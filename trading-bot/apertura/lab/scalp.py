"""Scalping masivo: 8 señales (a favor y en contra) x 6 velas x 4 salidas x 3 horarios en cada mercado.
Reglas escritas antes de ver resultados: se elige con 2015-2022 (ganancia neta por trade > 0, t > 3 y al menos 6 de 8 años
positivos, mínimo 200 trades) y 2023-2026 solo confirma. Uso: python scalp.py DATOS SALIDA MERCADO..."""
import sys

import numpy as np
import pandas as pd
from engine import MARKETS, load_1m
from numba import njit

VELAS = [1, 2, 5, 10, 15, 30]
SALIDAS = [(1.0, 1.0), (1.0, 2.0), (2.0, 1.0), (1.5, 3.0)]        # stop en ATR, objetivo en veces el stop
HORAS = {"todo": (0, 1440), "Londres": (180, 570), "Nueva York": (570, 955)}
NOMBRES = ["rompe 20 velas", "RSI(2) extremo", "Bollinger 2.5", "cruce EMA 9/21", "vela gigante", "barrida de stops", "3 velas seguidas", "lejos del promedio del día"]


def senales(b, dia):
    """Dirección 'a favor' de cada señal al cierre de cada vela; en contra es la misma con signo contrario."""
    o, h, l, c = (b[k] for k in "ohlc")
    p = c.shift()
    atr = pd.concat([h - l, (h - p).abs(), (l - p).abs()], axis=1).max(axis=1).rolling(20).mean()
    hh, ll = h.rolling(20).max().shift(), l.rolling(20).min().shift()
    d = c.diff()
    rsi = 100 - 100 / (1 + d.clip(lower=0).ewm(alpha=.5).mean() / (-d.clip(upper=0)).ewm(alpha=.5).mean().replace(0, 1e-12))
    z = (c - c.rolling(20).mean()) / c.rolling(20).std()
    e = np.sign(c.ewm(span=9).mean() - c.ewm(span=21).mean())
    s3 = np.sign(c - o)
    m = ((h + l + c) / 3).groupby(dia).expanding().mean().droplevel(0)
    q = (c - m) / atr
    f = lambda a, b_: np.where(a, 1, np.where(b_, -1, 0)).astype(np.int8)
    S = [f(c > hh, c < ll), f(rsi > 95, rsi < 5), f(z > 2.5, z < -2.5), f((e > 0) & (e.shift() < 0), (e < 0) & (e.shift() > 0)),
         f(c - o > 2 * atr.shift(), o - c > 2 * atr.shift()), f((h > hh) & (c < hh), (l < ll) & (c > ll)),
         f((s3 + s3.shift() + s3.shift(2) == 3), (s3 + s3.shift() + s3.shift(2) == -3)), f((q > 4) & (q.shift() <= 4), (q < -4) & (q.shift() >= -4))]
    return S, atr.to_numpy()


@njit(cache=True)
def sim(sig, d0, atr, at, O, H, L, C, tod, day, k, tp, hold, a, b, yr, bps, out):
    """Una posición a la vez, sobre velas de 1 minuto y precio medio. Si stop y objetivo caen en el mismo minuto, cuenta el stop.
    out por año: [n, suma bruta, suma neta, suma de cuadrados neta] en puntos base."""
    out[:] = 0
    libre = 0
    n = len(O)
    for i in range(len(sig)):
        s = sig[i] * d0
        j = at[i]                                  # primer minuto después del cierre de la vela
        if s == 0 or j < libre or j >= n - 1 or not atr[i] > 0 or tod[j] < a or tod[j] >= b:
            continue
        e = O[j]
        sd = k * atr[i]
        st, tg, r, slip = e - s * sd, e + s * sd * tp, 0.0, 0.0
        x = j
        while True:
            if day[x] != day[j]:                   # nunca pasa la noche
                r = s * (C[x - 1] - e)
                break
            if s * (O[x] - st) <= 0 and x > j:
                r, slip = s * (O[x] - e), .5
                break
            if (L[x] <= st) if s > 0 else (H[x] >= st):
                r, slip = -sd, .5
                break
            if (H[x] >= tg) if s > 0 else (L[x] <= tg):
                r = sd * tp
                break
            if x - j >= hold or x == n - 1:
                r = s * (C[x] - e)
                break
            x += 1
        libre = x + 1
        g = r / e * 1e4
        v = g - bps * (1 + slip)
        y = yr[j]
        out[y, 0] += 1
        out[y, 1] += g
        out[y, 2] += v
        out[y, 3] += v * v


if __name__ == "__main__":
    datos, dst = sys.argv[1:3]
    for mk in sys.argv[3:]:
        sym, bps, _ = MARKETS[mk]
        df = load_1m(datos, sym)
        df = df[(df.index >= "2015") & (df.index.weekday < 5)]
        ix = df.index
        O, H, L, C = (df[k].to_numpy(float) for k in "ohlc")
        tod = (ix.hour * 60 + ix.minute).to_numpy()
        fecha = ix.tz_localize(None).normalize()
        day, yr, filas, out = fecha.asi8, (ix.year - 2015).to_numpy(), [], np.zeros((12, 4))
        for v in VELAS:
            loc = ix.tz_localize(None).floor(f"{v}min")
            g = pd.DataFrame({"o": O, "h": H, "l": L, "c": C}).groupby(loc.asi8)
            b = g.agg({"o": "first", "h": "max", "l": "min", "c": "last"})
            at = np.cumsum(g.size().to_numpy())
            S, atr = senales(b, pd.Series(b.index).to_numpy() // (86400 * 10 ** (9 if b.index[0] > 1e17 else 6 if b.index[0] > 1e14 else 3 if b.index[0] > 1e11 else 0)))
            for q, s in enumerate(S):
                for sg in (1, -1):
                    for k, tp in SALIDAS:
                        for hn, (a, z) in HORAS.items():
                            sim(s, sg, atr, at, O, H, L, C, tod, day, k, tp, 20 * v, a, z, yr, bps * 1.25, out)
                            D, T = out[:8].sum(0), out[8:].sum(0)
                            if D[0] < 200 or T[0] < 50:
                                continue
                            f = lambda w: (w[0], w[1] / w[0], w[2] / w[0], w[2] / w[0] / max(1e-9, (w[3] / w[0] - (w[2] / w[0]) ** 2)) ** .5 * w[0] ** .5)
                            filas.append([mk, v, NOMBRES[q], "a favor" if sg > 0 else "en contra", k, tp, hn, bps * 1.25, *f(D), *f(T), int((out[:8, 2] > 0).sum())])
        R = pd.DataFrame(filas, columns="mercado vela senal lado stop objetivo horario costo n bruto neto t n2 bruto2 neto2 t2 anios".split())
        R.to_pickle(f"{dst}/{mk}.pkl")
        print(mk, len(R), "brutas+", f"{(R.bruto > 0).mean():.0%}", "netas+", f"{(R.neto > 0).mean():.0%}", flush=True)
