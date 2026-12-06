"""混合模式：模式核函数表驱动的标量/整图混合（仅 Python 标准库）。

结构要求的落地方式
------------------
* 模块级 :data:`MODE_KERNEL_TABLE` 是唯一的「模式核函数表」：每个合法
  模式名映射到一个**无分支标量核** ``kernel(a, b) -> float`` 与该模式的
  可交换标志。
* :class:`BlendMode` 构造时只做一次表查找，把核解析到实例属性
  ``self._kernel``；之后 :meth:`blend` 与 :meth:`blend_image` 调用的是
  **同一个核**，单像素与整图边界行为天然一致。
* 热路径（逐像素）只有一次核调用与常数次算术，不存在按 mode 堆叠的
  ``if/elif`` 分支，也不查大表。

三个核（输入、输出均为有限实数且落在 ``[0, 1]``）的边界退化
------------------------------------------------------------
* ``multiply`` : ``a * b``
    b=1 退化为 a（乘法单位元），b=0 退化为 0；可交换。
* ``screen``   : ``a + b - a*b``  （即 ``1-(1-a)(1-b)``）
    b=0 退化为 a（滤色单位元），b=1 退化为 1；可交换。
* ``overlay``  : ``a * b * (2 - b)``
    b=1 退化为 a（题面 ``overlay_identity`` 钉死的边界），b=0 退化为 0；
    一般 ``f(a, b) != f(b, a)``，故不可交换。该式是无分支多项式核，
    值域恒在 ``[0, 1]``（因子 ``b*(2-b) = 1-(1-b)**2`` 单调覆盖 [0,1]）。

所有非法输入——非法 mode、越界像素/权重、NaN/inf、非数值、二维结构
ragged、两张图尺寸不一致——都抛出 :class:`ValueError`，不产生静默结果。
"""

import math

__all__ = ["BlendMode", "MODE_KERNEL_TABLE"]

_isfinite = math.isfinite


# ---------------------------------------------------------------------------
# 模式核：每个核都是无分支的纯标量算术，签名统一为 (a, b) -> float。
# ---------------------------------------------------------------------------
def _kernel_multiply(a, b):
    """正片叠底：边界 b=1 -> a，b=0 -> 0。"""
    return a * b


def _kernel_screen(a, b):
    """滤色：边界 b=0 -> a，b=1 -> 1。"""
    return a + b - a * b


def _kernel_overlay(a, b):
    """叠加（本任务约定的无分支核）：边界 b=1 -> a，b=0 -> 0。"""
    return a * b * (2.0 - b)


#: 模式核函数表：``mode -> (核函数, 是否可交换)``。
#: 构造期一次性查表；运行期不再按模式名分支。
MODE_KERNEL_TABLE = {
    "multiply": (_kernel_multiply, True),
    "screen": (_kernel_screen, True),
    "overlay": (_kernel_overlay, False),
}

#: 合法模式名的不可变集合，用于构造校验（含不可哈希对象的安全拒绝）。
_VALID_MODES = frozenset(MODE_KERNEL_TABLE)


def _as_unit_float(value, label):
    """把单个像素/权重校验并转换为 ``[0, 1]`` 内的有限 float。

    任何不满足条件的输入（无法转成实数、NaN、±inf、越界）一律抛
    :class:`ValueError`。先做有限性检查再做区间比较，避免 NaN 比较
    恒为 False 而漏检。
    """
    try:
        f = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("%s must be a real number in [0, 1], got %r"
                         % (label, value))
    if not _isfinite(f):
        raise ValueError("%s must be finite (NaN/inf are not allowed): %r"
                         % (label, value))
    if f < 0.0 or f > 1.0:
        raise ValueError("%s is out of range [0, 1]: %r" % (label, value))
    return f


def _flatten_image(grid, name):
    """把二维图压平为 ``(flat_floats, rows, cols)``。

    接受任意按行嵌套的序列（list/tuple/生成器/类数组序列均可）；
    非二维结构、行宽不一致（ragged）、像素非法都抛 :class:`ValueError`。
    校验只在压平时做一遍，热混合循环不再重复校验。
    """
    try:
        rows = list(grid)
    except TypeError:
        raise ValueError("%s must be a 2-D sequence of rows, got %r"
                         % (name, grid))

    flat = []
    width = None
    for row in rows:
        try:
            cells = list(row)
        except TypeError:
            raise ValueError("%s row must be a sequence of pixels, got %r"
                             % (name, row))
        if width is None:
            width = len(cells)
        elif len(cells) != width:
            raise ValueError(
                "%s is ragged: row width %d does not match first width %d"
                % (name, len(cells), width))
        for pixel in cells:
            flat.append(_as_unit_float(pixel, "%s pixel" % name))

    return flat, len(rows), (width if width is not None else 0)


class BlendMode:
    """查表驱动的混合模式器，支持 ``multiply`` / ``screen`` / ``overlay``。

    用法::

        bm = BlendMode("multiply")
        bm.blend(0.5, 0.5)              # 0.25
        bm.blend_image([[0.5]], [[0.5]])  # [[0.25]]
        bm.commutative()                 # True
        bm.opacity(0.3)                  # (0.7, 0.3)
    """

    __slots__ = ("mode", "_kernel", "_commutative")

    def __init__(self, mode):
        # 显式类型+成员校验：非法模式（含 None、数字、不可哈希对象、
        # 错误大小写等）统一抛 ValueError，而不是 TypeError/KeyError。
        if not isinstance(mode, str) or mode not in _VALID_MODES:
            raise ValueError(
                "invalid mode %r: expected one of %s"
                % (mode, ", ".join(sorted(_VALID_MODES))))
        self.mode = mode
        self._kernel, self._commutative = MODE_KERNEL_TABLE[mode]

    def blend(self, a, b):
        """单像素混合，返回 ``float``。

        两个入参都必须是 ``[0, 1]`` 内的有限实数，否则抛
        :class:`ValueError`；结果由本实例绑定的模式核直接计算。
        """
        fa = _as_unit_float(a, "a")
        fb = _as_unit_float(b, "b")
        return float(self._kernel(fa, fb))

    def blend_image(self, x, y):
        """两张同形状二维图逐像素混合，返回同形状的 ``list[list[float]]``。

        每张图的每个像素都按 :meth:`blend` 的同一规则校验；两张图的行数
        与列数必须一致，否则抛 :class:`ValueError`。
        """
        fx, rows_x, cols_x = _flatten_image(x, "x")
        fy, rows_y, cols_y = _flatten_image(y, "y")
        if rows_x != rows_y or cols_x != cols_y:
            raise ValueError(
                "image size mismatch: x is %dx%d but y is %dx%d"
                % (rows_x, cols_x, rows_y, cols_y))

        kernel = self._kernel
        # 单趟常数次运算的核调用；zip 已保证等长（形状校验通过）。
        mixed = [kernel(a, b) for a, b in zip(fx, fy)]

        width = cols_x
        return [mixed[r * width:(r + 1) * width] for r in range(rows_x)]

    def commutative(self):
        """该模式是否可交换（``multiply``/``screen`` 为 True，
        ``overlay`` 为 False）。返回布尔单例。"""
        return self._commutative

    def opacity(self, alpha):
        """返回不透明度权重对 ``(w_base, w_blend) = (1-alpha, alpha)``。

        两个权重之和恒为 1，分别对应 :meth:`blend` 的第一个（底图）与
        第二个（混合层）入参的权重；``alpha`` 必须是 ``[0, 1]`` 内的
        有限实数，否则抛 :class:`ValueError`。
        """
        w = _as_unit_float(alpha, "alpha")
        return (1.0 - w, w)
