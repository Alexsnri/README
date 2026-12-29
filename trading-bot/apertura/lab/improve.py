"""Mejoras declaradas antes de correrlas. Se adoptan si suben el Sharpe 2015-2022 y ganan en 5 de 8 años; 2023+ solo confirma.
Uso: python improve.py DATOS SALIDA.pkl"""
import sys

import numpy as np
import pandas as pd
import engine
from decide_dev import prepare
from engine import MARKETS, day_matrix, load_1m, noise, noise_prep
from run_dev import trades

FOMC = pd.to_datetime([x.strip() for x in open("fomc.txt")], format="%Y%m%d")
days, X, tr, prep = prepare(sys.argv[1], "US100")
d5, X5, _, _ = prepare(sys.argv[1], "US500")
sp = MARKETS["US100"][1] * 1.25e-4
out = {}


def tab(kind, ix, tr=tr):
    t, d = trades(kind, X, tr, sp, prep, ix)
    q = ~days[d].isin(FOMC)
    return pd.DataFrame({"R": t[q, 0], "dir": t[q, 1], "j": t[q, 2].astype(int), "r": d[q]}, index=days[d[q]])


def show(name, x, base):
    f = lambda v: v.mean() / v.std() * 252 ** .5
    x, base = x.reindex(days).fillna(0), base.reindex(days).fillna(0)
    a, b = x[x.index < "2023"], x[x.index >= "2023"]
    s = lambda v: v.groupby(v.index.year).apply(f)
    w = (s(a) > s(base[base.index < "2023"])).sum()
    print(f"{name:44s} Sharpe 2015-22 {f(a):.2f} | mejora {w}/8 años | 2023+ {f(b):.2f}")
    out[name] = x


# reindexar a todos los días ANTES de promediar: sumar series con días faltantes da NaN y borra días usando el futuro
day = lambda t, w=1.0: (t.R * w).groupby(level=0).sum().reindex(days).fillna(0)
orb = tab("orb", (0, 0, 0, 1, 1, 0))
O = day(orb)
show("ruptura (base)", O, O)
wid = pd.Series((X[:, 60:90, 1].max(1) - X[:, 60:90, 2].min(1)) / X[:, 60, 0], days)
rel = wid / wid.rolling(20).median().shift(1)
wr = (1 / rel).clip(.5, 2).fillna(1)
show("ruptura: más riesgo con rango angosto", day(orb, wr.reindex(orb.index)), O)
show("ruptura: mitad salida al cierre, mitad 3R", (O + day(tab("orb", (0, 0, 0, 0, 0, 0)))) / 2, O)
C5 = pd.DataFrame(X5[:, :, 3], d5).reindex(days).to_numpy()
O5 = C5[:, 89]
conf = lambda t: np.sign(C5[t.r, t.j - 1] - O5[t.r]) == t.dir
show("ruptura: solo si US500 confirma", day(orb[conf(orb)]), O)
c = pd.Series(X[:, 475, 3], days)
vol = c.pct_change().rolling(20).std().shift(1)
vr = (vol / vol.rolling(250, min_periods=60).median()).fillna(1)
show("ruptura: más riesgo con volatilidad alta", day(orb, vr.clip(.5, 2).reindex(orb.index)), O)
show("ruptura: más riesgo con volatilidad baja", day(orb, (1 / vr).clip(.5, 2).reindex(orb.index)), O)

N0 = tab("noise", (0, 0, 0))
Nz = day(N0)
print()
show("noise (base)", Nz, Nz)
show("noise: promedio de 4 variantes", sum(day(tab("noise", (a, b, 0))) for a in (0, 1) for b in (0, 1)) / 4, Nz)
show("noise: solo si US500 confirma", day(N0[conf(N0)]), Nz)
show("noise: mitad de riesgo contra tendencia diaria", day(N0, np.where(tr[N0.r, 3] == N0.dir, 1, .5)), Nz)
show("noise: más riesgo con volatilidad alta", day(N0, vr.clip(.5, 2).reindex(N0.index)), Nz)
show("noise: más riesgo con volatilidad baja", day(N0, (1 / vr).clip(.5, 2).reindex(N0.index)), Nz)
show("noise: solo primera señal del día", N0.R.groupby(level=0).first(), Nz)

print("\nNoise Area en la apertura local de otros mercados (m 1.0, 2 ATR, sin reajustar)")
for m, h, z in (("DE40", 9, "Europe/Berlin"), ("UK100", 8, "Europe/London"), ("FR40", 9, "Europe/Paris"), ("J225", 9, "Asia/Tokyo"),
                ("GOLD", 8, "Europe/London"), ("OIL", 9, "America/New_York"), ("BTCUSD", 9.5, "America/New_York")):
    df = load_1m(sys.argv[1], MARKETS[m][0])
    df.index = df.index.tz_convert(z)
    engine.T0 = int(h * 60) - 90
    dd, Y, _ = day_matrix(df)
    o = np.empty((len(Y) * 12, 4))
    noise(Y, np.zeros(len(Y), np.int8), MARKETS[m][1] * 1.25e-4, 1.0, 2.0, *noise_prep(Y, dd), o)
    ok = ~np.isnan(o[:, 0])
    s = pd.Series(o[ok, 0], dd[np.nonzero(ok)[0] // 12]).groupby(level=0).sum().reindex(dd).fillna(0)
    f = lambda v: v.mean() / v.std() * 252 ** .5
    print(f"{m:7s} Sharpe 2015-22 {f(s[s.index < '2023']):+.2f} | 2023+ {f(s[s.index >= '2023']):+.2f}")
    out["noise " + m] = s
pd.DataFrame(out).to_pickle(sys.argv[2])
