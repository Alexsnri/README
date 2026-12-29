"""Prueba final de los 5 niveles y de la escalera para subir de nivel. Uso: python ladder.py lv.pkl"""
import sys

import numpy as np
import pandas as pd
import levels as L
from levels import CAPS, D, SCN, paths, rets
from numba import njit, prange

#        Hydra, ruptura por trade, Noise por trade
LV = [(.30, .0075, .005), (.35, .010, .0075), (.40, .0125, .010), (.50, .015, .0125), (.60, .020, .015)]
yr = D.index.year.to_numpy()
n = len(D)
SCN["solo 2023-2026"] = ("", "", (1, 1, 1), np.nonzero(yr[:-20] >= 2023)[0])
SCN["ventaja cero"] = ("", "", (0, 0, 0), np.arange(n - 20))
N = 10000
B = L.blocks(N, 7)
X = {s: np.array([rets(s, *l) for l in LV]) for s in SCN}
print("1 año, con freno. Mediana | caída típica | P(caída > límite) 1 año / 3 años | P(>50%) 3 años")
for i, lim in enumerate(CAPS):
    print(f"\nNivel {i + 1} (límite {lim:.0%}) hydra {LV[i][0]:.0%} ruptura {LV[i][1]:.2%} noise {LV[i][2]:.2%}")
    for s in SCN:
        v = paths(X[s][i], B[s], lim, 1)
        q = lambda p: np.quantile(v[:, 0], p)
        print(f"  {s:26s} {np.median(v[:, 0]):+6.1%} [p10 {q(.1):+.0%}, p90 {q(.9):+.0%}] pierde {(v[:, 0] < 0).mean():.0%} | {np.median(v[:, 1]):.0%} | {(v[:, 1] > lim).mean():.1%} / {(v[:, 3] > lim).mean():.1%} | {(v[:, 3] > .5).mean():.1%} | x11: {(v[:, 0] >= 10).mean():.1%}")
    e = p = 1
    m = 0
    ys = {}
    for t in range(n):
        dd = 1 - e / p
        r = X["historia completa"][i][t] * (.25 if dd > .75 * lim else .5 if dd > .5 * lim else 1)
        e *= 1 + r
        ys[yr[t]] = ys.get(yr[t], 1) * (1 + r)
        p = max(p, e)
        m = max(m, 1 - e / p)
    print(f"  HISTORIA REAL 2015-2026: anual {e ** (252 / n) - 1:+.0%} caída {m:.0%} años {({int(k): round(v * 100 - 100) for k, v in ys.items()})}")


@njit(parallel=True, cache=True)
def climb(X, idx, lims, wait, gate, start, top):
    """Sube un nivel tras `wait` días en él si (gate) va ganando desde que entró y la caída es menor a la mitad del límite.
    Baja uno si la caída pasa del 75% del límite de su nivel. El freno sigue activo."""
    N, T = idx.shape[0], idx.shape[1] * 20
    out = np.empty((N, 4))
    for i in prange(N):
        e = p = e0 = 1.0
        lv, since, m = start, 0, 0.0
        y1 = 0.0
        for t in range(T):
            dd = 1 - e / p
            lim = lims[lv]
            s = .25 if dd > .75 * lim else (.5 if dd > .5 * lim else 1.0)
            e = max(e * (1 + s * X[lv, idx[i, t // 20] + t % 20]), 1e-9)
            p = max(p, e)
            dd = 1 - e / p
            m = max(m, dd)
            since += 1
            if lv > start and dd > .75 * lim:
                lv, since, e0 = lv - 1, 0, e
            elif lv < top and since >= wait and (not gate or (e > e0 and dd < .5 * lim)):
                lv, since, e0 = lv + 1, 0, e
            if t == 251:
                y1 = e - 1
        out[i] = np.array([y1, m, e, lv + 1])
    return out


print("\nEscalera a 3 años: mediana del capital final con $5,000 | P(caída>50%) | P(terminar perdiendo) | nivel final mediano")
for s in ("historia completa", "ventaja a la mitad", "solo 2023-2026", "ventaja cero"):
    print(" ", s)
    for nm, a in (("siempre nivel 1", (999, 0, 0, 0)), ("siempre nivel 5", (999, 0, 4, 4)), ("sube cada mes sin condición", (21, 0, 0, 4)),
                  ("cada mes si va ganando", (21, 1, 0, 4)), ("cada 2 meses si va ganando", (42, 1, 0, 4)), ("cada 3 meses si va ganando", (63, 1, 0, 4))):
        v = climb(X[s], B[s], np.array(CAPS), *a)
        print(f"    {nm:30s} 1 año {np.median(v[:, 0]):+5.0%} | 3 años ${5000 * np.median(v[:, 2]):>8,.0f} [p10 ${5000 * np.quantile(v[:, 2], .1):,.0f}] | {(v[:, 1] > .5).mean():.1%} | {(v[:, 2] < 1).mean():.0%} | {np.median(v[:, 3]):.0f}")
