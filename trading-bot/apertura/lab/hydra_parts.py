"""Hydra con topes de tamaño: qué aporta cada pieza, y periodo 2006-2014 como prueba extra. Uso: python hydra_parts.py YAHOO N_PARTE"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backtest"))
import backtest as hy  # noqa: E402

data = {f[:-5]: hy.indicators(hy.load(os.path.join(sys.argv[1], f))) for f in os.listdir(sys.argv[1]) if f[:-5] in hy.UNIVERSE}
base = dict(pyramid=(2, 3), theme_cap=.15, tight_trail=(5, 1.5), notional_cap={"riesgo": 3, "crypto": 1}, fin_rate=.01)
ALLS = dict(hy.STRATS)
T = [("base", {}, None), ("sin Donchian", {}, "donchian"), ("sin Momentum", {}, "tsmom"), ("sin RSI(2)", {}, "meanrev"),
     ("sin pirámide", dict(pyramid=None), None), ("fuerza relativa", dict(rs_filter=True), None),
     ("volatilidad objetivo 30%", dict(vol_target=(.30, .5, 1.5)), None), ("sin acercar stop", dict(tight_trail=None), None)]
for i, (nm, o, drop) in enumerate(T):
    if i % 4 != int(sys.argv[2]):
        continue
    hy.STRATS.clear()
    hy.STRATS.update({k: v for k, v in ALLS.items() if k != drop})
    c, _ = hy.run(data, risk=.03, max_heat=.35, opts={**base, **o})
    r = c.pct_change().dropna()
    f = lambda a, b: r[a:b].mean() / r[a:b].std() * 252 ** .5
    dd = (1 - c / c.cummax()).max()
    print(f"{nm:26s} Sharpe 2006-14 {f('2006', '2014'):.2f} | 2015-22 {f('2015', '2022'):.2f} | 2023+ {f('2023', '2026'):.2f} | caída {dd:.0%}", flush=True)
