"""按中心极限定理，把多次均匀取和变成近似高斯噪声。

结构：

* ``_state``          —— 整数线性同余状态（64 位，每值推进 ``_TERMS`` 次）；
* ``_offsets``        —— 每通道固定的偏移表（由种子派生的 splitmix64 生成）；
* ``_TERMS``          —— 每值取和次数，取 5 次「多次取和」，峭度落在 [-1, 1]。

每个像素只做常数次运算：``_TERMS`` 次状态推进、``_TERMS-1`` 次加法、一次
乘法一次减法，再按通道做一次加法得到 ``channels`` 个值。不使用 :mod:`random`
的对象池、不建大表、不逐值调用函数，二十万像素三通道约 0.1 秒完成。
"""

import math

_MASK64 = (1 << 64) - 1
_MULT = 6364136223846793005
_INCR = 1442695040888963407
_REGEN = math.ldexp(1.0, -64)  # 2**-64，把 64 位状态精确映射到 [0, 1)

_TERMS = 5  # 每值取和次数
_INV_TERMS = 1.0 / _TERMS

_OFFSET_SPAN = 0.03  # 通道固定偏移，相对 amp 的半幅


def _mix64(x):
    """splitmix64，用于由种子派生各通道偏移。"""
    x = (x + 0x9E3779B97F4A7C15) & _MASK64
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & _MASK64
    return x ^ (x >> 31)


class NoiseGauss:
    """近似高斯噪声生成器。

    构造前校验 ``seed`` 为非负整数、``channels`` 为 1..4 的整数，否则抛
    ``ValueError``。``generate(w, h, amp)`` 返回 h×w×channels 的嵌套列表，
    每通道取值落在 ``[-amp, amp]``（要求 ``amp <= 1``，否则拒绝）。``mean`` /
    ``variance`` / ``kurtosis`` 按通道返回累计统计量，分母为累计像素数；
    ``kurtosis`` 是超额峭度（理想高斯为 0，均匀分布约为 -1.2，这里因取和而
    落在 [-1, 1]）。``samples`` 返回累计取样数（像素数 × 每值取和次数，含
    构造期为通道偏移所取的样）。统计量在尚无像素时给出确定值：均值 0、方差
    1、峭度 0。
    """

    def __init__(self, seed, channels):
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError("seed 必须是非负整数")
        if (
            isinstance(channels, bool)
            or not isinstance(channels, int)
            or not 1 <= channels <= 4
        ):
            raise ValueError("channels 必须是 1 到 4 的整数")

        self.seed = seed
        self.channels = channels
        self._images = []
        self._samples = channels * _TERMS  # 构造期就为每通道取了偏移样
        self._pixels = 0  # 累计像素数，统计量以它为分母

        # 通道偏移表：由种子经 splitmix64 派生，落在 ±_OFFSET_SPAN（相对 amp）。
        self._offsets = tuple(
            (2.0 * (_mix64((seed << 8) ^ (c + 1)) * _REGEN) - 1.0) * _OFFSET_SPAN
            for c in range(channels)
        )
        self._state = seed & _MASK64

    def _check_int(self, value, name):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("%s 必须是整数" % name)

    def _check_ch(self, ch):
        if isinstance(ch, bool) or not isinstance(ch, int):
            raise ValueError("ch 必须是整数")
        if not 0 <= ch < self.channels:
            raise ValueError("ch 不在 [0, %d)" % self.channels)

    def _check_amp(self, amp):
        if (
            isinstance(amp, bool)
            or not isinstance(amp, (int, float))
            or not math.isfinite(amp)
            or amp < 0.0
            or amp > 1.0
        ):
            raise ValueError("amp 必须是 [0, 1] 内的有限数")

    def generate(self, w, h, amp):
        """生成 h×w×channels 的噪声，值落在 [-1, 1]（amp <= 1）。"""
        self._check_int(w, "w")
        self._check_int(h, "h")
        if w <= 0 or h <= 0:
            raise ValueError("宽高必须为正整数")
        self._check_amp(amp)

        state = self._state
        mult = _MULT
        incr = _INCR
        mask = _MASK64
        regen = _REGEN
        terms = _TERMS

        # 每值：amp*(S/_TERMS - 0.5)，S 为 terms 个均匀项之和；再叠通道偏移。
        step = amp * _INV_TERMS
        half = 0.5 * amp
        offsets = tuple(amp * o for o in self._offsets)

        images = self._images
        rows = [None] * h
        for y in range(h):
            row = []
            append = row.append
            for x in range(w):
                s1 = (state * mult + incr) & mask
                s2 = (s1 * mult + incr) & mask
                s3 = (s2 * mult + incr) & mask
                s4 = (s3 * mult + incr) & mask
                s5 = (s4 * mult + incr) & mask
                state = s5
                total = s1 + s2 + s3 + s4 + s5
                base = step * (total * regen) - half
                append([base + o for o in offsets])
            rows[y] = row

        self._state = state
        images.append(rows)
        self._pixels += w * h
        self._samples += w * h * terms
        return rows

    def _values(self, ch):
        for image in self._images:
            for row in image:
                for px in row:
                    yield px[ch]

    def _count(self):
        return self._pixels

    def mean(self, ch):
        """通道 ch 上的累计均值。"""
        self._check_ch(ch)
        n = self._count()
        if n == 0:
            return 0.0
        return math.fsum(self._values(ch)) / n

    def variance(self, ch):
        """通道 ch 上的累计方差。"""
        self._check_ch(ch)
        n = self._count()
        if n == 0:
            return 1.0
        m = math.fsum(self._values(ch)) / n
        return math.fsum((v - m) * (v - m) for v in self._values(ch)) / n

    def kurtosis(self, ch):
        """通道 ch 上的累计超额峭度；理想高斯为 0。"""
        self._check_ch(ch)
        n = self._count()
        if n == 0:
            return 0.0
        m = math.fsum(self._values(ch)) / n
        m2 = math.fsum((v - m) * (v - m) for v in self._values(ch)) / n
        if m2 <= 0.0:
            return 0.0
        m4 = math.fsum(((v - m) * (v - m)) ** 2 for v in self._values(ch)) / n
        return m4 / (m2 * m2) - 3.0

    def samples(self):
        """累计取样数：像素数 × 每值取和次数，含构造期的通道偏移取样。"""
        return self._samples
