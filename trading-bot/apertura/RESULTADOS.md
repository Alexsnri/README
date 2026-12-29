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

## ¿Se puede +1000% al año? (`lab/growth.py`, `lab/pyramid.py`)
20,000 años simulados con bloques de 20 días de 2015-2026. "Hydra 1x" = modo Turbo actual con 1% de swap. La
correlación diaria entre Hydra y la ruptura es -0.03.

| Hydra | Ruptura por trade | Mediana anual | Con media ventaja | Caída típica | Prob. de caer 50% | Prob. de +1000% |
|---|---|---|---|---|---|---|
| 1x | - | +44% | +8% | 39% | 21% | 0.2% |
| 0.25x | 0.5% | +28% | +12% | 12% | 0% | 0% |
| 0.5x | 1% | +58% | +20% | 23% | 0.5% | 0% |
| 1x | 1% | +82% | +20% | 38% | 17% | 0.5% |
| 1x | 2% | +116% | +24% | 42% | 28% | 2% |
| 1.5x | 4% | +172% (máximo) | - | 63% | 84% | 13% |
| 3x | 7% | +68% | - | 90% | 100% | 20% (máximo) |

- Subir el riesgo deja de ayudar: pasada la mezcla 1.5x / 4%, la mediana baja.
- Una mediana de +1000% pide un Sharpe de 2.19 con el apalancamiento óptimo; los dos bots juntos dan 1.40.
- Las reglas de Hydra se ajustaron con estos mismos años; por eso importa la columna de media ventaja.
- Sumar a las ganadoras en la ruptura sube la ganancia y el riesgo casi igual (Sharpe 1.04 a 1.19 en 2015-2022, pero
  1.03 a 1.00 en 2023-2026): no se adopta.
- Hydra en vivo: +46% en 65 días, con caída máxima de 17.6% (5,440 a 4,480, 1 al 9 de noviembre). En el backtest, 12%
  de las ventanas de ese largo ganan 46% o más; la mediana gana 2% y 46% pierden.
- No modela márgenes, saltos de precio ni liquidación del bróker, que empeoran los casos de más riesgo.

## Límites
- La ventaja depende de la ejecución a las 9:35, el momento más movido. El spread real de esa hora no está medido.
- El scalper ya había probado otras rupturas en US100 2021-2026, así que ese tramo no es del todo virgen.
- Los spreads de 9 mercados son estimados. El petróleo solo tiene datos hasta 2023. No se probaron US30 ni Russell.
- 115 días de 2023-2026, aprox., quedaron fuera por huecos en los datos, días cortos o feriados.
- El 3:1 fijo salió mejor en el examen y peor en desarrollo. Cambiar por eso sería escoger viendo las respuestas.

## Reproducir
`histdata.py` y `binance_dl.py` bajan los datos; luego `test_engine.py`, `run_dev.py`, `rank_dev.py`, `decide_dev.py`,
`exam.py` y `check.py`, dentro de `lab/`.
