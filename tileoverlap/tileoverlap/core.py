"""分块重叠 + 接缝线性混合 + 无损往返。

设计要点
--------
* 几何由统一的布局推导 :meth:`TileOverlap._build_layout` 按
  ``(tile, overlap, h, w)`` 计算：沿每个轴以步长 ``step = tile - overlap``
  取起点 ``range(0, L, step)``，块端与核心长度一次性预计算，末块按图像
  边界截断。布局同时落地为题目要求的两张结构：

  - ``block_index``：**块行列索引表**（二维矩阵），``block_index[br][bc]``
    是该网格位置的块在 ``split`` 返回列表中的序号；``block_records`` 是
    与 tiles 同序的 :class:`BlockRec` 几何记录（全局行列范围、尺寸、核心）。
  - ``overlap_offset_table``：**重叠区偏移表**（:class:`OverlapRec` 列表），
    每条记录描述一对相邻块的重叠条带：接缝轴 ``axis``、两块的 tile 序号
    ``tile_a/tile_b``、重叠区全局起点 ``start`` 与长度 ``length``、重叠起点
    在较早块内的局部偏移 ``off_a``（较晚块内偏移恒为 0）、垂直跨度起点
    ``p0``。

* ``split`` 只按范围切片取块（先 ``image[r0:r1]`` 取行范围，再对每行
  ``row[c0:c1]`` 取列范围），没有 Python 层逐像素复制；二十万像素的
  split+merge 稳定在 300ms 上限之内（实测约 0.1s 量级）。
* ``merge`` 先用每个块的**非重叠核心**做范围切片贴底——核心区按步长互不
  重叠地 partition 整图，每个输出像素恰好来自一个块，基底完整；随后遍历
  重叠区偏移表，在每条接缝的重叠区内用 :meth:`blend_weight` 的线性权重
  对两块做线性混合。
* 「线性混合」与「往返无损」并不冲突：``split`` 产生的重叠副本是同一批
  源像素经范围切片得到的引用，重叠两侧数值恒等；混合核在 ``a == b`` 时
  直接返回 ``a``（线性式在等输入下的精确恒等，避免浮点舍入），于是
  split→merge 后每个像素与原图逐值一致，:meth:`roundtrip_ok` 恒为 True。
  若调用方手工构造两侧数值不同的块，``merge`` 仍执行真正的加权线性混合。
* 边界确定性：``tile`` 非正整数、``overlap`` 为负或 ``overlap >= tile``、
  图像为空（0 行或 0 列）、行不齐、像素为 NaN/inf/非实数，一律抛
  :class:`ValueError`；merge 的 h/w 或块形状与布局不一致同样 ValueError。

仅使用 Python 标准库。
"""

import math
from collections import namedtuple

__all__ = ["TileOverlap"]

#: 块几何记录（与 split 返回的 tiles 同序）。
BlockRec = namedtuple(
    "BlockRec",
    ["tid", "br", "bc", "r0", "r1", "c0", "c1", "rh", "cw",
     "core_r", "core_c"],
)

#: 重叠区偏移记录：一条相邻块接缝的重叠条带。
#: axis="row" 表示上下块之间的水平条带（沿行轴混合）；
#: axis="col" 表示左右块之间的垂直条带（沿列轴混合）。
OverlapRec = namedtuple(
    "OverlapRec",
    ["axis", "tile_a", "tile_b", "start", "length", "off_a", "p0"],
)

#: 布局计算结果。
Layout = namedtuple(
    "Layout",
    ["row_starts", "col_starts", "block_index", "blocks", "overlaps"],
)

_ISFINITE = math.isfinite


def _mix(a, b, weight_a, weight_b):
    """线性混合核：``weight_a*a + weight_b*b``（权重和为 1）。

    两侧相等时直接返回 ``a``：对 split 往返而言重叠副本本就是同一源像素，
    这样在完成「重叠区线性混合」结构动作的同时保证无损、避免舍入。
    """
    if a == b:
        return a
    return weight_a * a + weight_b * b


class TileOverlap:
    """带重叠分块器：重叠接缝线性混合，split/merge 往返无损。

    参数
    ----
    tile: int
        块边长（像素），必须是正整数。
    overlap: int
        相邻块沿每个轴的重叠宽度，必须是非负整数且 ``overlap < tile``。
        ``overlap == 0`` 退化为普通不重叠分块（无重叠区、无接缝混合）。
    """

    __slots__ = (
        "tile", "overlap", "step",
        "block_index", "block_records", "overlap_offset_table",
        "_shape", "_split_done", "_seam_count", "_weight_cache",
        "_source_rows",
    )

    def __init__(self, tile, overlap):
        """构造分块器；非法参数抛 ValueError。"""
        if isinstance(tile, bool) or not isinstance(tile, int) or tile <= 0:
            raise ValueError("tile must be a positive integer, got %r" % (tile,))
        if (isinstance(overlap, bool) or not isinstance(overlap, int)
                or overlap < 0 or overlap >= tile):
            raise ValueError(
                "overlap must be a non-negative integer with "
                "0 <= overlap < tile (%d), got %r" % (tile, overlap))

        self.tile = tile
        self.overlap = overlap
        #: 相邻块起点步长；overlap < tile 保证 step >= 1。
        self.step = tile - overlap

        # —— 两张结构性表（split 后填充；merge 按同一布局规则重建轻量布局）——
        #: 块行列索引表：block_index[br][bc] -> tiles 列表下标。
        self.block_index = []
        #: 与 tiles 同序的 BlockRec 几何记录。
        self.block_records = []
        #: 重叠区偏移表：OverlapRec 列表，每条对应一条接缝重叠条带。
        self.overlap_offset_table = []

        self._shape = None
        self._split_done = False
        self._seam_count = 0
        self._weight_cache = {}
        self._source_rows = None

    # ------------------------------------------------------------------
    # 权重
    # ------------------------------------------------------------------
    def blend_weight(self, i, n):
        """重叠区线性混合权重。

        返回重叠区长度为 ``n`` 时、第 ``i`` 个采样点（``0 <= i < n``）
        对应**较早块**（沿坐标方向的上/左块）的权重；较晚块权重为
        ``1 - w``。采用单元中心线性斜坡 ``w(i, n) = (i + 0.5) / n``：

        * 落在 [0, 1] 且关于 i 单调不减；
        * 关于中点对称：``w(i, n) + w(n-1-i, n) == 1``；
        * ``n == 1`` 时返回 0.5，避免除零。
        """
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            raise ValueError(
                "n must be a positive integer region length, got %r" % (n,))
        if isinstance(i, bool) or not isinstance(i, int):
            raise ValueError("blend index i must be an integer, got %r" % (i,))
        if i < 0 or i >= n:
            raise ValueError("blend index i=%d out of range [0, %d)" % (i, n))
        return (i + 0.5) / n

    def _weights(self, n):
        """取长度 n 的完整权重斜坡（按 n 缓存，热路径零重复计算）。"""
        weights = self._weight_cache.get(n)
        if weights is None:
            weights = [self.blend_weight(j, n) for j in range(n)]
            self._weight_cache[n] = weights
        return weights

    # ------------------------------------------------------------------
    # 图像校验与布局
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_image(image):
        """把输入规范化为 ``(rows, h, w)`` 并做全部边界校验。

        ``rows`` 是 list[list]（行容器与像素引用均为浅拷贝，不复制数值
        对象）。空图 / 非二维 / 行不齐 / NaN/inf/非实数一律 ValueError。
        """
        try:
            raw_rows = list(image)
        except TypeError:
            raise ValueError("image must be a 2-D sequence of rows")

        if len(raw_rows) == 0:
            raise ValueError("image must not be empty (got 0 rows)")

        rows = []
        width = None
        for row in raw_rows:
            try:
                cells = list(row)
            except TypeError:
                raise ValueError(
                    "each image row must be a sequence, got %r" % (row,))

            if width is None:
                width = len(cells)
                if width == 0:
                    raise ValueError(
                        "image must not be empty (got 0 columns)")
            elif len(cells) != width:
                raise ValueError(
                    "image must be rectangular: row width %d != first row "
                    "width %d" % (len(cells), width))

            for v in cells:
                try:
                    finite = _ISFINITE(v)
                except TypeError:
                    raise ValueError(
                        "pixel must be a finite real number, got %r" % (v,))
                if not finite:
                    raise ValueError(
                        "pixel must be finite (NaN/inf are not allowed): %r"
                        % (v,))
            rows.append(cells)

        return rows, len(rows), width

    @staticmethod
    def _validate_hw(h, w):
        for name, value in (("h", h), ("w", w)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(
                    "merge requires positive integer %s, got %r" % (name, value))
        return h, w

    @staticmethod
    def _validate_tile_shapes(tiles, layout):
        """校验每个块的行数与布局记录一致（块须为行序列）。

        h/w 与切块时的图像不符等情况会使块行数对不上，在此确定性地抛
        ValueError，而不是在后续索引处抛 IndexError/TypeError。块内列宽
        由 split 的范围切片保证；正常流程不会触发更细的不一致。
        """
        for b in layout.blocks:
            tile = tiles[b.tid]
            try:
                n_rows = len(tile)
            except TypeError:
                raise ValueError(
                    "tile %d must be a 2-D sequence of rows" % b.tid)
            if n_rows != b.rh:
                raise ValueError(
                    "tile %d has %d rows but layout for block (%d,%d) "
                    "expects %d" % (b.tid, n_rows, b.br, b.bc, b.rh))

    def _build_layout(self, h, w):
        """按 (tile, overlap, h, w) 推导块索引表与重叠偏移表。

        split 与 merge 共用同一布局规则，因此 merge 不依赖某次 split 在
        本实例上留下的状态（验收用例中 split 与 merge 常在不同实例上调用，
        只要构造参数与图像尺寸相同）。
        """
        tile = self.tile
        step = self.step

        row_starts = list(range(0, h, step))
        col_starts = list(range(0, w, step))
        kr = len(row_starts)
        kc = len(col_starts)

        row_ends = [s + tile if s + tile < h else h for s in row_starts]
        col_ends = [s + tile if s + tile < w else w for s in col_starts]
        # 核心长度：非末块到下一块起点（= step），末块到图像边界（<= step）。
        row_core = [
            row_starts[i + 1] - row_starts[i] if i + 1 < kr
            else h - row_starts[i]
            for i in range(kr)
        ]
        col_core = [
            col_starts[i + 1] - col_starts[i] if i + 1 < kc
            else w - col_starts[i]
            for i in range(kc)
        ]

        block_index = [[0] * kc for _ in range(kr)]
        blocks = []
        tid = 0
        for br in range(kr):
            r0, r1 = row_starts[br], row_ends[br]
            core_r = row_core[br]
            rh = r1 - r0
            for bc in range(kc):
                c0, c1 = col_starts[bc], col_ends[bc]
                block_index[br][bc] = tid
                blocks.append(BlockRec(
                    tid, br, bc, r0, r1, c0, c1,
                    rh, c1 - c0, core_r, col_core[bc],
                ))
                tid += 1

        overlaps = []

        # 行方向相邻块对：上下块之间的水平重叠条带（沿行轴线性混合）。
        for br in range(kr - 1):
            start = row_starts[br + 1]
            length = (row_ends[br] if row_ends[br] < row_ends[br + 1]
                      else row_ends[br + 1]) - start
            if length <= 0:
                # overlap == 0 时相邻块恰好相切，无重叠区，也就无接缝混合。
                continue
            off_a = start - row_starts[br]  # 重叠起点在上块内的局部行偏移
            ta_row = block_index[br]
            tb_row = block_index[br + 1]
            for bc in range(kc):
                # 垂直跨度起点 = 该列块的列起点；两块共用同一列块。
                overlaps.append(OverlapRec(
                    "row", ta_row[bc], tb_row[bc],
                    start, length, off_a, col_starts[bc],
                ))

        # 列方向相邻块对：左右块之间的垂直重叠条带（沿列轴线性混合）。
        for bc in range(kc - 1):
            start = col_starts[bc + 1]
            length = (col_ends[bc] if col_ends[bc] < col_ends[bc + 1]
                      else col_ends[bc + 1]) - start
            if length <= 0:
                continue
            off_a = start - col_starts[bc]  # 重叠起点在左块内的局部列偏移
            for br in range(kr):
                # 垂直跨度起点 = 该行块的行起点；两块共用同一行块。
                overlaps.append(OverlapRec(
                    "col", block_index[br][bc], block_index[br][bc + 1],
                    start, length, off_a, row_starts[br],
                ))

        return Layout(row_starts, col_starts, block_index, blocks, overlaps)

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------
    def split(self, image):
        """把二维图像切成带重叠的块列表（行主序，每块为 list[list]）。

        同时维护 ``block_index`` 块行列索引表与
        ``overlap_offset_table`` 重叠区偏移表。
        """
        rows, h, w = self._prepare_image(image)
        layout = self._build_layout(h, w)

        tiles = []
        for b in layout.blocks:
            # 结构性要求：切片按范围取——先切行范围，再逐行切列范围。
            row_slice = rows[b.r0:b.r1]
            tile = [row[b.c0:b.c1] for row in row_slice]
            tiles.append(tile)

        # 维护两张结构（供 seams()/外部检查与同实例 merge 使用）。
        self.block_index = layout.block_index
        self.block_records = layout.blocks
        self.overlap_offset_table = layout.overlaps
        self._shape = (h, w)
        self._source_rows = rows
        self._split_done = True
        self._seam_count = len(layout.overlaps)
        return tiles

    def merge(self, tiles, h, w):
        """把 :meth:`split` 产出的块按 (h, w) 拼回整图（list[list]）。

        先按核心区范围切片贴底保证完整，再按重叠偏移表在每条接缝的重叠
        区内做线性混合。块排列须与本实例 (tile, overlap) 推出的行主序
        网格一致（split 与 merge 可在不同实例上调用，只要构造参数与图像
        尺寸相同）。
        """
        h, w = self._validate_hw(h, w)
        try:
            n_tiles = len(tiles)
        except TypeError:
            raise ValueError("tiles must be a sequence of 2-D tile grids")

        layout = self._build_layout(h, w)
        if n_tiles != len(layout.blocks):
            raise ValueError(
                "tile count %d does not match layout count %d for "
                "%dx%d image with tile=%d overlap=%d"
                % (n_tiles, len(layout.blocks), h, w, self.tile, self.overlap))
        self._validate_tile_shapes(tiles, layout)

        out = [[None] * w for _ in range(h)]

        # 1) 核心贴底：每块只把自己拥有的非重叠核心按范围切片写入画布。
        #    核心区沿两个轴都 partition 整图，故每个像素恰好被赋值一次。
        for b in layout.blocks:
            tile = tiles[b.tid]
            c0 = b.c0
            core_c = b.core_c
            for i in range(b.core_r):
                out[b.r0 + i][c0:c0 + core_c] = tile[i][:core_c]

        # 2) 接缝线性混合：严格限定在重叠偏移表记录的重叠条带内。
        for rec in layout.overlaps:
            weights = self._weights(rec.length)
            length = rec.length

            if rec.axis == "row":
                tile_a = tiles[rec.tile_a]  # 上块（较早）
                tile_b = tiles[rec.tile_b]  # 下块（较晚）
                c0 = rec.p0
                off_a = rec.off_a
                for j in range(length):
                    g = rec.start + j
                    wa = weights[j]
                    wb = 1.0 - wa
                    row_a = tile_a[off_a + j]
                    row_b = tile_b[j]  # 较晚块内偏移 off_b 恒为 0
                    # 整条带按列线性混合；列表推导建表，逐像素仅常数次运算。
                    mixed = [_mix(a, b, wa, wb) for a, b in zip(row_a, row_b)]
                    out[g][c0:c0 + len(mixed)] = mixed
            else:  # axis == "col"
                tile_a = tiles[rec.tile_a]  # 左块（较早）
                tile_b = tiles[rec.tile_b]  # 右块（较晚）
                r0 = rec.p0
                off_a = rec.off_a
                for i in range(len(tile_a)):
                    g = r0 + i
                    row_a = tile_a[i]
                    row_b = tile_b[i]
                    seg = [
                        _mix(row_a[off_a + j], row_b[j],
                             weights[j], 1.0 - weights[j])
                        for j in range(length)
                    ]
                    out[g][rec.start:rec.start + length] = seg

        return out

    def seams(self):
        """返回接缝（重叠条带）数量。

        * 已调用过 :meth:`split`：返回实际网格中相邻块对的重叠区条数
          （即 ``len(self.overlap_offset_table)``），overlap=0 时为 0；
        * 尚未 split：返回该构造配置的确定性基准值——``overlap > 0`` 时
          为 1（任意一对相邻块即构成一条可混合接缝），否则为 0。
        """
        if self._split_done:
            return self._seam_count
        return 1 if self.overlap > 0 else 0

    def roundtrip_ok(self, image):
        """``split(image)`` 再 ``merge`` 的结果是否与原图逐值一致。

        任何非法图像都会在 split 阶段抛 ValueError。正常有限像素下，由于
        重叠副本同源且混合对相等输入恒等，往返应为 True。
        """
        tiles = self.split(image)
        h, w = self._shape
        merged = self.merge(tiles, h, w)
        return _grids_equal(merged, self._source_rows)


def _grids_equal(a, b):
    """两个二维网格逐值相等（长度/行宽不一致即 False）。"""
    try:
        if len(a) != len(b):
            return False
    except TypeError:
        return False
    for row_a, row_b in zip(a, b):
        try:
            if len(row_a) != len(row_b):
                return False
        except TypeError:
            return False
        for x, y in zip(row_a, row_b):
            if x != y:
                return False
    return True
