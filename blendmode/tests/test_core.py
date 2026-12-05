import math

import pytest

import blendmode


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


def _b():
    return blendmode.BlendMode('multiply')

CASES = [
    ("blend_float", lambda: isinstance(_b().blend(0.5, 0.5), float)),
    ("multiply_value", lambda: abs(_b().blend(0.5, 0.5) - 0.25) < 1e-9),
    ("multiply_identity", lambda: abs(_b().blend(0.3, 1.0) - 0.3) < 1e-9),
    ("screen_mode", lambda: abs(blendmode.BlendMode('screen').blend(0.3, 0.0) - 0.3) < 1e-9),
    ("overlay_identity", lambda: abs(blendmode.BlendMode('overlay').blend(0.3, 1.0) - 0.3) < 1e-9),
    ("commutative_true", lambda: _b().commutative() is True),
    ("commutative_false", lambda: blendmode.BlendMode('overlay').commutative() is False),
    ("opacity_sum", lambda: abs(sum(_b().opacity(0.3)) - 1.0) < 1e-9),
    ("blend_image", lambda: isinstance(_b().blend_image([[0.5]], [[0.5]]), list)),
    ("bad_mode", lambda: (_b().blend(0.5, 0.5), _raises(lambda: blendmode.BlendMode('bogus')))[1]),
    ("out_of_range", lambda: (_b().blend(0.5, 0.5), _raises(lambda: _b().blend(1.5, 0.5)))[1]),
    ("nan_input", lambda: (_b().blend(0.5, 0.5), _raises(lambda: _b().blend(float('nan'), 0.5)))[1]),
    ("size_mismatch", lambda: (_b().blend_image([[0.5]], [[0.5]]), _raises(lambda: _b().blend_image([[0.5] * 2], [[0.5]])))[1]),
    ("deterministic", lambda: _b().blend(0.5, 0.5) == _b().blend(0.5, 0.5)),
    ("perf_200k", lambda: _under(lambda: _b().blend_image([[0.5] * 400 for _ in range(500)], [[0.4] * 400 for _ in range(500)]), 0.25)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
