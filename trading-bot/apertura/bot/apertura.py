"""
Bot Apertura: segunda cuenta DEMO de Capital.com. Una sola cuenta con tres partes:
  A  ruptura del rango 09:00-09:30 de Nueva York en US100
  N  Noise Area en US100
  y Hydra a escala (sus reglas viven en ../../capital/hydra_capital.py; aquí solo se le da menos capital)

Lo corre .github/workflows/apertura.yml: arranca horas antes de la apertura, espera y opera hasta las 15:55 NY.
Diseño: docs/superpowers/specs/2026-12-29-apertura-design.md

Variables de entorno:
  APERTURA_API_KEY, APERTURA_IDENTIFIER, APERTURA_API_PASSWORD   llaves de la SEGUNDA cuenta demo (secretos)
  MISMO_USUARIO      "true" si el usuario es el mismo de Hydra: el bot se niega a operar
  APERTURA_INICIO    capital inicial (por defecto 5000); ajusta el saldo demo la primera vez
  STATE_DIR          carpeta del estado
  PUBLICAR           programa que guarda el estado en GitHub (publicar.sh)
"""
import csv
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "capital")]
import hydra_capital as H  # noqa: E402
import reglas as R  # noqa: E402

EPIC = "US100"
NOMBRE = {"A": "Ruptura", "N": "Noise", "D": "Hydra Donchian", "T": "Hydra Momentum", "M": "Hydra RSI(2)"}
HYDRA_RIESGO, HYDRA_CALOR, HYDRA_LEV = 3, 35, 10                 # modo turbo, como en el backtest de los niveles
HYDRA_TOPE = {"riesgo": 3.0, "crypto": 1.0}                      # tamaño total máximo por grupo, en veces su capital
log, ApiError = H.log, H.ApiError


class Reloj:
    def ahora(self):
        return pd.Timestamp(datetime.now(timezone.utc)).tz_convert(R.NY)

    def dormir_hasta(self, t):
        while (s := (t - self.ahora()).total_seconds()) > 0:
            time.sleep(min(s, 30))


class Cuenta(H.Capital):
    """Cliente de Capital.com, solo DEMO. Una orden de apertura nunca se reintenta: podría duplicarse."""

    def __init__(self, key, ident, pwd):
        super().__init__(True, key, ident, pwd)

    def req(self, method, path, **kw):
        if method == "POST" and path == "/positions":
            import requests
            try:
                r = self.s.request(method, self.base + path, timeout=30, **kw)
            except requests.RequestException as e:
                raise ApiError(f"orden sin respuesta: {type(e).__name__}")
            if r.status_code == 401:             # rechazada por sesión vencida: no se ejecutó, sí se puede repetir
                self.login()
                r = self.s.request(method, self.base + path, timeout=30, **kw)
            if r.status_code >= 400:
                raise ApiError(f"orden rechazada: {r.status_code} {r.text[:200]}")
            return r.json()
        return super().req(method, path, **kw)


class Bot:
    def __init__(self, api, st, reloj, nivel_path=os.path.join(HERE, "..", "nivel.json")):
        self.api, self.st, self.reloj, self.nivel_path = api, st, reloj, nivel_path
        self.d = st.d
        for k, v in (("intradia", {}), ("erres", {"A": [], "N": []}), ("ejecucion", []), ("avisos", []), ("last_bar", {}), ("hydra_hecho", {})):
            self.d.setdefault(k, v)
        self.info, self.sin_publicar = None, False

    # ------------------------------------------------------------ cuenta y estado
    def guardar(self, publicar=False):
        self.st.save()
        self.sin_publicar = self.sin_publicar or publicar

    def publicar(self):
        """Sube el estado a GitHub si hubo cambios importantes. Va aparte para no retrasar una orden."""
        if self.sin_publicar and os.environ.get("PUBLICAR"):
            self.sin_publicar = False
            try:
                subprocess.run([os.environ["PUBLICAR"]], timeout=60, check=True, capture_output=True)
            except (subprocess.SubprocessError, OSError) as e:
                log("Aviso: no pude guardar el estado en GitHub:", type(e).__name__)   # sin detalles: el registro es público

    def aviso(self, txt):
        log("AVISO:", txt)
        self.d["avisos"] = (self.d["avisos"] + [[self.reloj.ahora().strftime("%Y-%m-%d %H:%M"), txt]])[-20:]

    def posiciones(self):
        return {p["position"]["dealId"]: p for p in self.api.req("GET", "/positions").get("positions", [])}

    def capital(self):
        return H.account(self.api)["balance"]

    def iniciar(self, identificador, inicio):
        """Primera vez: ajusta el saldo demo y liga la cuenta. Después: se niega si las llaves llevan a otra cuenta."""
        accs = self.api.req("GET", "/accounts")["accounts"]
        a = next((x for x in accs if x.get("preferred")), accs[0])
        huella = hmac.new(identificador.strip().lower().encode(), str(a["accountId"]).encode(), hashlib.sha256).hexdigest()[:16]
        if self.d.get("cuenta"):
            if self.d["cuenta"] != huella:
                sys.exit("Las llaves llevan a una cuenta distinta a la de siempre: no opero nada.")
            return
        if self.posiciones():
            sys.exit("Es la primera corrida y la cuenta ya tiene posiciones abiertas: no opero nada. "
                     "La cuenta de Apertura debe ser nueva y estar vacía.")
        dif = round(inicio - a["balance"]["balance"], 2)
        if abs(dif) >= 1:
            self.api.req("POST", "/accounts/topUp", json={"amount": dif})
            log("Saldo demo ajustado al capital inicial")
        self.api.req("PUT", "/accounts/preferences", json={"hedgingMode": True})
        if not self.api.req("GET", "/accounts/preferences").get("hedgingMode"):
            sys.exit("No pude activar el modo cobertura; sin él las estrategias se cancelarían entre sí.")
        real = self.capital()
        if abs(real - inicio) >= 1:
            sys.exit(f"No pude dejar el saldo demo en {inicio:,.0f}. Ajústalo a mano en Capital.com y vuelve a correr.")
        self.d.update(cuenta=huella, start=real, peak=real, nivel=0, pedido=0, h_idx=1.0, h_peak=1.0,
                      desde=str(self.reloj.ahora().date()), cap_desde=real)
        self.guardar(True)
        self.publicar()

    def revisar_nivel(self):
        """Sube o baja a lo que pidió el dueño en nivel.json (cada pedido, una vez). Solo por su cuenta baja, nunca sube."""
        hoy, cap = str(self.reloj.ahora().date()), self.capital()
        self.d["peak"] = max(self.d["peak"], cap)
        caida = 1 - cap / self.d["peak"]
        ped = json.load(open(self.nivel_path))
        if ped["pedido"] > self.d["pedido"]:
            n = ped["nivel"]
            if n not in range(len(R.NIVELES)):
                self.aviso(f"nivel.json pide el nivel {n}, que no existe; sigo en el {self.d['nivel']}")
            elif n != self.d["nivel"]:
                self.aviso(f"nivel {self.d['nivel']} -> {n}, a petición del dueño")
                self.d.update(nivel=n, desde=hoy, cap_desde=cap)
            self.d.update(pedido=ped["pedido"], bajo=hoy)
        elif self.d["nivel"] > 0 and caida > .75 * R.NIVELES[self.d["nivel"]][3] and self.d.get("bajo") != hoy:
            self.d.update(nivel=self.d["nivel"] - 1, desde=hoy, cap_desde=cap, bajo=hoy)
            self.aviso(f"la caída llegó a {caida:.0%}: bajo al nivel {self.d['nivel']} como protección")
        self.guardar()

    def escala(self, cap):
        """(nivel vigente, multiplicador del freno) con el capital de este momento."""
        self.d["peak"] = max(self.d["peak"], cap)
        nv = R.NIVELES[self.d["nivel"]]
        return nv, R.freno(1 - cap / self.d["peak"], nv[3])

    # ------------------------------------------------------------ mercado
    def velas(self, resolucion, desde, hasta):
        """Velas entre dos horas de NY, con precio medio e índice en hora de NY."""
        f = lambda t: t.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%S")
        js = self.api.req("GET", f"/prices/{EPIC}", params={"resolution": resolucion, "max": 1000, "from": f(desde), "to": f(hasta)})
        filas = {}
        for p in js.get("prices", []):
            t = pd.Timestamp(p["snapshotTimeUTC"])
            t = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert(R.NY)
            filas[t] = [(p[k]["bid"] + (p[k].get("ask") or p[k]["bid"])) / 2 for k in ("openPrice", "highPrice", "lowPrice", "closePrice")]
        return pd.DataFrame.from_dict(filas, orient="index", columns=list("ohlc")).sort_index()

    def dia(self, hasta):
        """Matriz de minutos de hoy, de 08:00 hasta el minuto `hasta` (sin incluirlo)."""
        ini = pd.Timestamp(self.reloj.ahora().date(), tz=R.NY) + pd.Timedelta(hours=8)
        return R.minutos_del_dia(self.velas("MINUTE", ini, ini + pd.Timedelta(minutes=hasta)), ini.date(), hasta)

    def precio(self):
        s = self.api.req("GET", f"/markets/{EPIC}")["snapshot"]
        return s["bid"], s["offer"], s.get("marketStatus")

    def minuto(self):
        t = self.reloj.ahora()
        return t.hour * 60 + t.minute - 480

    # ------------------------------------------------------------ órdenes intradía
    def abrir(self, est, d, riesgo, stop=None, dist=None, visto=None):
        """Abre a mercado con el stop puesto en Capital.com. El stop es un precio (ruptura) o una distancia (Noise)."""
        bid, offer, estado = visto
        px, sp = (offer if d > 0 else bid), offer - bid
        mid = (bid + offer) / 2
        if estado != "TRADEABLE" or sp / mid > R.SPREAD_MAX:
            self.aviso(f"{NOMBRE[est]}: no entro, mercado {estado}, spread {sp / mid * 1e4:.1f} puntos base")
            return False
        dist = max(d * (px - stop) if stop is not None else dist, 4 * sp)
        cap = self.capital()
        nv, fr = self.escala(cap)
        vig, _ = R.vigilancia(est, self.d["erres"][est])
        size = self.info.round_size(R.tamano(cap, riesgo * fr * vig, dist, px, self.info.vpp))
        if size < self.info.min_size:
            self.aviso(f"{NOMBRE[est]}: no entro, el tamaño mínimo arriesga más de lo permitido")
            return False
        stop = round(px - d * dist, self.info.decimals)
        t = dict(est=est, dir=d, size=size, entry=px, stop=stop, dist=dist, risk=size * dist * self.info.vpp, vpp=self.info.vpp,
                 dia=str(self.reloj.ahora().date()), abierta=self.reloj.ahora().isoformat(), be=False, antes=list(self.posiciones()))
        self.d["por_confirmar"] = t                       # si la corrida se cae aquí, la siguiente la reconoce
        self.guardar()
        try:
            c = self.api.confirm(self.api.req("POST", "/positions", json={"epic": EPIC, "direction": "BUY" if d > 0 else "SELL",
                                                                          "size": size, "stopLevel": stop})["dealReference"])
        except ApiError as e:
            log(f"{NOMBRE[est]}: {e}")
            c = {}
        if c.get("dealStatus") == "ACCEPTED":
            self.registrar((c.get("affectedDeals") or [{}])[0].get("dealId") or c["dealId"], c.get("level") or px)
        elif c.get("dealStatus"):
            self.d.pop("por_confirmar")
            self.aviso(f"{NOMBRE[est]}: Capital.com rechazó la orden ({c.get('reason') or c.get('rejectReason') or 'sin motivo'})")
        else:
            self.reloj.dormir_hasta(self.reloj.ahora() + pd.Timedelta(seconds=2))
            self.recuperar()
        ok = "por_confirmar" not in self.d and any(x["abierta"] == t["abierta"] for x in self.d["intradia"].values())
        if ok:
            self.d["ejecucion"] = (self.d["ejecucion"] + [[est, round(sp / mid * 1e4, 2),
                                   round(d * (next(x["entry"] for x in self.d["intradia"].values() if x["abierta"] == t["abierta"]) - px) / mid * 1e4, 2)]])[-200:]
            log(f"{NOMBRE[est]}: {'COMPRA' if d > 0 else 'VENTA'} {size} a {px}, stop {stop}")
        self.guardar(True)
        return ok

    def registrar(self, deal, nivel):
        t = self.d.pop("por_confirmar")
        t.pop("antes")
        self.d["intradia"][deal] = {**t, "entry": nivel, "dist": t["dir"] * (nivel - t["stop"]) if t["dir"] * (nivel - t["stop"]) > 0 else t["dist"]}
        self.guardar()

    def recuperar(self):
        """Busca en la cuenta una orden que se mandó y no se alcanzó a confirmar."""
        t = self.d.get("por_confirmar")
        if not t:
            return
        for deal, p in self.posiciones().items():
            q = p["position"]
            if deal not in t["antes"] and p["market"]["epic"] == EPIC and abs(q["size"] - t["size"]) < 1e-9 \
                    and q["direction"] == ("BUY" if t["dir"] > 0 else "SELL"):
                log(f"{NOMBRE[t['est']]}: recuperada la orden que quedó sin confirmar")
                return self.registrar(deal, q["level"])
        self.d.pop("por_confirmar")
        self.guardar()

    def cerrar(self, deal, por_que):
        t = self.d["intradia"][deal]
        try:
            c = self.api.confirm(self.api.req("DELETE", f"/positions/{deal}")["dealReference"])
        except ApiError as e:
            if deal in self.posiciones():
                self.aviso(f"{NOMBRE[t['est']]}: no pude cerrar ({e}); reintento en un minuto")
                return False
            self.sincronizar()                               # el stop saltó justo antes
            return deal not in self.d["intradia"]
        bid, offer, _ = self.precio()
        self.anotar(deal, c.get("level") or (bid if t["dir"] > 0 else offer), por_que)
        return True

    def anotar(self, deal, px, por_que):
        t = self.d["intradia"].pop(deal)
        pnl = t["dir"] * (px - t["entry"]) * t["size"] * t["vpp"]
        r = pnl / t["risk"]
        self.st.journal([t["dia"], EPIC, NOMBRE[t["est"]], "compra" if t["dir"] > 0 else "venta", t["entry"], px, t["size"],
                         round(pnl, 2), round(r, 2), por_que])
        if "mano" not in por_que:                          # una decisión tuya no dice nada de la estrategia
            self.d["erres"][t["est"]] = (self.d["erres"][t["est"]] + [round(r, 4)])[-250:]
        if t["dia"] == self.d.get("hoy", {}).get("dia"):
            self.d["hoy"]["pnl"] = self.d["hoy"].get("pnl", 0) + pnl
        log(f"{NOMBRE[t['est']]}: cerrada a {px} ({por_que}), {pnl:+,.2f} USD, {r:+.2f}R")
        self.guardar(True)

    def sincronizar(self):
        """Anota las posiciones que ya cerró Capital.com por stop (o el dueño a mano)."""
        if not self.d["intradia"]:
            return
        vivas = self.posiciones()
        for deal, t in list(self.d["intradia"].items()):
            if deal in vivas:
                continue
            a = pd.Timestamp(t["abierta"]).floor("min")
            v = self.velas("MINUTE", a, self.reloj.ahora() + pd.Timedelta(minutes=1))
            mitad = R.SPREAD_MAX / 4 * t["entry"]            # las velas son de precio medio; el stop salta con la punta contraria
            toco = v[(v["l"] <= t["stop"] + mitad) if t["dir"] > 0 else (v["h"] >= t["stop"] - mitad)]
            if len(toco) or v.empty:
                self.anotar(deal, t["stop"], "stop en la entrada" if t["be"] is True else "stop")
            else:
                self.anotar(deal, float(v["c"].iloc[-1]), "cerrada a mano (fuera del bot)")

    def mover_stop(self, b):
        """Ruptura: cuando ya fue 1 vez el riesgo a favor, el stop pasa al precio de entrada."""
        for deal, t in list(self.d["intradia"].items()):
            if t["est"] != "A" or t["be"] is True:
                continue
            if not t["be"]:
                desde = max(pd.Timestamp(t["abierta"]).floor("min"), self.reloj.ahora().floor("min") - pd.Timedelta(minutes=15))
                v = self.velas("MINUTE", desde, self.reloj.ahora())
                if v.empty:
                    continue
                medio = t["entry"] * .32e-4                     # medio spread típico
                mejor = (v["h"].max() - medio) if t["dir"] > 0 else (v["l"].min() + medio)
                if t["dir"] * (mejor - t["entry"]) < t["dist"]:
                    continue
                t["be"] = "pendiente"
            bid, offer, _ = self.precio()
            px = bid if t["dir"] > 0 else offer
            if t["dir"] * (px - t["entry"]) <= 0:
                self.cerrar(deal, "stop en la entrada")
                continue
            try:
                nuevo = round(t["entry"], self.info.decimals)
                self.api.req("PUT", f"/positions/{deal}", json={"stopLevel": nuevo})
                t.update(stop=nuevo, be=True)
                log(f"{NOMBRE['A']}: stop movido a la entrada")
                self.guardar(True)
            except ApiError as e:                               # muy cerca del precio: se reintenta cada minuto
                log(f"{NOMBRE['A']}: todavía no pude mover el stop ({e})")

    def vaciar(self, por_que="cierre del día", antes_de="9999"):
        for deal, t in list(self.d["intradia"].items()):
            if t["dia"] < antes_de:
                self.cerrar(deal, por_que)

    # ------------------------------------------------------------ el día
    def preparar_dia(self):
        """Estado del día. Si el bot arranca tarde, una ruptura que ya pasó se da por perdida."""
        hoy = self.reloj.ahora().date()
        if self.d.get("hoy", {}).get("dia") != str(hoy):
            self.d["hoy"] = {"dia": str(hoy), "ruptura": "espera", "pnl": 0.0, "no": R.por_que_no_operar(hoy), "revisado": []}
        self.d["hoy"].pop("rango", None)                          # al leerlo de nuevo se revisa si la ruptura ya pasó
        self.info = H.Info(self.api, EPIC, H.fx_converter(self.api))
        self.vaciar("cierre atrasado", antes_de=str(hoy))
        self.guardar()
        return self.d["hoy"]

    def con_ruptura(self, b, visto):
        h = self.d["hoy"]
        if h["ruptura"] != "espera" or not h.get("rango"):
            return
        mid = (visto[0] + visto[1]) / 2
        d = R.lado_ruptura(mid, *h["rango"])
        if d and not self.limite_diario():
            h["ruptura"] = "hecha"
            hi, lo = h["rango"]
            if not self.abrir("A", d, R.NIVELES[self.d["nivel"]][1], stop=lo if d > 0 else hi, visto=visto):
                h["ruptura"] = "no se pudo entrar"

    def con_noise(self, b, visto, B):
        mid = (visto[0] + visto[1]) / 2
        mia = next(((k, t) for k, t in self.d["intradia"].items() if t["est"] == "N"), None)
        if mia and R.noise_sale(mia[1]["dir"], mid, B):
            if not self.cerrar(mia[0], "volvió a la zona de ruido"):
                return
            mia = None
        if not mia and b <= R.NOISE_FIN and not self.limite_diario():
            d = R.noise_entra(mid, B)
            if d:
                self.abrir("N", d, R.NIVELES[self.d["nivel"]][2], dist=2 * B["atr"], visto=visto)

    def limite_diario(self):
        nv = R.NIVELES[self.d["nivel"]]
        if self.d["hoy"]["pnl"] > -3 * (nv[1] + nv[2]) * self.d["peak"] * R.freno(0, nv[3]):
            return False
        if not self.d["hoy"].get("parado"):
            self.d["hoy"]["parado"] = True
            self.aviso("límite de pérdida del día: hoy no abro más operaciones intradía")
        return True

    def leer_rango(self):
        h = self.d["hoy"]
        b = min(self.minuto(), R.CIERRE)
        M, real = self.dia(b)
        r = R.rango_apertura(M, real)
        if r is None:
            h["ruptura"] = "sin datos del rango"
            self.aviso("faltan velas de 09:00 a 09:30: hoy no hay ruptura")
        else:
            h["rango"] = r
            # la revisión de este mismo minuto ya se fue si el bot llegó tarde; se cuenta como perdida
            if h["ruptura"] == "espera" and (b > R.ULTIMA_RUPTURA or R.ruptura_previa(M, *r, b + 1)):
                h["ruptura"] = "perdida (el bot no estaba)" if b <= R.ULTIMA_RUPTURA else "sin ruptura"
        self.guardar()

    def leer_ruido(self):
        ahora = self.reloj.ahora()
        hoy = ahora.normalize()                               # cortes a medianoche: a media sesión se pierde una vela y con ella el día
        v = pd.concat([self.velas("MINUTE_30", hoy - pd.DateOffset(days=a), hoy - pd.DateOffset(days=z)) for a, z in ((28, 14), (14, 0))])
        p = R.ruido(v[~v.index.duplicated()], ahora.date())
        if p is None:
            self.aviso("faltan velas para calcular el ruido: hoy no hay Noise")
        self.d["hoy"]["ruido"] = {**p, "sig": {str(k): x for k, x in p["sig"].items()}} if p else {"sig": {}}

    def sesion(self, fin):
        """Opera hasta `fin` o hasta quedar sin posiciones después de las 15:55. True si el día ya terminó."""
        h = self.preparar_dia()
        t0 = pd.Timestamp(self.reloj.ahora().date(), tz=R.NY) + pd.Timedelta(hours=8)
        if h["no"]:
            log("Hoy no hay intradía:", h["no"])
            self.vaciar("cierre atrasado")
            return True
        while True:
            ahora = self.reloj.ahora()
            b = int((ahora - t0).total_seconds() // 60) + 1            # siguiente minuto exacto
            if t0 + pd.Timedelta(minutes=b) >= fin and b < R.CIERRE:
                return False
            if b < R.APERTURA - 2:                                      # temprano: esperar y hacer lo de Hydra
                self.reloj.dormir_hasta(min(t0 + pd.Timedelta(minutes=R.APERTURA - 2), fin, ahora + pd.Timedelta(minutes=30)))
                self.intentar(self.hydra)
                self.publicar()
                continue
            try:
                self.tick(t0, b)
            except (ApiError, KeyError, ValueError) as e:
                self.aviso(f"error a las {t0 + pd.Timedelta(minutes=b):%H:%M}: {str(e)[:150]}")
                h.pop("rango", None)                              # si la falla tapó una ruptura, no se persigue tarde
                self.reloj.dormir_hasta(t0 + pd.Timedelta(minutes=b, seconds=5))
            self.publicar()
            if b >= R.CIERRE and not self.d["intradia"]:
                return True
            if b >= R.CIERRE + 50:
                self.aviso("quedó una posición intradía sin cerrar; la próxima corrida lo intenta de nuevo")
                return True

    def tick(self, t0, b):
        """Prepara lo que se pueda antes del minuto exacto `b`, decide en ese instante y luego hace el mantenimiento."""
        h, B, exacto = self.d["hoy"], None, t0 + pd.Timedelta(minutes=b)
        noise = b % 30 == 0 and R.NOISE_INI <= b <= R.NOISE_FIN and b not in h["revisado"]
        ruptura = b % 5 == 0 and R.APERTURA < b <= R.ULTIMA_RUPTURA and h["ruptura"] == "espera"
        if noise or ruptura:
            if ruptura and not h.get("rango"):
                self.leer_rango()
            if noise:
                if "ruido" not in h:
                    self.leer_ruido()
                self.reloj.dormir_hasta(exacto - pd.Timedelta(seconds=6))
                M, _ = self.dia(b)
                ru = h["ruido"]
                B = R.bandas(M, {**ru, "sig": {int(k): v for k, v in ru["sig"].items()}}, b) if ru.get("previo") else None
            self.sincronizar()
        self.reloj.dormir_hasta(exacto)
        tarde = (self.reloj.ahora() - exacto).total_seconds()
        if b >= R.CIERRE:
            self.sincronizar()
            return self.vaciar()
        if (noise or ruptura) and tarde > 20:
            self.aviso(f"llegué {tarde:.0f} segundos tarde a la revisión de las {exacto:%H:%M}: no entro")
            if ruptura:
                h.pop("rango", None)                          # obliga a revisar si la ruptura ya pasó
        elif noise or ruptura:
            visto = self.precio()
            if ruptura:
                self.con_ruptura(b, visto)
            if noise:
                h["revisado"].append(b)
                if B:
                    self.con_noise(b, visto if not ruptura else self.precio(), B)
        self.sincronizar()
        self.mover_stop(b)
        if b == R.APERTURA + 1 and not h.get("rango"):
            self.leer_rango()
        if b == R.APERTURA + 3 and "ruido" not in h:
            self.leer_ruido()
        if b % 60 == 13:
            self.intentar(self.hydra)
            self.intentar(self.resumen)

    def intentar(self, fn):
        try:
            fn()
        except (ApiError, KeyError, ValueError) as e:
            self.aviso(f"{fn.__name__}: {str(e)[:150]}")

    # ------------------------------------------------------------ la parte de Hydra
    def hydra(self):
        """Mismas reglas y mismo orden que Hydra, con su capital multiplicado por la escala del nivel."""
        st, api = self.st, self.api
        hoy_utc = self.reloj.ahora().tz_convert("UTC").tz_localize(None)
        faltan = [m for m in H.MARKETS if self.d["hydra_hecho"].get(m[1]) != str(hoy_utc.date())]
        if not faltan:
            return
        cap = self.capital()
        nv, fr = self.escala(cap)
        vivas = self.posiciones()
        pend = st.d.pop("pending", None)
        if pend:
            conocidas = {*st.d["positions"], *self.d["intradia"]}
            for i, p in vivas.items():
                q = p["position"]
                if i not in conocidas and p["market"]["epic"] == pend["epic"] and abs(q["size"] - pend["size"]) < 1e-9:
                    st.d["positions"][i] = {**pend, "entry": q["level"], "group": pend["group"] or i}
                    log(f"Hydra: recuperada la orden de {pend['name']} que quedó sin registrar")
                    break
            self.guardar()
        for i, t in list(st.d["positions"].items()):
            if i in vivas:
                continue
            px = H.manual_close_price(api, t, st.d.get("last_seen"))
            fue_stop = px is None
            px = t["stop"] if fue_stop else px
            H.record_close(st, i, t, px, t["dir"] * (px - t["entry"]) * t["size"] * t["vpp"],
                           "stop" if fue_stop else "cerrada a mano (fuera del bot)", learn=fue_stop)
        # curva propia de Hydra, para su freno interno (medio riesgo si cae más de 20%)
        total = self.ganado_hydra()
        total += sum(p["position"].get("upl", 0) for i, p in vivas.items() if i in st.d["positions"])
        base = self.d.get("h_base") or cap * nv[0]
        self.d["h_idx"] = max(self.d["h_idx"] * (1 + (total - self.d.get("h_total", 0.0)) / base), .01)
        self.d["h_peak"] = max(self.d["h_peak"], self.d["h_idx"])
        self.d.update(h_total=total, h_base=cap * nv[0])
        freno_h = .5 if 1 - self.d["h_idx"] / self.d["h_peak"] > H.DD_BRAKE else 1.0

        fx, todo = H.fx_converter(api), []
        for name, epic, cls in faltan:
            try:
                df = H.daily_bars(api, epic, hoy_utc, cls)
                info = H.Info(api, epic, fx)
            except (ApiError, KeyError) as e:
                log(f"Hydra {name}: no disponible ({str(e)[:100]})")
                continue
            if len(df) < 300 or info.status != "TRADEABLE":
                continue
            bar = str(df.index[-1].date())
            if self.d["last_bar"].get(epic) != bar:
                todo.append(dict(name=name, epic=epic, cls=cls, df=df, r=H.indicators(df).iloc[-1], info=info, bar=bar))
            self.d["hydra_hecho"][epic] = str(hoy_utc.date())
        ctx = dict(api=api, st=st, equity=cap * nv[0], risk_pct=HYDRA_RIESGO, heat_pct=HYDRA_CALOR, lev=HYDRA_LEV, brake=fr * freno_h,
                   n_mk=len(H.MARKETS), dry=False)
        for m in todo:
            H.manage_positions(ctx, m)
        for m in todo:
            for code in ("D", "T"):
                g = [t for t in st.d["positions"].values() if t["epic"] == m["epic"] and t["strat"] == code]
                if not g:
                    continue
                n, d = max(t.get("unit") or 1 for t in g), g[0]["dir"]
                if n < H.PYR_MAX and d * (m["r"].c - g[0]["last_add"]) >= H.PYR_STEP * g[0]["atr0"] \
                        and self.abrir_hydra(ctx, m, code, d, group=g[0]["group"], unit=n + 1):
                    for t in g:
                        t["last_add"] = float(m["r"].c)
        for m in todo:
            for code, (fn, _, _) in H.STRATS.items():
                if not any(t["epic"] == m["epic"] and t["strat"] == code for t in st.d["positions"].values()):
                    sig = fn(m["r"], m["cls"])
                    if sig:
                        self.abrir_hydra(ctx, m, code, sig[0])
        for m in todo:
            self.d["last_bar"][m["epic"]] = m["bar"]
        self.d["last_seen"] = hoy_utc.strftime("%Y-%m-%dT%H:%M:%S")
        self.guardar(bool(todo))
        if todo:
            log(f"Hydra: {len(todo)} mercados revisados, {len(st.d['positions'])} posiciones abiertas")

    def abrir_hydra(self, ctx, m, code, d, **kw):
        """Aplica el tope de tamaño total por grupo (índices y petróleo / cripto) antes de abrir."""
        g = {"index": "riesgo", "energy": "riesgo", "crypto": "crypto"}.get(m["cls"])
        lev = HYDRA_LEV
        if g:
            clase = {n: c for n, _, c in H.MARKETS}
            usado = sum(t["size"] * t["entry"] * t["vpp"] for t in self.st.d["positions"].values()
                        if {"index": "riesgo", "energy": "riesgo", "crypto": "crypto"}.get(clase[t["name"]]) == g)
            libre = HYDRA_TOPE[g] - usado / ctx["equity"]
            if libre <= .02:
                log(f"Hydra {m['name']} {code}: señal ignorada, tope de tamaño del grupo")
                return False
            lev = min(lev, libre * max(1, ctx["n_mk"] / 4))
        return H.open_position({**ctx, **m, "lev": lev}, code, d, **kw)

    def ganado_hydra(self):
        intradia = {NOMBRE["A"], NOMBRE["N"]}
        p = os.path.join(self.st.folder, "journal.csv")
        return sum(float(r[7]) for r in list(csv.reader(open(p)))[1:] if r[2] not in intradia) if os.path.exists(p) else 0.0

    # ------------------------------------------------------------ resumen
    def puede_subir(self, cap):
        """Condiciones acordadas con el dueño: 3 meses en el nivel, ganando, y caída menor a la mitad del límite."""
        n = self.d["nivel"]
        dias = (self.reloj.ahora().date() - pd.Timestamp(self.d["desde"]).date()).days
        c = [("3 meses en el nivel", dias >= 90, f"{dias} días"),
             ("va ganando desde que entró", cap > self.d["cap_desde"], f"{cap / self.d['cap_desde'] - 1:+.1%}"),
             ("caída menor a la mitad del límite", 1 - cap / self.d["peak"] < R.NIVELES[n][3] / 2, f"{1 - cap / self.d['peak']:.1%} de {R.NIVELES[n][3] / 2:.0%}")]
        return c

    def resumen(self):
        cap = self.capital()
        self.d["peak"] = max(self.d["peak"], cap)
        ahora, vivas = self.reloj.ahora(), self.posiciones()
        hoy = str(ahora.date())
        hist = self.d["history"]
        if hist and hist[-1][0] == hoy:
            hist[-1] = [hoy, round(cap, 2)]
        else:
            hist.append([hoy, round(cap, 2)])
        n, caida = self.d["nivel"], 1 - cap / self.d["peak"]
        nv = R.NIVELES[n]
        c = self.puede_subir(cap)
        L = [f"# Apertura: estado al {ahora.tz_convert('UTC'):%Y-%m-%d %H:%M} UTC", "",
             f"- Cuenta: Capital.com DEMO | **nivel {n}** desde el {self.d['desde']}",
             f"- Capital: **${cap:,.2f}** ({cap / self.d['start'] - 1:+.1%} desde ${self.d['start']:,.0f})",
             f"- Caída desde el máximo: {caida:.1%} (límite del nivel {nv[3]:.0%})" + ({.5: " | freno: medio tamaño", .25: " | freno: un cuarto del tamaño"}.get(R.freno(caida, nv[3]), "")),
             f"- Lo esperado en un año en este nivel: {R.ESPERADO[n][0]:+d}%, o {R.ESPERADO[n][1]:+d}% si la ventaja real es la mitad; caída típica {R.ESPERADO[n][2]}%"]
        if n < len(R.NIVELES) - 1:
            L += ["", f"## ¿Listo para el nivel {n + 1}? {'**Sí, cuando el dueño lo pida**' if all(x[1] for x in c) else 'Todavía no'}", ""]
            L += [f"- {'✅' if ok else '⬜'} {txt}: {v}" for txt, ok, v in c]
        h = self.d.get("hoy", {})
        L += ["", "## Hoy en US100", "", f"- {h['dia']}: " + (f"sin intradía ({h['no']})" if h.get("no") else f"ruptura: {h['ruptura']}; resultado intradía cerrado ${h['pnl']:+,.2f}")] if h else []
        L += ["", "## Posiciones abiertas", "", "| Mercado | Estrategia | Dirección | Entrada | Stop | Ganancia |", "|---|---|---|---|---|---|"]
        for i, p in vivas.items():
            t = self.d["intradia"].get(i) or self.d["positions"].get(i)
            q = p["position"]
            quien = NOMBRE[t.get("est") or t["strat"]] if t else "**no la abrió el bot**"
            L.append(f"| {p['market']['epic']} | {quien} | {'compra' if q['direction'] == 'BUY' else 'venta'} | {q['level']} | {q.get('stopLevel', '')} | ${q.get('upl', 0):+,.2f} |")
        p = os.path.join(self.st.folder, "journal.csv")
        filas = list(csv.reader(open(p)))[1:] if os.path.exists(p) else []
        L += ["", "## Cómo va cada estrategia contra el backtest", "", "| Estrategia | Trades | Aciertos | Resultado | R medio | R esperado | Tamaño |", "|---|---|---|---|---|---|---|"]
        for k in "ANDTM":
            f = [r for r in filas if r[2] == (NOMBRE[k] if k in "AN" else k)]
            if not f:
                continue
            m, z = R.vigilancia(k, self.d["erres"][k]) if k in "AN" else (None, None)
            L.append(f"| {NOMBRE[k]} | {len(f)} | {sum(float(r[7]) > 0 for r in f) / len(f):.0%} | ${sum(float(r[7]) for r in f):+,.2f} | {sum(float(r[8]) for r in f) / len(f):+.2f} | "
                     + (f"{R.BASE[k][0]:+.2f} | {'normal' if m == 1 else 'reducido x' + str(m)} |" if k in "AN" else "- | según su propio aprendizaje |"))
        if self.d["ejecucion"]:
            e = self.d["ejecucion"]
            L += ["", f"Ejecución ({len(e)} entradas): spread medio {sum(x[1] for x in e) / len(e):.2f} y deslizamiento medio {sum(x[2] for x in e) / len(e):+.2f} puntos base "
                      "(el backtest supone 0.80 de spread; con 1 punto base extra la ruptura pierde más de la mitad de su ventaja)."]
        if filas:
            L += ["", "## Últimos trades", "", "| Fecha | Mercado | Estrategia | Resultado | R | Motivo |", "|---|---|---|---|---|---|"]
            L += [f"| {r[0]} | {r[1]} | {NOMBRE.get(r[2], r[2])} | ${float(r[7]):+,.2f} | {r[8]} | {r[9]} |" for r in reversed(filas[-20:])]
        if self.d["avisos"]:
            L += ["", "## Avisos", ""] + [f"- {a}: {b}" for a, b in reversed(self.d["avisos"])]
        open(os.path.join(self.st.folder, "STATUS.md"), "w").write("\n".join(L) + "\n")
        self.guardar(True)
        self.publicar()


def seguir(v):
    """Le dice al workflow si debe lanzar otro trabajo (el día no ha terminado)."""
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"seguir={'si' if v else 'no'}\n")


def main(reloj=None, api=None):
    k, u, p = (os.environ.get(x, "").strip() for x in ("APERTURA_API_KEY", "APERTURA_IDENTIFIER", "APERTURA_API_PASSWORD"))
    seguir(False)
    if not (k and u and p):
        log("Faltan las llaves de la segunda cuenta demo (ver trading-bot/apertura/GUIA.md). No hago nada.")
        return
    if os.environ.get("MISMO_USUARIO") == "true":
        sys.exit("Las llaves son del mismo usuario que Hydra: no opero nada para no interferir. Usa una cuenta con otro correo.")
    reloj = reloj or Reloj()
    bot = Bot(api or Cuenta(k, u, p), H.State(os.environ.get("STATE_DIR", "state")), reloj)
    bot.iniciar(u, float(os.environ.get("APERTURA_INICIO") or 5000))
    bot.recuperar()
    bot.sincronizar()
    bot.revisar_nivel()
    bot.intentar(bot.hydra)
    ahora = reloj.ahora()
    abre = ahora.weekday() < 5 and 3.5 <= ahora.hour + ahora.minute / 60 < 15.9
    if abre:
        seguir(True)
        fin = bot.sesion(R.relevo(ahora))
        seguir(not fin)
    elif bot.d["intradia"]:                                   # algo quedó abierto de un trabajo que se cayó
        bot.info = H.Info(bot.api, EPIC, H.fx_converter(bot.api))
        if bot.info.status == "TRADEABLE":
            bot.vaciar("cierre atrasado")
    bot.resumen()
    log("Listo.")


if __name__ == "__main__":
    main()
