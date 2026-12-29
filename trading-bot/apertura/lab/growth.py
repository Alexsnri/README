"""¿Cuánto se puede crecer en un año y a qué costo? Remuestrea bloques de 20 días de 2015-2026. Uso: python growth.py SERIES.pkl"""
import sys

import numpy as np
import pandas as pd

D = pd.read_pickle(sys.argv[1])
O, H = D["orb"].to_numpy(), D["hydra"].to_numpy()
n = len(D)
g = np.random.default_rng(0)
N = 20000
IDX = (g.integers(0, n - 20, (N, 13))[:, :, None] + np.arange(20)).reshape(N, -1)[:, :252]


def year(f, h, cut):
    """f = riesgo por trade de la ruptura; h = tamaño de Hydra (1 = actual); cut = fracción de la ventaja que se pierde."""
    x = f * (O - cut * O.mean()) + h * (H - cut * H.mean())
    eq = np.cumprod(np.maximum(1 + x[IDX], 0), 1)
    pk = np.maximum(np.maximum.accumulate(eq, 1), 1)
    dd = (1 - eq / pk).max(1)
    fin = eq[:, -1] - 1
    return dict(med=np.median(fin), p10=np.quantile(fin, .1), p90=np.quantile(fin, .9), x10=(fin >= 10).mean(), perder=(fin < 0).mean(),
                ddmed=np.median(dd), dd25=(dd > .25).mean(), dd50=(dd > .5).mean(), dd80=(dd > .8).mean())


rows = []
for cut in (0, .5):
    for h in (0, .25, .5, .75, 1, 1.5, 2, 3):
        for f in (0, .005, .01, .02, .03, .04, .05, .07, .1, .15):
            if h or f:
                rows.append(dict(cut=cut, hydra=h, ruptura=f, **year(f, h, cut)))
R = pd.DataFrame(rows)
pd.set_option("display.width", 200)
show = lambda t, d: print("\n" + t + "\n" + d.assign(**{c: (d[c] * 100).round(1) for c in d.columns[2:]}).to_string(index=False))
for cut in (0, .5):
    q = R[R.cut == cut].drop(columns="cut")
    t = f"ventaja {'completa' if not cut else 'a la mitad'}"
    show(t + ": casos clave", q[q.set_index(["hydra", "ruptura"]).index.isin([(0, .005), (0, .01), (0, .05), (1, 0), (1, .005), (1, .01), (1, .02), (.5, .01), (.5, .02), (.25, .005), (.25, .01), (2, .05)])])
    show(t + ": mayor mediana", q.nlargest(3, "med"))
    show(t + ": mayor probabilidad de +1000%", q.nlargest(3, "x10"))
    for lim, c in ((.10, "dd25"), (.10, "dd50"), (.33, "dd50")):
        show(f"{t}: mayor mediana con P({c}) <= {lim:.0%}", q[q[c] <= lim].nlargest(2, "med"))
w = pd.Series(H).add(1).rolling(45).apply(np.prod, raw=True).dropna() - 1
print("\nHydra, ventanas de 45 días hábiles: >= +46%:", f"{(w >= .46).mean():.1%}", "mediana", f"{w.median():+.1%}", "pierden", f"{(w < 0).mean():.0%}", "peor", f"{w.min():.0%}")
for k, x in (("ruptura", O), ("Hydra", H), ("juntos (Hydra + 1.5%)", H + .015 * O)):
    s = x.mean() / x.std() * 252 ** .5
    print(f"{k}: Sharpe {s:.2f}, techo teórico (Kelly completo) {np.exp(s * s / 2) - 1:+.0%}/año;")
print("Sharpe necesario para +1000% mediano:", round((2 * np.log(11)) ** .5, 2))
for h, f in ((1, 0), (1, .01), (1, .02), (.5, .01), (.5, .02)):
    x = pd.Series(h * H + f * O, D.index)
    e = (1 + x).cumprod()
    print(f"historia real hydra={h} ruptura={f:.1%}: anual {e.iloc[-1] ** (252 / n) - 1:+.0%} caída {(1 - e / e.cummax()).max():.0%} mejor año {max((1 + v).prod() - 1 for _, v in x.groupby(x.index.year)):+.0%} peor {min((1 + v).prod() - 1 for _, v in x.groupby(x.index.year)):+.0%}")
