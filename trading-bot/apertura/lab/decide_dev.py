"""Decisiones con datos de desarrollo: entrada contraria, noticias y correlación. Uso: python decide_dev.py DATOS"""
import sys

import numpy as np
import pandas as pd
from engine import MARKETS, day_matrix, load_1m, noise_prep, trends
from run_dev import CUT, stats, trades

CAND = {"ORB US100": ("US100", "orb", (0, 0, 0, 1, 1, 0)), "Noise US100": ("US100", "noise", (0, 0, 0)),
        "Noise US500": ("US500", "noise", (0, 1, 0))}


def prepare(data, name, a=None, b=None):
    df = load_1m(data, MARKETS[name][0])
    df = df[(df.index >= (a or "2015")) & (df.index < (b or "2100"))]
    days, X, _ = day_matrix(df)
    return days, X, trends(df, days), noise_prep(X, days)


if __name__ == "__main__":
    M = {m: prepare(sys.argv[1], m, b=CUT) for m in ("US100", "US500")}
    fomc = pd.to_datetime([x.strip() for x in open("fomc.txt")], format="%Y%m%d")
    daily = {}
    for k, (m, kind, ix) in CAND.items():
        days, X, tr, prep = M[m]
        for re in ([0, 1] if kind == "orb" else [0]):
            a, d = trades(kind, X, tr, MARKETS[m][1] * 1.25e-4, prep, ix, re)
            print(f"{k:12s} contraria={re}  n={len(a)} E={a[:, 0].mean():+.3f} suma R={a[:, 0].sum():.0f} t={stats(a[:, 0])[2]:.2f}")
            if re == 0:
                R, dd = a[:, 0], days[d]
                nfp = (dd.weekday == 4) & (dd.day <= 7)
                f = dd.isin(fomc)
                for lab, q in (("empleo", nfp), ("Fed", f), ("resto", ~nfp & ~f)):
                    print(f"     {lab:7s} n={q.sum():4d} E={R[q].mean():+.3f}")
                daily[k] = pd.Series(R, dd).groupby(level=0).sum()
    D = pd.DataFrame(daily).fillna(0)
    print(D.corr().round(2))
    for c in D:
        eq = (1 + .01 * D[c]).cumprod()
        print(f"{c:12s} a 1%: caída {(1 - eq / eq.cummax()).max():.0%}, por año {eq.iloc[-1] ** (252 / len(eq)) - 1:+.1%}")
