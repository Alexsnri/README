"""Series diarias para el estudio de crecimiento. Uso: python growth_data.py DATOS YAHOO SALIDA.pkl"""
import os
import sys

import numpy as np
import pandas as pd
from decide_dev import prepare
from engine import MARKETS
from run_dev import trades

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backtest"))
import backtest as hy  # noqa: E402

FOMC = pd.to_datetime([x.strip() for x in open("fomc.txt")], format="%Y%m%d")
D = {}
days, X, tr, prep = prepare(sys.argv[1], "US100")
for k, kind, ix in (("orb", "orb", (0, 0, 0, 1, 1, 0)), ("orb3", "orb", (0, 0, 0, 0, 0, 0)), ("noise", "noise", (0, 0, 0))):
    t, d = trades(kind, X, tr, MARKETS["US100"][1] * 1.25e-4, prep, ix)
    q = ~days[d].isin(FOMC)
    D[k] = pd.Series(t[q, 0], days[d][q]).groupby(level=0).sum()
data = {f[:-5]: hy.indicators(hy.load(os.path.join(sys.argv[2], f))) for f in os.listdir(sys.argv[2]) if f[:-5] in hy.UNIVERSE}
# misma configuración que el modo Turbo que corre en vivo, con 1% de swap
opts = dict(pyramid=(2, 3), theme_cap=.15, tight_trail=(5, 1.5), fin_rate=.01)
data = {k: v[v.index >= "2014-01-01"] for k, v in data.items()}
c, tt = hy.run(data, risk=.03, max_heat=.35, opts=opts)
D["hydra"] = c.pct_change().groupby(c.index.normalize()).sum()
D = pd.DataFrame(D)
D = D[(D.index >= "2015-01-01") & (D.index <= "2026-11-13") & (D.index.weekday < 5)].fillna(0)
D.to_pickle(sys.argv[3])
print(len(D), len(tt), D.corr().round(2).to_string())
for k in D:
    r = D[k] * (1 if k == "hydra" else .01)
    e = (1 + r).cumprod()
    print(k, "Sharpe %.2f anual %.0f%% caída %.0f%%" % (r.mean() / r.std() * 252 ** .5, (e.iloc[-1] ** (252 / len(e)) - 1) * 100, (1 - e / e.cummax()).max() * 100),
          {y: round((1 + v).prod() * 100 - 100) for y, v in r.groupby(r.index.year)})
