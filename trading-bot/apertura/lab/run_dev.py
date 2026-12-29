"""Etapa de desarrollo (2015-2022). No calcula nada de 2023 en adelante. Uso: python run_dev.py DATOS SALIDA MERCADO..."""
import itertools
import sys

import numpy as np
import pandas as pd
from engine import MARKETS, day_matrix, load_1m, noise, noise_prep, orb, trends

AXES = {"orb": [("win", ["9:00-9:30", "9:30-9:45", "9:30-10:00"]), ("touch", [0, 1]), ("mid", [0, 1]),
                ("exit", ["3R", "cierre", "3R+movil"]), ("be", [0, 1]), ("trend", ["no", "1h", "4h", "1d"])],
        "noise": [("m", [1.0, 1.25]), ("atr", [2.0, 3.0]), ("trend", ["no", "1h", "4h", "1d"])]}
WIN = [(60, 90), (90, 105), (90, 120)]
CUT = "2023-01-01"


def trades(kind, X, tr, sp, prep, ix, reent=0):
    if kind == "orb":
        w, t, m, e, b, k = ix
        out = np.empty((len(X) * 2, 4))
        orb(X, tr[:, k], sp, *WIN[w], t, m, e, b, reent, out)
        per = 2
    else:
        out = np.empty((len(X) * 12, 4))
        noise(X, tr[:, ix[2]], sp, AXES["noise"][0][1][ix[0]], AXES["noise"][1][1][ix[1]], *prep, out)
        per = 12
    ok = ~np.isnan(out[:, 0])
    return out[ok], np.nonzero(ok)[0] // per


def stats(R):
    n = len(R)
    return (n, R.mean(), R.mean() / R.std() * np.sqrt(n), (R > 0).mean()) if n > 30 else (n, np.nan, np.nan, np.nan)


if __name__ == "__main__":
    data, dst = sys.argv[1:3]
    for name in sys.argv[3:]:
        sym, bps, grp = MARKETS[name]
        df = load_1m(data, sym)
        df = df[df.index < CUT]
        days, X, real = day_matrix(df)
        tr = trends(df, days)
        prep = noise_prep(X, days)
        yr = days.year.to_numpy()
        rows = []
        for kind, ax in AXES.items():
            for ix in itertools.product(*[range(len(v)) for _, v in ax]):
                a, d = trades(kind, X, tr, bps * 1.25e-4, prep, ix)
                s, _ = trades(kind, X, tr, bps * 2e-4, prep, ix)
                n, E, t, w = stats(a[:, 0])
                y = pd.Series(a[:, 0]).groupby(yr[d]).mean()
                rows.append([name, grp, kind, ix, n, E, t, w, s[:, 0].mean() if len(s) else np.nan, (y > 0).sum(), len(y)]
                            + [v[i] for (_, v), i in zip(ax, ix)])
        r = pd.DataFrame(rows, columns="mkt grp kind ix n E t win E2x yp ny a b c d e f".split())
        out = []
        for kind, g in r.groupby("kind"):
            T = dict(zip(g.ix, g.t))
            nb = lambda i: [j for j in T if sum(x != y for x, y in zip(i, j)) <= 1]
            g = g.assign(ts=[np.nanmean([T[j] for j in nb(i)]) for i in g.ix], plateau=(g.E > 0).mean())
            out.append(g)
        pd.concat(out).to_pickle(f"{dst}/{name}.pkl")
        vol = np.abs(np.log(X[:, 1:, 3] / X[:, :-1, 3]))
        jump = pd.Series(vol[:, 89:94].mean(1) / vol[:, 75:88].mean(1)).groupby([yr, (days.month.isin([3, 11])).astype(int)]).median()
        print(name, len(days), days[0].date(), days[-1].date(), "salto 9:30 min/med", round(jump.min(), 2), round(jump.median(), 2), flush=True)
