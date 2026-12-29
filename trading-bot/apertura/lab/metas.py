"""¿Qué hace falta para ganar 1% o 1.5% al día? Uso: python metas.py lv.pkl"""
import sys

import numpy as np
import levels as L
from level0 import njit, prange, rets  # noqa: F401
from levels import SCN

g = np.random.default_rng(5)
LV = {0: (.20, .005, .0035), 1: (.30, .0075, .005), 2: (.35, .010, .0075), 4: (.50, .015, .0125)}
print("Meta diaria -> anual compuesto (252 días):", {f"{d:.2%}": f"{(1 + d) ** 252 - 1:+,.0%}" for d in (.0055, .01, .015, .02)})


@njit(parallel=True, cache=True)
def anio(x, idx, k, tope):
    N = idx.shape[0]
    out = np.empty((N, 2))
    for i in prange(N):
        e = p = 1.0
        m = 0.0
        for t in range(252):
            e = max(e * (1 + max(min(k * x[idx[i, t // 20] + t % 20], tope), -1.0)), 1e-9)
            p = max(p, e)
            m = max(m, 1 - e / p)
        out[i] = np.array([e - 1, m])
    return out


B = L.blocks(20000, 21)
H = "historia completa"
for n, l in LV.items():
    x = rets(H, *l)
    x23 = x[L.yr >= 2023]
    print(f"nivel {n}: promedio por día {x.mean():+.3%} (2023+ {x23.mean():+.3%}), Sharpe {x.mean() / x.std() * 252 ** .5:.2f}; días >= +1%: {(x >= .01).mean():.0%}, >= +1.5%: {(x >= .015).mean():.0%}, negativos {(x < 0).mean():.0%}, <= -1%: {(x <= -.01).mean():.0%}, peor {x.min():.1%}")
    a, b = anio(x, B[H], 1.0, 9.), anio(x, B[H], 1.0, .015)
    print(f"     dejar de operar al llegar a +1.5%: mediana anual {np.median(a[:, 0]):+.0%} -> {np.median(b[:, 0]):+.0%}, caída {np.median(a[:, 1]):.0%} -> {np.median(b[:, 1]):.0%}")
x = rets(H, *LV[2])
print("\nSubir el tamaño de la mejor mezcla hasta PROMEDIAR la meta (sin freno):")
for meta in (.0055, .01, .015, .02):
    for s in (H, "ventaja a la mitad"):
        y = rets(s, *LV[2])
        k = meta / x.mean()
        a = anio(y, B[s], k, 9.)
        print(f"  {meta:.2%}/día {s:20s} tamaño x{k:.1f} | mediana anual {np.median(a[:, 0]):+,.0%} | caída típica {np.median(a[:, 1]):.0%} | cae >=50%: {(a[:, 1] >= .5).mean():.0%} | cae >=80%: {(a[:, 1] >= .8).mean():.0%} | pierde {(a[:, 0] < 0).mean():.0%}")
print("\nCalidad (Sharpe) necesaria para mediana de la meta con caída típica de 20%:")
Zn = g.standard_normal((3000, 252))
for nm, meta in (("+300% anual (0.55%/día)", 4.0), ("1%/día", 1.01 ** 252), ("1.5%/día", 1.015 ** 252)):
    for S in np.arange(1, 15, .1):
        lo, hi = 0.0, S                              # mayor volatilidad con caída típica <= 20%
        for _ in range(12):
            v = (lo + hi) / 2
            c = np.cumsum((S * v - v * v / 2) / 252 + v / 252 ** .5 * Zn, 1)
            m = np.median((1 - np.exp(c - np.maximum(np.maximum.accumulate(c, 1), 0))).max(1))
            lo, hi = (v, hi) if m < .20 else (lo, v)
        if np.exp(S * lo - lo * lo / 2) >= meta:
            print(f"  {nm}: Sharpe {S:.1f}")
            break
print("\nMartingala: doblar tras cada pérdida hasta juntar +1.5% en el día (apuesta 1:1, acierto 50% menos costo de 5% de lo arriesgado)")
for tope in (5, 6):
    N, e, vivo = 20000, np.ones(20000), np.ones(20000, bool)
    e[:] = 1
    dias, buenos, mes6 = 0, 0, 0
    minimo = np.ones(N)
    for d in range(252):
        base = .015 / .95
        gan, bet, hecho = np.zeros(N), np.full(N, base), np.zeros(N, bool)
        for _ in range(tope):
            w = g.random(N) < .5
            act = ~hecho
            gan = np.where(act, gan + np.where(w, bet * .95, -bet * 1.05), gan)
            hecho |= act & w
            bet = np.where(hecho, bet, (.015 - gan) / .95)
        buenos += (hecho & vivo).sum()
        dias += vivo.sum()
        e = np.where(vivo, e * np.maximum(1 + gan, 0), e)
        minimo = np.minimum(minimo, e)
        vivo &= e > .1
    print(f"  hasta {tope} apuestas: cumple la meta {buenos / dias:.1%} de los días; peor día {max(gan.min(), -1):.0%}; al año: mediana {np.median(e) - 1:+.0%}, pierde 90%+ {(~vivo).mean():.0%}, termina perdiendo {(e < 1).mean():.0%}")
