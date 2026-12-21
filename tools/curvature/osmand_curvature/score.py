"""Pure-geometry curvature scoring of a way (no osmium dependency).

A way is resampled every STEP_M metres. For each sample the radius of the
circle through it and the samples ARM steps before and after is computed
and mapped to a weight (tighter bend, higher weight). Using samples 30 m
apart ignores vertex jitter. density = weighted curvy length / way length.
"""
import math

STEP_M = 10.0  # resample spacing
ARM = 3        # radius from points ARM samples apart (30 m)
# radius upper bound (m) -> weight; tighter bends weigh more
WEIGHTS = ((30, 2.0), (60, 1.6), (100, 1.3), (175, 1.0))
# density lower bounds for classes 1..4
THRESHOLDS = (0.10, 0.25, 0.45, 0.70)

_KY = 110540.0
_KX_EQUATOR = 111320.0


def to_xy(coords):
    """lon/lat -> local metres (equirectangular at the mean latitude)."""
    lat0 = math.radians(sum(c[1] for c in coords) / len(coords))
    kx = _KX_EQUATOR * math.cos(lat0)
    return [(lon * kx, lat * _KY) for lon, lat in coords]


def _resample(pts, step):
    out = [pts[0]]
    carry = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        d = math.hypot(x2 - x1, y2 - y1)
        if d == 0:
            continue
        t = step - carry
        while t <= d:
            out.append((x1 + (x2 - x1) * t / d, y1 + (y2 - y1) * t / d))
            t += step
        carry = d - (t - step)
    return out


def _weight(radius):
    for bound, w in WEIGHTS:
        if radius < bound:
            return w
    return 0.0


def sample_weights(xy):
    """Return (positions, weights) for the resampled points of a way.

    positions are cumulative metres along the way; only samples with ARM
    neighbours on both sides get a weight, so the first and last ARM
    samples are omitted. Collinear samples have weight 0.
    """
    rs = _resample(xy, STEP_M) if len(xy) >= 2 else list(xy)
    positions, weights = [], []
    for i in range(ARM, len(rs) - ARM):
        p1, p2, p3 = rs[i - ARM], rs[i], rs[i + ARM]
        a, b, c = math.dist(p1, p2), math.dist(p2, p3), math.dist(p1, p3)
        area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p3[0] - p1[0]) * (p2[1] - p1[1]))
        w = 0.0 if area2 < 1e-9 else _weight(a * b * c / (2.0 * area2))
        positions.append(i * STEP_M)
        weights.append(w)
    return positions, weights


def density(xy):
    """Return (length_m, weighted curvy length / length)."""
    length = sum(math.dist(xy[i], xy[i + 1]) for i in range(len(xy) - 1))
    if length < 2 * ARM * STEP_M:
        return length, 0.0
    _, weights = sample_weights(xy)
    return length, sum(weights) * STEP_M / length


def classify(d, thresholds=THRESHOLDS):
    """Class 0..4: number of thresholds that d reaches."""
    return sum(d >= t for t in thresholds)
