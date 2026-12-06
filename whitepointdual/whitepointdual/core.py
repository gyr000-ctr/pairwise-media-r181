"""双白点估计：白点（逐通道最大值）与灰世界（逐通道均值）交叉校验。

只信白点会被高光骗，因此同时维护两张估计表；两者不一致（或估计本身
不接近中性）时走保守路线，所有通道增益为 1，不做校正。

统计阶段对图像只做单趟遍历，两张表与一致性标记在同一个循环中产生。
"""

import math


class WhitePointDual:
    """白点 + 灰世界双估计的白平衡器。"""

    _NUM = (int, float)

    def __init__(self, max_gain, tol):
        if isinstance(max_gain, bool) or not isinstance(max_gain, self._NUM):
            raise ValueError("max_gain 必须是正有限数")
        if isinstance(tol, bool) or not isinstance(tol, self._NUM):
            raise ValueError("tol 必须是 (0, 1] 内的有限数")

        max_gain = float(max_gain)
        tol = float(tol)
        if not math.isfinite(max_gain) or max_gain <= 0:
            raise ValueError("max_gain 必须是正有限数")
        if not math.isfinite(tol) or tol <= 0 or tol > 1:
            raise ValueError("tol 必须是 (0, 1] 内的有限数")

        self.max_gain = max_gain
        self.tol = tol

        # 两张估计表 + 一致性标记（结构性要求）
        self._white = None          # 白点表（逐通道最大值）
        self._gray = None           # 灰世界表（逐通道均值）
        self._consistent = True     # 两估计是否一致
        self._count = 0

    # ------------------------------------------------------------------
    # 单趟统计
    # ------------------------------------------------------------------
    def _analyze(self, image):
        """单趟遍历图像，同时填充白点表、灰世界表和一致性标记。"""
        if image is None:
            raise ValueError("image 不能为 None")

        num_types = self._NUM
        count = 0
        sr = sg = sb = 0.0
        mr = mg = mb = -math.inf

        try:
            rows = iter(image)
        except TypeError:
            raise ValueError("image 必须是像素行的序列") from None

        try:
            for row in rows:
                for px in row:
                    if type(px) is not tuple and type(px) is not list:
                        raise ValueError("像素必须是三元组")
                    if len(px) != 3:
                        raise ValueError("像素必须是三元组")
                    r = px[0]
                    g = px[1]
                    b = px[2]
                    if not (isinstance(r, num_types)
                            and isinstance(g, num_types)
                            and isinstance(b, num_types)):
                        raise ValueError("像素各通道必须是数值")
                    # NaN 检测（x != x 仅对 NaN 成立）
                    if r != r or g != g or b != b:
                        raise ValueError("像素通道不能为 NaN")

                    sr += r
                    sg += g
                    sb += b
                    if r > mr:
                        mr = r
                    if g > mg:
                        mg = g
                    if b > mb:
                        mb = b
                    count += 1
        except TypeError:
            raise ValueError("像素行必须是可迭代的三元组序列") from None

        if count == 0:
            self._white = (0.0, 0.0, 0.0)
            self._gray = (0.0, 0.0, 0.0)
            self._consistent = True
            self._count = 0
            return

        self._white = (float(mr), float(mg), float(mb))
        self._gray = (sr / count, sg / count, sb / count)
        self._count = count
        self._consistent = self._evaluate_consistency()

    # ------------------------------------------------------------------
    # 一致性判定
    # ------------------------------------------------------------------
    def _evaluate_consistency(self):
        tol = self.tol
        tiny = 1e-12
        w = self._white
        g = self._gray

        # 两张估计表逐通道的相对偏差（分母取两值中的较大者，避免除零）
        for a, b in zip(w, g):
            denom = max(abs(a), abs(b), tiny)
            if abs(a - b) / denom > tol:
                return False

        # 灰世界估计本身须落在中性附近：纯高光或整体偏色的场景里
        # 白点与灰世界可能恰好吻合，却并不能说明场景是中性灰。
        mean = (g[0] + g[1] + g[2]) / 3.0
        denom = max(abs(mean), tiny)
        for c in g:
            if abs(c - mean) / denom > tol:
                return False

        return True

    # ------------------------------------------------------------------
    # 对外接口
    # ------------------------------------------------------------------
    def estimate(self, image):
        """白点估计三元组（逐通道最大值）。"""
        self._analyze(image)
        return self._white

    def estimate_gray(self, image):
        """灰世界估计三元组（逐通道均值）。"""
        self._analyze(image)
        return self._gray

    def consistent(self, image):
        """两张估计表是否一致。"""
        self._analyze(image)
        return self._consistent

    def gain(self, image=None):
        """最终增益三元组。

        不一致时保守返回 (1, 1, 1)；一致时由白点表导出并夹在
        [1/max_gain, max_gain] 内。不传 image 时使用最近一次统计结果。
        """
        if image is not None:
            self._analyze(image)
        elif self._white is None:
            raise ValueError("尚无统计结果，请先传入 image")

        if not self._consistent:
            return (1.0, 1.0, 1.0)

        w = self._white
        ref = (w[0] + w[1] + w[2]) / 3.0
        if ref <= 0.0:
            return (1.0, 1.0, 1.0)

        lo = 1.0 / self.max_gain
        hi = self.max_gain
        gains = []
        for channel in w:
            if channel <= 0.0:
                gains.append(1.0)
                continue
            value = ref / channel
            if value < lo:
                value = lo
            elif value > hi:
                value = hi
            gains.append(value)
        return (gains[0], gains[1], gains[2])

    def correct(self, image):
        """校正图：逐像素乘增益并夹到 [0, 1]。"""
        self._analyze(image)
        if self._count == 0:
            return []

        gr, gg, gb = self.gain()

        # 保守路线 / 恒等增益：只需复制容器，避免逐像素运算。
        if gr == 1.0 and gg == 1.0 and gb == 1.0:
            return [list(row) for row in image]

        out = []
        for row in image:
            new_row = []
            append = new_row.append
            for px in row:
                r, g, b = px
                r = r * gr
                if r > 1.0:
                    r = 1.0
                elif r < 0.0:
                    r = 0.0
                g = g * gg
                if g > 1.0:
                    g = 1.0
                elif g < 0.0:
                    g = 0.0
                b = b * gb
                if b > 1.0:
                    b = 1.0
                elif b < 0.0:
                    b = 0.0
                append((r, g, b))
            out.append(new_row)
        return out
