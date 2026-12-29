"""Corredor simulado con reloj falso: repite velas reales de 1 minuto de US100 y ejecuta stops como el backtest."""
import itertools
import os
import sys

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(AQUI, ".."), os.path.join(AQUI, "..", "..", "lab"), os.path.join(AQUI, "..", "..", "..", "backtest")]
import apertura as A  # noqa: E402

SPB = 0.64 * 1.25e-4
f = lambda t: t.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%S")


class Corredor:
    """Hace de reloj y de API a la vez: al avanzar el reloj se revisan los stops de cada minuto que pasó."""

    def __init__(self, velas, inicio, saldo=1000.0, diarias=None, tarda=0.0, exacto=False):
        self.v, self.t = velas, pd.Timestamp(inicio, tz="America/New_York")
        self.M, self.ix = velas[["o", "h", "l", "c"]].to_numpy(float), velas.index
        self.i = int(self.ix.searchsorted(self.t))
        self.saldo, self.pos, self.conf, self.n = saldo, {}, {}, itertools.count(1)
        self.cobertura, self.cierres, self.diarias, self.tarda = False, [], diarias or {}, tarda
        self.exacto = exacto        # el precio visto en el minuto exacto es el cierre anterior, como decide el backtest
        self.falla, self.v30, self.cuenta, self.ordenes = None, None, "123", 0

    # reloj
    def ahora(self):
        return self.t

    def dormir_hasta(self, t):
        if t <= self.t:
            return
        while self.i < len(self.ix) and self.ix[self.i] + pd.Timedelta(minutes=1) <= t:
            for k, p in list(self.pos.items()):
                if p["epic"] == "US100":
                    self._stop(k, p, *self.M[self.i])
            self.i += 1
        self.t = t

    def _stop(self, k, p, o, h, l, c):
        d, sp = p["dir"], SPB * o
        if d * (o - d * sp / 2 - p["stop"]) <= 0:
            self._cierra(k, o - d * sp)
        elif d * ((l - sp / 2 if d > 0 else h + sp / 2) - p["stop"]) <= 0:
            self._cierra(k, p["stop"] - d * sp / 2)

    def _cierra(self, k, px):
        p = self.pos.pop(k)
        self.saldo += p["dir"] * (px - p["level"]) * p["size"]
        self.cierres.append({**p, "px": px, "t1": self.t})
        return px

    def mid(self, epic="US100"):
        if epic != "US100" and epic in self.diarias:
            d = self.diarias[epic]
            return float(d["c"].iloc[max(0, d.index.searchsorted(self.t.tz_convert("UTC").tz_localize(None).normalize()) - 1)])
        if self.exacto and self.t.second < 5 and self.i:
            return self.M[self.i - 1, 3]
        return self.M[min(self.i, len(self.M) - 1), 0]

    def upl(self, p):
        m = self.mid(p["epic"])
        return p["dir"] * (m - p["dir"] * SPB * m / 2 - p["level"]) * p["size"]

    # API
    def login(self):
        pass

    def confirm(self, ref):
        return self.conf.get(ref, {})

    def req(self, metodo, ruta, params=None, json=None):
        if self.falla:
            self.falla(self, metodo, ruta, json)
        self.t += pd.Timedelta(seconds=self.tarda)
        x = ruta.strip("/").split("/")
        if ruta == "/accounts":
            u = sum(self.upl(p) for p in self.pos.values())
            return {"accounts": [{"accountId": self.cuenta, "preferred": True, "balance": {"balance": self.saldo + u, "profitLoss": u}}]}
        if ruta == "/accounts/preferences":
            if metodo == "PUT":
                self.cobertura = json["hedgingMode"]
            return {"hedgingMode": self.cobertura}
        if ruta == "/accounts/topUp":
            self.saldo += json["amount"]
            return {}
        if x[0] == "markets":
            if x[1] != "US100" and x[1] not in self.diarias:
                raise A.ApiError("404")
            m = self.mid(x[1])
            return {"instrument": {"lotSize": 1, "currency": "USD"},
                    "dealingRules": {"minDealSize": {"value": .001}, "minSizeIncrement": {"value": .001}, "maxDealSize": {"value": 1e7}},
                    "snapshot": {"marketStatus": "TRADEABLE", "bid": m * (1 - SPB / 2), "offer": m * (1 + SPB / 2), "decimalPlacesFactor": 5}}
        if x[0] == "prices":
            return {"prices": [{"snapshotTimeUTC": t, **{k: {"bid": z * (1 - SPB / 2), "ask": z * (1 + SPB / 2)}
                                                         for k, z in zip(("openPrice", "highPrice", "lowPrice", "closePrice"), fila)}}
                               for t, fila in self._velas(x[1], params)]}
        if ruta == "/positions" and metodo == "GET":
            return {"positions": [{"position": {"dealId": k, "size": p["size"], "level": p["level"], "stopLevel": p["stop"], "upl": self.upl(p),
                                                "direction": "BUY" if p["dir"] > 0 else "SELL"}, "market": {"epic": p["epic"]}} for k, p in self.pos.items()]}
        if ruta == "/positions":
            d, m, k = 1 if json["direction"] == "BUY" else -1, self.mid(json["epic"]), f"D{next(self.n)}"
            self.ordenes += 1
            self.pos[k] = dict(epic=json["epic"], dir=d, size=json["size"], level=m * (1 + d * SPB / 2), stop=json["stopLevel"], t0=self.t, dist=None)
            self.pos[k]["dist"] = d * (self.pos[k]["level"] - json["stopLevel"])
            self.conf[k] = {"dealStatus": "ACCEPTED", "affectedDeals": [{"dealId": k}], "level": self.pos[k]["level"]}
            return {"dealReference": k}
        if x[1] not in self.pos:
            raise A.ApiError("404 posición inexistente")
        if metodo == "PUT":
            self.pos[x[1]]["stop"] = json["stopLevel"]
            return {}
        if metodo == "DELETE":
            p = self.pos[x[1]]
            m = self.mid(p["epic"])
            self.conf[x[1] + "c"] = {"dealStatus": "ACCEPTED", "level": self._cierra(x[1], m * (1 - p["dir"] * SPB / 2))}
            return {"dealReference": x[1] + "c"}
        raise RuntimeError(ruta)

    def _velas(self, epic, p):
        if p["resolution"] == "DAY":
            if epic not in self.diarias:
                raise A.ApiError("404")
            d = self.diarias[epic]
            d = d[d.index < self.t.tz_convert("UTC").tz_localize(None).normalize()].iloc[-1000:]
            return [(t.strftime("%Y-%m-%dT%H:%M:%S"), tuple(z)) for t, z in zip(d.index, d[["o", "h", "l", "c"]].to_numpy(float))]
        if epic != "US100":
            return []
        a, b = (pd.Timestamp(p[k], tz="UTC").tz_convert("America/New_York") for k in ("from", "to") if k in p) if "to" in p else (pd.Timestamp(p["from"], tz="UTC").tz_convert("America/New_York"), self.t)
        b = min(b, self.t)
        if p["resolution"] == "MINUTE_30":
            if self.v30 is None:
                self.v30 = self.v.resample("30min").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
            d = self.v30[(self.v30.index >= a) & (self.v30.index + pd.Timedelta(minutes=30) <= b)]
        else:
            i, j = self.ix.searchsorted(a), min(self.ix.searchsorted(b, side="right"), self.i)
            # la vela en curso existe con lo que va del minuto: a falta de segundos, se da completa solo si ya va a cerrar
            j += int(self.t.second >= 50 and j == self.i and self.i < len(self.ix) and b >= self.ix[self.i])
            d = self.v.iloc[i:j]
        assert len(d) <= 1000, "pide más velas de las que da la API"
        return [(f(t), tuple(z)) for t, z in zip(d.index, d[["o", "h", "l", "c"]].to_numpy(float))]
