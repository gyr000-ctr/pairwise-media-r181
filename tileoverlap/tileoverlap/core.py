"""分块必须有重叠：接缝要在重叠区线性混合，且往返仍要无损。构造参数 tile 与 overlap 为正整数，且 overlap 小于 tile，否则抛 ValueError。split(image) 返回块列表；merge(tiles, h, w) 返回整图；seams() 返回接缝数；roundtrip_ok(image) 返回往返是否一致；blend_weight(i, n) 返回混合权重。边界：tile 为 0、overlap 不小于 tile、图为空、像素 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素 split 加 merge 各一次耗时不超过 300 毫秒；朴素做法逐像素复制两次，必然超时。结构性要求：必须维护「块行列索引 + 重叠区偏移表」两张结构，切片按范围取。领域约束：overlap 大于 0 时接缝必须落在重叠区内并做线性混合，roundtrip_ok 仍必须为 True。"""


class TileOverlap:
    """分块必须有重叠：接缝要在重叠区线性混合，且往返仍要无损。构造参数 tile 与 overlap 为正整数，且 overlap 小于 tile，否则抛 ValueError。split(image) 返回块列表；merge(tiles, h, w) 返回整图；seams() 返回接缝数；roundtrip_ok(image) 返回往返是否一致；blend_weight(i, n) 返回混合权重。边界：tile 为 0、overlap 不小于 tile、图为空、像素 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素 split 加 merge 各一次耗时不超过 300 毫秒；朴素做法逐像素复制两次，必然超时。结构性要求：必须维护「块行列索引 + 重叠区偏移表」两张结构，切片按范围取。领域约束：overlap 大于 0 时接缝必须落在重叠区内并做线性混合，roundtrip_ok 仍必须为 True。"""

    def __init__(self, tile, overlap):
        """构造"""
        raise NotImplementedError

    def split(self, image):
        """切块"""
        raise NotImplementedError

    def merge(self, tiles, h, w):
        """合并"""
        raise NotImplementedError

    def seams(self):
        """接缝数"""
        raise NotImplementedError

    def roundtrip_ok(self, image):
        """往返一致"""
        raise NotImplementedError

    def blend_weight(self, i, n):
        """混合权重"""
        raise NotImplementedError

