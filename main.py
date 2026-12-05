#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [...]} to /output/<id>.out.

Model: a logistic regression fitted on the 12 public practice snapshots
(2,325 eligible games, 68 breakouts). Features capture the shape of a
game's last 14 days of visits: recent level, growth slopes over several
windows (sustained growth scores; one-day spikes fade), favourites share
and session length as staying-power signals, age, and how much of the
100k-visit gap the recent daily level already covers.

List length is chosen to maximise the expected checker score: with only
a few breakouts in a quiet week, a short list beats a 10-pick list,
because every extra pick grows the score's denominator. A week-level
gate (platform drift + median game slope) outputs an empty list when the
whole snapshot looks like a week where nothing breaks out, since any
pick on such a week scores 0 while an empty list scores 1.

Python 3.13 standard library only. No randomness: output is fully
deterministic.
"""

import json
import math
import os
import sys

# Logistic-regression weights fitted on the 12 public practice snapshots.
# Feature order (see features()): lr3, lr3^2, lr7, s7, s7^2, s14, s14^2,
# s3, sf, s7-sf, log(last/r3), log(r3/r7), fav, fav^2, sess, log(days),
# log1p(visits), cons, log(spike), act/14, plat, need, s14*lr3.
W = [0.424204, 0.457942, 0.226901, -0.157717, -0.661439, -0.035643,
     0.238022, -0.727625, 0.334059, -0.322569, 0.877826, 0.766599,
     0.779577, -0.312763, 0.370403, -0.270109, 0.391741, 0.114481,
     -0.409553, 0.27304, 0.421951, 0.165828, 0.929006]
B = -5.615554
MU = [4.712229, 24.595563, 4.624823, 0.014552, 0.020682, 0.015252,
      0.007791, 0.011736, 0.006316, 0.008236, 0.014919, 0.088478,
      0.052467, 0.003644, 0.395435, 3.572775, 8.060291, 0.854009,
      0.421022, 0.852258, 1.236141, 106.233601, 0.098875]
SD = [1.546112, 14.283589, 1.50224, 0.143073, 0.05417, 0.086941,
      0.015093, 0.223216, 0.077099, 0.1498, 0.309001, 0.403347,
      0.029847, 0.004324, 0.215831, 1.581743, 1.31499, 0.260347,
      0.454717, 0.287697, 0.212167, 207.724435, 0.507416]

# Rank weights of the checker score: a pick at rank i earns 1/log2(i+1).
RW = [1.0 / math.log2(i + 2) for i in range(10)]


def slope(dd):
    """Log-linear slope of daily visits over the given window."""
    xs = []
    ys = []
    for i, x in enumerate(dd):
        if x > 0:
            xs.append(i)
            ys.append(math.log(x))
    if len(xs) < 3:
        return 0.0
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def features(g, plat):
    d = g["daily_visits"]
    last = d[-1]
    r3 = sum(d[-3:]) / 3.0
    r7 = sum(d[-7:]) / 7.0
    s7 = slope(d[-7:])
    s14 = slope(d)
    s3 = slope(d[-4:])
    sf = slope(d[:7])
    cons = (sum(1 for x in d[-7:] if x >= 0.5 * r7) / 7.0) if r7 > 0 else 0.0
    spike = max(d[-7:]) / max(r3, 1.0)
    act = sum(1 for x in d if x > 0)
    lr3 = math.log1p(r3)
    lr7 = math.log1p(r7)
    visits = g["visits"]
    fav = g["favorites"] / max(visits, 1)
    sess = min(g["avg_session_min"], 35.0) / 35.0
    need = (100000 - visits) / max(r3 * 30.0, 1.0)
    return [lr3, lr3 * lr3, lr7, s7, s7 * s7, s14, s14 * s14, s3, sf,
            s7 - sf, math.log(max(last, 1) / max(r3, 1.0)),
            math.log(max(r3, 1.0) / max(r7, 1.0)), fav, fav * fav, sess,
            math.log(g["days_since_release"]), math.log1p(visits), cons,
            math.log(spike), act / 14.0, plat, need, s14 * lr3]


def prob(feat):
    z = B
    for w, m, s, x in zip(W, MU, SD, feat):
        z += w * (x - m) / s
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def choose_list(probs, ids):
    """Pick the list length maximising the expected checker score."""
    order = sorted(range(len(ids)), key=lambda i: (-probs[i], ids[i]))
    ps = [probs[i] for i in order]
    sids = [ids[i] for i in order]
    total = sum(ps)
    p_none = math.exp(-total)
    b_hat = max(1, int(round(total)))
    best_k = 0
    best_ev = -1.0
    best = []
    for k in range(1, min(10, len(ps)) + 1):
        gain = sum(ps[i] * RW[i] for i in range(k))
        ev = gain / sum(RW[:max(k, b_hat)]) * (1.0 - p_none)
        if ev > best_ev:
            best_ev = ev
            best_k = k
            best = sids[:k]
    if p_none > best_ev:
        return []
    return best


def rank(snapshot):
    games = snapshot["games"]
    n = len(games[0]["daily_visits"]) if games else 0
    half = max(1, n // 2)
    # Platform drift: second-half daily visits over first-half, all games.
    first = 0
    second = 0
    for g in games:
        d = g["daily_visits"]
        first += sum(d[:half])
        second += sum(d[half:])
    plat = second / first if first > 0 else 1.0

    elig = [g for g in games if g["visits"] < 25000]
    if not elig:
        return []
    # Week gate: a week where nothing breaks out drifts down and its
    # games' slopes skew negative. Only apply with enough games to tell.
    if len(elig) >= 10:
        slopes = sorted(slope(g["daily_visits"]) for g in elig)
        m = len(slopes)
        med = slopes[m // 2] if m % 2 else 0.5 * (slopes[m // 2 - 1] + slopes[m // 2])
        if plat + 2.0 * med < 1.06:
            return []
    probs = [prob(features(g, plat)) for g in elig]
    ids = [g["id"] for g in elig]
    return choose_list(probs, ids)


def main():
    if len(sys.argv) >= 3:
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        in_dir = "/input"
        names = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
        case = names[0]
        in_path = os.path.join(in_dir, case)
        out_path = os.path.join("/output", case[:-3] + ".out")
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = rank(snapshot)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
