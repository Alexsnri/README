"""La parte de Hydra dentro de Apertura, con precios diarios reales: topes, escala y registro. Uso: python hydra.py YAHOO"""
import contextlib
import io
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from corredor import A, Corredor
from backtest import load

FILES = {"EURUSD": "EURUSDX", "GBPUSD": "GBPUSDX", "USDJPY": "USDJPYX", "AUDUSD": "AUDUSDX", "USDCAD": "USDCADX", "GOLD": "GCF", "SILVER": "SIF",
         "OIL_CRUDE": "CLF", "US500": "GSPC", "US100": "NDX", "US30": "DJI", "DE40": "GDAXI", "BTCUSD": "BTC-USD"}
GRUPO = {"index": "riesgo", "energy": "riesgo", "crypto": "crypto"}
CLASE = {e: c for _, e, c in A.H.MARKETS}


def corre(x):
    nivel, a = x
    datos = {e: load(f"{sys.argv[1]}/{f}.json") for e, f in FILES.items()}
    dias = pd.bdate_range(f"{a}-01-03", f"{a}-12-20")
    nada = pd.DataFrame({k: [1.0] for k in "ohlc"}, index=[pd.Timestamp("2000-01-01", tz=A.R.NY)])
    c = Corredor(nada, f"{dias[0].date()} 01:00", diarias=datos)
    c.mid = lambda epic="US100": Corredor.mid(c, epic) if epic != "US100" else float(datos["US100"].c.iloc[max(0, datos["US100"].index.searchsorted(c.t.tz_convert("UTC").tz_localize(None).normalize()) - 1)])
    velas = c._velas
    c._velas = lambda e, p: velas(e, p) if p["resolution"] == "DAY" else [
        (t.strftime("%Y-%m-%dT%H:%M:%S"), tuple(z)) for t, z in zip(datos[e].index, datos[e][list("ohlc")].to_numpy(float)) if pd.Timestamp(p["from"]).normalize() <= t < c.t.tz_convert("UTC").tz_localize(None).normalize()]
    t = tempfile.mkdtemp()
    json.dump({"nivel": nivel, "pedido": 1}, open(t + "/n", "w"))
    b = A.Bot(c, A.H.State(t), c, t + "/n")
    tope, riesgo, malos = 0, [], []
    with contextlib.redirect_stdout(io.StringIO()):
        b.iniciar("x", 50000)
        b.revisar_nivel()
        for d in dias:
            c.t = pd.Timestamp(d, tz=A.R.NY) + pd.Timedelta(hours=1)
            for k, p in list(c.pos.items()):                       # stops con la vela de ayer
                h = datos[p["epic"]]
                q = h[h.index < pd.Timestamp(d)].iloc[-1]
                if q.name >= p["t0"].tz_localize(None).normalize() and p["dir"] * ((q.l if p["dir"] > 0 else q.h) - p["stop"]) <= 0:
                    c._cierra(k, p["stop"])
            b.hydra()
            n = c.ordenes
            b.hydra()                                              # segunda corrida del día: no hace nada
            malos += [d] if c.ordenes != n else []
            cap = b.capital() * A.R.NIVELES[nivel][0]
            uso = {}
            for p in c.pos.values():
                g = GRUPO.get(CLASE[p["epic"]])
                uso[g] = uso.get(g, 0) + p["size"] * p["level"]
            tope = max([tope] + [uso.get(g, 0) / cap / A.HYDRA_TOPE[g] for g in A.HYDRA_TOPE])
            riesgo.append(sum(x["risk"] for x in b.st.d["positions"].values()) / cap)
            malos += [("registro", d)] if set(c.pos) != set(b.st.d["positions"]) else []
        b.resumen()
    j = pd.read_csv(t + "/journal.csv")
    return nivel, a, c.ordenes, len(j), b.capital() / 50000 - 1, tope, max(riesgo), malos, abs(50000 + j.resultado_usd.sum() + sum(c.upl(p) for p in c.pos.values()) - b.capital()) / 50000, [x for x in b.d["avisos"] if "petición" not in x[1]]


if __name__ == "__main__":
    ok = True
    with ProcessPoolExecutor(4) as ex:
        for nv, a, n, cerr, g, tope, rg, malos, dif, av in ex.map(corre, [(0, 2024), (5, 2025)]):
            bien = n > 20 and tope <= 1.1 and rg <= .40 and not malos and dif < .01 and not av
            ok &= bien
            print(f"[{'OK' if bien else 'FALLA'}] nivel {nv} año {a}: {n} órdenes, {cerr} cerradas, {g:+.1%} de la cuenta | uso máximo del tope {tope:.0%} | riesgo abierto máximo {rg:.0%} de su parte | descuadre {dif:.2%} | {malos[:3]} {av[:2]}")
    print("TODO BIEN" if ok else "HAY FALLAS")
    sys.exit(not ok)
