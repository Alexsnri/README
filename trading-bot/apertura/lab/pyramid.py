"""Sumar a las ganadoras y filtros de tamaño de rango en la ruptura de US100. Se juzga con 2015-2022. Uso: python pyramid.py DATOS"""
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


def sim(step=None, units=1, trail=None, spread=0.8e-4):
    """Agrega una unidad (riesgo 1R nuevo como máximo) cada `step` R; el stop de todo sube a `trail` R del último agregado."""
    out = []
    for day, hi, lo, s, A, i in S:
        if i >= len(A) - 1:
            continue
        sp = A[i, 0] * spread
        e = A[i, 0] + s * sp / 2
        w = max(s * (e - (lo if s > 0 else hi)), 4 * sp)
        st, fills, R, nxt = e - s * w, [e], None, step
        for o, h, l, c in A[i:-1]:
            worst, best = (l - sp / 2, h - sp / 2) if s > 0 else (h + sp / 2, l + sp / 2)
            if s * (worst - st) <= 0:
                f = min(s * (o - s * sp / 2), s * st) * s - s * sp / 2
                R = sum(s * (f - x) for x in fills) / w
                break
            if s * (best - e) >= w and s * (e - st) > 0:
                st = e
            if step and len(fills) < units and s * (c - e) >= nxt * w:     # agrega al cierre del minuto
                fills.append(c + s * sp / 2)
                nxt += step
                if s * (c - s * trail * w - st) > 0:
                    st = c - s * trail * w
        if R is None:
            R = sum(s * (A[-1, 0] - s * sp / 2 - x) for x in fills) / w
        out.append((day.year, R))
    return np.array(out)


def line(name, x):
    q = x[:, 0] >= 2023
    f = lambda v: f"{v.mean():+.3f}R, Sharpe {v.mean() / v.std() * 252 ** .5:.2f}"
    print(f"{name:34s} 2015-22 {f(x[~q, 1])} | 2023-26 {f(x[q, 1])}")


line("base", sim())
for st, u, tr in ((1, 2, 1), (1, 3, 1), (2, 2, 1), (2, 3, 1), (2, 3, 2), (3, 3, 2), (1, 3, 2)):
    line(f"suma cada {st}R, hasta {u}, stop {tr}R", sim(st, u, tr))
wid = np.array([(s[1] - s[2]) / s[1] for s in S if s[5] < len(s[4]) - 1])
rel = (pd.Series(wid) / pd.Series(wid).rolling(20).median().shift(1)).to_numpy()
b = sim()
for a, z in ((0, .8), (.8, 1.2), (1.2, 99)):
    line(f"rango {a}-{z} veces lo normal", b[(rel >= a) & (rel < z)])

