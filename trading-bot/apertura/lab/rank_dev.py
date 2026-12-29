"""Aplica las reglas de desarrollo escritas en el diseño. Uso: python rank_dev.py SALIDA"""
import glob
import sys

import pandas as pd

pd.set_option("display.width", 220, "display.max_columns", 40, "display.max_rows", 200)
r = pd.concat([pd.read_pickle(f) for f in glob.glob(sys.argv[1] + "/*.pkl")])
b = r.sort_values("ts", ascending=False).groupby(["kind", "mkt"]).head(1).sort_values(["kind", "ts"], ascending=False)
b["pasa"] = (b.E > .05) & (b.t > 2) & (b.E2x > 0) & (b.plateau >= .6) & (b.yp / b.ny >= 5 / 8)
print(b[["kind", "mkt", "a", "b", "c", "d", "e", "f", "n", "win", "E", "t", "ts", "E2x", "yp", "ny", "plateau", "pasa"]].round(3).to_string(index=False))
u = r[(r.kind == "orb") & (r.a == "9:00-9:30") & (r.d == "3R") & (r.f == "no") & (r.e == 0) & (r.c == 0)]
print("\nIdea original (9:00-9:30, 3R fijo, stop al otro lado, sin filtro):")
print(u[["mkt", "b", "n", "win", "E", "t", "E2x"]].sort_values("E", ascending=False).round(3).to_string(index=False))
