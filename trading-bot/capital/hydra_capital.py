"""
Hydra para Capital.com: misma lógica que el EA de MT5 y que el backtest, pero opera por la API de
Capital.com. Está pensado para ejecutarse una vez al día (GitHub Actions, gratis): revisa cada
mercado con la última vela diaria cerrada, mueve stops, cierra y abre posiciones, aprende y guarda
su estado en la carpeta STATE_DIR.

Variables de entorno:
  CAPITAL_API_KEY, CAPITAL_IDENTIFIER, CAPITAL_API_PASSWORD   credenciales de la API (secretos)
  CAPITAL_ENV        demo (por defecto) o live
  HYDRA_MODE         conservador | normal | reto | turbo (por defecto turbo)
  HYDRA_START        capital inicial del reto (por defecto 5000). En demo ajusta el saldo la 1a vez.
  HYDRA_GOAL         meta (por defecto 1000000)
  HYDRA_DRY_RUN      1 = sólo muestra lo que haría, sin mandar órdenes
  STATE_DIR          carpeta del estado (por defecto ./state)
"""
import csv, json, math, os, sys, time
from datetime import datetime, timedelta, timezone

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
from backtest import indicators, s_donchian, s_tsmom, s_meanrev  # noqa: E402

# modo -> (% riesgo por unidad, % riesgo abierto máx., % drawdown que pausa, apalancamiento nocional, pirámide)
MODES = {"conservador": (0.5, 6, 25, 10, False), "normal": (1, 10, 35, 20, False),
         "reto": (3, 20, 60, 30, False), "turbo": (3, 35, 85, 40, True)}
# pirámide de las Tortugas: sumar una unidad a una ganadora de tendencia cada 2 ATR a favor, hasta 3 unidades
PYR_STEP, PYR_MAX = 2.0, 3
# cuando una operación de tendencia ya va 5 veces lo que arriesgó, el stop se pega a 1.5 ATR para no devolver tanto
TIGHT_R, TIGHT_K = 5.0, 1.5
# tope de riesgo inicial abierto por tema (todas las posiciones que ganan si el dólar sube cuentan como una sola apuesta)
THEME_CAP_PCT = 15
USD_BASE = {"USDJPY", "USDCAD"}
# tope de tamaño total (nocional, en veces el capital) contra saltos de precio que brincan los stops
NOTIONAL_CAP = {"riesgo": 4.0, "crypto": 1.0}


def gap_group(name):
    cls = next(c for n, _, c in MARKETS if n == name)
    return "riesgo" if cls in ("index", "energy") else ("crypto" if cls == "crypto" else None)


def theme(name, d):
    cls = next(c for n, _, c in MARKETS if n == name)
    if cls in ("index", "energy"):
        return "riesgo"
    up = (d == 1) if name in USD_BASE else (d == -1)
    return "dólar arriba" if up else "dólar abajo"
# (nombre, epic en Capital.com, clase)
MARKETS = [
    ("EURUSD", "EURUSD", "fx"), ("GBPUSD", "GBPUSD", "fx"), ("USDJPY", "USDJPY", "fx"),
    ("AUDUSD", "AUDUSD", "fx"), ("USDCAD", "USDCAD", "fx"), ("XAUUSD", "GOLD", "metal"),
    ("XAGUSD", "SILVER", "metal"), ("USOIL", "OIL_CRUDE", "energy"), ("US500", "US500", "index"),
    ("USTEC", "US100", "index"), ("US30", "US30", "index"), ("DE30", "DE40", "index"),
    ("BTCUSD", "BTCUSD", "crypto"),
]
# código -> (función de señal, multiplicador ATR del stop inicial, multiplicador ATR del trailing)
STRATS = {"D": (s_donchian, 2.5, 2.5), "T": (s_tsmom, 3.0, 3.0), "M": (s_meanrev, 2.5, 0.0)}
LEARN_WINDOW, LEARN_MIN, DD_BRAKE = 30, 8, 0.20
# lo aprendido en el backtest de 20 años (make_seed.py); los trades reales lo van reemplazando
SEED = json.load(open(os.path.join(HERE, "seed_learning.json"))) if os.path.exists(os.path.join(HERE, "seed_learning.json")) else {}


def log(*a):
    print(datetime.now(timezone.utc).strftime("%H:%M:%S"), *a, flush=True)


class ApiError(Exception):
    pass


class Capital:
    def __init__(self, demo, key, ident, pwd):
        import requests
        host = "demo-api-capital" if demo else "api-capital"
        self.base = f"https://{host}.backend-capital.com/api/v1"
        self.s = requests.Session()
        self.s.headers["X-CAP-API-KEY"] = key
        self.creds = {"identifier": ident, "password": pwd, "encryptedPassword": False}
        self.login()

    def login(self):
        r = self.s.post(self.base + "/session", json=self.creds, timeout=30)
        if r.status_code >= 400:
            raise ApiError(f"No pude iniciar sesión en Capital.com: {r.status_code} {r.text[:200]}")
        self.s.headers.update({"CST": r.headers["CST"], "X-SECURITY-TOKEN": r.headers["X-SECURITY-TOKEN"]})

    def req(self, method, path, **kw):
        import requests
        r = None
        for attempt in range(4):
            try:
                r = self.s.request(method, self.base + path, timeout=30, **kw)
            except requests.RequestException as e:
                if attempt == 3:
                    raise ApiError(f"{method} {path}: error de red {e}")
                time.sleep(2)
                continue
            if r.status_code == 401 and attempt < 3:
                # la sesión expiró o la cerró otro inicio de sesión (p. ej. la publicación del capital): se renueva
                self.login()
                continue
            if r.status_code != 429:
                break
            time.sleep(2)
        time.sleep(0.15)  # límite de 10 peticiones/seg
        if r.status_code >= 400:
            raise ApiError(f"{method} {path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.text else {}

    def confirm(self, ref):
        for _ in range(5):
            try:
                c = self.req("GET", f"/confirms/{ref}")
                if c.get("dealStatus"):
                    return c
            except ApiError:
                pass
            time.sleep(1)
        return {}


# ---------------------------------------------------------------- estado
class State:
    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, "state.json")
        self.d = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self.d.setdefault("positions", {})   # dealId -> info del trade
        self.d.setdefault("learning", [])    # [brazo, R]
        self.d.setdefault("peak", 0.0)
        self.d.setdefault("history", [])     # [fecha, capital]

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.d, f, indent=1)
        os.replace(tmp, self.path)

    def mult(self, arm):
        rs = (SEED.get(arm, []) + [r for a, r in self.d["learning"] if a == arm])[-LEARN_WINDOW:]
        if len(rs) < LEARN_MIN:
            return 1.0
        return max(0.25, min(1.5, 1 + sum(rs) / len(rs)))

    def journal(self, row):
        p = os.path.join(self.folder, "journal.csv")
        new = not os.path.exists(p)
        with open(p, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["fecha", "mercado", "estrategia", "direccion", "entrada", "salida", "tamano", "resultado_usd", "R", "motivo"])
            w.writerow(row)


# ---------------------------------------------------------------- mercado
def daily_bars(api, epic, now, cls="fx"):
    js = api.req("GET", f"/prices/{epic}", params={"resolution": "DAY", "max": 1000})
    if os.environ.get("HYDRA_DRY_RUN") == "1" and epic in ("EURUSD", "BTCUSD"):
        log(f"[diag] {epic} velas crudas: {[p['snapshotTimeUTC'] for p in js.get('prices', [])[-4:]]}")
    rows = []
    for p in js.get("prices", []):
        ts = pd.Timestamp(p["snapshotTimeUTC"])
        ts = ts.tz_convert(None) if ts.tzinfo else ts
        mid = lambda k: (p[k]["bid"] + p[k]["ask"]) / 2 if p[k].get("ask") is not None else p[k]["bid"]
        rows.append((ts, mid("openPrice"), mid("highPrice"), mid("lowPrice"), mid("closePrice")))
    df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c"]).set_index("t").sort_index()
    df.index = df.index.normalize()
    if cls != "crypto":
        # la vela corta del domingo (y cualquier dato de sábado) se une a la del lunes, como en los datos del backtest
        wd = df.index.weekday
        df.index = df.index + pd.to_timedelta(((7 - wd) % 7) * (wd >= 5), unit="D")
        df = df.groupby(level=0).agg({"o": "first", "h": "max", "l": "min", "c": "last"})
    # sólo velas cerradas: las de días anteriores a hoy (UTC)
    return df[df.index < now.normalize()]


class Info:
    def __init__(self, api, epic, fx):
        m = api.req("GET", f"/markets/{epic}")
        ins, rules, snap = m["instrument"], m["dealingRules"], m["snapshot"]
        self.epic = epic
        self.status = snap.get("marketStatus")
        self.bid, self.offer = snap["bid"], snap["offer"]
        self.decimals = int(snap.get("decimalPlacesFactor", 5))
        self.min_size = rules["minDealSize"]["value"]
        self.step = (rules.get("minSizeIncrement") or {}).get("value") or self.min_size
        self.max_size = (rules.get("maxDealSize") or {}).get("value") or 1e12
        # dólares que gana/pierde 1 unidad de tamaño por cada 1.0 de movimiento del precio
        self.vpp = float(ins.get("lotSize") or 1) * fx(ins.get("currency", "USD"))

    def round_size(self, s):
        s = math.floor(s / self.step + 1e-9) * self.step
        return round(min(s, self.max_size), 8)


def fx_converter(api):
    cache = {"USD": 1.0}

    def fx(cur):
        if cur in cache:
            return cache[cur]
        for epic, inv in ((f"{cur}USD", False), (f"USD{cur}", True)):
            try:
                s = api.req("GET", f"/markets/{epic}")["snapshot"]
                mid = (s["bid"] + s["offer"]) / 2
                cache[cur] = 1 / mid if inv else mid
                return cache[cur]
            except ApiError:
                continue
        raise ApiError(f"No encontré tipo de cambio para {cur}")
    return fx


# ---------------------------------------------------------------- lógica principal
def run():
    demo = os.environ.get("CAPITAL_ENV", "demo").lower() != "live"
    mode = os.environ.get("HYDRA_MODE", "turbo").lower()
    risk_pct, heat_pct, kill_pct, lev, pyramid = MODES[mode]
    start = float(os.environ.get("HYDRA_START", 5000))
    goal = float(os.environ.get("HYDRA_GOAL", 1_000_000))
    dry = os.environ.get("HYDRA_DRY_RUN", "0") == "1"
    if not demo and mode in ("reto", "turbo") and os.environ.get("HYDRA_ALLOW_AGGRESSIVE_LIVE") != "1":
        sys.exit("Los modos reto y turbo están bloqueados en cuenta real.")

    st = State(os.environ.get("STATE_DIR", os.path.join(os.getcwd(), "state")))
    api = Capital(demo, os.environ["CAPITAL_API_KEY"], os.environ["CAPITAL_IDENTIFIER"], os.environ["CAPITAL_API_PASSWORD"])
    now = pd.Timestamp(datetime.now(timezone.utc)).tz_localize(None)
    log(f"Hydra en Capital.com ({'DEMO' if demo else 'REAL'}), modo {mode}{' [simulación]' if dry else ''}")

    # primera vez: cobertura activada y, en demo, saldo igual al capital del reto
    if not st.d.get("initialized") and api.req("GET", "/positions").get("positions"):
        sys.exit("El estado está vacío pero la cuenta tiene posiciones abiertas: no se reinicia nada. "
                 "Revisa que la rama hydra-state se haya cargado.")
    if not st.d.get("initialized"):
        try:
            if not dry:
                api.req("PUT", "/accounts/preferences", json={"hedgingMode": True})
        except ApiError as e:
            log("Aviso: no pude activar el modo cobertura:", e)
        if demo and not dry:
            bal = account(api)["balance"]
            diff = round(start - bal, 2)
            if abs(diff) >= 1:
                try:
                    api.req("POST", "/accounts/topUp", json={"amount": diff})
                    log(f"Saldo demo ajustado a {start:,.0f} (cambio {diff:+,.2f})")
                except ApiError as e:
                    log("Aviso: no pude ajustar el saldo demo:", e)
        st.d["initialized"] = True
        st.d["start"] = start
        st.d["peak"] = 0.0

    fx = fx_converter(api)
    acc = account(api)
    equity = acc["balance"]
    if not st.d.get("equity_v2"):
        fix_history(st, equity)
    st.d["peak"] = max(st.d["peak"], equity)
    dd = 1 - equity / st.d["peak"] if st.d["peak"] else 0
    paused = dd * 100 >= kill_pct
    brake = 0.5 if dd > DD_BRAKE else 1.0
    log(f"Capital {equity:,.2f}  máximo {st.d['peak']:,.2f}  drawdown {dd*100:.1f}%{'  PAUSADO' if paused else ''}")

    # 1) posiciones que cerró el broker por stop desde la última vez
    live = {p["position"]["dealId"]: p for p in api.req("GET", "/positions").get("positions", [])}
    for deal_id, t in list(st.d["positions"].items()):
        if deal_id in live:
            continue
        # si el precio no tocó el stop desde la última corrida, no fue el stop: la cerraron a mano
        px = manual_close_price(api, t, st.d.get("last_seen"))
        if px is not None:
            pnl = t["dir"] * (px - t["entry"]) * t["size"] * t["vpp"]
            record_close(st, deal_id, t, px, pnl, "cerrada a mano (fuera del bot)")
            # sigue la operación "en sombra" con las reglas del bot para comparar tu cierre contra el suyo
            st.d.setdefault("shadows", {})[deal_id] = {**t, "manual_px": px, "manual_pnl": round(pnl, 2),
                                                       "manual_date": now.strftime("%Y-%m-%d"),
                                                       "manual_R": round(pnl / t["risk"], 2) if t["risk"] else 0}
        else:
            pnl = t["dir"] * (t["stop"] - t["entry"]) * t["size"] * t["vpp"]
            record_close(st, deal_id, t, t["stop"], pnl, "stop")
    # posiciones en la cuenta que el bot no tiene registradas (p. ej. si una corrida falló a la mitad)
    pend = st.d.pop("pending", None)
    if pend:
        for i, p in live.items():
            pp = p["position"]
            if i not in st.d["positions"] and p.get("market", {}).get("epic") == pend["epic"] and abs(pp["size"] - pend["size"]) < 1e-9:
                st.d["positions"][i] = {**pend, "entry": pp["level"], "group": pend["group"] or i}
                log(f"Recuperada la orden {pend['name']} {pend['strat']} que quedó sin registrar en la corrida anterior")
                break
        st.save()
    st.d["untracked"] = [f"{p.get('market', {}).get('epic')} {p['position']['direction']} {p['position']['size']}"
                         for i, p in live.items() if i not in st.d["positions"]]
    for u in st.d["untracked"]:
        log("Posición que no abrió el bot (manual o sin registrar):", u)

    # 2) datos de cada mercado; cada vela diaria se procesa una sola vez
    last_bar = st.d.setdefault("last_bar", {})
    todo = []
    for name, epic, cls in MARKETS:
        try:
            df = daily_bars(api, epic, now, cls)
            if len(df) < 300:
                log(f"{name}: pocos datos ({len(df)} velas), se omite")
                continue
            r = indicators(df).iloc[-1]
            info = Info(api, epic, fx)
        except (ApiError, KeyError) as e:
            log(f"{name}: no disponible ({e})")
            continue
        bar = str(df.index[-1].date())
        if dry:
            log(f"[diag] {name}: últimas velas {[str(x.date()) for x in df.index[-3:]]}, estado {info.status}, procesada {last_bar.get(epic)}")
        if info.status != "TRADEABLE" or last_bar.get(epic) == bar:
            continue    # mercado cerrado (se procesa al abrir) o vela ya procesada
        todo.append(dict(name=name, epic=epic, cls=cls, df=df, r=r, info=info, bar=bar))
    prices = {p["market"]["epic"]: (p["market"]["bid"] + p["market"]["offer"]) / 2
              for p in live.values() if p.get("market", {}).get("bid") and p["market"].get("offer")}
    ctx = dict(api=api, st=st, equity=equity, risk_pct=risk_pct, heat_pct=heat_pct, lev=lev,
               brake=brake, n_mk=len(MARKETS), dry=dry, prices=prices)

    # 3) primero todas las salidas y stops, luego pirámides y al final entradas (mismo orden que el backtest)
    for m in todo:
        manage_positions(ctx, m)
        follow_shadows(st, m)
    if not paused:
        if pyramid:
            for m in todo:
                r = m["r"]
                for code in ("D", "T"):
                    group = [t for t in st.d["positions"].values() if t["epic"] == m["epic"] and t["strat"] == code]
                    if not group:
                        continue
                    units = max(t.get("unit") or 1 for t in group)
                    first = group[0]
                    d = first["dir"]
                    if units >= PYR_MAX or d * (r.c - first["last_add"]) < PYR_STEP * first["atr0"]:
                        continue
                    if open_position({**ctx, **m}, code, d, group=first["group"], unit=units + 1):
                        for t in group:
                            t["last_add"] = float(r.c)
                        st.save()
        for m in todo:
            for code, (fn, _, _) in STRATS.items():
                if any(t["epic"] == m["epic"] and t["strat"] == code for t in st.d["positions"].values()):
                    continue
                sig = fn(m["r"], m["cls"])
                if sig:
                    open_position({**ctx, **m}, code, sig[0])
    if not dry:
        for m in todo:
            last_bar[m["epic"]] = m["bar"]

    acc = account(api)
    equity = acc["balance"]
    # resultado propio del bot: inicio + sus trades cerrados + lo que llevan sus posiciones abiertas.
    # Lo demás (operaciones manuales, financiamiento y comisiones) queda aparte en el resumen.
    try:
        bot_upl = sum(p["position"].get("upl", 0) for p in api.req("GET", "/positions").get("positions", [])
                      if p["position"]["dealId"] in st.d["positions"])
        st.d["bot_capital"] = round(st.d.get("start", 5000) + realized(st) + bot_upl, 2)
    except ApiError as e:
        log("Aviso: no pude calcular el resultado propio del bot:", e)
    st.d["peak"] = max(st.d["peak"], equity)
    # capital, y efectivo sin la ganancia abierta: la diferencia contra el diario de trades son los swaps y comisiones
    if not dry:
        st.d["last_seen"] = now.strftime("%Y-%m-%dT%H:%M:%S")
    row = [now.strftime("%Y-%m-%d"), round(equity, 2), round(equity - acc.get("profitLoss", 0), 2)]
    if st.d["history"] and st.d["history"][-1][0] == row[0]:
        st.d["history"][-1] = row      # corre varias veces al día: un registro por día
    else:
        st.d["history"].append(row)
    st.save()
    write_status(st, equity, goal, mode, demo, paused)
    write_equity_json(st, equity, now)
    log(f"Listo. Capital {equity:,.2f}, {len(st.d['positions'])} posiciones abiertas.")


def account(api):
    """Saldos de la cuenta. En Capital.com "balance" YA incluye la ganancia abierta (profitLoss),
    así que el capital es "balance" a secas; sumarle profitLoss contaría lo abierto dos veces."""
    accs = api.req("GET", "/accounts")["accounts"]
    a = next((x for x in accs if x.get("preferred")), accs[0])
    return a["balance"]


def fix_history(st, equity):
    """Hasta dic-2026 el bot reportaba balance + profitLoss (lo abierto contado dos veces). Corrige el
    historial con una estimación: capital real ~ (reportado + efectivo) / 2, con efectivo = inicio +
    trades cerrados (sin swaps, que no se registraban), y reinicia el máximo con los valores corregidos."""
    start = st.d.get("start", 5000)
    closed = []
    p = os.path.join(st.folder, "journal.csv")
    if os.path.exists(p):
        closed = [(r[0], float(r[7])) for r in list(csv.reader(open(p)))[1:]]
    fixed = []
    for row in st.d["history"]:
        cash = start + sum(pnl for day, pnl in closed if day <= row[0])
        fixed.append([row[0], round((row[1] + cash) / 2, 2)])
    st.d["history"] = fixed
    st.d["peak"] = max([equity] + [v for _, v in fixed])
    st.d["equity_v2"] = True
    log(f"Capital corregido: el historial contaba la ganancia abierta dos veces. Máximo corregido {st.d['peak']:,.2f}")


def manual_close_price(api, t, since):
    """Precio actual si la posición desapareció sin que el precio tocara su stop desde `since`
    (velas de 1 hora); None si lo tocó o si no se puede saber (entonces se trata como stop)."""
    if not since:
        return None
    try:
        start = (pd.Timestamp(since) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
        bars = api.req("GET", f"/prices/{t['epic']}", params={"resolution": "HOUR", "max": 1000, "from": start}).get("prices", [])
        snap = api.req("GET", f"/markets/{t['epic']}")["snapshot"]
    except (ApiError, KeyError):
        return None
    if not bars:
        return None
    if t["dir"] == 1:
        touched = min(b["lowPrice"]["bid"] for b in bars) <= t["stop"]
        px = snap["bid"]
    else:
        touched = max((b["highPrice"].get("ask") or b["highPrice"]["bid"]) for b in bars) >= t["stop"]
        px = snap["offer"]
    return None if touched else px


def follow_shadows(st, m):
    """Posiciones que cerraste a mano: el bot las sigue sin dinero hasta donde él las habría cerrado
    (stop, salida de la estrategia o stop móvil) y anota quién sacó más."""
    r = m["r"]
    for sid, t in list(st.d.get("shadows", {}).items()):
        if t["epic"] != m["epic"]:
            continue
        d, code = t["dir"], t["strat"]
        exit_px, why = None, None
        if (d == 1 and r.l <= t["stop"]) or (d == -1 and r.h >= t["stop"]):
            exit_px, why = t["stop"], "stop"
        elif code == "D" and ((d == 1 and r.c < r.ex_lo) or (d == -1 and r.c > r.ex_hi)):
            exit_px, why = r.c, "salida de la estrategia"
        elif code == "T" and ((d == 1 and r.mom <= 0) or (d == -1 and r.mom >= 0)):
            exit_px, why = r.c, "salida de la estrategia"
        elif code == "M":
            exit_px, why = r.c, "salida de la estrategia"
        if exit_px is None:
            k = STRATS[code][2]
            if d * (r.c - t["entry"]) >= TIGHT_R * STRATS[code][1] * t.get("atr0", r.atr):
                k = min(k, TIGHT_K)
            ns = r.c - d * k * r.atr
            t["stop"] = max(t["stop"], ns) if d == 1 else min(t["stop"], ns)
            continue
        bot_pnl = round(d * (exit_px - t["entry"]) * t["size"] * t["vpp"], 2)
        st.d.setdefault("manual_vs_bot", []).append(
            [t["manual_date"], str(m["df"].index[-1].date()), t["name"], t["strat"], t["manual_pnl"], bot_pnl, t["manual_R"], why])
        del st.d["shadows"][sid]
        log(f"Comparación {t['name']} {t['strat']}: tu cierre ${t['manual_pnl']:+,.2f} vs el bot ${bot_pnl:+,.2f} ({why})")


def manage_positions(ctx, m):
    """Salidas de la estrategia y trailing stops de las posiciones de un mercado."""
    api, st, dry = ctx["api"], ctx["st"], ctx["dry"]
    r, df, info, name = m["r"], m["df"], m["info"], m["name"]
    mine = {i: t for i, t in st.d["positions"].items() if t["epic"] == m["epic"]}
    for deal_id, t in mine.items():
        t.setdefault("group", deal_id)
        t.setdefault("atr0", float(r.atr))
        t.setdefault("last_add", t["entry"])
    # ganancia de cada pirámide medida como en el backtest: precio promedio contra la distancia del stop inicial
    tight = set()
    for g in {t["group"] for t in mine.values()}:
        units = [t for t in mine.values() if t["group"] == g]
        first = min(units, key=lambda t: t.get("unit") or 1)
        avg = sum(t["entry"] * t["size"] for t in units) / sum(t["size"] for t in units)
        if first["strat"] != "M" and first["dir"] * (r.c - avg) >= TIGHT_R * STRATS[first["strat"]][1] * first["atr0"]:
            tight.add(g)
    for deal_id, t in list(mine.items()):
        if deal_id not in st.d["positions"]:
            continue
        code, d = t["strat"], t["dir"]
        if code == "D":
            close = (d == 1 and r.c < r.ex_lo) or (d == -1 and r.c > r.ex_hi)
        elif code == "T":
            close = (d == 1 and r.mom <= 0) or (d == -1 and r.mom >= 0)
        else:
            held = int((df.index > pd.Timestamp(t["opened"])).sum())
            close = r.c > r.sma5 or held >= 10
        why = "salida de la estrategia"
        k = STRATS[code][2]
        if t["group"] in tight:
            k = min(k, TIGHT_K)
        nsl = round(r.c - d * k * r.atr, info.decimals) if k > 0 else None
        # el stop nuevo ya quedó atrás del precio actual: en el backtest eso es salir en el stop
        if nsl is not None and ((d == 1 and nsl >= info.bid) or (d == -1 and nsl <= info.offer)):
            close, why = True, "stop rebasado"
        if close:
            if dry:
                log(f"[sim] cerraría {name} {code} ({why})")
                continue
            try:
                c = api.confirm(api.req("DELETE", f"/positions/{deal_id}")["dealReference"])
                px = c.get("level") or (info.bid if d == 1 else info.offer)
                record_close(st, deal_id, t, px, d * (px - t["entry"]) * t["size"] * t["vpp"], why)
            except ApiError as e:
                log(f"{name}: no pude cerrar {deal_id}: {e}")
            continue
        if nsl is not None and ((d == 1 and nsl > t["stop"]) or (d == -1 and nsl < t["stop"])) and not dry:
            try:
                api.req("PUT", f"/positions/{deal_id}", json={"stopLevel": nsl})
                t["stop"] = nsl
                st.save()
                log(f"{name} {code}: stop movido a {nsl}")
            except ApiError as e:
                log(f"{name}: no pude mover stop: {e}")


def open_position(ctx, code, d, group=None, unit=1):
    """Abre una unidad (entrada nueva o pirámide) con stop en el servidor. Devuelve True si abrió."""
    api, st, info, r, name = ctx["api"], ctx["st"], ctx["info"], ctx["r"], ctx["name"]
    equity = ctx["equity"]
    m = st.mult(f"{name}_{code}")
    risk_usd = equity * ctx["risk_pct"] / 100 * m * ctx["brake"]
    what = f"{name} {code}" + (f" pirámide unidad {unit}" if unit > 1 else "")
    if open_risk(st) + risk_usd > equity * ctx["heat_pct"] / 100:
        log(f"{what}: señal ignorada, riesgo abierto al límite")
        return False
    th = theme(name, d)
    th_risk = sum(t["risk"] for t in st.d["positions"].values() if theme(t["name"], t["dir"]) == th)
    if th_risk + risk_usd > equity * THEME_CAP_PCT / 100:
        log(f"{what}: señal ignorada, el tema '{th}' ya tiene {th_risk / equity * 100:.0f}% de riesgo (tope {THEME_CAP_PCT}%)")
        return False
    price = info.offer if d == 1 else info.bid
    dist = STRATS[code][1] * r.atr
    size = risk_usd / (dist * info.vpp)
    size = min(size, equity * ctx["lev"] / max(1, ctx["n_mk"] / 4) / (price * info.vpp))
    g = gap_group(name)
    room = None
    if g:
        used = sum(t["size"] * ctx.get("prices", {}).get(t["epic"], t["entry"]) * t["vpp"]
                   for t in st.d["positions"].values() if gap_group(t["name"]) == g)
        room = NOTIONAL_CAP[g] * equity - used
        if room <= 0:
            log(f"{what}: señal ignorada, el tope de tamaño de {g} ({NOTIONAL_CAP[g]:g}x el capital) está lleno")
            return False
        size = min(size, room / (price * info.vpp))
    size = info.round_size(size)
    if size < info.min_size:
        if info.min_size * dist * info.vpp <= risk_usd * 1.5:
            size = info.min_size
        else:
            log(f"{what}: el tamaño mínimo arriesga demasiado, se omite")
            return False
    if room is not None and size * price * info.vpp > room * 1.001:
        log(f"{what}: el tamaño mínimo rebasa el tope de tamaño de {g}, se omite")
        return False
    stop = round(price - d * dist, info.decimals)
    real_risk = size * dist * info.vpp
    txt = f"{what} {'COMPRA' if d == 1 else 'VENTA'} tamaño {size} a ~{price} stop {stop} riesgo ${real_risk:,.2f} (x{m:.2f})"
    if ctx["dry"]:
        log("[sim]", txt)
        return False
    record = dict(epic=ctx["epic"], name=name, strat=code, dir=d, entry=price, stop=stop, size=size, vpp=info.vpp,
                  risk=real_risk, opened=str(ctx["df"].index[-1].date()), group=group, unit=unit,
                  atr0=float(r.atr), last_add=float(r.c))
    # se anota antes de enviar: si la corrida se cae después de ejecutarse la orden, la siguiente la reconoce
    st.d["pending"] = record
    st.save()
    try:
        ref = api.req("POST", "/positions", json={"epic": ctx["epic"], "direction": "BUY" if d == 1 else "SELL",
                                                  "size": size, "stopLevel": stop})["dealReference"]
        c = api.confirm(ref)
        deal_id, entry = None, None
        if c.get("dealStatus") == "ACCEPTED":
            deal_id = (c.get("affectedDeals") or [{}])[0].get("dealId") or c.get("dealId")
            entry = c.get("level") or price
        elif not c:
            # sin confirmación: la orden pudo haberse ejecutado; se busca en la cuenta antes de darla por perdida
            for p in api.req("GET", "/positions").get("positions", []):
                pp = p["position"]
                if p["market"]["epic"] == ctx["epic"] and pp["dealId"] not in st.d["positions"] and abs(pp["size"] - size) < 1e-9:
                    deal_id, entry = pp["dealId"], pp["level"]
        if not deal_id:
            st.d.pop("pending", None)
            st.save()
            log(f"{what}: orden rechazada {c.get('reason') or c}")
            return False
        st.d["positions"][deal_id] = {**record, "entry": entry, "group": group or deal_id}
        st.d.pop("pending", None)
        st.save()
        log("Abierta:", txt)
        return True
    except ApiError as e:
        log(f"{what}: error al abrir: {e}")
        return False


def open_risk(st):
    # riesgo inicial de cada unidad abierta, igual que en el backtest: una ganadora no libera riesgo
    return sum(t["risk"] for t in st.d["positions"].values())


def record_close(st, deal_id, t, px, pnl, why, learn=True):
    R = pnl / t["risk"] if t["risk"] else 0
    st.journal([datetime.now(timezone.utc).strftime("%Y-%m-%d"), t["name"], t["strat"],
                "compra" if t["dir"] == 1 else "venta", t["entry"], px, t["size"], round(pnl, 2), round(R, 2), why])
    del st.d["positions"][deal_id]
    st.save()
    # el aprendizaje cuenta la pirámide completa como un solo trade, igual que el backtest
    group = t.get("group", deal_id)
    g = st.d.setdefault("groups", {}).setdefault(group, {"pnl": 0.0, "risk": 0.0})
    g["pnl"] += pnl
    g["risk"] += t["risk"]
    if not learn:
        g["manual"] = True      # una decisión tuya no le enseña nada sobre la estrategia
    if any(x.get("group") == group for x in st.d["positions"].values()):
        log(f"Cerrada {t['name']} {t['strat']} (unidad): {pnl:+,.2f} USD ({why})")
        return
    del st.d["groups"][group]
    gR = g["pnl"] / g["risk"] if g["risk"] else 0
    arm = f"{t['name']}_{t['strat']}"
    if g.get("manual"):
        st.save()
        log(f"Cerrada {t['name']} {t['strat']}: {g['pnl']:+,.2f} USD ({why}); no cuenta para el aprendizaje")
        return
    st.d["learning"].append([arm, round(gR, 4)])
    st.save()
    log(f"Cerrada {t['name']} {t['strat']}: {g['pnl']:+,.2f} USD ({gR:+.2f}R, {why}). Nuevo multiplicador x{st.mult(arm):.2f}")


def realized(st):
    p = os.path.join(st.folder, "journal.csv")
    return sum(float(r[7]) for r in list(csv.reader(open(p)))[1:]) if os.path.exists(p) else 0.0


def stop_floor(st, equity):
    """Capital si todos los stops se ejecutaran ahora (sin deslizamiento): efectivo + lo que asegura cada stop."""
    cash = st.d["history"][-1][2] if st.d["history"] and len(st.d["history"][-1]) > 2 else equity
    return cash + sum(t["dir"] * (t["stop"] - t["entry"]) * t["size"] * t["vpp"] for t in st.d["positions"].values())


def write_equity_json(st, equity, now):
    """equity.json público (sin datos de la cuenta ni claves) para widgets y tableros: capital actual y su
    historial diario, con t en milisegundos UTC. El último punto lleva la hora de esta corrida."""
    ms = lambda ts: int(pd.Timestamp(ts).tz_localize("UTC").timestamp() * 1000)
    daily = {row[0]: row[1] for row in st.d["history"][:-1]}      # un punto por día (el último)
    hist = [{"t": ms(day), "v": round(v, 2)} for day, v in daily.items() if day != now.strftime("%Y-%m-%d")]
    hist.append({"t": ms(now), "v": round(equity, 2)})
    data = {"equity": round(equity, 2), "history": hist, "start": st.d.get("start", 5000),
            "bot_equity": st.d.get("bot_capital"), "peak": round(st.d["peak"], 2), "currency": "USD",
            "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
    with open(os.path.join(st.folder, "equity.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))


def write_status(st, equity, goal, mode, demo, paused):
    start = st.d.get("start", 5000)
    prog = math.log(equity / start) / math.log(goal / start) * 100 if equity > start else 0
    dd = 1 - equity / st.d["peak"] if st.d["peak"] else 0
    names = {"D": "Donchian", "T": "Momentum", "M": "RSI(2)"}
    L = [f"# Hydra: estado al {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
         f"- Cuenta: Capital.com {'DEMO' if demo else 'REAL'} | modo **{mode}** | {'PAUSADO por drawdown' if paused else 'operando'}",
         f"- Capital: **${equity:,.2f}** (inicio ${start:,.0f}, máximo ${st.d['peak']:,.2f}, drawdown {dd*100:.1f}%)",
         f"- Meta ${goal:,.0f}: progreso {prog:.1f}% (escala logarítmica)"]
    if "bot_capital" in st.d:
        bc = st.d["bot_capital"]
        L += [f"- Resultado propio del bot: **${bc - start:+,.2f}** ({(bc / start - 1) * 100:+.1f}%). "
              f"Operaciones manuales, financiamiento y comisiones: ${equity - bc:+,.2f}"]
    L += ["",
         "## Posiciones abiertas", "", "| Mercado | Estrategia | Dirección | Entrada | Stop | Tamaño |", "|---|---|---|---|---|---|"]
    for t in st.d["positions"].values():
        L.append(f"| {t['name']} | {names[t['strat']]} | {'compra' if t['dir'] == 1 else 'venta'} | {t['entry']} | {t['stop']} | {t['size']} |")
    themes = {}
    for t in st.d["positions"].values():
        th = theme(t["name"], t["dir"]); themes[th] = themes.get(th, 0) + t["risk"]
    L += ["", "## Riesgo", "",
          f"- Riesgo por tema (tope {THEME_CAP_PCT}% cada uno): " + (", ".join(f"{k} {v / equity * 100:.0f}%" for k, v in themes.items()) or "ninguno"),
          f"- Si saltaran todos los stops hoy, el capital quedaría en unos ${stop_floor(st, equity):,.0f}"]
    if st.d.get("untracked"):
        L += ["", "## Posiciones que no abrió el bot (manuales o sin registrar); el bot no las toca", ""] + [f"- {u}" for u in st.d["untracked"]]
    mvb, sh = st.d.get("manual_vs_bot", []), st.d.get("shadows", {})
    if mvb or sh:
        L += ["", "## Tus cierres a mano vs lo que hubiera hecho el bot", ""]
        if mvb:
            diff = sum(x[4] - x[5] for x in mvb)
            wins = sum(1 for x in mvb if x[4] > x[5])
            L += [f"- {len(mvb)} comparados: tú sacaste más en {wins}; en total tus cierres van ${diff:+,.2f} contra el bot", "",
                  "| Cerraste | El bot habría cerrado | Mercado | Tú | El bot | Ibas ganando (R) |", "|---|---|---|---|---|---|"]
            L += [f"| {x[0]} | {x[1]} ({x[7]}) | {x[2]} {names.get(x[3], x[3])} | ${x[4]:+,.2f} | ${x[5]:+,.2f} | {x[6]:+.1f} |" for x in mvb[-15:]]
        if sh:
            L += ["", f"- En seguimiento: " + ", ".join(f"{t['name']} {names.get(t['strat'], t['strat'])} (cerraste con ${t['manual_pnl']:+,.2f})" for t in sh.values())]
    L += ["", "## Lo que sabe (multiplicador de riesgo por estrategia y mercado)", "",
          "Arranca con lo aprendido en 20 años de historia y cada trade real lo va ajustando. "
          "Más de 1.00 = le está yendo bien y le asigna más riesgo; menos de 1.00 = le asigna menos.", "",
          "| Mercado | Donchian | Momentum | RSI(2) | Trades reales |", "|---|---|---|---|---|"]
    for name, _, cls in MARKETS:
        cells = [f"x{st.mult(f'{name}_{c}'):.2f}" if (c != "M" or cls in ("index", "metal")) else "-" for c in "DTM"]
        live = sum(1 for a, _ in st.d["learning"] if a.startswith(name + "_"))
        L.append(f"| {name} | {' | '.join(cells)} | {live} |")
    p = os.path.join(st.folder, "journal.csv")
    if os.path.exists(p):
        rows = list(csv.reader(open(p)))[1:][-15:]
        L += ["", "## Últimos trades cerrados", "", "| Fecha | Mercado | Estrategia | Resultado | R |", "|---|---|---|---|---|"]
        for r in reversed(rows):
            L.append(f"| {r[0]} | {r[1]} | {names.get(r[2], r[2])} | ${float(r[7]):+,.2f} | {r[8]} |")
    open(os.path.join(st.folder, "STATUS.md"), "w").write("\n".join(L) + "\n")


def publish_equity():
    """Sólo actualiza equity.json con el capital del momento (para widgets). No opera ni toca state.json."""
    demo = os.environ.get("CAPITAL_ENV", "demo").lower() != "live"
    st = State(os.environ.get("STATE_DIR", os.path.join(os.getcwd(), "state")))
    api = Capital(demo, os.environ["CAPITAL_API_KEY"], os.environ["CAPITAL_IDENTIFIER"], os.environ["CAPITAL_API_PASSWORD"])
    now = pd.Timestamp(datetime.now(timezone.utc)).tz_localize(None)
    equity = account(api)["balance"]
    bot_upl = sum(p["position"].get("upl", 0) for p in api.req("GET", "/positions").get("positions", [])
                  if p["position"]["dealId"] in st.d["positions"])
    st.d["bot_capital"] = round(st.d.get("start", 5000) + realized(st) + bot_upl, 2)
    st.d["peak"] = max(st.d["peak"], equity)
    write_equity_json(st, equity, now)
    log(f"Capital publicado: {equity:,.2f}")


if __name__ == "__main__":
    publish_equity() if "--equity-only" in sys.argv else run()
