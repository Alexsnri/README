"""El bot en vivo, minuto a minuto, contra el simulador del backtest. Uso: python paridad.py DATOS AÑO [vivo|exacto]
DATOS es la carpeta de lab/histdata.py. Parte el año en 4 trimestres en paralelo (menos de un minuto).
"exacto": el precio de decisión es el cierre anterior, como en el backtest; deben salir los mismos trades.
"vivo": decide y entra con el precio del instante, como en la realidad; cambian algunos trades al borde."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from corredor import SPB, A, Corredor
from decide_dev import prepare
from engine import load_1m, noise, orb

R = A.R


def trimestre(q):
    datos, a, exacto = sys.argv[1], int(sys.argv[2]), sys.argv[3:] == ["exacto"]
    ini = pd.Timestamp(a, 3 * q + 1, 1)
    fin, antes = ini + pd.DateOffset(months=3), str((ini - pd.Timedelta(days=45)).date())
    v = load_1m(datos, "NSXUSD")
    v = v[(v.index >= antes) & (v.index < str(fin.date()))]
    days, X, tr, prep = prepare(datos, "US100", antes, str(fin.date()))
    Z, esp = np.zeros(len(days), np.int8), {}
    for k, fn, per, args in (("A", orb, 2, (60, 90, 0, 0, 1, 1, 0)), ("N", noise, 12, (1.0, 2.0, *prep))):
        out = np.empty((len(days) * per, 4))
        fn(X, Z, SPB, *args, out)
        for i in np.nonzero(~np.isnan(out[:, 0]))[0]:
            d = days[i // per]
            if d >= ini:
                esp[(k, str(d.date()), int(out[i, 2]))] = (int(out[i, 1]), out[i, 0], int(out[i, 3]))
    fed = {str(pd.Timestamp(x.strip()).date()) for x in open(os.path.join(os.path.dirname(A.HERE), "lab", "fomc.txt"))}
    buenos = {str(d.date()) for d in days if d >= ini and R.dia_normal(d.date())} - fed
    esp = {k: x for k, x in esp.items() if k[1] in buenos}
    R.dias_fed = lambda: {pd.Timestamp(x).date() for x in fed}
    tmp = tempfile.mkdtemp()
    c = Corredor(v, f"{sorted(buenos)[0]} 09:20", saldo=1e6, exacto=exacto)
    json.dump({"nivel": 0, "pedido": 0}, open(tmp + "/nivel.json", "w"))
    bot = A.Bot(c, A.H.State(tmp), c, tmp + "/nivel.json")
    bot.hydra = lambda: None
    real = {}
    with contextlib.redirect_stdout(io.StringIO()):
        bot.iniciar("x", 1e6)
        for d in sorted(buenos):
            c.dormir_hasta(pd.Timestamp(f"{d} 09:20", tz=R.NY))
            assert bot.sesion(pd.Timestamp(f"{d} 23:00", tz=R.NY)) and not c.pos
            c.saldo, bot.d["peak"], bot.d["erres"] = 1e6, 1e6, {"A": [], "N": []}
    # la estrategia de cada cierre se toma del diario del bot (mismo orden de cierre dentro del día)
    J = pd.read_csv(tmp + "/journal.csv")
    m = lambda t: t.hour * 60 + t.minute - 480
    for z in c.cierres:
        g = J[(J.fecha == str(z["t0"].date())) & np.isclose(J.entrada, z["level"]) & np.isclose(J["tamano"], z["size"])]
        k = "A" if g.estrategia.iloc[0] == "Ruptura" else "N"
        real[(k, str(z["t0"].date()), m(z["t0"]))] = (z["dir"], z["dir"] * (z["px"] - z["level"]) / z["dist"], m(z["t1"]))
    avisos = [x for x in bot.d["avisos"] if "error" in x[1]]
    shutil.rmtree(tmp)
    return esp, real, len(buenos), avisos


if __name__ == "__main__":
    ok, exacto = True, sys.argv[3:] == ["exacto"]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(trimestre, range(4)))
    esp, real = ({k: v for r in res for k, v in r[i].items()} for i in (0, 1))
    for k in "AN":
        e, r = ({x: y for x, y in z.items() if x[0] == k} for z in (esp, real))
        comun = [x for x in e if x in r and e[x][0] == r[x][0]]
        dif = np.array([r[x][1] - e[x][1] for x in comun])
        igual = len(comun) / max(1, len(set(e) | set(r)))
        sr, se = sum(x[1] for x in r.values()), sum(x[1] for x in e.values())
        bien = igual > (.97 if exacto else .80) and np.abs(np.median(dif)) < .03
        ok &= bien
        print(f"[{'OK' if bien else 'FALLA'}] {A.NOMBRE[k]:8s} {sum(x[2] for x in res)} días | backtest {len(e)} trades {se:+.1f}R | bot {len(r)} trades {sr:+.1f}R | iguales {igual:.1%} | "
              f"diferencia por trade: mediana {np.median(dif):+.4f}R, p95 {np.quantile(np.abs(dif), .95):.3f}R")
        if os.environ.get("VER"):
            print("  solo backtest", [(x[1:], e[x]) for x in e if x not in r][:12], "\n  solo bot", [(x[1:], r[x]) for x in r if x not in e][:12])
    errores = [x for r in res for x in r[3]]
    print("  errores:", errores[:5])
    print("TODO BIEN" if ok and not errores else "HAY FALLAS")
    sys.exit(not ok or bool(errores))
