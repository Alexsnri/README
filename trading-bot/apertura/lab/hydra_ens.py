"""Hydra repartida entre canales Donchian y horizontes vecinos. Uso: python hydra_ens.py YAHOO SALIDA.pkl VARIANTE FINANCIAMIENTO"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backtest"))
import backtest as hy  # noqa: E402

V = {"base": (55, 20, (21, 63, 126, 252)), "rapida": (40, 15, (15, 45, 90, 180)), "lenta": (80, 30, (30, 90, 180, 252))}
en, ex, mo = V[sys.argv[3]]
data = {}
for f in os.listdir(sys.argv[1]):
    if f[:-5] in hy.UNIVERSE:
        d = hy.indicators(hy.load(os.path.join(sys.argv[1], f)))
        d["dc_hi"], d["dc_lo"] = d.h.rolling(en).max().shift(), d.l.rolling(en).min().shift()
        d["ex_hi"], d["ex_lo"] = d.h.rolling(ex).max().shift(), d.l.rolling(ex).min().shift()
        d["mom"] = sum(np.sign(d.c / d.c.shift(k) - 1) for k in mo) / 4
        data[f[:-5]] = d
c, _ = hy.run(data, risk=.03, max_heat=.35, opts=dict(pyramid=(2, 3), theme_cap=.15, tight_trail=(5, 1.5), notional_cap={"riesgo": 3, "crypto": 1}, fin_rate=float(sys.argv[4])))
c.pct_change().dropna().to_pickle(sys.argv[2])
