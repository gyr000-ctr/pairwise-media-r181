"""主体大小未知：窗口尺寸也要一起搜，最后再用 NMS 去重。构造参数 scales 是升序正整数序列（窗口边长），iou 为 (0,1] 内有限数，否则抛 ValueError。best_window(image) 返回 (scale, r, c)；candidates(image, k) 返回至多 k 个窗口且两两 IoU 不超过 iou；iou_of(a, b) 返回交并比；crop(image) 按最优窗口裁剪；score(image) 返回最优窗口能量占比。边界：scales 为空、窗口大于图、iou 越界、像素 NaN、空图，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素、三个尺度求 k=4 候选耗时不超过 300 毫秒；朴素做法逐窗算能量，必然超时。结构性要求：必须维护「每尺度二维前缀和」，窗口能量常数时间算出，NMS 只做排序与过滤。领域约束：best_window 的 scale 必须来自 scales 且该尺度下的窗口能量为全体尺度中的最大值。"""


class SalScale:
    """主体大小未知：窗口尺寸也要一起搜，最后再用 NMS 去重。构造参数 scales 是升序正整数序列（窗口边长），iou 为 (0,1] 内有限数，否则抛 ValueError。best_window(image) 返回 (scale, r, c)；candidates(image, k) 返回至多 k 个窗口且两两 IoU 不超过 iou；iou_of(a, b) 返回交并比；crop(image) 按最优窗口裁剪；score(image) 返回最优窗口能量占比。边界：scales 为空、窗口大于图、iou 越界、像素 NaN、空图，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素、三个尺度求 k=4 候选耗时不超过 300 毫秒；朴素做法逐窗算能量，必然超时。结构性要求：必须维护「每尺度二维前缀和」，窗口能量常数时间算出，NMS 只做排序与过滤。领域约束：best_window 的 scale 必须来自 scales 且该尺度下的窗口能量为全体尺度中的最大值。"""

    def __init__(self, scales, iou):
        """构造"""
        raise NotImplementedError

    def best_window(self, image):
        """最优窗口"""
        raise NotImplementedError

    def candidates(self, image, k):
        """候选"""
        raise NotImplementedError

    def iou_of(self, a, b):
        """交并比"""
        raise NotImplementedError

    def crop(self, image):
        """裁剪"""
        raise NotImplementedError

    def score(self, image):
        """占比"""
        raise NotImplementedError
