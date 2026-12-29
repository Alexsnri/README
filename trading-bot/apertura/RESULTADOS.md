# Bot Apertura: resultados del backtest (29 dic 2026)

15 mercados, 4,560 variantes, velas de 1 minuto 2015-2026, netas de costos. Reglas escritas antes de ver resultados:
`docs/superpowers/specs/2026-12-29-apertura-design.md`. 1R = lo arriesgado en un trade.

## Desarrollo (2015-2022)
Solo pasaron índices de EE. UU.: ruptura en US100 y Noise Area en US100 y US500. EURUSD, GBPUSD, USDJPY, AUDUSD,
USDCAD, plata, UK100, FR40 y J225 pierden con las dos estrategias. Oro, petróleo, DE40 y BTC no llegaron al mínimo.

## Examen (2023 a nov 2026, abierto una vez)
| | Trades | Aciertos | Por trade | t | Spread x2 | Sin las 10 mejores |
|---|---|---|---|---|---|---|
| **Ruptura US100, elegida** | 821 | 25% | **+0.110R** | 1.88 | +0.085R | +0.015R |
| Ruptura US100, 3:1 fijo (referencia) | 821 | 37% | +0.160R | 2.80 | +0.132R | +0.125R |
| Noise Area US100 | 845 | 37% | +0.035R | 0.79 | +0.020R | -0.041R |
| Noise Area US500 | 849 | 37% | -0.020R | -0.64 | -0.041R | -0.075R |

| Ruptura US100 | Rend. anual | Rango 90% | Peor caída | Prob. de caer más de 25% | Prob. de perder |
|---|---|---|---|---|---|
| 0.5% por trade | +13.3% | +1% a +27% | 13% | 2% | 4% |
| 1% por trade | +26.2% | +2% a +58% | 25% | 45% | 3% |

Las probabilidades salen de remuestrear 2023-2026 y suponen que la ventaja se mantiene igual.

## Regla elegida
US100, rango 9:00-9:30 NY; entra cuando una vela de 5 min cierra fuera (hasta las 12:00); stop al otro lado del rango;
al ir +1R el stop pasa a la entrada; cierra a las 15:55. Sin filtro de tendencia, sin entrada contraria, sin operar en
días de Fed. Un trade al día como máximo.

## Comprobación independiente (`lab/check.py`, no usa el simulador)
| Prueba, 2015-2026 | Por trade |
|---|---|
| Elegida | +0.118R (t 3.4) |
| 3:1 fijo | +0.093R (t 3.0) |
| Entra 1 minuto tarde | +0.061R |
| Entra 5 minutos tarde | +0.056R |
| Desliza 1 punto base extra por lado (~2.5 puntos con US100 en 25,000) | +0.043R |
| Spread x3 | +0.055R |
| Spread x3 y 1 punto base extra | **-0.006R** |
| Dirección al azar | entre -0.010R y -0.001R |

## Límites
- La ventaja depende de la ejecución a las 9:35, el momento más movido. El spread real de esa hora no está medido.
- El scalper ya había probado otras rupturas en US100 2021-2026, así que ese tramo no es del todo virgen.
- Los spreads de 9 mercados son estimados. El petróleo solo tiene datos hasta 2023. No se probaron US30 ni Russell.
- 115 días de 2023-2026, aprox., quedaron fuera por huecos en los datos, días cortos o feriados.
- El 3:1 fijo salió mejor en el examen y peor en desarrollo. Cambiar por eso sería escoger viendo las respuestas.

## Reproducir
`histdata.py` y `binance_dl.py` bajan los datos; luego `test_engine.py`, `run_dev.py`, `rank_dev.py`, `decide_dev.py`,
`exam.py` y `check.py`, dentro de `lab/`.
