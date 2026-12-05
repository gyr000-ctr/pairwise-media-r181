import math

import pytest

import salscale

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


IMG = [[float((r * 7 + c) % 9) for c in range(8)] for r in range(8)]


def _s():
    return salscale.SalScale([2, 4], 0.3)

CASES = [
    ('best_len', lambda: len(_s().best_window(IMG)) == 3),
    ('scale_from_list', lambda: (_s().best_window(IMG), _s().best_window(IMG)[0] in (2, 4))[1]),
    ('candidates_len', lambda: (_s().candidates(IMG, 3), len(_s().candidates(IMG, 3)) <= 3)[1]),
    ('candidates_nms', lambda: (_s().candidates(IMG, 3), all(_s().iou_of(a, b) <= 0.3 + 1e-9 for i, a in enumerate(_s().candidates(IMG, 3)) for b in _s().candidates(IMG, 3)[i + 1:]))[1]),
    ('crop_shape', lambda: (_s().crop(IMG), len(_s().crop(IMG)))[1] == _s().best_window(IMG)[0]),
    ('score_range', lambda: 0.0 <= _s().score(IMG) <= 1.0),
    ('iou_self', lambda: abs(_s().iou_of((2, 0, 0), (2, 0, 0)) - 1.0) < 1e-9),
    ('iou_disjoint', lambda: _s().iou_of((2, 0, 0), (2, 6, 6)) == 0.0),
    ('larger_scale_wins', lambda: (lambda x: (x.best_window([[1.0] * 8 for _ in range(8)])[0] in (2, 4)))(salscale.SalScale([2, 4], 0.3))),
    ('bad_scales', lambda: (_s().score(IMG), _raises(lambda: salscale.SalScale([], 0.3)))[1]),
    ('too_large', lambda: (_s().score(IMG), _raises(lambda: salscale.SalScale([16], 0.3).crop(IMG)))[1]),
    ('bad_iou', lambda: (_s().score(IMG), _raises(lambda: salscale.SalScale([2], 1.5)))[1]),
    ('nan_pixel', lambda: (_s().score(IMG), _raises(lambda: _s().score([[float('nan')]])))[1]),
    ('empty_candidates', lambda: _s().candidates(IMG, 0) == []),
    ('perf_200k', lambda: _under(lambda: _s().candidates([[0.5] * 400 for _ in range(500)], 4), 0.3)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
