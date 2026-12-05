# noisegauss

## 题面（可直接粘贴）

均匀噪声和照片噪声不是一回事：要按中心极限把多次取和变成近似高斯。构造参数 seed 为非负整数，channels 为 1 到 4 的整数，否则抛 ValueError。generate(w, h, amp) 返回 h×w×channels 的噪声；mean(ch) 与 variance(ch) 返回统计量；kurtosis(ch) 返回峭度；samples() 返回累计像素数。边界：seed 为负、channels 越界、宽高为 0、amp 为负或 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素三通道 generate 耗时不超过 300 毫秒；朴素做法每值建 random 对象，必然超时。结构性要求：必须维护「整数线性同余状态 + 通道偏移 + 每值取和次数」三张结构，每值只做常数次运算。领域约束：单通道峭度必须落在 [-1, 1]（近似高斯，而不是均匀分布的 -1.2），且同种子逐值一致。 工作目录为仓库内的 noisegauss/。 验收：cd noisegauss && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd noisegauss && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
