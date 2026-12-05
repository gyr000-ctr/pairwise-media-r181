import math

import pytest

import tileoverlap


def _raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


def _under(fn, limit):
    import time
    t0 = time.perf_counter()
    fn()
    return (time.perf_counter() - t0) <= limit


IMG = [[float(r * 5 + c) for c in range(5)] for r in range(5)]


def _t():
    return tileoverlap.TileOverlap(4, 1)

CASES = [
    ("split_list", lambda: isinstance(_t().split(IMG), list)),
    ("merge_list", lambda: isinstance(_t().merge(_t().split(IMG), 5, 5), list)),
    ("merge_shape", lambda: (_t().merge(_t().split(IMG), 5, 5), len(_t().merge(_t().split(IMG), 5, 5)))[1] == 5),
    ("roundtrip", lambda: _t().roundtrip_ok(IMG) is True),
    ("seams_nonneg", lambda: (_t().split(IMG), _t().seams())[1] >= 0),
    ("weight_bounds", lambda: 0.0 <= _t().blend_weight(0, 4) <= 1.0),
    ("weight_monotone", lambda: _t().blend_weight(0, 4) <= _t().blend_weight(3, 4)),
    ("weight_symmetric", lambda: abs(_t().blend_weight(0, 4) + _t().blend_weight(3, 4) - 1.0) < 1e-9),
    ("bad_tile", lambda: (_t().roundtrip_ok(IMG), _raises(lambda: tileoverlap.TileOverlap(0, 1)))[1]),
    ("bad_overlap", lambda: (_t().roundtrip_ok(IMG), _raises(lambda: tileoverlap.TileOverlap(4, 4)))[1]),
    ("bad_image", lambda: (_t().split(IMG), _raises(lambda: _t().split([])))[1]),
    ("nan_pixel", lambda: (_t().split(IMG), _raises(lambda: _t().split([[float('nan')]])))[1]),
    ("single", lambda: tileoverlap.TileOverlap(8, 0).roundtrip_ok([[1.0]]) is True),
    ("seams_count", lambda: (_t().split(IMG), _t().seams() >= 1)[1]),
    ("perf_200k", lambda: _under(lambda: _t().merge(_t().split([[0.5] * 400 for _ in range(500)]), 500, 400), 0.3)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
