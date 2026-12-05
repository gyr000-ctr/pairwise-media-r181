# salscale

## 题面（可直接粘贴）

主体大小未知：窗口尺寸也要一起搜，最后再用 NMS 去重。构造参数 scales 是升序正整数序列（窗口边长），iou 为 (0,1] 内有限数，否则抛 ValueError。best_window(image) 返回 (scale, r, c)；candidates(image, k) 返回至多 k 个窗口且两两 IoU 不超过 iou；iou_of(a, b) 返回交并比；crop(image) 按最优窗口裁剪；score(image) 返回最优窗口能量占比。边界：scales 为空、窗口大于图、iou 越界、像素 NaN、空图，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素、三个尺度求 k=4 候选耗时不超过 300 毫秒；朴素做法逐窗算能量，必然超时。结构性要求：必须维护「每尺度二维前缀和」，窗口能量常数时间算出，NMS 只做排序与过滤。领域约束：best_window 的 scale 必须来自 scales 且该尺度下的窗口能量为全体尺度中的最大值。 工作目录为仓库内的 salscale/。 验收：cd salscale && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd salscale && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
