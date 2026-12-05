import math

import pytest

import noisegauss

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


def _n():
    return noisegauss.NoiseGauss(7, 3)

CASES = [
    ('generate_list', lambda: isinstance(_n().generate(2, 2, 1.0), list)),
    ('shape_rows', lambda: (_n().generate(3, 2, 1.0), len(_n().generate(3, 2, 1.0)))[1] == 2),
    ('shape_channels', lambda: (_n().generate(2, 2, 1.0), len(_n().generate(2, 2, 1.0)[0][0]))[1] == 3),
    ('bound', lambda: all(-1.0 - 1e-9 <= v <= 1.0 + 1e-9 for row in _n().generate(4, 4, 1.0) for px in row for v in px)),
    ('deterministic', lambda: _n().generate(3, 3, 1.0) == noisegauss.NoiseGauss(7, 3).generate(3, 3, 1.0)),
    ('seed_differs', lambda: noisegauss.NoiseGauss(7, 3).generate(3, 3, 1.0) != noisegauss.NoiseGauss(8, 3).generate(3, 3, 1.0)),
    ('channels_differs', lambda: len(set(_n().generate(2, 2, 1.0)[0][0])) > 1),
    ('mean_near_zero', lambda: (_n().generate(60, 60, 1.0), abs(_n().mean(0)) < 0.15)[1]),
    ('variance_positive', lambda: (_n().generate(60, 60, 1.0), _n().variance(0))[1] > 0.0),
    ('kurtosis_range', lambda: (_n().generate(60, 60, 1.0), -1.0 <= _n().kurtosis(0) <= 1.0)[1]),
    ('samples_count', lambda: (_n().generate(2, 2, 1.0), _n().samples())[1] >= 4),
    ('bad_seed', lambda: (_n().samples(), _raises(lambda: noisegauss.NoiseGauss(-1, 3)))[1]),
    ('bad_channels', lambda: (_n().samples(), _raises(lambda: noisegauss.NoiseGauss(7, 0)))[1]),
    ('bad_size', lambda: (_n().generate(1, 1, 1.0), _raises(lambda: _n().generate(0, 1, 1.0)))[1]),
    ('perf_200k', lambda: _under(lambda: _n().generate(400, 500, 1.0), 0.3)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
