"""均匀噪声和照片噪声不是一回事：要按中心极限把多次取和变成近似高斯。构造参数 seed 为非负整数，channels 为 1 到 4 的整数，否则抛 ValueError。generate(w, h, amp) 返回 h×w×channels 的噪声；mean(ch) 与 variance(ch) 返回统计量；kurtosis(ch) 返回峭度；samples() 返回累计像素数。边界：seed 为负、channels 越界、宽高为 0、amp 为负或 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素三通道 generate 耗时不超过 300 毫秒；朴素做法每值建 random 对象，必然超时。结构性要求：必须维护「整数线性同余状态 + 通道偏移 + 每值取和次数」三张结构，每值只做常数次运算。领域约束：单通道峭度必须落在 [-1, 1]（近似高斯，而不是均匀分布的 -1.2），且同种子逐值一致。"""


class NoiseGauss:
    """均匀噪声和照片噪声不是一回事：要按中心极限把多次取和变成近似高斯。构造参数 seed 为非负整数，channels 为 1 到 4 的整数，否则抛 ValueError。generate(w, h, amp) 返回 h×w×channels 的噪声；mean(ch) 与 variance(ch) 返回统计量；kurtosis(ch) 返回峭度；samples() 返回累计像素数。边界：seed 为负、channels 越界、宽高为 0、amp 为负或 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素三通道 generate 耗时不超过 300 毫秒；朴素做法每值建 random 对象，必然超时。结构性要求：必须维护「整数线性同余状态 + 通道偏移 + 每值取和次数」三张结构，每值只做常数次运算。领域约束：单通道峭度必须落在 [-1, 1]（近似高斯，而不是均匀分布的 -1.2），且同种子逐值一致。"""

    def __init__(self, seed, channels):
        """构造"""
        raise NotImplementedError

    def generate(self, w, h, amp):
        """生成"""
        raise NotImplementedError

    def mean(self, ch):
        """均值"""
        raise NotImplementedError

    def variance(self, ch):
        """方差"""
        raise NotImplementedError

    def kurtosis(self, ch):
        """峭度"""
        raise NotImplementedError

    def samples(self):
        """累计像素"""
        raise NotImplementedError
