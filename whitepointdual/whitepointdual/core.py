"""白点 + 灰世界双估计白平衡（whitepointdual）。

只信「白点」估计会被高光 / 镜面反射骗到，因此每个图像都在**单趟遍历**
中同时统计两张估计表：

* ``white_table``：白点表 —— 逐通道最大值（最亮白补丁）；
* ``gray_table``：灰世界表 —— 逐通道均值；
* ``consistency_flag``：两张估计表是否一致的标记（bool）。

统计只遍历像素一次，两张表与一致性标记在同一个循环内产生；
``estimate`` / ``estimate_gray`` / ``consistent`` / ``gain`` /
``correct`` 全部复用这次单趟统计的结果。

领域约束：两估计任一通道的相对偏差超过 ``tol`` 时 ``consistent`` 为
``False``，此时 ``gain`` 三个通道必须全部为 1（保守不校正）。此外，
均匀偏色图上白点表与灰世界表会逐通道完全相同，单靠两表互比无法发现
偏色，所以一致性还要求每张表自身的通道失衡不超过 ``tol`` —— 任一
不满足都走保守路线。

仅使用 Python 标准库。
"""

import math


class WhitePointDual:
    """白点 + 灰世界双估计的白平衡器。

    构造参数
    --------
    max_gain : int / float
        最终增益的正有限上界（一致路线下另取对称下界 ``1/max_gain``）。
        为 0、负数、NaN 或无穷大时抛 ``ValueError``。
    tol : int / float
        相对偏差容差，必须是 ``(0, 1]`` 内的有限数。为 0、负数、
        大于 1、NaN 或无穷大时抛 ``ValueError``。

    接口
    ----
    estimate(image)      -> (r, g, b)  白点三元组（逐通道最大值）
    estimate_gray(image) -> (r, g, b)  灰世界三元组（逐通道均值）
    consistent(image)    -> bool       两估计是否一致
    gain(image=None)     -> (r, g, b)  最终增益（不一致时全为 1）
    correct(image)       -> 校正后的图像（行的列表）
    """

    def __init__(self, max_gain, tol):
        self.max_gain = self._validate_positive_finite(max_gain, "max_gain")
        self.tol = self._validate_tol(tol)

        # —— 结构性要求：两张估计表 + 一致性标记 ——
        self.white_table = None         # 白点表：(R, G, B) 逐通道最大值
        self.gray_table = None          # 灰世界表：(R, G, B) 逐通道均值
        self.consistency_flag = False   # 一致性标记（严格的 True/False 单例）
        self.pixel_count = 0

    # ------------------------------------------------------------------
    # 构造参数校验
    # ------------------------------------------------------------------
    @staticmethod
    def _as_finite_float(value, name):
        # bool 是 int 的子类：True -> 1.0、False -> 0.0，按普通数值处理，
        # 于是 max_gain=False / tol=False 都会被下面的范围检查拒绝。
        if not isinstance(value, (int, float)):
            raise ValueError(
                f"{name} 必须是有限数值，收到 {type(value).__name__}: {value!r}"
            )
        result = float(value)
        if not math.isfinite(result):
            raise ValueError(f"{name} 必须是有限数，收到 {value!r}")
        return result

    @classmethod
    def _validate_positive_finite(cls, value, name):
        result = cls._as_finite_float(value, name)
        if result <= 0.0:  # 覆盖 0 与负数（NaN 已在 finite 检查中排除）
            raise ValueError(f"{name} 必须是正有限数，收到 {value!r}")
        return result

    @classmethod
    def _validate_tol(cls, value):
        result = cls._as_finite_float(value, "tol")
        if result <= 0.0 or result > 1.0:  # 区间 (0, 1]，1.0 合法
            raise ValueError(f"tol 必须是 (0, 1] 内的有限数，收到 {value!r}")
        return result

    # ------------------------------------------------------------------
    # 单趟统计：一次遍历同时填充白点表、灰世界表与一致性标记
    # ------------------------------------------------------------------
    def _analyze(self, image):
        if image is None:
            raise ValueError("image 必须是像素行的序列，不能为 None")

        try:
            row_iterator = iter(image)
        except TypeError:
            raise ValueError("image 必须是像素行的序列（二维图像）") from None

        count = 0
        sum_r = 0.0
        sum_g = 0.0
        sum_b = 0.0
        max_r = -math.inf
        max_g = -math.inf
        max_b = -math.inf

        for row in row_iterator:
            try:
                pixel_iterator = iter(row)
            except TypeError:
                raise ValueError("图像的每一行都必须是像素三元组的序列") from None

            for pixel in pixel_iterator:
                # 像素必须是长度恰好为 3 的 tuple / list
                if isinstance(pixel, (tuple, list)):
                    if len(pixel) != 3:
                        raise ValueError("像素必须是包含 R/G/B 三个通道的三元组")
                    r = pixel[0]
                    g = pixel[1]
                    b = pixel[2]
                else:
                    raise ValueError("像素必须是包含 R/G/B 三个通道的三元组")

                if not (isinstance(r, (int, float))
                        and isinstance(g, (int, float))
                        and isinstance(b, (int, float))):
                    raise ValueError("像素的 R/G/B 通道必须全部是数值")

                # NaN 检测：NaN 是唯一与自身不相等的浮点数，且比
                # math.isnan 少一次函数调用，热路径上更快。
                if r != r or g != g or b != b:
                    raise ValueError("像素通道不能为 NaN")

                sum_r += r
                sum_g += g
                sum_b += b
                if r > max_r:
                    max_r = r
                if g > max_g:
                    max_g = g
                if b > max_b:
                    max_b = b
                count += 1

        self.pixel_count = count

        # 空图：两张表归零、标记为一致，交由 correct 返回空列表；
        # 估计类接口则给出确定的 (0, 0, 0) 三元组。
        if count == 0:
            self.white_table = (0.0, 0.0, 0.0)
            self.gray_table = (0.0, 0.0, 0.0)
            self.consistency_flag = True
            return

        white_table = (float(max_r), float(max_g), float(max_b))
        gray_table = (sum_r / count, sum_g / count, sum_b / count)

        self.white_table = white_table
        self.gray_table = gray_table
        self.consistency_flag = self._check_consistency(white_table, gray_table)

    # ------------------------------------------------------------------
    # 一致性判定
    # ------------------------------------------------------------------
    @staticmethod
    def _relative_deviation(a, b):
        """对称相对偏差 ``|a-b| / max(|a|, |b|, 1e-12)``。

        分母取两值中较大的绝对值并带极小地板，避免零值除零，同时让
        偏差度量对两个估计对称。
        """
        scale = max(abs(a), abs(b), 1e-12)
        return abs(a - b) / scale

    def _check_consistency(self, white_table, gray_table):
        tol = self.tol

        # 规则一（题面领域约束）：两张估计表任一通道相对偏差超过 tol
        # 即不一致。
        for white_c, gray_c in zip(white_table, gray_table):
            if self._relative_deviation(white_c, gray_c) > tol:
                return False

        # 规则二（保守中性校验）：均匀偏色图上两张表逐通道相等，规则一
        # 不会报警；但白平衡的前提是估计出的光源接近中性，因此要求每张
        # 表自身三通道的相对失衡也不超过 tol。任一不满足都走保守路线。
        for table in (white_table, gray_table):
            channel_mean = (table[0] + table[1] + table[2]) / 3.0
            scale = max(abs(channel_mean), 1e-12)
            for channel in table:
                if abs(channel - channel_mean) / scale > tol:
                    return False

        return True

    # ------------------------------------------------------------------
    # 对外接口
    # ------------------------------------------------------------------
    def estimate(self, image):
        """白点估计：返回白点三元组（逐通道最大值）。

        调用会触发一次单趟统计并刷新两张估计表与一致性标记。
        """
        self._analyze(image)
        return self.white_table

    def estimate_gray(self, image):
        """灰世界估计：返回灰世界三元组（逐通道均值）。"""
        self._analyze(image)
        return self.gray_table

    def consistent(self, image):
        """返回两张估计（含中性度校验）是否一致的 bool。"""
        self._analyze(image)
        return self.consistency_flag

    def gain(self, image=None):
        """返回最终增益三元组 ``(gr, gg, gb)``。

        * 传入 ``image`` 时先做单趟统计；
        * 不传参数时复用最近一次统计维护的两张表（例如先调用
          ``correct`` / ``estimate`` 之后）。

        不一致（保守路线）时三个增益全部为精确的 ``1.0``；一致时以
        白点表三通道均值作为中性参考，``gain_c = ref / white_c``，
        并夹到 ``[1/max_gain, max_gain]``。
        """
        if image is not None:
            self._analyze(image)
        elif self.white_table is None:
            raise ValueError("尚无统计结果：请传入 image，或先调用 estimate/correct")
        return self._gain_from_tables()

    def _gain_from_tables(self):
        # 保守路线：不一致一律恒等增益。
        if not self.consistency_flag:
            return (1.0, 1.0, 1.0)

        white = self.white_table
        reference = (white[0] + white[1] + white[2]) / 3.0

        # 退化场景（全黑 / 非有限值）下不做校正，保证行为确定。
        if not math.isfinite(reference) or reference <= 0.0:
            return (1.0, 1.0, 1.0)

        lower = 1.0 / self.max_gain
        upper = self.max_gain
        gains = []
        for channel in white:
            if not math.isfinite(channel) or channel <= 0.0:
                gains.append(1.0)
                continue
            value = reference / channel
            if value > upper:
                value = upper
            elif value < lower:
                value = lower
            gains.append(value)
        return (gains[0], gains[1], gains[2])

    def correct(self, image):
        """返回校正后的图像：外层为行的列表，每行是像素三元组的列表。

        统计只单趟遍历一次；随后按最终增益做一次逐像素变换。恒等增益
        （保守路线或中性白点）时只复制行容器、不做逐像素运算，以满足
        二十万像素 300ms 的硬性能要求。
        """
        self._analyze(image)

        if self.pixel_count == 0:
            return []

        gr, gg, gb = self._gain_from_tables()

        # 恒等增益快路径：不触碰每个像素的算术。
        if gr == 1.0 and gg == 1.0 and gb == 1.0:
            return [list(row) for row in image]

        output = []
        append_row = output.append
        for row in image:
            new_row = []
            append_pixel = new_row.append
            for pixel in row:
                r = pixel[0] * gr
                if r > 1.0:
                    r = 1.0
                elif r < 0.0:
                    r = 0.0

                g = pixel[1] * gg
                if g > 1.0:
                    g = 1.0
                elif g < 0.0:
                    g = 0.0

                b = pixel[2] * gb
                if b > 1.0:
                    b = 1.0
                elif b < 0.0:
                    b = 0.0

                append_pixel((r, g, b))
            append_row(new_row)
        return output
