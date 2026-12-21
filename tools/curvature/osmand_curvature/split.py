"""Split a way into stretches of homogeneous curvature class.

Each resampled point gets the class of the mean bend weight in a centred
200 m window. Runs of equal class are merged until every run is at least
MIN_RUN_M long and neighbouring runs differ by at least MIN_CLASS_GAP
classes; the remaining run boundaries become cuts at the nearest way node.
"""
import math

from .score import STEP_M, classify, sample_weights

WINDOW_M = 200.0
MIN_RUN_M = 300.0
MIN_CLASS_GAP = 2
MIN_PIECE_M = 100.0
EDGE_N = 10  # samples (100 m) either side when locating a step edge


def _sample_classes(weights):
    half = int(WINDOW_M / STEP_M / 2)
    n = len(weights)
    prefix = [0.0]
    for w in weights:
        prefix.append(prefix[-1] + w)
    classes = []
    for i in range(n):
        lo, hi = max(0, i - half), min(n, i + half + 1)
        classes.append(classify((prefix[hi] - prefix[lo]) / (hi - lo)))
    return classes


def _runs(classes):
    runs = []  # [class, sample count]
    for c in classes:
        if runs and runs[-1][0] == c:
            runs[-1][1] += 1
        else:
            runs.append([c, 1])
    return runs


def _merge(runs, i, j):
    """Merge adjacent runs i and j; the longer one's class wins."""
    keep = runs[i] if runs[i][1] >= runs[j][1] else runs[j]
    lo = min(i, j)
    runs[lo:lo + 2] = [[keep[0], runs[i][1] + runs[j][1]]]


def _simplify(runs):
    min_count = MIN_RUN_M / STEP_M
    changed = True
    while changed and len(runs) > 1:
        changed = False
        k = min(range(len(runs)), key=lambda r: runs[r][1])
        if runs[k][1] < min_count:
            if 0 < k < len(runs) - 1:
                # a short run between two others is a smeared transition:
                # split it so the boundary stays at its midpoint
                half = runs[k][1] // 2
                runs[k - 1][1] += half
                runs[k + 1][1] += runs[k][1] - half
                del runs[k]
                if runs[k - 1][0] == runs[k][0]:
                    _merge(runs, k - 1, k)
            else:
                _merge(runs, k, 1 if k == 0 else k - 1)
            changed = True
            continue
        for k in range(len(runs) - 1):
            if abs(runs[k][0] - runs[k + 1][0]) < MIN_CLASS_GAP:
                _merge(runs, k, k + 1)
                changed = True
                break
    return runs


def _refine(weights, k):
    """Move boundary k (between samples k-1 and k) to the sharpest step edge.

    The smoothed classes ramp over a whole window and class thresholds are
    asymmetric, so the ramp midpoint can sit tens of metres off the true
    change. Look within half a window for the position where the mean weight
    over the next EDGE_N samples differs most from the previous EDGE_N.
    """
    n = len(weights)
    reach = int(WINDOW_M / STEP_M / 2)
    best, best_j = -1.0, k
    for j in range(max(EDGE_N, k - reach), min(n - EDGE_N, k + reach) + 1):
        step = abs(sum(weights[j:j + EDGE_N]) - sum(weights[j - EDGE_N:j]))
        if step > best + 1e-9 or (abs(step - best) <= 1e-9 and abs(j - k) < abs(best_j - k)):
            best, best_j = step, j
    return best_j


def cut_indices(xy):
    """Node indices (1..len(xy)-2) at which to cut the way; [] keeps it whole."""
    if len(xy) < 3:
        return []
    positions, weights = sample_weights(xy)
    if not positions:
        return []
    runs = _simplify(_runs(_sample_classes(weights)))
    if len(runs) < 2:
        return []

    cum = [0.0]
    for a, b in zip(xy, xy[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    total = cum[-1]

    cuts = []
    k = 0
    for run in runs[:-1]:
        k += run[1]
        # boundary lies midway between the last sample of this run and the next
        j = _refine(weights, k)
        boundary = (positions[j - 1] + positions[j]) / 2
        idx = min(range(1, len(xy) - 1), key=lambda n: abs(cum[n] - boundary))
        if idx not in cuts:
            cuts.append(idx)

    kept = []
    prev = 0.0
    for idx in cuts:
        if cum[idx] - prev >= MIN_PIECE_M and total - cum[idx] >= MIN_PIECE_M:
            kept.append(idx)
            prev = cum[idx]
    return kept
