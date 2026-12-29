"""Junta los resultados de scalp.py con las reglas escritas ahí. Uso: python resumen_scalp.py CARPETA"""
import glob
import sys

import pandas as pd

pd.set_option("display.width", 250)
R = pd.concat([pd.read_pickle(f) for f in sorted(glob.glob(sys.argv[1] + "/*.pkl"))], ignore_index=True)
print(len(R), "combinaciones en", R.mercado.nunique(), "mercados;", f"{R.n.sum() + R.n2.sum():,.0f} trades simulados")
print(R.groupby("vela").agg(pruebas=("n", "size"), costo=("costo", "median"), bruto=("bruto", "median"), neto=("neto", "median"), netas=("neto", lambda x: (x > 0).mean()), brutas=("bruto", lambda x: (x > 0).mean())).round(3).to_string())
P = R[(R.neto > 0) & (R.t > 3) & (R.anios >= 6)]
print("\nPasan en 2015-2022 (neto>0, t>3, 6 de 8 años):", len(P), "| de esas, 2023-2026 también positivas:", (P.neto2 > 0).sum(), "| con t>2:", (P.t2 > 2).sum())
print(P.sort_values("t", ascending=False).head(25).round(2).to_string(index=False))
B = R[(R.neto > 0) & (R.neto2 > 0) & (R.t > 2) & (R.t2 > 2)]
print("\nTambién buenas en los dos periodos con t>2:", len(B), "\n", B.round(2).to_string(index=False))
Q = R[(R.bruto > 0) & (R.n > 2000)].assign(tb=lambda x: x.bruto / x.neto.sub(x.bruto).abs())
print("\nSin costos, la mejor señal repetida (n>2000):\n", R[R.n > 2000].nlargest(6, "bruto")[["mercado", "vela", "senal", "lado", "horario", "costo", "n", "bruto", "neto", "bruto2", "neto2"]].round(2).to_string(index=False))
