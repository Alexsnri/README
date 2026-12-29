"""Las reglas de Hydra, sin cambios, en materias primas que no opera. Uso: python commodities.py CARPETA"""
import json
import os
import sys
import time
import urllib.request

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backtest"))
import backtest as hy  # noqa: E402

M = dict(CORN="ZC=F", WHEAT="ZW=F", SOY="ZS=F", SUGAR="SB=F", COFFEE="KC=F", COCOA="CC=F", COTTON="CT=F", COPPER="HG=F", PLAT="PL=F", PALL="PA=F", NATGAS="NG=F")
os.makedirs(sys.argv[1], exist_ok=True)
data = {}
for k, t in M.items():
    p = os.path.join(sys.argv[1], k + ".json")
    if not os.path.exists(p):
        u = f"https://query2.finance.yahoo.com/v8/finance/chart/{t}?period1=1104537600&period2={int(time.time())}&interval=1d"
        open(p, "wb").write(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read())
        time.sleep(.5)
    hy.UNIVERSE[k] = (k, "soft", .003)              # costo ida y vuelta estimado 0.3%
    data[k] = hy.indicators(hy.load(p))
for nm, cost, fin in (("costo 0.3%", .003, .01), ("costo 0.6%, swap 3%", .006, .03)):
    for k in M:
        hy.UNIVERSE[k] = (k, "soft", cost)
    c, t = hy.run(data, risk=.03, max_heat=.35, opts=dict(pyramid=(2, 3), theme_cap=.15, tight_trail=(5, 1.5), fin_rate=fin))
    r = c.pct_change().dropna()
    f = lambda a, b: r[a:b].mean() / r[a:b].std() * 252 ** .5
    print(nm, f"Sharpe 2006-14 {f('2006', '2014'):.2f} | 2015-22 {f('2015', '2022'):.2f} | 2023+ {f('2023', '2026'):.2f} | trades {len(t)} E {t.R.mean():+.2f}R")
    if fin == .01:
        h = pd.read_pickle(sys.argv[2])
        print("correlación con Hydra", round(r.corr(h), 2), "| por mercado:", t.groupby("sym").R.mean().round(2).to_dict())
    r.to_pickle(sys.argv[3] + ("" if fin == .01 else "_caro"))
