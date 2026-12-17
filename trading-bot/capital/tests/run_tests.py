"""
Pruebas de Hydra contra una API de Capital.com simulada con precios reales. Correr antes de subir cualquier
cambio al bot (protocolo de MEJORA_SEMANAL.md).

Uso: HYDRA_TEST_DATA=<carpeta_datos> python run_tests.py <carpeta_temporal>
"""
import contextlib, csv, io, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import mock_capital as M

tmp = sys.argv[1]
results = []


def check(name, cond, detail=""):
    results.append(cond)
    print(f"[{'OK' if cond else 'FALLA'}] {name} {detail}")


def run_day(day):
    M.Fake.today = day
    M.Fake.hit_stops()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        M.H.run()
    return buf.getvalue()


def account_equity():
    return M.Fake().req("GET", "/accounts")["accounts"][0]["balance"]["balance"]


# 1) un año corriendo 2 veces por día: el bot cuadra con la cuenta y cada vela se procesa una vez
d = os.path.join(tmp, "anual")
st = M.simulate("2024-01-02", "2024-12-31", d, runs_per_day=2)
eq = account_equity()
check("capital del bot = capital de la cuenta", abs(st["history"][-1][1] - eq) < 1, f"({st['history'][-1][1]:.2f} vs {eq:.2f})")
check("mismas posiciones en bot y cuenta", set(st["positions"]) == set(M.Fake.pos), f"({len(st['positions'])} vs {len(M.Fake.pos)})")
check("ninguna posición sin registrar", not st.get("untracked"))
manual = [r for r in csv.reader(open(os.path.join(d, "journal.csv"))) if "mano" in r[-1]]
check("ningún stop confundido con cierre a mano", not manual, f"({len(manual)})")
check("se operó y se aprendió", len(st["learning"]) > 50, f"({len(st['learning'])} trades)")

# 2) una corrida que se cae justo después de ejecutarse una orden: la siguiente la recupera sin duplicar
d = os.path.join(tmp, "caida")
M.simulate("2024-03-01", "2024-04-26", d)
M.Fake.posts = 0
M.FAIL_AFTER["n"] = 0
recovered = False
for day in pd.bdate_range("2024-04-29", "2024-06-28"):
    try:
        run_day(day)
    except RuntimeError:
        M.FAIL_AFTER["n"] = None
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            M.H.run()
        recovered = "Recuperada" in out.getvalue()
        break
st = json.load(open(os.path.join(d, "state.json")))
check("recupera la orden de una corrida caída", recovered)
check("tras la caída, bot y cuenta iguales", set(st["positions"]) == set(M.Fake.pos), f"({len(st['positions'])} vs {len(M.Fake.pos)})")

# 3) cierres a mano: se detectan, se aprende de ellos y se siguen en sombra
d = os.path.join(tmp, "manual")
M.simulate("2024-01-02", "2024-06-28", d)
f = M.Fake()
win = [(k, p) for k, p in M.Fake.pos.items() if p["dir"] * (f.bar(p["epic"]).c - p["level"]) > 0][:2]
for k, p in win:
    M.Fake.cash += p["dir"] * (f.bar(p["epic"]).c - p["level"]) * p["size"] * p["vpp"]
    del M.Fake.pos[k]
out = run_day(pd.Timestamp("2024-07-01"))
for day in pd.bdate_range("2024-07-02", "2024-10-31"):
    out += run_day(day)
st = json.load(open(os.path.join(d, "state.json")))
manual = [r for r in csv.reader(open(os.path.join(d, "journal.csv"))) if "mano" in r[-1]]
check("detecta exactamente los cierres a mano", len(manual) == len(win), f"({len(manual)} de {len(win)})")
check("compara cada cierre a mano contra el bot", len(st.get("manual_vs_bot", [])) + len(st.get("shadows", {})) == len(win))
check("bot y cuenta iguales", set(st["positions"]) == set(M.Fake.pos))

print(f"\n{sum(results)}/{len(results)} pruebas OK")
sys.exit(0 if all(results) else 1)
