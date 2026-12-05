# tileoverlap

## 题面（可直接粘贴）

分块必须有重叠：接缝要在重叠区线性混合，且往返仍要无损。构造参数 tile 与 overlap 为正整数，且 overlap 小于 tile，否则抛 ValueError。split(image) 返回块列表；merge(tiles, h, w) 返回整图；seams() 返回接缝数；roundtrip_ok(image) 返回往返是否一致；blend_weight(i, n) 返回混合权重。边界：tile 为 0、overlap 不小于 tile、图为空、像素 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素 split 加 merge 各一次耗时不超过 300 毫秒；朴素做法逐像素复制两次，必然超时。结构性要求：必须维护「块行列索引 + 重叠区偏移表」两张结构，切片按范围取。领域约束：overlap 大于 0 时接缝必须落在重叠区内并做线性混合，roundtrip_ok 仍必须为 True。 工作目录为仓库内的 tileoverlap/。 验收：cd tileoverlap && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd tileoverlap && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
