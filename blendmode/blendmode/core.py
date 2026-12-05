"""混合模式：压成可调用核的查表实现。

设计要点
--------
* 每种模式对应一个**无分支标量核函数**，统一收进模块级「模式核函数表」
  ``_KERNELS``；构造时一次查表把核解析到实例上，逐像素只做常数次算术，
  不存在分支套分支。
* 标量入口 :meth:`BlendMode.blend` 与整图入口 :meth:`BlendMode.blend_image`
  共用同一个核，边界退化行为天然一致：
    - multiply: a*b            （b=1 时退化为 a）
    - screen:   a+b-a*b        （b=0 时退化为 a）
    - overlay:  a*b*(2-b)      （b=1 时退化为 a；不可交换）
* 所有非法输入（非法模式、越界、NaN/inf、尺寸不一致、非法 alpha）
  一律抛 :class:`ValueError`。
仅使用 Python 标准库。
"""

import math

__all__ = ["BlendMode"]

_isfinite = math.isfinite


# ---------------------------------------------------------------------------
# 模式核函数表：每个核都是无分支的纯标量算术，每像素常数次运算。
# ---------------------------------------------------------------------------
def _kernel_multiply(a, b):
    return a * b


def _kernel_screen(a, b):
    return a + b - a * b


def _kernel_overlay(a, b):
    # b 加权地从 multiply 走向 screen：b=0 -> 0，b=1 -> a（恒等退化）。
    return a * b * (2.0 - b)


_KERNELS = {
    "multiply": (_kernel_multiply, True),
    "screen": (_kernel_screen, True),
    "overlay": (_kernel_overlay, False),
}


def _check_unit(v):
    """校验单个像素/权重：必须是有限实数且落在 [0, 1]，否则 ValueError。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("expected a real number in [0, 1], got %r" % (v,))
    if not _isfinite(f):
        raise ValueError("input must be finite (NaN/inf not allowed): %r" % (v,))
    if f < 0.0 or f > 1.0:
        raise ValueError("input out of range [0, 1]: %r" % (v,))
    return f


def _flatten_grid(grid, name):
    """把二维图压成 (扁平 float 列表, 行数, 列数)；结构/数值非法一律 ValueError。"""
    try:
        rows = list(grid)
    except TypeError:
        raise ValueError("%s must be a 2-D sequence of rows" % name)
    flat = []
    width = None
    for row in rows:
        try:
            cells = list(row)
        except TypeError:
            raise ValueError("%s contains a non-sequence row: %r" % (name, row))
        if width is None:
            width = len(cells)
        elif len(cells) != width:
            raise ValueError("%s is ragged: row width %d != %d"
                             % (name, len(cells), width))
        for v in cells:
            flat.append(_check_unit(v))
    return flat, len(rows), (0 if width is None else width)


class BlendMode:
    """查表驱动的混合模式器（multiply / screen / overlay）。"""

    __slots__ = ("mode", "_kernel", "_commutative")

    def __init__(self, mode):
        entry = _KERNELS.get(mode)
        if entry is None:
            raise ValueError(
                "invalid mode %r; expected one of multiply, screen, overlay"
                % (mode,))
        self.mode = mode
        self._kernel, self._commutative = entry

    def blend(self, a, b):
        """单像素混合，返回 float。"""
        fa = _check_unit(a)
        fb = _check_unit(b)
        return float(self._kernel(fa, fb))

    def blend_image(self, x, y):
        """两张同尺寸二维图逐像素混合，返回同形状的 list[list[float]]。"""
        fx, rows_x, width_x = _flatten_grid(x, "x")
        fy, rows_y, width_y = _flatten_grid(y, "y")
        if rows_x != rows_y or width_x != width_y:
            raise ValueError(
                "size mismatch: x is %dx%d but y is %dx%d"
                % (rows_x, width_x, rows_y, width_y))

        kernel = self._kernel
        width = width_x
        # 单趟核调用，无逐像素校验/分支开销。
        mixed = [kernel(a, b) for a, b in zip(fx, fy)]
        return [mixed[r * width:(r + 1) * width] for r in range(rows_x)]

    def commutative(self):
        """该模式是否可交换（multiply/screen 为 True，overlay 为 False）。"""
        return self._commutative

    def opacity(self, alpha):
        """返回权重对 (1-alpha, alpha)，两者之和恒为 1。"""
        w = _check_unit(alpha)
        return (1.0 - w, w)
