"""Reglas puras del bot Apertura (sin red ni estado). Son las mismas del backtest: ../lab/engine.py.
Los minutos se cuentan desde las 08:00 de Nueva York, igual que en el backtest."""
import math
import os
from datetime import timedelta

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday, sunday_to_monday)

HERE = os.path.dirname(os.path.abspath(__file__))
NY = "America/New_York"

# nivel -> (escala de Hydra, riesgo por trade de la ruptura, riesgo por trade de Noise, límite de caída)
NIVELES = [(.20, .0050, .0035, .20), (.30, .0075, .0050, .30), (.35, .0100, .0075, .35),
           (.40, .0125, .0100, .40), (.50, .0150, .0125, .45), (.60, .0200, .0150, .50)]
# lo que se espera de cada nivel en un año (../RESULTADOS.md): mediana, mediana con media ventaja, caída mediana
ESPERADO = [(28, 9, 11), (42, 12, 16), (55, 14, 19), (68, 16, 22), (82, 18, 26), (94, 18, 29)]

RANGO, APERTURA, ULTIMA_RUPTURA = 60, 90, 240          # 09:00, 09:30, 12:00
NOISE_INI, NOISE_FIN, CIERRE = 120, 450, 475           # 10:00, 15:30, 15:55
CAP_NOCIONAL = 5.0                                     # tamaño máximo por estrategia intradía, en veces el capital
SPREAD_MAX = 2.5e-4                                    # en el backtest el spread típico es 0.64 puntos base
# (ganancia media por trade en R, desviación) del backtest 2015-2026 con spread x1.25
BASE = {"A": (0.120, 1.81), "N": (0.101, 1.37)}


# ---------------------------------------------------------------- calendario
class _NYSE(AbstractHolidayCalendar):
    rules = [Holiday("Año nuevo", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay, GoodFriday,
             USMemorialDay, Holiday("Juneteenth", month=6, day=19, observance=nearest_workday),
             Holiday("Independencia", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Navidad", month=12, day=25, observance=nearest_workday)]


def feriados(anio):
    """Días sin mercado de EE. UU. y medias jornadas (cierre a las 13:00)."""
    cerrado = {d.date() for d in _NYSE().holidays(f"{anio}-01-01", f"{anio}-12-31")}
    accion = next(d for d in cerrado if d.month == 11)
    media = {accion + timedelta(days=1)}
    for m, d in ((7, 3), (12, 24)):
        x = pd.Timestamp(anio, m, d).date()
        if x.weekday() < 5 and x not in cerrado:
            media.add(x)
    return cerrado, media


def dia_normal(d):
    cerrado, media = feriados(d.year)
    return d.weekday() < 5 and d not in cerrado and d not in media


def dias_fed():
    return {pd.Timestamp(x.strip()).date() for x in open(os.path.join(HERE, "fomc.txt")) if x.strip()}


def por_que_no_operar(d):
    """Motivo para no operar intradía ese día, o None."""
    if not dia_normal(d):
        return "fin de semana, feriado o media jornada"
    fed = dias_fed()
    if d in fed:
        return "día de decisión de la Fed"
    if d.year not in {x.year for x in fed}:
        return f"faltan las fechas de la Fed de {d.year} en fomc.txt"
    return None


# ---------------------------------------------------------------- riesgo
def freno(caida, limite):
    return .25 if caida > .75 * limite else (.5 if caida > .5 * limite else 1.0)


def vigilancia(estrategia, erres):
    """Multiplicador (nunca mayor a 1) y z de los trades reales contra lo que prometía el backtest."""
    n = len(erres)
    if n < 30:
        return 1.0, None
    mu, sd = BASE[estrategia]
    z = (sum(erres) - n * mu) / (sd * math.sqrt(n))
    return (.25 if z < -2.33 else .5 if z < -1.65 else 1.0), z


def tamano(capital, riesgo, distancia, precio, vpp):
    """Unidades que arriesgan `riesgo` (fracción del capital) sin pasar del tope de tamaño."""
    return min(capital * riesgo / distancia, capital * CAP_NOCIONAL / precio) / vpp


# ---------------------------------------------------------------- señales
def minutos_del_dia(velas, dia, hasta):
    """Velas de 1 minuto (índice en hora de NY) -> matriz [minuto, ohlc] de 08:00 a `hasta`, con huecos rellenos."""
    ini = pd.Timestamp(dia, tz=NY) + pd.Timedelta(hours=8)
    d = velas.reindex(pd.date_range(ini, periods=hasta, freq="min"))
    real = d["c"].notna().to_numpy()
    d["c"] = d["c"].ffill()
    for k in "ohl":
        d[k] = d[k].fillna(d["c"])
    return d[["o", "h", "l", "c"]].to_numpy(float), real


def rango_apertura(M, real):
    """Máximo y mínimo de 09:00 a 09:30; None si faltan datos."""
    if real[RANGO:APERTURA].mean() < .8:
        return None
    hi, lo = np.nanmax(M[RANGO:APERTURA, 1]), np.nanmin(M[RANGO:APERTURA, 2])
    return (float(hi), float(lo)) if hi > lo else None


def lado_ruptura(precio, hi, lo):
    return 1 if precio > hi else (-1 if precio < lo else 0)


def ruptura_previa(M, hi, lo, minuto):
    """¿Ya había cerrado fuera del rango alguna vela de 5 minutos antes de `minuto`?"""
    return any(lado_ruptura(M[b - 1, 3], hi, lo) for b in range(APERTURA + 5, min(minuto, ULTIMA_RUPTURA + 1), 5) if b <= len(M))


def ruido(v30, hoy):
    """Prepara Noise Area con velas de 30 minutos: ruido medio por revisión (14 días normales) y cierre anterior."""
    dias = {}
    for d, g in v30.groupby(v30.index.date):
        if d >= hoy or not dia_normal(d):
            continue
        t = {i.hour * 60 + i.minute - 480: r for i, r in zip(g.index, g.itertuples())}
        if APERTURA in t and sum(APERTURA <= m < 480 for m in t) >= 11:
            dias[d] = t
    ult = sorted(dias)[-14:]
    if len(ult) < 14:
        return None
    sig = {}
    for b in range(NOISE_INI, NOISE_FIN + 1, 30):
        mov = [abs(dias[d][b - 30].c / dias[d][APERTURA].o - 1) for d in ult if b - 30 in dias[d]]
        sig[b] = float(np.mean(mov)) if len(mov) >= 12 else None
    fin = dias[ult[-1]]
    return {"sig": sig, "previo": float(fin[max(m for m in fin if m < 480)].c), "ultimo": str(ult[-1])}


def bandas(M, prep, b):
    """Bandas, promedio del día y ATR para la revisión del minuto b (usa datos hasta b-1). None si faltan datos."""
    s = prep["sig"].get(b)
    if s is None or len(M) < b or np.isnan(M[APERTURA:b]).any():
        return None
    op = M[APERTURA, 0]
    arriba, abajo = max(op, prep["previo"]) * (1 + s), min(op, prep["previo"]) * (1 - s)
    medio = float(M[APERTURA:b, 1:].mean())
    k = b // 5
    h, l, c = M[:k * 5, 1].reshape(k, 5).max(1), M[:k * 5, 2].reshape(k, 5).min(1), M[4:k * 5:5, 3]
    p = np.r_[c[:1], c[:-1]]
    atr = float((np.maximum(h, p) - np.minimum(l, p))[-14:].mean())
    return None if np.isnan(atr) else dict(arriba=float(arriba), abajo=float(abajo), medio=medio, atr=atr)


def noise_sale(d, precio, B):
    return d * (precio - (max(B["arriba"], B["medio"]) if d > 0 else min(B["abajo"], B["medio"]))) < 0


def noise_entra(precio, B):
    return lado_ruptura(precio, B["arriba"], B["abajo"])


# ---------------------------------------------------------------- horario del trabajo de GitHub
def relevo(inicio, vida=timedelta(hours=5, minutes=30)):
    """Hora (NY) en que este trabajo le pasa la estafeta al siguiente: nunca entre 09:10 y 12:05, y siempre a los
    12 minutos de una hora o media hora, lejos de las revisiones. GitHub corta los trabajos a las 6 horas."""
    fin = inicio + vida
    fin = fin.replace(minute=42 if fin.minute >= 42 else 12, second=0, microsecond=0) - timedelta(hours=1 if fin.minute < 12 else 0)
    a, b = (fin.replace(hour=h, minute=m) for h, m in ((9, 10), (12, 5)))
    return a if a < fin < b and inicio < a - timedelta(minutes=5) else fin
