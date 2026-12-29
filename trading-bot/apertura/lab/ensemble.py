"""Repartir cada estrategia entre variantes vecinas (declaradas antes de correr). Uso: python ensemble.py DATOS SALIDA.pkl"""
import itertools
import sys

import numpy as np
import pandas as pd
from decide_dev import prepare
from engine import MARKETS, noise, orb

FOMC = pd.to_datetime([x.strip() for x in open("fomc.txt")], format="%Y%m%d")
days, X, tr, prep = prepare(sys.argv[1], "US100")
Z, good = np.zeros(len(days), np.int8), ~days.isin(FOMC)
f = lambda v: v.mean() / v.std() * 252 ** .5


def ser(out, per):
    r = np.nansum(out[:, 0].reshape(-1, per), 1)
    return pd.Series(np.where(good, r, 0), days)


def nz(m, a, off, mult):
    o = np.empty((len(X) * 12, 4))
    noise(X, Z, MARKETS["US100"][1] * mult * 1e-4, m, a, *prep, o, off)
    return ser(o, 12)


def ob(w0, w1, ex, be, mult):
    o = np.empty((len(X) * 2, 4))
    orb(X, Z, MARKETS["US100"][1] * mult * 1e-4, w0, w1, 0, 0, ex, be, 0, o)
    return ser(o, 2)


OUT = {}


def show(name, fn, keys, base=None):
    s = pd.concat([fn(*k, 1.25) for k in keys], axis=1)
    x, caro = s.mean(axis=1), pd.concat([fn(*k, 2.5) for k in keys], axis=1).mean(axis=1)
    y = lambda v: v[v.index < "2023"].groupby(v[v.index < "2023"].index.year).apply(f)
    w = "-" if base is None else f"{(y(x) > y(base)).sum()}/8"
    print(f"{name:44s} n={len(keys):2d} E={x.mean():+.3f} Sharpe 2015-22 {f(x[:'2022']):.2f} mejora {w} | 2023+ {f(x['2023':]):.2f} | costo doble {f(caro):.2f} | variantes+ {(s.mean() > 0).mean():.0%} | desv {x.std():.2f}")
    OUT[name], OUT[name + "_caro"] = x, caro
    return x


b = show("noise base", nz, [(1.0, 2.0, 0)])
show("noise 4 (m 1/1.25, 2/3 ATR)", nz, list(itertools.product((1.0, 1.25), (2.0, 3.0), (0,))), b)
show("noise 8 (+ revisión a los 15)", nz, list(itertools.product((1.0, 1.25), (2.0, 3.0), (0, 15))), b)
show("noise 24 (m .75-1.5, 2-4 ATR, 2 horarios)", nz, list(itertools.product((.75, 1.0, 1.25, 1.5), (2.0, 3.0, 4.0), (0, 15))), b)
b = show("ruptura base", ob, [(60, 90, 1, 1)])
show("ruptura 2 salidas (cierre, 3R+móvil)", ob, [(60, 90, 1, 1), (60, 90, 2, 1)], b)
show("ruptura 3 rangos (45, 30 y 15 min previos)", ob, [(45, 90, 1, 1), (60, 90, 1, 1), (75, 90, 1, 1)], b)
show("ruptura 6 (3 rangos x cierre/3R)", ob, list(itertools.product((45, 60, 75), (90,), (0, 1), (1,))), b)
D = pd.DataFrame(OUT)
D.to_pickle(sys.argv[2])
