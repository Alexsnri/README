"""¿Un mercado avisa a otro un minuto antes? ¿Hay horas que siempre suben o bajan? Uso: python adelanto.py DATOS
Se elige con 2015-2022 (t > 3 después de costos); 2023-2026 solo confirma."""
import sys

import numpy as np
import pandas as pd
from engine import MARKETS, load_1m

C, O = {}, {}
for m, (s, b, _) in MARKETS.items():
    d = load_1m(sys.argv[1], s)
    d = d[(d.index >= "2015") & (d.index.weekday < 5)]
    C[m], O[m] = d["c"], d["o"]
C = pd.DataFrame(C)
t = lambda x: x.mean() / x.std() * len(x) ** .5 if len(x) > 30 else np.nan
r = np.log(C / C.shift()).where((C.index.to_series().diff() == pd.Timedelta(minutes=1)), np.nan)
sd = r.rolling(240, min_periods=120).std().shift()
z = r / sd
dev = np.asarray(C.index < "2023")
filas = []
for y in C:
    fut = {k: (np.log(C[y].shift(-k) / C[y]) * 1e4).where(C.index.to_series().shift(-k) - C.index.to_series() == pd.Timedelta(minutes=k)) for k in (1, 3, 10)}
    for x in C:
        if x == y:
            continue
        sg = np.sign(r[x][dev].corr(r[y][dev]))
        for u in (3, 5, 8):
            q = (z[x].abs() > u) & (z[y].abs() < 1)
            for k, f in fut.items():
                g = (f * np.sign(z[x]) * sg)[q].dropna()
                a, b = g[g.index < "2023"], g[g.index >= "2023"]
                if len(a) > 100 and len(b) > 30:
                    c = MARKETS[y][1] * 1.25
                    filas.append((f"{x}->{y}", u, k, len(a), a.mean(), c, t(a), t(a - c), b.mean(), b.mean() - c))
R = pd.DataFrame(filas, columns="par umbral min n bruto costo t_bruto t_neto bruto23 neto23".split())
print("ADELANTO:", len(R), "pruebas | t bruto > 3:", (R.t_bruto > 3).sum(), "| t neto > 3:", (R.t_neto > 3).sum())
print(R.nlargest(8, "t_bruto").round(2).to_string(index=False))
print("mejores netas:\n", R.assign(neto=R.bruto - R.costo).nlargest(5, "t_neto").round(2).to_string(index=False))
filas = []
for m in C:
    c = C[m].dropna()
    h = c.groupby(c.index.floor("30min")).last()
    g = (np.log(h / h.shift()) * 1e4)[h.index.to_series().diff() == pd.Timedelta(minutes=30)]
    for tod, x in g.groupby(g.index.hour * 60 + g.index.minute):
        a, b = x[x.index < "2023"], x[x.index >= "2023"]
        if len(a) > 500 and len(b) > 200:
            s = np.sign(a.mean())
            k = MARKETS[m][1] * 1.25
            filas.append((m, f"{tod // 60:02d}:{tod % 60:02d}", s, a.mean() * s, k, t(a * s), t(a * s - k), b.mean() * s, b.mean() * s - k))
H = pd.DataFrame(filas, columns="mercado hora lado bruto costo t_bruto t_neto bruto23 neto23".split())
print("\nHORAS:", len(H), "pruebas | t bruto > 3:", (H.t_bruto > 3).sum(), "| t neto > 3:", (H.t_neto > 3).sum())
print(H.nlargest(8, "t_neto").round(2).to_string(index=False))
