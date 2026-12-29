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
**Corrección:** esta tabla supone que los dos bots operan sobre el mismo capital (una sola cuenta). En dos cuentas
separadas el rendimiento conjunto es aproximadamente el promedio, no la suma. Los 5 niveles de abajo la sustituyen.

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

## Los 5 niveles (`lab/levels.py`, `lab/ladder.py`)
Una sola cuenta con tres estrategias: Hydra a escala, ruptura US100 y Noise Area US100. Se buscó la mezcla de mayor
crecimiento con probabilidad de pasar el límite de caída a 3 años <= 5% promedio y <= 10% en el peor escenario, y
después se redondeó a una escalera pareja. 10,000 trayectorias de 3 años por nivel y escenario.

| Nivel | Hydra | Ruptura | Noise | Límite | Mediana anual | Con media ventaja | Solo 2023-2026 | Sin ventaja | Caída típica | Repetición 2015-2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.1x | 0.25% | - | 10% | +10% | +4% | +10% | -2% | 5% | +10% anual, caída 7% |
| 2 | 0.2x | 0.50% | 0.25% | 20% | +26% | +8% | +22% | -5% | 11% | +26%, 14% |
| 3 | 0.3x | 0.75% | 0.50% | 30% | +43% | +12% | +34% | -8% | 16% | +42%, 20% |
| 4 | 0.4x | 1.00% | 0.75% | 40% | +59% | +15% | +46% | -12% | 21% | +61%, 26% |
| 5 | 0.5x | 1.50% | 1.00% | 50% | +77% | +17% | +59% | -17% | 27% | +80%, 34% |

Probabilidad de pasar 50% de caída en el nivel 5 a 3 años: 0.1% con la historia completa, 2.1% con media ventaja y 24%
si no hubiera ninguna ventaja.

- **Freno:** a la mitad del límite de caída opera a medio tamaño; al 75% del límite, a un cuarto.
- **Topes de tamaño:** ruptura 6x el capital; Hydra (a escala 1x) 3x en índices y petróleo y 1x en cripto. Con ellos, un salto de
  -20% en índices y -30% en cripto costaría a Hydra hasta 95% a escala 1x, o sea unos 48% en el nivel 5.
- **Subir:** cada mes, si la cuenta va ganando desde que entró al nivel y la caída es menor a la mitad del límite.
  **Bajar:** si la caída pasa del 75% del límite de su nivel.
- Escalera mensual con $5,000, mediana a 3 años: $20,700 (historia), $5,600 (media ventaja), $15,900 (2023-2026),
  $4,300 (sin ventaja).

**Lo que no pasó:** la misma regla de ruptura en la apertura local de otros mercados (Londres, Fráncfort, París, Tokio,
COMEX, 8:30 NY; 16 combinaciones) solo salió positiva, sin significancia, en Tokio. La ventaja es específica de US100, lo
que aumenta la probabilidad de que sea suerte. Tampoco pasaron 14 variantes diarias (cambio de mes, noche, media de 200,
víspera de Fed): Sharpe máximo 0.40 hasta 2022 después de financiamiento.

**Límites:** el freno supone reducir las posiciones al momento; las caídas se miden al cierre del día y dentro del día
pueden ser mayores; Hydra se ajustó con estos mismos años; Noise Area se debilitó en 2023-2026.

## Límites
- La ventaja depende de la ejecución a las 9:35, el momento más movido. El spread real de esa hora no está medido.
- El scalper ya había probado otras rupturas en US100 2021-2026, así que ese tramo no es del todo virgen.
- Los spreads de 9 mercados son estimados. El petróleo solo tiene datos hasta 2023. No se probaron US30 ni Russell.
- 115 días de 2023-2026, aprox., quedaron fuera por huecos en los datos, días cortos o feriados.
- El 3:1 fijo salió mejor en el examen y peor en desarrollo. Cambiar por eso sería escoger viendo las respuestas.

## Reproducir
`histdata.py` y `binance_dl.py` bajan los datos; luego `test_engine.py`, `run_dev.py`, `rank_dev.py`, `decide_dev.py`,
`exam.py` y `check.py`, dentro de `lab/`.
