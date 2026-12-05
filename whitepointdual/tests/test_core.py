import math

import pytest

import whitepointdual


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


GRAY = [[(0.5, 0.5, 0.5)] * 4 for _ in range(4)]
TINT = [[(0.7, 0.5, 0.4)] * 4 for _ in range(4)]


def _w():
    return whitepointdual.WhitePointDual(4.0, 0.05)

CASES = [
    ("estimate_len", lambda: len(_w().estimate(GRAY)) == 3),
    ("gray_len", lambda: len(_w().estimate_gray(GRAY)) == 3),
    ("consistent_true", lambda: (_w().estimate(GRAY), _w().consistent(GRAY))[1] is True),
    ("gain_len", lambda: (_w().gain(GRAY), len(_w().gain(GRAY)))[1] == 3),
    ("gain_one_when_consistent", lambda: (_w().gain(GRAY), all(abs(g - 1.0) < 1e-6 for g in _w().gain(GRAY)))[1]),
    ("inconsistent_false", lambda: (_w().estimate(TINT), _w().consistent(TINT))[1] is False),
    ("conservative_gain", lambda: (_w().gain(TINT), all(abs(g - 1.0) < 1e-6 for g in _w().gain(TINT)))[1]),
    ("correct_shape", lambda: (_w().correct(GRAY), len(_w().correct(GRAY)))[1] == 4),
    ("gain_bounded", lambda: (_w().gain(TINT), all(g <= 4.0 + 1e-9 for g in _w().gain(TINT)))[1]),
    ("bad_gain", lambda: (_w().gain(GRAY), _raises(lambda: whitepointdual.WhitePointDual(0.0, 0.05)))[1]),
    ("bad_tol", lambda: (_w().gain(GRAY), _raises(lambda: whitepointdual.WhitePointDual(4.0, 0.0)))[1]),
    ("bad_pixel", lambda: (_w().gain(GRAY), _raises(lambda: _w().correct([[(0.5, 0.5)]])))[1]),
    ("nan_pixel", lambda: (_w().gain(GRAY), _raises(lambda: _w().correct([[(float('nan'), 0.5, 0.5)]])))[1]),
    ("empty", lambda: (_w().correct(GRAY), _w().correct([]) == [])[1]),
    ("perf_200k", lambda: _under(lambda: _w().correct([[(0.5, 0.5, 0.5)] * 400 for _ in range(500)]), 0.3)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
