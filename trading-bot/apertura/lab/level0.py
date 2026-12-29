"""Nivel 0 (~30% anual con la menor caída), apalancamiento, aportaciones y cuenta fondeada. Uso: python level0.py lv.pkl"""
import itertools
import sys

import numpy as np
import pandas as pd
import levels as L
from levels import CAP, D, SCN, paths, rets
from numba import njit, prange

SCN["solo 2023-2026"] = ("", "", (1, 1, 1), np.nonzero(D.index.year.to_numpy()[:-20] >= 2023)[0])
B = L.blocks(4000, 3)
H, HALF = "historia completa", "ventaja a la mitad"
rows = []
for h, f, z in itertools.product((.1, .15, .2, .25, .3), (.0025, .004, .005, .006, .0075), (0, .0025, .0035, .005, .0075)):
    a = paths(rets(H, h, f, z), B[H], .25, 1)
    b = paths(rets(HALF, h, f, z), B[HALF], .25, 1)
    c = paths(rets("solo 2023-2026", h, f, z), B["solo 2023-2026"], .25, 1)
    rows.append((h, f, z, np.median(a[:, 0]), np.median(b[:, 0]), np.median(c[:, 0]), np.median(a[:, 1]), np.quantile(a[:, 1], .95), np.median(b[:, 1])))
R = pd.DataFrame(rows, columns="hydra ruptura noise anual media reciente caida caida95 caida_media".split())
q = R[(R.anual >= .285) & (R.anual <= .33)]
print("mezclas con ~30%, por menor caída en el 5% peor:\n", q.nsmallest(8, "caida95").round(4).to_string(index=False))
print("por mayor rendimiento 2023-2026:\n", q.nlargest(5, "reciente").round(4).to_string(index=False))


@njit(parallel=True, cache=True)
def run(x, idx, lim, k, add):
    """k = apalancamiento extra; add = aportación mensual en fracción del capital inicial. Devuelve capital por día sin aportar y con ella."""
    N, T = idx.shape[0], 252
    E, A = np.empty((N, T)), np.empty((N, T))
    for i in prange(N):
        e = p = a = 1.0
        for t in range(T):
            dd = 1 - e / p
            s = .25 if dd > .75 * lim else (.5 if dd > .5 * lim else 1.0)
            r = max(s * k * x[idx[i, t // 20] + t % 20], -1.0)
            e, a = max(e * (1 + r), 1e-9), a * (1 + r) + (add if t % 21 == 20 else 0)
            p = max(p, e)
            E[i, t], A[i, t] = e, a
    return E, A


LV0 = tuple(float(v) for v in sys.argv[2].split(",")) if len(sys.argv) > 2 else None
if LV0:
    lim = float(sys.argv[3])
    B = L.blocks(20000, 11)
    pc = lambda v: f"{100 * np.mean(v):.1f}%"
    dd = lambda E: 1 - E / np.maximum(np.maximum.accumulate(E, 1), 1)
    print("\nNIVEL 0", LV0, "límite", lim)
    for s in SCN:
        E, _ = run(rets(s, *LV0), B[s], lim, 1.0, 0.0)
        m, fin, d = dd(E).max(1), E[:, -1] - 1, dd(E)
        w = E[:, 44] - 1
        print(f" {s:25s} mediana {np.median(fin):+.0%} [p10 {np.quantile(fin, .1):+.0%} p90 {np.quantile(fin, .9):+.0%}] caída med {np.median(m):.0%} | >=10 {pc(m >= .1)} >=15 {pc(m >= .15)} >=20 {pc(m >= .2)} >=25 {pc(m >= .25)} >=30 {pc(m >= .3)} | bajo inicial -10 {pc(E.min(1) <= .9)} -20 {pc(E.min(1) <= .8)}"
              f" | termina perdiendo {pc(fin < 0)} -20 {pc(fin <= -.2)} | termina en lo más bajo {pc((d[:, -1] >= m - .02) & (m >= np.median(m)))}")
    x = rets(H, *LV0)
    e = p = 1
    mm, ys = 0, {}
    for t, y in enumerate(D.index.year):
        q_ = 1 - e / p
        r = x[t] * (.25 if q_ > .75 * lim else .5 if q_ > .5 * lim else 1)
        e *= 1 + r
        ys[int(y)] = ys.get(int(y), 1) * (1 + r)
        p = max(p, e)
        mm = max(mm, 1 - e / p)
    print(f" repetición: {e ** (252 / len(x)) - 1:+.0%} caída {mm:.0%} {({k: round(v * 100 - 100) for k, v in ys.items()})}")
    print("\nAPALANCAR el nivel 0 (sin freno, $5,000 propios): mediana ganancia en $ | caída típica | P(cae>=50%) | P(cae>=80%) | P(termina perdiendo)")
    for s in (H, HALF):
        for k in (1, 2, 3, 5, 8, 10):
            E, _ = run(rets(s, *LV0), B[s], 99.0, float(k), 0.0)
            m = dd(E).max(1)
            print(f"  {s:20s} {k:2d}x (como ${5000 * k:,}) ${5000 * (np.median(E[:, -1]) - 1):>+8,.0f} | {np.median(m):.0%} | {pc(m >= .5)} | {pc(m >= .8)} | {pc(E[:, -1] < 1)}")
        for add in (0, 100, 200, 500):
            E, A = run(rets(s, *LV0), B[s], lim, 1.0, add / 5000)
            print(f"  {s:20s} aportando ${add}/mes: capital mediano a 1 año ${5000 * np.median(A[:, -1]):,.0f} (aportado ${5000 + 12 * add:,})")

    @njit(parallel=True, cache=True)
    def prop(x, idx, k):
        """Reto de 2 fases: +10% y +5%; pérdida total 10% fija, diaria 5%. Luego fondeada, retiro mensual de 80% de la ganancia, 1 año."""
        N, T = idx.shape[0], idx.shape[1] * 20
        out = np.zeros((N, 3))
        for i in prange(N):
            ph, e, paid, t0, n21 = 0, 1.0, 0.0, 0, 0
            for t in range(T):
                r = k * x[idx[i, t // 20] + t % 20]
                e = e * (1 + r)
                if r <= -.05 or e <= .90:
                    break
                if ph < 2 and e >= (1.10 if ph == 0 else 1.05):
                    ph, e = ph + 1, 1.0
                    if ph == 2:
                        out[i, 0], out[i, 1], t0 = 1, t, t
                elif ph == 2:
                    n21 += 1
                    if n21 % 21 == 0 and e > 1:
                        paid += .8 * (e - 1)
                        e = 1.0
                    if t - t0 >= 252:
                        break
            out[i, 2] = paid
        return out
    print("\nCUENTA FONDEADA (reto 10%/5%, pérdida máx. 10% total y 5% diaria): P(pasar) | días hábiles | cobro medio 1 año, % de la cuenta, por intento")
    for s in (H, HALF, "costos al doble o triple"):
        for k in (.33, .5, .75, 1.0):
            o = prop(rets(s, *LV0), B[s], k)
            ok = o[:, 0] == 1
            print(f"  {s:25s} tamaño {k:.2f}x  {ok.mean():.0%} | {np.median(o[ok, 1]):.0f} | {o[:, 2].mean():.1%} (mediana {np.median(o[:, 2]):.1%})")
    no = np.minimum(LV0[1] / D.stop[D.stop < 1], CAP)
    nz = np.minimum(LV0[2] / D.stopn[D.stopn < 1], CAP) if LV0[2] else pd.Series([0.])
    print(f"\nApalancamiento que el nivel 0 ya usa: ruptura mediana {no.median():.1f}x (p95 {no.quantile(.95):.1f}x), noise {nz.median():.1f}x (p95 {nz.quantile(.95):.1f}x)")
