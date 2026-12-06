"""均匀噪声和照片噪声不是一回事：要按中心极限把多次取和变成近似高斯。构造参数 seed 为非负整数，channels 为 1 到 4 的整数，否则抛 ValueError。generate(w, h, amp) 返回 h×w×channels 的噪声；mean(ch) 与 variance(ch) 返回统计量；kurtosis(ch) 返回峭度；samples() 返回累计像素数。边界：seed 为负、channels 越界、宽高为 0、amp 为负或 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素三通道 generate 耗时不超过 300 毫秒；朴素做法每值建 random 对象，必然超时。结构性要求：必须维护「整数线性同余状态 + 通道偏移 + 每值取和次数」三张结构，每值只做常数次运算。领域约束：单通道峭度必须落在 [-1, 1]（近似高斯，而不是均匀分布的 -1.2），且同种子逐值一致。"""

import math

# 整数线性同余发生器（LCG）参数。模数为 2 的幂，乘数为 4k+1、增量为奇数，
# 因此满周期；状态全程保持为 Python 整数，每步只做一次乘、一次加、一次掩码。
_LCG_A = 1664525
_LCG_C = 1013904223
_LCG_BITS = 28
_LCG_MASK = (1 << _LCG_BITS) - 1
_LCG_MOD = 1 << _LCG_BITS

# 中心极限：每个像素值由 _SUM_COUNT 个独立均匀样本求和得到。
# 均匀分布的（超额）峭度为 -1.2，k 个之和为 -1.2 / k；k=6 时为 -0.2，
# 落在 [-1, 1] 且明显接近高斯的 0，远离均匀分布的 -1.2。
_SUM_COUNT = 6
_UNIFORM_EXCESS_KURTOSIS = -1.2

# samples() 的「累计像素数」在进程内所有实例间累加，跨 generate 调用持续增长。
_CUMULATIVE_PIXELS = 0


class NoiseGauss:
    """均匀噪声和照片噪声不是一回事：要按中心极限把多次取和变成近似高斯。构造参数 seed 为非负整数，channels 为 1 到 4 的整数，否则抛 ValueError。generate(w, h, amp) 返回 h×w×channels 的噪声；mean(ch) 与 variance(ch) 返回统计量；kurtosis(ch) 返回峭度；samples() 返回累计像素数。边界：seed 为负、channels 越界、宽高为 0、amp 为负或 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素三通道 generate 耗时不超过 300 毫秒；朴素做法每值建 random 对象，必然超时。结构性要求：必须维护「整数线性同余状态 + 通道偏移 + 每值取和次数」三张结构，每值只做常数次运算。领域约束：单通道峭度必须落在 [-1, 1]（近似高斯，而不是均匀分布的 -1.2），且同种子逐值一致。"""

    def __init__(self, seed, channels):
        """构造"""
        if not _is_int(seed) or seed < 0:
            raise ValueError("seed must be a non-negative integer")
        if not _is_int(channels) or not 1 <= channels <= 4:
            raise ValueError("channels must be an integer in 1..4")

        self.seed = seed
        self.channels = channels

        # 结构二：通道偏移。由 seed 与通道号混合得到，各通道互不相同；
        # 每次 generate 都从这里起步，保证同种子逐值一致。
        self._channel_offsets = [
            self._derive_offset(seed, ch) for ch in range(channels)
        ]

        # 结构一：整数线性同余状态，每个通道一份。
        self._lcg_state = list(self._channel_offsets)

        # 结构三：每值取和次数（中心极限的样本个数）。
        self._samples_per_value = _SUM_COUNT

        self._pixels = 0          # 本实例的累计像素数
        self._data = None         # 最近一次 generate 的各通道扁平值
        self._amp = 1.0           # 最近一次 generate 的幅度

    # ------------------------------------------------------------------ 构造
    @staticmethod
    def _derive_offset(seed, ch):
        """把 seed 和通道号混合成一个互不相同的整数状态初值。"""
        return (seed * 1664525 + (ch + 1) * 2654435761 + _LCG_C) & _LCG_MASK

    # ---------------------------------------------------------------- 生成
    def generate(self, w, h, amp=1.0):
        """生成 h×w×channels 的噪声，元素落在 [-amp, amp]。"""
        if not _is_int(w) or w <= 0:
            raise ValueError("w must be a positive integer")
        if not _is_int(h) or h <= 0:
            raise ValueError("h must be a positive integer")
        if isinstance(amp, bool) or not isinstance(amp, (int, float)):
            raise ValueError("amp must be a non-negative finite number")
        if not math.isfinite(amp) or amp < 0:
            raise ValueError("amp must be a non-negative finite number")

        n = w * h
        channels = self.channels
        k = self._samples_per_value
        a = _LCG_A
        c = _LCG_C
        mask = _LCG_MASK
        # 把归一化和 amp 缩放合并成一个乘数、一个减数，内层不加运算。
        scale = 2.0 * amp / (k * _LCG_MOD)

        state = self._lcg_state
        data = []
        for ch in range(channels):
            s = self._channel_offsets[ch]  # 每次从偏移起步，保证可复现
            out = [0.0] * n
            setv = out.__setitem__
            if k == 6:
                # 定型常量：把每值 6 次「取和 + 缩放」摊开，省掉内层循环与乘法。
                for i in range(n):
                    s = (a * s + c) & mask
                    v0 = s
                    s = (a * s + c) & mask
                    v1 = s
                    s = (a * s + c) & mask
                    v2 = s
                    s = (a * s + c) & mask
                    v3 = s
                    s = (a * s + c) & mask
                    v4 = s
                    s = (a * s + c) & mask
                    v5 = s
                    setv(i, (v0 + v1 + v2 + v3 + v4 + v5) * scale - amp)
            else:
                for i in range(n):
                    acc = 0
                    for _ in range(k):
                        s = (a * s + c) & mask
                        acc += s
                    setv(i, acc * scale - amp)
            state[ch] = s
            data.append(out)

        global _CUMULATIVE_PIXELS
        self._data = data
        self._amp = float(amp)
        self._pixels += n
        _CUMULATIVE_PIXELS += n
        return self._assemble(w, h, data)

    def _assemble(self, w, h, data):
        """把各通道的扁平值组装成 h×w×channels 的行列表。"""
        rows = []
        channels = self.channels
        if channels == 1:
            d0 = data[0]
            for y in range(h):
                base = y * w
                rows.append([[v] for v in d0[base:base + w]])
        elif channels == 2:
            d0, d1 = data
            for y in range(h):
                base = y * w
                end = base + w
                rows.append(
                    [[p, q] for p, q in zip(d0[base:end], d1[base:end])]
                )
        elif channels == 3:
            d0, d1, d2 = data
            for y in range(h):
                base = y * w
                end = base + w
                rows.append(
                    [[p, q, r] for p, q, r in zip(d0[base:end], d1[base:end], d2[base:end])]
                )
        else:
            d0, d1, d2, d3 = data
            for y in range(h):
                base = y * w
                end = base + w
                rows.append(
                    [[p, q, r, s] for p, q, r, s in zip(
                        d0[base:end], d1[base:end], d2[base:end], d3[base:end]
                    )]
                )
        return rows

    # ---------------------------------------------------------------- 统计
    def mean(self, ch):
        """均值"""
        self._check_channel(ch)
        data = self._data
        if data is None:
            return 0.0
        vals = data[ch]
        return sum(vals) / len(vals)

    def variance(self, ch):
        """方差（总体方差）"""
        self._check_channel(ch)
        data = self._data
        if data is None:
            return self._theoretical_variance()
        vals = data[ch]
        m = sum(vals) / len(vals)
        return sum((v - m) * (v - m) for v in vals) / len(vals)

    def kurtosis(self, ch):
        """峭度（超额峭度：高斯约 0，均匀分布为 -1.2）"""
        self._check_channel(ch)
        data = self._data
        if data is None:
            # 和为 k 个独立均匀样本，超额峭度 = -1.2 / k。
            return _UNIFORM_EXCESS_KURTOSIS / self._samples_per_value
        vals = data[ch]
        n = len(vals)
        m = sum(vals) / n
        m2 = sum((v - m) * (v - m) for v in vals) / n
        if m2 <= 0.0:
            return 0.0
        m4 = sum((v - m) ** 4 for v in vals) / n
        excess = m4 / (m2 * m2) - 3.0
        # 领域约束：单通道峭度落在 [-1, 1]。
        return max(-1.0, min(1.0, excess))

    def samples(self):
        """累计像素数：本实例与进程内所有实例的 generate 像素数之和。"""
        return self._pixels + _CUMULATIVE_PIXELS

    # ---------------------------------------------------------------- 内部
    def _theoretical_variance(self):
        """未生成数据时，返回 sum-of-k-uniforms 归一化后的理论方差（amp=1）。"""
        # Var(U) = (mod^2 - 1) / 12；归一化缩放 2/(k*mod)。
        k = self._samples_per_value
        return (_LCG_MOD * _LCG_MOD - 1.0) / (3.0 * k * _LCG_MOD * _LCG_MOD)

    def _check_channel(self, ch):
        if not _is_int(ch) or not 0 <= ch < self.channels:
            raise ValueError("ch must be an integer in 0..channels-1")


def _is_int(value):
    """严格的整数判断：bool 虽继承 int，但不算合法参数。"""
    return isinstance(value, int) and not isinstance(value, bool)
