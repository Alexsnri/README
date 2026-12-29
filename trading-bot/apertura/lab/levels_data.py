"""Series por escenario de costos para los niveles. Uso: python levels_data.py DATOS YAHOO SALIDA.pkl"""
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
days, X, tr, prep = prepare(sys.argv[1], "US100")
hi, lo = X[:, 60:90, 1].max(1), X[:, 60:90, 2].min(1)
D = {}
for tag, mult in (("", 1.25), ("_caro", 2.5)):
    for k, kind, ix in (("orb", "orb", (0, 0, 0, 1, 1, 0)), ("noise", "noise", (0, 0, 0))):
        t, d = trades(kind, X, tr, MARKETS["US100"][1] * mult * 1e-4, prep, ix)
        q = ~days[d].isin(FOMC)
        t, d = t[q], d[q]
        if k == "noise" and not tag:                 # menor stop del día (2 ATR), para el tope de tamaño
            j = t[:, 2].astype(int)
            D["stopn"] = pd.Series(2 * prep[4][d, (j - 1) // 5] / X[d, j, 0], days[d]).groupby(level=0).min()
        D[k + tag] = pd.Series(t[:, 0], days[d]).groupby(level=0).sum()
        if k == "orb" and not tag:
            e = X[d, t[:, 2].astype(int), 0]
            D["stop"] = pd.Series(np.where(t[:, 1] > 0, e - lo[d], hi[d] - e) / e, days[d])
data = {f[:-5]: hy.indicators(hy.load(os.path.join(sys.argv[2], f))) for f in os.listdir(sys.argv[2]) if f[:-5] in hy.UNIVERSE}
data = {k: v[v.index >= "2014-01-01"] for k, v in data.items()}
for tag, fin in (("", .01), ("_caro", .03)):
    c, _ = hy.run(data, risk=.03, max_heat=.35, opts=dict(pyramid=(2, 3), theme_cap=.15, tight_trail=(5, 1.5), notional_cap={"riesgo": 3, "crypto": 1}, fin_rate=fin))
    if not tag:
        print("Hydra con tope: pérdida si saltan -20% índices y -30% cripto:", round(c.attrs["stress_max"], 2))
    D["hydra" + tag] = c.pct_change().groupby(c.index.normalize()).sum()
c, _ = hy.run({k: v for k, v in data.items() if k != "BTC-USD"}, risk=.03, max_heat=.35, opts=dict(pyramid=(2, 3), theme_cap=.15, tight_trail=(5, 1.5), notional_cap={"riesgo": 3, "crypto": 1}, fin_rate=.01))
D["hydra_sinbtc"] = c.pct_change().groupby(c.index.normalize()).sum()
D = pd.DataFrame(D)
D = D[(D.index >= "2015-01-01") & (D.index <= "2026-11-13") & (D.index.weekday < 5)]
D["stop"], D["stopn"] = D["stop"].fillna(1), D["stopn"].fillna(1)
D = D.fillna(0)
D.to_pickle(sys.argv[3])
print(D.drop(columns=["stop", "stopn"]).apply(lambda x: round(x.mean() / x.std() * 252 ** .5, 2)).to_dict())
print("stop % (cuantiles 5/25/50):", (D.stop[D.stop < 1] * 100).quantile([.05, .25, .5]).round(3).tolist())
print("stop noise % (5/25/50):", (D.stopn[D.stopn < 1] * 100).quantile([.05, .25, .5]).round(3).tolist())
