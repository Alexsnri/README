"""Segunda implementación (sin usar engine.py) del ORB US100 y pruebas de ejecución. Uso: python check.py DATOS"""
import glob
import sys

import numpy as np
import pandas as pd

d = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(sys.argv[1] + "/NSXUSD/*.parquet"))])
d.index = (d.index.tz_convert("UTC") - pd.Timedelta(hours=5)).tz_localize(None)      # hora de NY
d = d[~d.index.duplicated()].sort_index()
fomc = {x.strip() for x in open("fomc.txt")}
S = []
for day, g in d.between_time("09:00", "15:55").groupby(lambda t: t.date()):
    if day.weekday() > 4 or day.strftime("%Y%m%d") in fomc or len(g) < 340:
        continue
    pre, ses = g.between_time("09:00", "09:29"), g.between_time("09:30", "15:55")
    if len(pre) < 24:
        continue
    c5 = ses["c"].resample("5min").last()
    c5.index += pd.Timedelta(minutes=5)
    c5 = c5[c5.index.strftime("%H:%M") < "12:00"]
    hi, lo = pre["h"].max(), pre["l"].min()
    b = c5[(c5 > hi) | (c5 < lo)]
    if len(b):
        S.append((day, hi, lo, 1 if b.iloc[0] > hi else -1, ses[["o", "h", "l", "c"]].to_numpy(), ses.index.searchsorted(b.index[0])))
print("días con señal", len(S), "| entra en la primera vela (9:35):", f"{np.mean([s[5] <= 5 for s in S]):.0%}",
      "| stop mediano %:", round(np.median([(s[1] - s[2]) / s[1] for s in S]) * 100, 2))


def sim(delay=0, spread=0.8e-4, slip=0.0, tp=None, be=True, flip=None):
    out = []
    for k, (day, hi, lo, s, A, i) in enumerate(S):
        i += delay
        if i >= len(A) - 1:
            continue
        w = max(s * (A[i, 0] - (lo if s > 0 else hi)), 0)
        if flip is not None:
            s = flip[k]
        sp = A[i, 0] * spread
        e = A[i, 0] + s * (sp / 2 + slip * A[i, 0])
        w = max(w + sp / 2, 4 * sp)
        st, R = e - s * w, None
        for o, h, l, c in A[i:-1]:
            worst, best = (l - sp / 2, h - sp / 2) if s > 0 else (h + sp / 2, l + sp / 2)
            if s * (worst - st) <= 0:
                f = o - s * sp / 2 if s * (o - s * sp / 2 - st) < 0 else st
                R = s * (f - s * (sp / 2 + slip * o) - e) / w
                break
            if tp and s * (best - e) >= tp * w:
                R = tp
                break
            if be and s * (best - e) >= w and s * (e - st) > 0:
                st = e
        if R is None:
            R = s * (A[-1, 0] - s * sp / 2 - e) / w
        out.append((day.year, R))
    x = np.array(out)
    q = x[:, 0] >= 2023
    t = x[:, 1].mean() / x[:, 1].std() * len(x) ** .5
    return f"todo {x[:, 1].mean():+.3f} (t {t:.1f}) | 2015-22 {x[~q, 1].mean():+.3f} | 2023-26 {x[q, 1].mean():+.3f}"


print("elegida                       ", sim())
print("3:1 fijo                      ", sim(tp=3, be=False))
print("entra 1 min tarde             ", sim(delay=1))
print("entra 5 min tarde             ", sim(delay=5))
print("desliza 1 pb extra por lado   ", sim(slip=1e-4))
print("spread x3                     ", sim(spread=1.92e-4))
print("spread x3 + 1 pb              ", sim(spread=1.92e-4, slip=1e-4))
g = np.random.default_rng(0)
for _ in range(3):
    print("dirección al azar             ", sim(flip=g.choice([-1, 1], len(S))))
print("dirección contraria           ", sim(flip=[-s[3] for s in S]))
print("siempre compra                ", sim(flip=[1] * len(S)))
