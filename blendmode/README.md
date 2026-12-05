# blendmode

## 题面（可直接粘贴）

混合模式不能写成分支套分支，要压成可调用核并保证边界退化正确。构造参数 mode 只接受 multiply、screen、overlay，否则抛 ValueError。blend(a, b) 返回单像素结果；blend_image(x, y) 返回整图；commutative() 返回是否可交换；opacity(alpha) 返回权重对。边界：mode 非法、输入越界、输入 NaN、尺寸不一致，都要给出确定行为；全部抛 ValueError。硬性能：二十万像素 blend_image 总耗时不超过 250 毫秒；朴素做法查大表，必然超时。结构性要求：必须维护「模式核函数表」，每像素常数次运算，不得分支堆叠。 工作目录为仓库内的 blendmode/。 验收：cd blendmode && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd blendmode && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
