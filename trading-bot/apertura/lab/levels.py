"""Los 5 niveles: mezcla que más crece en escenarios adversos sin pasar de su caída máxima. Uso: python levels.py lv.pkl SALIDA.json"""
import itertools
import json
import sys

import numpy as np
import pandas as pd
from numba import njit, prange

D = pd.read_pickle(sys.argv[1])
CAP = 5.0             # nocional máximo por estrategia intradía, en veces el capital
CAPS = [.30, .35, .40, .45, .50]
n = len(D)
yr = D.index.year.to_numpy()
ALL = np.arange(n - 20)
REC = np.nonzero(yr[:-20] >= 2021)[0]
#            nombre                        columnas              ventaja que queda   bloques
SCN = {"historia completa": ("", "", (1, 1, 1), ALL), "ventaja a la mitad": ("", "", (.5, .5, .5), ALL),
       "costos al doble o triple": ("_caro", "_caro", (1, 1, 1), ALL), "solo 2021-2026": ("", "", (1, 1, 1), REC),
       "sin Bitcoin": ("_sinbtc", "", (1, 1, 1), ALL)}


def rets(scn, h, f, z):
    a, b, k, _ = SCN[scn]
    H, O, Z = D["hydra" + a].to_numpy(), D["orb" + b].to_numpy(), D["noise" + b].to_numpy()
    fe = np.minimum(f, CAP * D["stop"].to_numpy())             # con stop muy corto, el límite de tamaño baja el riesgo
    ze = np.minimum(z, CAP * D["stopn"].to_numpy())
    x = [h * H, fe * O, ze * Z]
    return sum(v - (1 - q) * v.mean() for v, q in zip(x, k))


@njit(parallel=True, cache=True)
def paths(x, idx, lim, brake):
    N, T = idx.shape[0], idx.shape[1] * 20
    out = np.empty((N, 4))
    for i in prange(N):
        e = p = 1.0
        m = 0.0
        for t in range(T):
            dd = 1 - e / p
            s = 1.0
            if brake:                                          # freno: mitad al 50% del límite, un cuarto al 75%
                s = .25 if dd > .75 * lim else (.5 if dd > .5 * lim else 1.0)
            e = max(e * (1 + s * x[idx[i, t // 20] + t % 20]), 1e-9)
            p = max(p, e)
            m = max(m, 1 - e / p)
            if t == 251:
                out[i, 0], out[i, 1] = e - 1, m
        out[i, 2], out[i, 3] = e ** (252 / T) - 1, m
    return out


def blocks(N, seed):
    g = np.random.default_rng(seed)
    return {s: g.choice(SCN[s][3], (N, 38)) for s in SCN}      # 38 bloques de 20 días = 3 años


if __name__ == "__main__":
    B = blocks(1500, 0)
    H, F, Z = [.2, .3, .4, .5, .6, .8, 1.0], [.005, .0075, .01, .0125, .015, .02, .03], [.0025, .005, .0075, .01, .0125, .015, .02]
    rows = []
    for h, f, z in itertools.product(H, F, Z):
        if not (h or f or z):
            continue
        X = {s: rets(s, h, f, z) for s in SCN}
        for lim in CAPS:
            for br in (1,):
                r = {s: paths(X[s], B[s], lim, br) for s in SCN}
                rows.append((lim, br, h, f, z, np.mean([np.median(v[:, 2]) for v in r.values()]),
                             np.mean([(v[:, 3] > lim).mean() for v in r.values()]), max((v[:, 3] > lim).mean() for v in r.values())))
    R = pd.DataFrame(rows, columns="lim freno hydra ruptura noise anual p_prom p_peor".split())
    ok = R[(R.p_prom <= .05) & (R.p_peor <= .10)]
    pd.set_option("display.width", 200)
    for lim in CAPS:
        for br in (1,):
            print(f"\nlímite {lim:.0%} freno={br}")
            print(ok[(ok.lim == lim) & (ok.freno == br)].nlargest(6, "anual").round(4).to_string(index=False))
    R.to_pickle(sys.argv[2])
