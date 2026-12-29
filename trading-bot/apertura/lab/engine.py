"""Simulador de 1 minuto para la ruptura de apertura (ORB) y Noise Area. R = ganancia / riesgo, neto de costos."""
import glob
import os

import numpy as np
import pandas as pd
from numba import njit

T0, NMIN = 8 * 60, 480            # cada fila es un día, columnas 08:00-15:59 NY
FLAT = 15 * 60 + 55 - T0          # todo cerrado al abrir 15:55
LAST = 12 * 60 - T0               # última entrada
# (símbolo, spread en puntos base, grupo). "pub" = publicado por Capital.com (nov 2026); el resto son estimaciones
MARKETS = {
    "US100": ("NSXUSD", 0.64, "indices"), "US500": ("SPXUSD", 0.78, "indices"),      # pub
    "DE40": ("GRXEUR", 0.9, "indices"), "UK100": ("UKXGBP", 1.3, "indices"),
    "FR40": ("FRXEUR", 1.6, "indices"), "J225": ("JPXJPY", 2.0, "indices"),
    "GOLD": ("XAUUSD", 1.21, "metales"), "SILVER": ("XAGUSD", 7.0, "metales"),       # oro pub
    "OIL": ("WTIUSD", 4.5, "petroleo"), "BTCUSD": ("BTC", 6.23, "cripto"),           # btc pub
    "EURUSD": ("EURUSD", 0.62, "divisas"), "GBPUSD": ("GBPUSD", 0.96, "divisas"),    # pub
    "USDJPY": ("USDJPY", 0.8, "divisas"), "AUDUSD": ("AUDUSD", 1.0, "divisas"),
    "USDCAD": ("USDCAD", 1.2, "divisas"),
}


def load_1m(data, sym):
    if sym == "BTC":
        files = sorted(glob.glob(os.path.join(data, "bin", "BTCUSDT", "*.parquet")))
    else:
        files = sorted(glob.glob(os.path.join(data, sym, "*.parquet")))
    df = pd.concat([pd.read_parquet(f)[["o", "h", "l", "c"]] for f in files])
    if sym == "BTC":
        df.index = df.index.tz_convert("America/New_York")
    else:                          # la etiqueta real es hora de NY con horario de verano (verificado en el scalper)
        lab = (df.index.tz_convert("UTC") - pd.Timedelta(hours=5)).tz_localize(None)
        ix = lab.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT")
        df = df[~ix.isna()]
        df.index = ix[~ix.isna()]
    df = df[~df.index.duplicated()].sort_index()
    return df[(df["h"] >= df["l"]) & (df["l"] > 0)]


def day_matrix(df):
    """Devuelve días, matriz (día, minuto, ohlc) con huecos rellenos, y máscara de minutos reales."""
    m = df.index.hour * 60 + df.index.minute - T0
    ok = (m >= 0) & (m < NMIN) & (df.index.weekday < 5)
    d, m = df[ok], np.asarray(m[ok])
    days, di = np.unique(d.index.tz_localize(None).normalize().values, return_inverse=True)
    X = np.full((len(days), NMIN, 4), np.nan)
    X[di, m] = d[["o", "h", "l", "c"]].to_numpy(float)
    real = ~np.isnan(X[:, :, 3])
    c = pd.DataFrame(X[:, :, 3]).ffill(axis=1).to_numpy()
    for k in range(4):
        X[:, :, k] = np.where(real, X[:, :, k], c)
    good = (real[:, 60:480].mean(1) > 0.8) & (real[:, 60:120].mean(1) > 0.8) & ~np.isnan(X[:, 60, 3])
    return pd.DatetimeIndex(days[good]), X[good], real[good]


def trends(df, days):
    """Signo EMA20-EMA50 con barras ya cerradas a las 09:30 NY de cada día: columnas 0, 1h, 4h, diaria."""
    t = days.tz_localize("America/New_York") + pd.Timedelta(hours=9, minutes=30)
    out = np.zeros((len(days), 4), dtype=np.int8)
    for k, rule in ((1, "1h"), (2, "4h"), (3, "1D")):
        s = df["c"].resample(rule, label="right", closed="left").last().dropna()
        g = np.sign(s.ewm(span=20).mean() - s.ewm(span=50).mean()).to_numpy()
        i = s.index.searchsorted(t, side="right") - 1
        out[:, k] = np.where(i >= 60, g[np.clip(i, 0, None)], 0)
    return out


@njit(cache=True)
def _exit(X, r, j0, d, entry, sd, sp, exit_k, be, same_bar):
    """Recorre minutos desde j0. exit_k: 0 = 3R fijo, 1 = cierre, 2 = 3R y luego stop móvil a 1R."""
    stop, best, locked = entry - d * sd, entry, False
    tp = entry + d * 3 * sd
    for j in range(j0, FLAT):
        o, h, l, c = X[r, j]
        h2 = sp / 2
        xo, xc = o - d * h2, c - d * h2
        adv, fav = (l - h2, h - h2) if d > 0 else (h + h2, l + h2)
        if (j > j0 or not same_bar) and d * (xo - stop) <= 0:
            return (d * (xo - entry) - sp / 2) / sd, j
        if d * (adv - stop) <= 0:
            return (d * (stop - entry) - sp / 2) / sd, j
        if exit_k == 0 and d * (fav - tp) >= 0:
            return 3.0, j
        if d * (fav - best) > 0:
            best = fav
        if be and d * (best - entry) >= sd and d * (entry - stop) > 0:
            stop = entry
        if exit_k == 2 and d * (best - tp) >= 0:
            locked = True
        if locked and d * (best - d * sd - stop) > 0:
            stop = best - d * sd
    return d * (X[r, FLAT, 0] - d * sp / 2 - entry) / sd, FLAT


@njit(cache=True)
def orb(X, tr, spb, w0, w1, touch, mid, exit_k, be, reent, out):
    """out: (día*2, 4) = R, dirección, minuto entrada, minuto salida."""
    out[:] = np.nan
    for r in range(X.shape[0]):
        hi, lo = X[r, w0:w1, 1].max(), X[r, w0:w1, 2].min()
        if not hi > lo:
            continue
        last_dir, j, n = 0, w1, 0
        while j < LAST and n < 2:
            d, e, j0 = 0, 0.0, 0
            sp = spb * X[r, j, 0]
            if touch:
                up, dn = X[r, j, 1] >= hi, X[r, j, 2] <= lo
                if up and dn:
                    d = 1 if X[r, j, 3] < X[r, j, 0] else -1   # ambos lados en un minuto: toma el peor
                elif up:
                    d = 1
                elif dn:
                    d = -1
                if d:
                    lvl = hi if d > 0 else lo
                    e = max(lvl, X[r, j, 0]) if d > 0 else min(lvl, X[r, j, 0])
                    e += d * sp           # medio spread + medio de deslizamiento
                    j0 = j
            elif (j + 1) % 5 == 0:
                c = X[r, j, 3]
                d = 1 if c > hi else (-1 if c < lo else 0)
                if d:
                    j0 = j + 1
                    e = X[r, j0, 0] + d * sp / 2
            if d and tr[r] != 0 and d != tr[r]:
                d = 0
            if d and d == last_dir:
                d = 0
            if d:
                far = (hi + lo) / 2 if mid else (lo if d > 0 else hi)
                sd = max(d * (e - far), 4 * sp)
                R, jx = _exit(X, r, j0, d, e, sd, sp, exit_k, be, touch)
                k = r * 2 + n
                out[k, 0], out[k, 1], out[k, 2], out[k, 3] = R, d, j0, jx
                n += 1
                if not reent or R >= 0:
                    break
                last_dir, j = d, jx
            j += 1


def noise_prep(X, days):
    """Bandas de Noise Area: ruido promedio de 14 días por minuto, anclado a las 09:30."""
    op, C = X[:, 90, 0], X[:, :, 3]
    mv = np.abs(C / op[:, None] - 1)
    sig = pd.DataFrame(mv).rolling(14, min_periods=14).mean().shift(1).to_numpy()
    pc = np.r_[np.nan, C[:-1, 479]]
    pc = np.where(np.isnan(pc), op, pc)
    tp = X[:, 90:, 1:].mean(2)
    tw = np.full(C.shape, np.nan)
    tw[:, 90:] = np.cumsum(tp, 1) / np.arange(1, tp.shape[1] + 1)
    h5 = X[:, :, 1].reshape(len(X), 96, 5).max(2)
    l5 = X[:, :, 2].reshape(len(X), 96, 5).min(2)
    c5 = C[:, 4::5]
    p = np.c_[c5[:, :1], c5[:, :-1]]
    trr = np.maximum(h5, p) - np.minimum(l5, p)
    atr = pd.DataFrame(trr).T.rolling(14).mean().T.to_numpy()
    return np.maximum(op, pc), np.minimum(op, pc), sig, tw, atr


@njit(cache=True)
def noise(X, tr, spb, m, k_atr, up0, dn0, sig, tw, atr, out, off=0):
    out[:] = np.nan
    for r in range(X.shape[0]):
        pos, e, sd, stop, j0, n = 0, 0.0, 1.0, 0.0, 0, 0
        for j in range(120, FLAT + 1):
            sp = spb * X[r, j, 0]
            if pos:
                o, h, l, c = X[r, j]
                xo = o - pos * sp / 2
                adv = (l - sp / 2) if pos > 0 else (h + sp / 2)
                px = np.nan
                if pos * (xo - stop) <= 0:
                    px = xo - pos * sp / 2
                elif j == FLAT:
                    px = xo
                elif pos * (adv - stop) <= 0:
                    px = stop - pos * sp / 2
                if px == px:
                    out[r * 12 + n] = np.array([pos * (px - e) / sd, pos, j0, j])
                    n += 1
                    pos = 0
            if (j - off) % 30 or j >= FLAT or n >= 12:
                continue
            i = j - 1                      # último cierre conocido al abrir el minuto j
            if not sig[r, i] == sig[r, i]:
                continue
            c = X[r, i, 3]
            ub, lb = up0[r] * (1 + m * sig[r, i]), dn0[r] * (1 - m * sig[r, i])
            if pos and pos * (c - (max(ub, tw[r, i]) if pos > 0 else min(lb, tw[r, i]))) < 0:
                out[r * 12 + n] = np.array([pos * (X[r, j, 0] - pos * sp / 2 - e) / sd, pos, j0, j])
                n += 1
                pos = 0
            if not pos and n < 12 and j <= 450:
                d = 1 if c > ub else (-1 if c < lb else 0)
                if d and tr[r] != 0 and d != tr[r]:
                    d = 0
                if d:
                    pos, j0 = d, j
                    e = X[r, j, 0] + d * sp / 2
                    sd = max(k_atr * atr[r, i // 5], 4 * sp)
                    stop = e - d * sd
