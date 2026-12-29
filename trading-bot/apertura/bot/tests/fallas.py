"""Qué hace el bot cuando algo sale mal. Usa precios inventados, no necesita datos. Uso: python fallas.py"""
import contextlib
import io
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd
from corredor import A, Corredor

R, NY = A.R, "America/New_York"
HOY = "2027-03-10"                    # miércoles normal, sin Fed
malas = 0


def velas(camino, hoy=HOY):
    """35 días de ruido suave y hoy el camino pedido {minuto desde las 08:00: precio}."""
    g, partes = np.random.default_rng(1), []
    for d in pd.bdate_range(pd.Timestamp(hoy) - pd.Timedelta(days=40), hoy):
        t = pd.date_range(d + pd.Timedelta(hours=8), periods=540, freq="min", tz=NY)
        if str(d.date()) == hoy:
            p = np.interp(np.arange(541), *zip(*sorted(camino.items())))
        else:
            p = 20000 * np.exp(np.cumsum(np.r_[0, g.normal(0, 1.5e-4, 540)]))
        o, c = p[:-1], p[1:]
        partes.append(pd.DataFrame({"o": o, "h": np.maximum(o, c) + 1, "l": np.minimum(o, c) - 1, "c": c}, index=t))
    return pd.concat(partes)


# rango 19980-20020, ruptura arriba a las 09:35-09:40, llega a +1R y sigue subiendo
SUBE = {0: 20000, 60: 20000, 70: 20020, 80: 19980, 90: 20000, 98: 20040, 130: 20140, 475: 20300, 540: 20300}
REGRESA = {**SUBE, 130: 20140, 200: 19900, 475: 19900, 540: 19900}      # va a favor y se devuelve


def nuevo(camino=SUBE, hora="09:10", nivel=0, hoy=HOY, carpeta=None, corredor=None, **kw):
    c = corredor or Corredor(velas(camino, hoy), f"{hoy} {hora}", **kw)
    t = carpeta or tempfile.mkdtemp()
    if not os.path.exists(t + "/nivel.json"):
        json.dump({"nivel": nivel, "pedido": 1}, open(t + "/nivel.json", "w"))
    b = A.Bot(c, A.H.State(t), c, t + "/nivel.json")
    b.hydra = lambda: None
    b.iniciar("correo@x", 5000)
    b.recuperar()
    b.sincronizar()
    b.revisar_nivel()
    b.t = t
    return b, c


def dia(b, c, hasta="23:00"):
    return b.sesion(pd.Timestamp(f"{c.t.date()} {hasta}", tz=NY))


def rupturas(c):
    return [x for x in c.cierres if x["t0"].hour * 60 + x["t0"].minute < 600]


def caso(nombre):
    def deco(fn):
        global malas
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                fn()
            print("[OK]", nombre)
        except (AssertionError, Exception) as e:  # noqa: B014
            malas += 1
            print("[FALLA]", nombre, "|", type(e).__name__, e, "\n", out.getvalue()[-1500:])
    return deco


def sale(fn, texto):
    try:
        fn()
    except SystemExit as e:
        assert texto in str(e), e
        return
    raise AssertionError("no se negó")


@caso("día normal: una ruptura, stop a la entrada, todo cerrado a las 15:55 y riesgo de 0.5%")
def _():
    b, c = nuevo()
    assert dia(b, c) and not c.pos and not b.d["intradia"]
    x = rupturas(c)
    assert len(x) == 1 and x[0]["dir"] == 1, x
    assert abs(x[0]["size"] * x[0]["dist"] / 5000 - .005) < .0002, x[0]
    assert abs(x[0]["stop"] - x[0]["level"]) < 1e-3 and x[0]["t1"].strftime("%H:%M") == "15:55"
    assert abs(b.d["start"] - 5000) < 1 and not b.d["avisos"]
    b.resumen()
    assert "nivel 0" in open(b.t + "/STATUS.md").read()


@caso("va a favor y se devuelve: sale en la entrada, no pierde el riesgo completo")
def _():
    b, c = nuevo(REGRESA)
    dia(b, c)
    x = rupturas(c)[0]
    assert abs(x["px"] - x["level"]) < 3 and x["t1"].hour < 12, x


@caso("orden ejecutada pero sin respuesta: la encuentra y no la duplica")
def _():
    def f(c, m, r, j):
        if m == "POST" and r == "/positions":
            c.falla = None
            c.req(m, r, json=j)
            raise A.ApiError("orden sin respuesta: Timeout")
    b, c = nuevo()
    c.falla = f
    dia(b, c)
    assert len(rupturas(c)) == 1 and c.ordenes == len(c.cierres) and rupturas(c)[0]["t1"].strftime("%H:%M") == "15:55"


@caso("orden que nunca llegó: no la persigue ni la repite")
def _():
    def f(c, m, r, j):
        if m == "POST" and r == "/positions":
            c.falla = None
            raise A.ApiError("orden sin respuesta: Timeout")
    b, c = nuevo()
    c.falla = f
    dia(b, c)
    assert not rupturas(c) and b.d["hoy"]["ruptura"] == "no se pudo entrar"


@caso("la computadora se apaga justo al mandar la orden: la siguiente corrida la reconoce y la maneja")
def _():
    class Apagon(BaseException):
        pass

    def f(c, m, r, j):
        if m == "POST" and r == "/positions":
            c.falla = None
            c.req(m, r, json=j)
            raise Apagon
    b, c = nuevo()
    c.falla = f
    try:
        dia(b, c)
        raise AssertionError
    except Apagon:
        pass
    c.dormir_hasta(c.t + pd.Timedelta(minutes=3))
    b2, _c = nuevo(carpeta=b.t, corredor=c)
    assert len(b2.d["intradia"]) == 1
    assert dia(b2, c) and len(rupturas(c)) == 1 and not c.pos


@caso("arranca tarde, después de la ruptura: la da por perdida")
def _():
    b, c = nuevo(hora="10:07")
    dia(b, c)
    assert "perdida" in b.d["hoy"]["ruptura"] and not rupturas(c), b.d["hoy"]


@caso("reinicio a media mañana con el rango ya leído: tampoco persigue")
def _():
    b, c = nuevo(hora="09:29")
    dia(b, c, "09:34")
    c.dormir_hasta(pd.Timestamp(f"{HOY} 10:21", tz=NY))
    b2, _c = nuevo(carpeta=b.t, corredor=c)
    dia(b2, c)
    assert "perdida" in b2.d["hoy"]["ruptura"] and not rupturas(c), b2.d["hoy"]


@caso("Capital.com caído durante la ruptura: no entra tarde")
def _():
    def f(c, m, r, j):
        if 94 <= c.t.hour * 60 + c.t.minute - 480 <= 107:
            raise A.ApiError("503")
    b, c = nuevo()
    c.falla = f
    dia(b, c)
    assert not rupturas(c) and "perdida" in b.d["hoy"]["ruptura"], b.d["hoy"]


@caso("no deja mover el stop: cierra él mismo cuando el precio vuelve a la entrada")
def _():
    def f(c, m, r, j):
        if m == "PUT" and r.startswith("/positions"):
            raise A.ApiError("400 stop muy cerca")
    b, c = nuevo(REGRESA)
    c.falla = f
    dia(b, c)
    x = rupturas(c)[0]
    assert abs(x["px"] - x["level"]) < 8 and x["px"] > x["stop"] + 20, x


@caso("no deja cerrar a las 15:55: reintenta cada minuto hasta lograrlo")
def _():
    def f(c, m, r, j):
        if m == "DELETE" and c.t.strftime("%H:%M") in ("15:55", "15:56", "15:57"):
            raise A.ApiError("500")
    b, c = nuevo()
    c.falla = f
    assert dia(b, c) and not c.pos and max(x["t1"] for x in c.cierres).strftime("%H:%M") == "15:58"


@caso("relevo entre dos trabajos de GitHub: el segundo sigue donde iba el primero")
def _():
    b, c = nuevo(hora="04:10")
    fin = R.relevo(c.t)
    assert not b.sesion(fin) and c.t <= fin
    c.dormir_hasta(c.t + pd.Timedelta(minutes=2))
    b2, _c = nuevo(carpeta=b.t, corredor=c)
    assert not b2.sesion(R.relevo(c.t)) and len(b2.d["intradia"]) >= 1
    b3, _c = nuevo(carpeta=b.t, corredor=c)
    assert b3.sesion(R.relevo(c.t)) and not c.pos and len(rupturas(c)) == 1


@caso("cada consulta tarda medio segundo: entra a menos de 5 segundos de la señal")
def _():
    b, c = nuevo(tarda=.5)
    dia(b, c)
    x = rupturas(c)[0]
    assert x["t0"].second + x["t0"].microsecond / 1e6 < 5, x["t0"]


@caso("días de Fed, feriados y medias jornadas: sin intradía, y cierra lo que hubiera quedado")
def _():
    for d in ("2027-03-17", "2027-03-26", "2027-11-26", "2027-07-05", "2027-12-24"):
        assert R.por_que_no_operar(pd.Timestamp(d).date()), d
    assert "faltan" in R.por_que_no_operar(pd.Timestamp("2028-02-02").date())
    b, c = nuevo(hoy="2027-03-17")
    b.info = A.H.Info(c, "US100", lambda x: 1)
    assert b.abrir("A", 1, .005, stop=19900, visto=b.precio())
    next(iter(b.d["intradia"].values()))["dia"] = "2027-03-16"
    assert dia(b, c) and not c.pos and c.ordenes == 1


@caso("cuenta equivocada, cuenta usada, mismo usuario que Hydra o sin llaves: se niega")
def _():
    b, c = nuevo()
    c.cuenta = "999"
    sale(lambda: nuevo(carpeta=b.t, corredor=c), "cuenta distinta")
    c2 = Corredor(velas(SUBE), f"{HOY} 09:10")
    c2.req("POST", "/positions", json=dict(epic="US100", direction="BUY", size=1, stopLevel=1))
    sale(lambda: nuevo(corredor=c2), "ya tiene posiciones")
    assert c2.saldo == 1000
    c3 = Corredor(velas(SUBE), f"{HOY} 09:10")
    for k in ("APERTURA_API_KEY", "APERTURA_IDENTIFIER", "APERTURA_API_PASSWORD"):
        os.environ.pop(k, None)
    A.main(c3, c3)
    for k in ("APERTURA_API_KEY", "APERTURA_IDENTIFIER", "APERTURA_API_PASSWORD"):
        os.environ[k] = "x"
    os.environ["MISMO_USUARIO"] = "true"
    sale(lambda: A.main(c3, c3), "mismo usuario")
    os.environ.pop("MISMO_USUARIO")
    assert c3.saldo == 1000 and not c3.ordenes


@caso("nivel: sube solo cuando se pide, baja solo por protección y no repite un pedido viejo")
def _():
    b, c = nuevo(nivel=2)
    assert b.d["nivel"] == 2
    c.saldo = 9000
    b.revisar_nivel()
    assert b.d["nivel"] == 2                          # ganar no sube el nivel
    c.saldo = 9000 * (1 - .27)                        # 75% del límite de 35%
    b.revisar_nivel()
    assert b.d["nivel"] == 2                          # el mismo día del pedido no se mueve
    c.t += pd.Timedelta(days=1)
    b.revisar_nivel()
    b.revisar_nivel()
    assert b.d["nivel"] == 1                          # baja uno, una vez al día
    c.saldo = 9000
    c.t += pd.Timedelta(days=1)
    b.revisar_nivel()
    assert b.d["nivel"] == 1                          # nivel.json sigue diciendo 2, pero ese pedido ya se usó
    json.dump({"nivel": 3, "pedido": 2}, open(b.t + "/nivel.json", "w"))
    b.revisar_nivel()
    assert b.d["nivel"] == 3
    json.dump({"nivel": 9, "pedido": 3}, open(b.t + "/nivel.json", "w"))
    b.revisar_nivel()
    assert b.d["nivel"] == 3


@caso("cuenta nueva con el nivel.json del repositorio: arranca en ese nivel y con su riesgo")
def _():
    real = json.load(open(A.HERE + "/../nivel.json"))
    b, c = nuevo(nivel=real["nivel"])
    assert b.d["nivel"] == real["nivel"]
    dia(b, c)
    x, r = rupturas(c)[0], R.NIVELES[real["nivel"]][1]
    esp = min(5000 * r / x["dist"], 5000 * R.CAP_NOCIONAL / x["level"])      # rango angosto: manda el tope de 5x
    assert abs(x["size"] / esp - 1) < .02, (x, esp)


@caso("freno y aprendizaje: reducen el tamaño, nunca lo suben")
def _():
    assert [R.freno(x, .2) for x in (0, .1, .11, .15, .16)] == [1, 1, .5, .5, .25]
    assert R.vigilancia("A", [-1] * 29)[0] == 1 and R.vigilancia("A", [-1] * 40)[0] == .25
    assert R.vigilancia("A", [-.4] * 40)[0] == .5 and R.vigilancia("A", [5] * 200)[0] == 1
    b, c = nuevo()
    b.d["erres"]["A"] = [-1] * 40
    dia(b, c)
    x = rupturas(c)[0]
    assert abs(x["size"] * x["dist"] / 5000 - .005 / 4) < .0002


@caso("límite de pérdida del día: deja de abrir")
def _():
    b, c = nuevo()
    b.preparar_dia()
    b.d["hoy"]["pnl"] = -3 * .0085 * 5000 - 1
    dia(b, c)
    assert not c.ordenes and "límite" in b.d["avisos"][-1][1]


@caso("el cliente solo conoce la dirección DEMO y no repite una orden de apertura")
def _():
    import requests
    api, n = A.Cuenta.__new__(A.Cuenta), []

    class S:
        def request(self, *a, **k):
            n.append(a)
            raise requests.ConnectionError
    api.s, api.base = S(), "https://demo"
    try:
        api.req("POST", "/positions", json={})
    except A.ApiError:
        pass
    assert len(n) == 1
    vistos = []
    A.H.Capital.login, viejo = lambda self: vistos.append(self.base), A.H.Capital.login
    A.Cuenta("a", "b", "c")
    A.H.Capital.login = viejo
    assert vistos == ["https://demo-api-capital.backend-capital.com/api/v1"]


@caso("corrida completa como en GitHub: temprano pasa la estafeta, la última cierra el día y escribe el resumen")
def _():
    c, t = Corredor(velas(SUBE), f"{HOY} 05:20"), tempfile.mkdtemp()
    os.environ.update(STATE_DIR=t, GITHUB_OUTPUT=t + "/salida")
    for esperado in ("si", "si", "no"):
        A.main(c, c)
        assert open(t + "/salida").read().split()[-1] == f"seguir={esperado}", (esperado, c.t)
        c.dormir_hasta(c.t + pd.Timedelta(minutes=2))
    os.environ.pop("GITHUB_OUTPUT")
    s = open(t + "/STATUS.md").read()
    assert not c.pos and len(rupturas(c)) == 1 and "Todavía no" in s and "Ruptura" in s
    print(s)


print("TODO BIEN" if not malas else f"{malas} FALLAS")
sys.exit(bool(malas))
