"""La misma regla de US100 en la apertura local de cada mercado, más variantes de salida. Uso: python opens.py DATOS SALIDA MERCADO:HORA:ZONA..."""
import sys

import numpy as np
import pandas as pd
import engine
from engine import MARKETS, day_matrix, load_1m, orb

dst = sys.argv[2]
for a in sys.argv[3:]:
    m, hm, tz = a.split(":", 1)[0], a.split("@")[0].split(":", 1)[1], a.split("@")[1]
    h, mi = map(int, hm.split(":"))
    df = load_1m(sys.argv[1], MARKETS[m][0])
    df.index = df.index.tz_convert(tz)
    engine.T0 = h * 60 + mi - 90                    # la columna 90 es la apertura local; el rango es la media hora previa
    if engine.T0 < 0:
        sys.exit("apertura demasiado temprano")
    days, X, _ = day_matrix(df)
    tr = np.zeros(len(days), np.int8)
    for name, ex, be in (("cierre", 1, 1), ("3R", 0, 0)):
        r = []
        for mult in (1.25, 2.0):
            out = np.empty((len(X) * 2, 4))
            orb(X, tr, MARKETS[m][1] * mult * 1e-4, 60, 90, 0, 0, ex, be, 0, out)
            ok = ~np.isnan(out[:, 0])
            r.append(pd.Series(out[ok, 0], days[np.nonzero(ok)[0] // 2]))
        d = r[0][r[0].index < "2023"]
        t = d.mean() / d.std() * len(d) ** .5 if len(d) > 30 else np.nan
        d2 = r[1][r[1].index < "2023"]
        print(f"{m:7s} {hm} {tz.split('/')[1]:9s} {name:6s} 2015-22 n={len(d)} E={d.mean():+.3f} t={t:+.2f} E2x={d2.mean():+.3f} años+ {(d.groupby(d.index.year).mean() > 0).sum()}/{d.index.year.nunique()}", flush=True)
        r[0].to_pickle(f"{dst}/{m}_{hm.replace(':', '')}_{tz.split('/')[1]}_{name}.pkl")
