"""Niveles finales (30% a 50%) y probabilidades de caída en un año. Uso: python probs.py lv.pkl growth.pkl"""
import sys

import numpy as np
import pandas as pd
import levels as L
from levels import CAPS, D, SCN, paths, rets
from numba import njit, prange

LV = [(.30, .0075, .005), (.35, .010, .0075), (.40, .0125, .010), (.50, .015, .0125), (.60, .020, .015)]
yr = D.index.year.to_numpy()
n = len(D)
SCN["solo 2023-2026"] = ("", "", (1, 1, 1), np.nonzero(yr[:-20] >= 2023)[0])
SCN["ventaja cero"] = ("", "", (0, 0, 0), np.arange(n - 20))
N = 20000
B = L.blocks(N, 11)


@njit(parallel=True, cache=True)
def full(x, idx, lim):
    N = idx.shape[0]
    E = np.empty((N, 252))
    for i in prange(N):
        e = p = 1.0
        for t in range(252):
            dd = 1 - e / p
            s = .25 if dd > .75 * lim else (.5 if dd > .5 * lim else 1.0)
            e = max(e * (1 + s * x[idx[i, t // 20] + t % 20]), 1e-9)
            p = max(p, e)
            E[i, t] = e
    return E


pc = lambda v: f"{100 * np.mean(v):.1f}%"
for i, lim in enumerate(CAPS):
    print(f"\n== Nivel {i + 1}: límite {lim:.0%}, Hydra {LV[i][0]:.0%}, ruptura {LV[i][1]:.2%}, noise {LV[i][2]:.2%}")
    for s in SCN:
        x = rets(s, *LV[i])
        E = full(x, B[s], lim)
        P = np.maximum(np.maximum.accumulate(E, 1), 1)
        dd, fin, low = (1 - E / P), E[:, -1] - 1, E.min(1) - 1
        m = dd.max(1)
        v = paths(x, B[s], lim, 1)
        print(f" {s:25s} mediana {np.median(fin):+.0%} [p10 {np.quantile(fin, .1):+.0%} p90 {np.quantile(fin, .9):+.0%}] | caída mediana {np.median(m):.0%}; desde el pico >=20 {pc(m >= .2)} >=30 {pc(m >= .3)} >=40 {pc(m >= .4)} >=50 {pc(m >= .5)} | 3 años >50 {pc(v[:, 3] > .5)}")
        if s in ("historia completa", "ventaja a la mitad"):
            print(f"      bajo tu capital inicial, algún día: -5 {pc(low <= -.05)} -10 {pc(low <= -.1)} -20 {pc(low <= -.2)} -30 {pc(low <= -.3)} | termina el año: perdiendo {pc(fin < 0)} -10 {pc(fin <= -.1)} -20 {pc(fin <= -.2)} -30 {pc(fin <= -.3)}"
                  f" | termina en su punto más bajo (a 2 puntos de su caída máxima, siendo >= la mediana) {pc((dd[:, -1] >= m - .02) & (m >= np.median(m)))} | días del año a esa profundidad (>= mediana) {pc(dd >= np.median(m))}")
        if s == "historia completa":
            w = E[:, 44] - 1
            print(f"      en 45 días hábiles: >= +40% {pc(w >= .4)}, pierde {pc(w < 0)}, mediana {np.median(w):+.1%}")
    x = rets("historia completa", *LV[i])
    e = p = 1
    mm = 0
    ys = {}
    for t in range(n):
        dd = 1 - e / p
        r = x[t] * (.25 if dd > .75 * lim else .5 if dd > .5 * lim else 1)
        e *= 1 + r
        ys[int(yr[t])] = ys.get(int(yr[t]), 1) * (1 + r)
        p = max(p, e)
        mm = max(mm, 1 - e / p)
    print(f"  repetición 2015-2026: anual {e ** (252 / n) - 1:+.0%} caída {mm:.0%} {({k: round(v * 100 - 100) for k, v in ys.items()})}")
print("\nHydra actual (sin topes ni freno nuevo), mismo cálculo")
h = pd.read_pickle(sys.argv[2])["hydra"].to_numpy()
E = full(h, B["historia completa"], 9.0)
m = (1 - E / np.maximum(np.maximum.accumulate(E, 1), 1)).max(1)
print(f" mediana {np.median(E[:, -1]) - 1:+.0%} caída mediana {np.median(m):.0%} >=30 {pc(m >= .3)} >=40 {pc(m >= .4)} >=50 {pc(m >= .5)} | 45 días >= +40% {pc(E[:, 44] >= 1.4)} pierde {pc(E[:, 44] < 1)}")
