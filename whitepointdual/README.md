# whitepointdual

## 题面（可直接粘贴）

只信白点会被高光骗：必须同时算灰世界估计，两者不一致就走保守路线。构造参数 max_gain 为正有限数，tol 为 (0,1] 内有限数，否则抛 ValueError。estimate(image) 返回白点三元组；estimate_gray(image) 返回灰世界三元组；consistent(image) 返回两估计是否一致；gain(image) 返回最终增益；correct(image) 返回校正图。边界：max_gain 为 0、tol 越界、像素不是三元组、像素 NaN、空图，都要给出确定行为；其中前两类与三元组非法、NaN 抛 ValueError，空图返回空列表。硬性能：二十万像素 correct 耗时不超过 300 毫秒；朴素做法逐像素调用两次估计，必然超时。结构性要求：必须维护「白点与灰世界两张估计表 + 一致性标记」，统计只单趟遍历一次。领域约束：两估计任一通道相对偏差超过 tol 时 consistent 为 False，且 gain() 必须全部为 1（保守不校正）。 工作目录为仓库内的 whitepointdual/。 验收：cd whitepointdual && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd whitepointdual && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
