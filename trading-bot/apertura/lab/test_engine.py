"""Casos a mano y control con ruido puro. Uso: python test_engine.py"""
import numpy as np
from engine import FLAT, orb, noise, noise_prep
import pandas as pd

Z = np.zeros(1, np.int8)


def day(path):
    """path: {minuto: precio}; línea recta entre puntos, vela de 1 punto por debajo/arriba fija en la ventana."""
    p = np.interp(np.arange(481), list(path), list(path.values()))
    X = np.zeros((1, 480, 4))
    X[0, :, 0], X[0, :, 3] = p[:-1], p[1:]
    X[0, :, 1], X[0, :, 2] = np.maximum(p[:-1], p[1:]), np.minimum(p[:-1], p[1:])
    X[0, 60:90, 1], X[0, 60:90, 2] = 101, 99
    return X


def run(X, tr=Z, sp=0.0, touch=1, mid=0, ex=0, be=0, re=0):
    out = np.empty((len(X) * 2, 4))
    orb(X, tr, sp, 60, 90, touch, mid, ex, be, re, out)
    return out


flat = {0: 100, 89: 100}
up = day({**flat, 150: 110, 480: 110})
assert np.isclose(run(up)[0, 0], 3) and run(up)[0, 1] == 1                       # toca 101, stop 99, objetivo 107
assert np.isclose(run(up, ex=1)[0, 0], 4.5)                                      # cierre 110: (110-101)/2
assert np.isclose(run(up, mid=1, ex=1)[0, 0], 9)                                 # riesgo 1
back = day({**flat, 150: 110, 300: 95, 480: 95})
assert np.isclose(run(back, ex=2)[0, 0], 3.5)                                    # máximo 110, stop móvil en 108
assert np.isclose(run(back, ex=1)[0, 0], -1)
be = day({**flat, 150: 104, 300: 95, 480: 95})
assert np.isclose(run(be, be=1)[0, 0], 0) and np.isclose(run(be)[0, 0], -1)
r = run(be, re=1, ex=1)
assert r[1, 1] == -1 and np.isclose(r[1, 0], (98.96 - 95) / 2.04)             # vende un minuto después, en 98.96
assert np.isnan(run(up, tr=np.array([-1], np.int8))[0, 0])                       # tendencia en contra: no entra
assert run(up, sp=1e-3)[0, 0] <= 3 and run(up, sp=1e-3, ex=1)[0, 0] < 4.5
late = day({**flat, 245: 100, 300: 110, 480: 110})
assert np.isnan(run(late)[0, 0])                                                 # ruptura después de las 12:00

# control: caminata al azar sin costos ~0R; con costos, pierde
g = np.random.default_rng(1)
n = 6000
s = g.normal(0, 1e-4, (n, 480, 10)).cumsum(2)
base = np.cumsum(s[:, :, -1], 1)
o = np.c_[np.zeros(n), base[:, :-1]]
P = np.exp(o[:, :, None] + np.concatenate([np.zeros((n, 480, 1)), s], 2)) * 100
R = np.stack([P[:, :, 0], P.max(2), P.min(2), P[:, :, -1]], 2)
tr = np.zeros(n, np.int8)
days = pd.date_range("2000", periods=n)
for ex in range(3):
    for t in (0, 1):
        a, b = (np.nanmean(run(R, tr, sp=k, touch=t, ex=ex)[:, 0]) for k in (0.0, 1e-4))
        print("azar orb", ex, t, round(a, 3), round(b, 3))
        assert abs(a) < .06 and b < a - .02
q = noise_prep(R, days)
v = []
for k in (0.0, 1e-4):
    out = np.empty((n * 12, 4))
    noise(R, tr, k, 1.0, 2.0, *q, out)
    v.append(np.nanmean(out[:, 0]))
print("azar noise", np.round(v, 3))
assert abs(v[0]) < .06 and v[1] < v[0]
print("OK")
