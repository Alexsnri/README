"""
Evalúa una variante contra la configuración que hoy corre en el bot real, con el protocolo de
MEJORA_SEMANAL.md: 15 arranques (cada año de 2006 a 2020), sin costo y con 1% anual de financiamiento.

Uso:
  python evaluate.py <carpeta_datos> '<opciones de la variante en JSON>' [riesgo] [riesgo_total]
  ej.: python evaluate.py data '{"tight_trail": [6, 1.5]}'
       python evaluate.py data '{}' 0.035          (cambia el riesgo por unidad)

Imprime la tabla y si la variante cumple los criterios de adopción.
"""
import json, os, sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest import UNIVERSE, indicators, load, run, np, pd  # noqa: E402

# configuración que corre hoy en el bot (modo turbo de hydra_capital.py); mantener sincronizada
BASE_RISK, BASE_HEAT, BASE_LEV = 0.03, 0.35, 40
BASE_OPTS = {"pyramid": (2.0, 3), "theme_cap": 0.15, "tight_trail": (5, 1.5), "notional_cap": {"riesgo": 4.0, "crypto": 1.0}}
STARTS = [f"{y}-01-01" for y in range(2006, 2021)]
COSTS = (0.0, 0.01)
DATA = {}


def job(a):
    tag, start, fin, risk, heat, opts = a
    data = {s: d[d.index >= pd.Timestamp(start) - pd.Timedelta(days=420)].copy() for s, d in DATA.items()}
    for d in data.values():
        d.loc[d.index < pd.Timestamp(start), "dc_hi"] = np.nan
    c, _ = run(data, risk=risk, max_heat=heat, lev=BASE_LEV, opts={**opts, "fin_rate": fin})
    c = c[c.index >= pd.Timestamp(start)]
    yrs = (c.index[-1] - c.index[0]).days / 365.25
    rets = c.pct_change().dropna()
    cagr = (c.iloc[-1] / c.iloc[0]) ** (1 / yrs) - 1 if c.iloc[-1] > 0 else -1
    return tag, start, fin, cagr, (1 - c / c.cummax()).max(), rets.mean() / rets.std() * np.sqrt(252)


def main():
    folder, variant = sys.argv[1], json.loads(sys.argv[2])
    risk = float(sys.argv[3]) if len(sys.argv) > 3 else BASE_RISK
    heat = float(sys.argv[4]) if len(sys.argv) > 4 else BASE_HEAT
    for f in os.listdir(folder):
        if f[:-5] in UNIVERSE:
            DATA[f[:-5]] = indicators(load(os.path.join(folder, f)))
    var_opts = {**BASE_OPTS, **{k: tuple(v) if isinstance(v, list) else v for k, v in variant.items()}}
    jobs = [(tag, s, fin, r, h, o) for tag, r, h, o in (("base", BASE_RISK, BASE_HEAT, BASE_OPTS), ("variante", risk, heat, var_opts))
            for s in STARTS for fin in COSTS]
    with Pool() as p:
        df = pd.DataFrame(p.map(job, jobs), columns=["tag", "inicio", "fin", "cagr", "dd", "sharpe"])
    ok = True
    for fin in COSTS:
        b = df[(df.tag == "base") & (df.fin == fin)].set_index("inicio")
        v = df[(df.tag == "variante") & (df.fin == fin)].set_index("inicio")
        first, second = STARTS[:8], STARTS[8:]
        row = lambda x: f"anual mediano {x.cagr.median()*100:5.1f}% | peor arranque {x.cagr.min()*100:5.1f}% | caída mediana {x.dd.median()*100:5.1f}% | Sharpe {x.sharpe.median():.2f}"
        print(f"\nFinanciamiento {fin:.0%}\n  base:     {row(b)}\n  variante: {row(v)}")
        faster, lower_dd = int((v.cagr > b.cagr).sum()), int((v.dd < b.dd).sum())
        halves = [v.loc[h].cagr.median() > b.loc[h].cagr.median() for h in (first, second)]
        print(f"  más rápida en {faster}/15, menor caída en {lower_dd}/15, mejora en 1a mitad de arranques: {halves[0]}, en 2a: {halves[1]}")
        if fin > 0:
            checks = {
                "rendimiento mediano mayor": v.cagr.median() > b.cagr.median(),
                "peor arranque no más de 1 punto peor": v.cagr.min() >= b.cagr.min() - 0.01,
                "caída mediana no más de 2 puntos peor": v.dd.median() <= b.dd.median() + 0.02,
                "más rápida en al menos 11 de 15": faster >= 11,
                "mejora en ambas mitades de arranques": all(halves),
            }
        else:
            checks = {"sin costos, rendimiento mediano no peor": v.cagr.median() >= b.cagr.median()}
        for name, passed in checks.items():
            print(f"  [{'OK' if passed else 'NO'}] {name}")
            ok &= bool(passed)
    print(f"\nVEREDICTO: {'CUMPLE los criterios (falta revisar vecinos y revisión independiente)' if ok else 'NO cumple: no se adopta'}")


if __name__ == "__main__":
    main()
