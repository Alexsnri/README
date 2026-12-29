"""Candidatas a tercera estrategia con datos diarios (2005-2026). Reglas publicadas, sin ajustar. Se juzgan con 2005-2022.
Rendimiento diario por 1x de nocional, con spread y 6% anual de financiamiento por noche. Uso: python third.py YAHOO SERIES.pkl SALIDA.pkl"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backtest"))
import backtest as hy  # noqa: E402

old = pd.read_pickle(sys.argv[2])
fomc = pd.to_datetime([x.strip() for x in open("fomc.txt")], format="%Y%m%d")
out = {}
for k, nm, sp in (("NDX", "US100", .8e-4), ("GSPC", "US500", 1e-4), ("GDAXI", "DE40", 1.1e-4), ("GCF", "GOLD", 1.5e-4)):
    d = hy.load(os.path.join(sys.argv[1], k + ".json"))
    d.index = d.index.normalize()
    c, r = d.c, d.c.pct_change()
    nights = pd.Series(d.index, d.index).diff().dt.days.fillna(1)
    fin = .06 / 365 * nights
    per = pd.Series(d.index.to_period("M"), d.index)
    pos_i = d.groupby(per.values).cumcount()
    left = d.groupby(per.values).cumcount(ascending=False)
    if per.index[-1].day < 28:                      # el mes en curso está incompleto: su "último día" no lo es
        left[per == per.iloc[-1]] = 99

    def ser(w):                                     # w = posición al cierre de ayer (decidida con datos de ayer)
        w = w.shift(1).fillna(0).astype(float)
        return w * (r - fin) - w.diff().abs().fillna(0) * sp / 2

    out[f"{nm} cambio de mes"] = ser(((left == 1) | (left == 0) | (pos_i <= 1)).astype(float))   # último día y 3 primeros
    night = d.o / c.shift() - 1
    out[f"{nm} solo de noche"] = night - fin - sp
    vol = r.rolling(20).std() * 252 ** .5
    out[f"{nm} largo sobre media 200"] = ser((c > c.rolling(200).mean()) * (.15 / vol).clip(0, 2))
    if nm in ("US500", "US100"):
        pre = pd.Series(np.r_[d.index[1:].isin(fomc), False], d.index)
        out[f"{nm} víspera de Fed"] = ser(pre.astype(float))
O = pd.DataFrame(out)
O = O[O.index >= "2005-10-01"]
f = lambda x: x.mean() / x.std() * 252 ** .5
for k in O:
    x = O[k].dropna()
    if "Fed" in k:
        x = x[x.index >= "2015"]
    a, b = x[x.index < "2023"], x[x.index >= "2023"]
    al = O[k].reindex(old.index).fillna(0)
    e = (1 + a).cumprod()
    print(f"{k:32s} hasta 2022: Sharpe {f(a):+.2f} anual {a.mean() * 252:+.1%} caída {(1 - e / e.cummax()).max():.0%} | 2023+: {f(b):+.2f} | corr Hydra {al.corr(old.hydra):+.2f} ruptura {al.corr(old.orb):+.2f}")
O.to_pickle(sys.argv[3])
