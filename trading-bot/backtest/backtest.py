"""
Backtest del sistema "Hydra" (misma lógica que el EA de MT5 y el script de TradingView).

Datos: velas diarias (Yahoo Finance JSON). Señales al cierre, ejecución en la apertura siguiente.
Incluye costo por operación (spread + comisión aproximados) para no inflar resultados.

Uso: python backtest.py <carpeta_datos> [riesgo_por_trade_pct]
"""
import json, sys, os, math
import numpy as np
import pandas as pd

# Símbolo de datos -> (nombre Exness, clase, costo ida+vuelta en fracción del precio)
UNIVERSE = {
    "EURUSDX": ("EURUSD", "fx", 0.00012), "GBPUSDX": ("GBPUSD", "fx", 0.00015),
    "USDJPYX": ("USDJPY", "fx", 0.00012), "AUDUSDX": ("AUDUSD", "fx", 0.00015),
    "USDCADX": ("USDCAD", "fx", 0.00015), "GCF": ("XAUUSD", "metal", 0.00025),
    "SIF": ("XAGUSD", "metal", 0.0006), "CLF": ("USOIL", "energy", 0.0006),
    "GSPC": ("US500", "index", 0.0002), "NDX": ("USTEC", "index", 0.0002),
    "DJI": ("US30", "index", 0.0002), "GDAXI": ("DE30", "index", 0.0003),
    "BTC-USD": ("BTCUSD", "crypto", 0.0015),
}

def load(path):
    d = json.load(open(path))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    df = pd.DataFrame({"o": q["open"], "h": q["high"], "l": q["low"], "c": q["close"]},
                      index=pd.to_datetime(d["timestamp"], unit="s").normalize())
    df = df.dropna()
    df = df[(df.h >= df.l) & (df.c > 0)]
    return df[~df.index.duplicated(keep="last")]

def atr(df, n=20):
    pc = df.c.shift()
    tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()

def rsi(c, n=2):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))

def indicators(df):
    df = df.copy()
    df["atr"] = atr(df)
    df["dc_hi"] = df.h.rolling(55).max().shift()   # canal Donchian de entrada (excluye la vela actual)
    df["dc_lo"] = df.l.rolling(55).min().shift()
    df["ex_hi"] = df.h.rolling(20).max().shift()   # canal de salida
    df["ex_lo"] = df.l.rolling(20).min().shift()
    df["sma200"] = df.c.rolling(200).mean()
    df["sma5"] = df.c.rolling(5).mean()
    for n in (3, 10):
        df[f"sma{n}"] = df.c.rolling(n).mean()
    df["ema50"] = df.c.ewm(span=50, adjust=False).mean()
    df["ema200"] = df.c.ewm(span=200, adjust=False).mean()
    df["rsi2"] = rsi(df.c, 2)
    df["mom"] = sum(np.sign(df.c / df.c.shift(n) - 1) for n in (21, 63, 126, 252)) / 4
    return df

# ---------------- Estrategias: devuelven (dirección, stop) o None ----------------
def s_donchian(r, cls):
    # Breakout de 55 días (Tortugas) filtrado por tendencia larga
    if r.c > r.dc_hi and r.ema50 > r.ema200: return 1, r.c - 2.5 * r.atr
    if r.c < r.dc_lo and r.ema50 < r.ema200 and cls != "index": return -1, r.c + 2.5 * r.atr
    return None

def s_tsmom(r, cls):
    # Momentum de series de tiempo (Moskowitz-Ooi-Pedersen): consenso de 4 horizontes
    if r.mom >= 0.75 and r.c > r.ema50: return 1, r.c - 3 * r.atr
    if r.mom <= -0.75 and r.c < r.ema50 and cls != "index": return -1, r.c + 3 * r.atr
    return None

def s_meanrev(r, cls):
    # RSI(2) de Connors: comprar retrocesos en tendencia alcista (índices y oro)
    if cls in ("index", "metal") and r.c > r.sma200 and r.rsi2 < 10: return 1, r.c - 2.5 * r.atr
    return None

STRATS = {"donchian": s_donchian, "tsmom": s_tsmom, "meanrev": s_meanrev}

class Learner:
    """Aprendizaje adaptativo: cada brazo (estrategia x símbolo) recibe un multiplicador de riesgo
    según la expectativa de sus últimos N trades en múltiplos de R. Nunca llega a cero (sigue
    explorando con poco riesgo) y nunca pasa de 1.5x (para no apostar de más a una racha)."""
    def __init__(self, window=30, min_trades=8, lo=0.25, hi=1.5):
        self.hist, self.window, self.min_trades, self.lo, self.hi = {}, window, min_trades, lo, hi
    def mult(self, arm):
        h = self.hist.get(arm, [])[-self.window:]
        if len(h) < self.min_trades: return 1.0
        e = np.mean(h)
        return float(np.clip(1 + e, self.lo, self.hi))
    def update(self, arm, r_mult):
        self.hist.setdefault(arm, []).append(r_mult)

def run(data, risk=0.01, start_eq=5000.0, learn=True, max_heat=0.06, dd_brake=0.20, lev=10, opts=None):
    """opts (todas apagadas por defecto):
      heat_current  el riesgo abierto cuenta lo que se perdería HOY si salta el stop (una posición con
                    el stop ya en ganancia libera su riesgo y deja entrar señales nuevas)
      breakeven_R   al ir X R a favor, el stop se mueve al precio de entrada (Paul Tudor Jones: defensa primero)
      partial_R     al ir X R a favor, cierra la mitad y deja correr el resto
      pyramid       (cada_ATR, max_unidades): agrega unidades a las ganadoras como las Tortugas / Livermore
      rs_filter     sólo compra lo más fuerte y vende lo más débil del universo (fuerza relativa, Antonacci)
      theme_cap     tope de riesgo inicial abierto por tema: dólar arriba / dólar abajo / riesgo (índices y petróleo)
      fin_rate      costo de financiamiento nocturno (swap) como fracción anual del nocional, por día calendario
      tight_trail   (R, k): al ir R a favor, el stop móvil se pega a k ATR en vez de 2.5/3
      take_R        cierra todo al ir R a favor
      giveback      (R, f): ya habiendo ido R a favor, cierra si devuelve la fracción f de la mayor ganancia
      vol_target    (objetivo anual, mín, máx): multiplica el riesgo por objetivo / volatilidad de la cuenta (60 días)
      learn_cfg     (ventana, mínimo de trades): parámetros del aprendizaje (por defecto 30, 8)
      mr_exit       (máx_días, media): la RSI(2) sale al cerrar sobre la media de N días (3, 5 o 10) o tras máx_días
      notional_cap  {"riesgo": x, "crypto": y}: tamaño total máximo (nocional) en índices+petróleo y en cripto, en
                    veces el capital; las entradas y pirámides se recortan para caber
    Siempre mide el estrés: la mayor pérdida (fracción del capital) si los índices y el petróleo saltaran −20% en
    contra y la cripto −30% en contra de golpe, sin stops (queda en curva.attrs["stress_max"]).
    """
    o = dict(heat_current=False, breakeven_R=None, partial_R=None, pyramid=None, rs_filter=False, theme_cap=None,
             fin_rate=0.0, tight_trail=None, take_R=None, giveback=None, vol_target=None, learn_cfg=None, notional_cap=None,
             mr_exit=(10, 5))
    usd_base = {"USDJPYX", "USDCADX"}

    def theme(sym, d):
        if UNIVERSE[sym][1] in ("index", "energy"):
            return "riesgo"
        up = (d == 1) if sym in usd_base else (d == -1)
        return "usd_up" if up else "usd_down"
    prev_t = None
    stress_max = 0.0

    def group(sym):
        c = UNIVERSE[sym][1]
        return "riesgo" if c in ("index", "energy") else ("crypto" if c == "crypto" else None)

    def room(sym, mtm, price):
        """Unidades que caben bajo el tope de nocional del grupo del mercado (infinito si no hay tope)."""
        g = group(sym)
        if not o["notional_cap"] or g not in o["notional_cap"]:
            return float("inf")
        used = sum(p["size"] * p["last"] for (sy, _s), p in pos.items() if group(sy) == g)
        return max(0.0, (o["notional_cap"][g] * mtm - used) / price)
    o.update(opts or {})
    dates = sorted(set().union(*[d.index for d in data.values()]))
    rank = {}
    if o["rs_filter"]:
        sc = pd.DataFrame({s: (d.c / d.c.shift(126) - 1) / (d.c.pct_change().rolling(126).std() * math.sqrt(126)) for s, d in data.items()})
        rank = sc.rank(axis=1, pct=True).stack().to_dict()
    rows = {sym: {t: r for t, r in zip(df.index, df.itertuples(index=False))} for sym, df in data.items()}
    eq, peak = start_eq, start_eq
    pos = {}       # (sym, strat) -> dict
    learner = Learner(*o["learn_cfg"]) if o["learn_cfg"] else Learner()
    curve, trades = [], []
    for t in dates:
        # 0) financiamiento nocturno de las posiciones abiertas
        if o["fin_rate"] and prev_t is not None:
            for p in pos.values():
                fin = o["fin_rate"] / 365.0 * (t - prev_t).days * p["size"] * p["last"]
                eq -= fin; p["realized"] -= fin
        prev_t = t
        # 1) gestionar posiciones abiertas con la vela de hoy
        for key in list(pos):
            sym, st = key
            r = rows[sym].get(t)
            if r is None: continue
            p = pos[key]
            if t <= p["entry_date"]: continue
            p["bars"] += 1
            exit_px = None
            # stop intradía
            if p["dir"] == 1 and r.l <= p["stop"]: exit_px = min(r.o, p["stop"])
            if p["dir"] == -1 and r.h >= p["stop"]: exit_px = max(r.o, p["stop"])
            if exit_px is None and o["partial_R"] and not p.get("partial") and st != "meanrev":
                if p["dir"] * (r.h if p["dir"] == 1 else r.l) >= p["dir"] * (p["entry"] + p["dir"] * o["partial_R"] * p["dist0"]):
                    px = p["entry"] + p["dir"] * o["partial_R"] * p["dist0"]
                    half = p["size"] / 2
                    gain = p["dir"] * (px - p["entry"]) * half - p["cost"] * px * half
                    eq += gain; p["realized"] += gain; p["size"] -= half; p["partial"] = True
            if exit_px is None and o["take_R"] and st != "meanrev":
                tgt = p["entry"] + p["dir"] * o["take_R"] * p["dist0"]
                if (p["dir"] == 1 and r.h >= tgt) or (p["dir"] == -1 and r.l <= tgt):
                    exit_px = max(r.o, tgt) if p["dir"] == 1 else min(r.o, tgt)
            fav = p["dir"] * (r.c - p["entry"])
            p["peak_fav"] = max(p.get("peak_fav", 0.0), fav)
            if exit_px is None and o["giveback"] and st != "meanrev":
                gR, gf = o["giveback"]
                if p["peak_fav"] >= gR * p["dist0"] and fav <= (1 - gf) * p["peak_fav"]:
                    exit_px = r.c
            if exit_px is None and o["breakeven_R"] and st != "meanrev":
                if p["dir"] * (r.c - p["entry"]) >= o["breakeven_R"] * p["dist0"]:
                    p["stop"] = max(p["stop"], p["entry"]) if p["dir"] == 1 else min(p["stop"], p["entry"])
            if exit_px is None:
                # salidas al cierre
                if st == "meanrev" and (r.c > getattr(r, f"sma{o['mr_exit'][1]}") or p["bars"] >= o["mr_exit"][0]): exit_px = r.c
                elif st == "donchian" and ((p["dir"] == 1 and r.c < r.ex_lo) or (p["dir"] == -1 and r.c > r.ex_hi)): exit_px = r.c
                elif st == "tsmom" and ((p["dir"] == 1 and r.mom <= 0) or (p["dir"] == -1 and r.mom >= 0)): exit_px = r.c
                else:  # trailing stop por ATR (sólo a favor)
                    k = 2.5 if st != "tsmom" else 3.0
                    if o["tight_trail"] and fav >= o["tight_trail"][0] * p["dist0"]:
                        k = min(k, o["tight_trail"][1])
                    if st != "meanrev":
                        if p["dir"] == 1: p["stop"] = max(p["stop"], r.c - k * r.atr)
                        else: p["stop"] = min(p["stop"], r.c + k * r.atr)
            if exit_px is not None:
                cost = p["cost"] * exit_px * p["size"]
                pnl = p["dir"] * (exit_px - p["entry"]) * p["size"] - cost
                eq += pnl
                pnl += p["realized"]
                rm = pnl / p["risk_usd"]
                learner.update(key, rm)
                trades.append(dict(sym=sym, strat=st, dir=p["dir"], entry_date=p["entry_date"], exit_date=t, pnl=pnl, R=rm))
                del pos[key]
        # 2) equity a mercado
        mtm = eq
        for (sym, st), p in pos.items():
            r = rows[sym].get(t)
            if r is not None: p["last"] = r.c
            mtm += p["dir"] * (p["last"] - p["entry"]) * p["size"]
        peak = max(peak, mtm)
        dd = 1 - mtm / peak
        curve.append((t, mtm))
        stress = sum(p["size"] * p["last"] * (0.30 if UNIVERSE[sy][1] == "crypto" else 0.20)
                     for (sy, _s), p in pos.items() if UNIVERSE[sy][1] in ("index", "energy", "crypto"))
        stress_max = max(stress_max, stress / max(mtm, 1))
        if mtm <= start_eq * 0.02: break  # cuenta quemada
        # 3) nuevas señales al cierre de hoy; entrada en la apertura siguiente (aprox. al cierre + costo)
        def open_risk(p):
            if o["heat_current"]:
                return max(0.0, p["dir"] * (p["entry"] - p["stop"])) * p["size"]
            return p["risk_usd"]
        heat = sum(open_risk(p) for p in pos.values()) / max(mtm, 1)
        th_heat = {}
        for (sy, _s), p in pos.items():
            th = theme(sy, p["dir"]); th_heat[th] = th_heat.get(th, 0.0) + open_risk(p) / max(mtm, 1)
        brake = 0.5 if dd > dd_brake else 1.0   # freno de drawdown: mitad de riesgo
        if o["vol_target"] and len(curve) > 61:
            vt, lo, hi = o["vol_target"]
            eqs = np.array([v for _, v in curve[-61:]])
            vol = np.std(np.diff(eqs) / eqs[:-1]) * math.sqrt(252)
            brake *= float(np.clip(vt / vol, lo, hi)) if vol > 0 else 1.0
        # pirámide: agregar a las ganadoras de tendencia
        if o["pyramid"]:
            step, max_u = o["pyramid"]
            for (sym, st), p in pos.items():
                r = rows[sym].get(t)
                if st == "meanrev" or r is None or p["units"] >= max_u or p["entry_date"] == t: continue
                if p["dir"] * (r.c - p["last_add"]) < step * p["atr0"]: continue
                k = 2.5 if st != "tsmom" else 3.0
                add_risk = mtm * risk * (learner.mult((sym, st)) if learn else 1.0) * brake
                if heat + add_risk / mtm > max_heat: continue
                th = theme(sym, p["dir"])
                if o["theme_cap"] and th_heat.get(th, 0) + add_risk / mtm > o["theme_cap"]: continue
                add = add_risk / (k * r.atr)
                add = min(add, room(sym, mtm, r.c))
                if add <= 0: continue
                add_risk = add * k * r.atr
                p["entry"] = (p["entry"] * p["size"] + r.c * add) / (p["size"] + add)
                p["size"] += add; p["risk_usd"] += add_risk; p["units"] += 1; p["last_add"] = r.c
                ns = r.c - p["dir"] * k * r.atr
                p["stop"] = max(p["stop"], ns) if p["dir"] == 1 else min(p["stop"], ns)
                heat += add_risk / mtm
                th_heat[th] = th_heat.get(th, 0) + add_risk / mtm
        for sym in data:
            r = rows[sym].get(t)
            if r is None or any(math.isnan(v) for v in r): continue
            name, cls, cst = UNIVERSE[sym]
            for st, fn in STRATS.items():
                key = (sym, st)
                if key in pos: continue
                sig = fn(r, cls)
                if not sig: continue
                d, stop = sig
                if o["rs_filter"] and st != "meanrev":
                    q = rank.get((t, sym))
                    if q is None or (d == 1 and q < 0.5) or (d == -1 and q > 0.5): continue
                dist = abs(r.c - stop)
                if dist <= 0: continue
                m = learner.mult(key) if learn else 1.0
                risk_usd = mtm * risk * m * brake
                if heat + risk_usd / mtm > max_heat: continue
                th = theme(sym, d)
                if o["theme_cap"] and th_heat.get(th, 0) + risk_usd / mtm > o["theme_cap"]: continue
                size = risk_usd / dist
                # límite de apalancamiento nocional 10x por posición
                size = min(size, mtm * lev / r.c / max(1, len(data) / 4), room(sym, mtm, r.c))
                if size <= 0: continue
                risk_usd = size * dist
                entry = r.c
                pos[key] = dict(dir=d, entry=entry, stop=stop, size=size, risk_usd=risk_usd,
                                entry_date=t, bars=0, cost=cst, last=entry, dist0=dist, atr0=r.atr,
                                realized=0.0, units=1, last_add=entry)
                heat += risk_usd / mtm
                th_heat[th] = th_heat.get(th, 0) + risk_usd / mtm
    s = pd.Series(dict(curve))
    s.attrs["stress_max"] = stress_max
    return s, pd.DataFrame(trades)

def stats(curve, trades, start_eq=5000):
    yrs = (curve.index[-1] - curve.index[0]).days / 365.25
    cagr = (curve.iloc[-1] / start_eq) ** (1 / yrs) - 1 if curve.iloc[-1] > 0 else -1
    dd = (1 - curve / curve.cummax()).max()
    rets = curve.pct_change().dropna()
    sharpe = rets.mean() / rets.std() * math.sqrt(252) if rets.std() > 0 else 0
    out = dict(final=curve.iloc[-1], cagr=cagr, maxdd=dd, sharpe=sharpe, years=yrs, trades=len(trades))
    if len(trades):
        out.update(winrate=(trades.pnl > 0).mean(), avgR=trades.R.mean(),
                   pf=trades.pnl[trades.pnl > 0].sum() / max(1e-9, -trades.pnl[trades.pnl < 0].sum()))
    return out

def monte_carlo(R, trades_per_year, start=5000, goal=1_000_000, years=10, sims=4000, seed=7):
    """Remuestrea los trades históricos (en R) para estimar la probabilidad de llegar a la meta
    y de perder la mitad de la cuenta, según el % arriesgado por trade."""
    rng = np.random.default_rng(seed)
    n = int(trades_per_year * years)
    print(f"\nMonte Carlo ({sims} simulaciones, {years} años, ~{trades_per_year:.0f} trades/año):")
    for f in (0.005, 0.01, 0.02, 0.03, 0.05, 0.08):
        draws = rng.choice(R, size=(sims, n))
        eq = start * np.cumprod(np.maximum(1 + f * draws, 0), axis=1)
        hit = (eq >= goal).any(axis=1).mean()
        dd = 1 - eq / np.maximum.accumulate(eq, axis=1)
        half = (dd.max(axis=1) >= 0.5).mean()
        med = np.median(eq[:, -1])
        print(f"  riesgo {f*100:>4.1f}%/trade: mediana final ${med:>14,.0f} | P(llegar a $1M) {hit*100:5.1f}% | P(caída >=50%) {half*100:5.1f}%")

if __name__ == "__main__":
    folder = sys.argv[1]
    data = {}
    for f in os.listdir(folder):
        k = f[:-5]
        if k in UNIVERSE: data[k] = indicators(load(os.path.join(folder, f)))
    risks = [float(x) / 100 for x in sys.argv[2:]] or [0.005, 0.01, 0.02, 0.03]
    for rk in risks:
        for learn in (False, True):
            c, tr = run(data, risk=rk, learn=learn)
            s = stats(c, tr)
            print(f"riesgo {rk*100:.1f}% learn={learn!s:5} | final ${s['final']:>14,.0f} CAGR {s['cagr']*100:6.1f}% "
                  f"maxDD {s['maxdd']*100:5.1f}% Sharpe {s['sharpe']:.2f} trades {s['trades']} "
                  f"win {s.get('winrate',0)*100:.0f}% PF {s.get('pf',0):.2f} avgR {s.get('avgR',0):.2f}")
            if learn and rk == risks[0]:
                c.to_csv(os.path.join(os.path.dirname(__file__), "equity_curve.csv"))
                tr.to_csv(os.path.join(os.path.dirname(__file__), "trades.csv"), index=False)
                print(tr.groupby("strat").agg(n=("R", "size"), avgR=("R", "mean"), pnl=("pnl", "sum")).round(2))
                yearly = c.resample("YE").last()
                print("Rendimiento por año (%):")
                print((yearly.pct_change().fillna(yearly.iloc[0] / 5000 - 1) * 100).round(1).to_string())
                half = c.index[len(c) // 2]
                for nm, part in (("1a mitad", c[:half]), ("2a mitad", c[half:])):
                    y = (part.index[-1] - part.index[0]).days / 365.25
                    print(f"{nm}: CAGR {((part.iloc[-1]/part.iloc[0])**(1/y)-1)*100:.1f}% maxDD {(1-part/part.cummax()).max()*100:.1f}%")
                monte_carlo(tr.R.values, len(tr) / s["years"])
