import math

from osmand_curvature.score import classify, density
from osmand_curvature.split import cut_indices


def build(parts, step=5.0):
    """Path from (length_m, radius_m or None; sign = turn direction) parts."""
    x = y = h = 0.0
    pts = [(0.0, 0.0)]
    for length, r in parts:
        n = max(1, round(length / step))
        d = length / n
        for _ in range(n):
            if r:
                h += d / r
            x += d * math.cos(h)
            y += d * math.sin(h)
            pts.append((x, y))
    return pts


def path_len(xy):
    return sum(math.dist(a, b) for a, b in zip(xy, xy[1:]))


def pos_of(xy, i):
    return path_len(xy[: i + 1])


SBENDS = [(40, 25), (40, -25)]


def test_uniform_straight_no_cut():
    assert cut_indices(build([(1500, None)])) == []


def test_straight_then_hairpins_one_cut():
    xy = build([(600, None)] + SBENDS * 8)
    cuts = cut_indices(xy)
    assert len(cuts) == 1
    assert abs(pos_of(xy, cuts[0]) - 600) <= 50


def test_short_bend_not_split():
    xy = build([(900, None), (150, 40), (950, None)])
    assert cut_indices(xy) == []


def test_similar_classes_not_split():
    half_a = [(80, None), (30, 40), (80, None), (30, -40)] * 8
    half_b = [(120, None), (30, 40), (120, None), (30, -40)] * 8
    ca = classify(density(build(half_a))[1])
    cb = classify(density(build(half_b))[1])
    assert abs(ca - cb) == 1
    assert cut_indices(build(half_a + half_b)) == []


def test_cut_is_existing_node_index():
    xy = build([(600, None)] + SBENDS * 8)
    cuts = cut_indices(xy)
    assert cuts
    assert all(1 <= c <= len(xy) - 2 for c in cuts)
    assert cuts == sorted(set(cuts))


def test_short_input():
    assert cut_indices([(0.0, 0.0), (10.0, 0.0)]) == []
