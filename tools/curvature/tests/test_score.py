import math

import pytest

from osmand_curvature.score import classify, density, sample_weights, to_xy


def line(n_m, step=1.0):
    return [(i * step, 0.0) for i in range(int(n_m / step) + 1)]


def arc(radius, arc_len, step=1.0):
    n = int(arc_len / step)
    return [
        (radius * math.sin(i * step / radius), radius * (1 - math.cos(i * step / radius)))
        for i in range(n + 1)
    ]


def test_straight_line_density_zero():
    length, d = density(line(1000))
    assert length == 1000
    assert d == 0.0


def test_jittered_straight_stays_class_0():
    xy = [(i * 10.0, 1.0 if i % 2 else -1.0) for i in range(101)]
    _, d = density(xy)
    assert classify(d) == 0


def test_arc_radius_20m_weight_3():
    _, weights = sample_weights(arc(20, math.pi * 20))
    assert weights and all(w == 3.0 for w in weights)


def test_arc_radius_150m_weight_0_3():
    _, weights = sample_weights(arc(150, 400))
    assert weights and all(w == 0.3 for w in weights)


def test_arc_radius_300m_weight_0():
    _, weights = sample_weights(arc(300, 400))
    assert weights and all(w == 0.0 for w in weights)


def test_short_way_returns_zero_density():
    length, d = density(line(50))
    assert length == 50
    assert d == 0.0


def test_classify_bounds():
    assert classify(0.24) == 0
    assert classify(0.25) == 1
    assert classify(0.45) == 2
    assert classify(0.68) == 3
    assert classify(0.80) == 4


def test_to_xy_scales_by_latitude():
    xy = to_xy([(0.0, 60.0), (0.001, 60.0), (0.0, 60.001)])
    dx = xy[1][0] - xy[0][0]
    dy = xy[2][1] - xy[0][1]
    assert dx == pytest.approx(111.32 * 0.5, rel=1e-3)
    assert dy == pytest.approx(110.54, rel=1e-3)
