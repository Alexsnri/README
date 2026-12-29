"""Examen final 2023-2026 con todo fijado de antemano. Uso: python exam.py DATOS"""
import sys

import numpy as np
import pandas as pd
from decide_dev import CAND, prepare
from engine import MARKETS
from run_dev import stats, trades

REF = {"(ref) tu idea con 3:1 fijo": ("US100", "orb", (0, 0, 0, 0, 0, 0))}
FOMC = pd.to_datetime([x.strip() for x in open("fomc.txt")], format="%Y%m%d")
g = np.random.default_rng(0)


def dd(x):
    eq = np.r_[1, (1 + x).cumprod()]
    return (1 - eq / np.maximum.accumulate(eq)).max()


def port(D, risk, label):
    x = risk * D.sum(axis=1).to_numpy()
    yrs = len(x) / 252
    boot = []
    for _ in range(4000):                       # bloques de 10 días
        i = (g.integers(0, len(x) - 10, len(x) // 10 + 1)[:, None] + np.arange(10)).ravel()[: len(x)]
        boot.append((np.prod(1 + x[i]) ** (1 / yrs) - 1, dd(x[i])))
    b = np.array(boot)
    print(f"{label:34s} anual {np.prod(1 + x) ** (1 / yrs) - 1:+6.1%}  [p5 {np.quantile(b[:, 0], .05):+.0%}, p95 {np.quantile(b[:, 0], .95):+.0%}]"
          f"  caída {dd(x):.0%} (p95 {np.quantile(b[:, 1], .95):.0%})  P(caída>25%) {(b[:, 1] > .25).mean():.0%}  P(perder) {(b[:, 0] < 0).mean():.0%}"
          f"  peor día {x.min():.1%}")


for a, z, tag in (("2023", "2100", "EXAMEN 2023-2026"), ("2015", "2023", "desarrollo 2015-2022")):
    print("\n==", tag)
    M = {m: prepare(sys.argv[1], m, a, z) for m in ("US100", "US500")}
    all_days = M["US100"][0].union(M["US500"][0])
    print("días", len(all_days), all_days[0].date(), all_days[-1].date())
    D = pd.DataFrame(index=all_days)
    for k, (m, kind, ix) in {**CAND, **REF}.items():
        days, X, tr, prep = M[m]
        res = []
        for mult in (1.25, 2.0):
            t, d = trades(kind, X, tr, MARKETS[m][1] * mult * 1e-4, prep, ix)
            keep = ~days[d].isin(FOMC)
            res.append((t[keep], days[d][keep]))
        R, dt = res[0][0][:, 0], res[0][1]
        n, E, tt, w = stats(R)
        top = np.sort(R)[:-10].mean()
        by = pd.Series(R, dt).groupby(dt.year).mean().round(2).to_dict()
        print(f"{k:28s} n={n} aciertos={w:.0%} E={E:+.3f} t={tt:.2f} E2x={res[1][0][:, 0].mean():+.3f} sin las 10 mejores={top:+.3f} años={by}")
        if k in CAND:
            D[k] = pd.Series(R, dt).groupby(level=0).sum()
    D = D.fillna(0)
    port(D[["ORB US100"]], .01, "ORB US100 a 1%")
    port(D[["ORB US100"]], .005, "ORB US100 a 0.5%")
    port(D[["Noise US100"]], .01, "Noise US100 a 1%")
    port(D[["ORB US100", "Noise US100"]], .005, "ORB+Noise US100 a 0.5% c/u")
    port(D, .005, "Las 3 a 0.5% c/u")
    port(D, .01, "Las 3 a 1% c/u")
