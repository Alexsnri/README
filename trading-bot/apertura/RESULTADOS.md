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

## Los 5 niveles, versión 2 (`lab/levels.py`, `lab/probs.py`, `lab/ladder.py`)
El dueño pidió que el nivel 3 anterior sea el nuevo nivel 1 y que el 5 no pase de 50% de caída. Una sola cuenta con Hydra a
escala, ruptura US100 y Noise Area US100. 20,000 años simulados por nivel y escenario.

| Nivel | Hydra | Ruptura | Noise | Límite | Mediana anual | Media ventaja | Solo 2023-2026 | Sin ventaja | Repetición 2015-2026 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.30x | 0.75% | 0.50% | 30% | +42% | +12% | +34% | -8% | +42% anual, caída 20% |
| 2 | 0.35x | 1.00% | 0.75% | 35% | +55% | +14% | +41% | -11% | +55%, 25% |
| 3 | 0.40x | 1.25% | 1.00% | 40% | +68% | +16% | +50% | -13% | +73%, 30% |
| 4 | 0.50x | 1.50% | 1.25% | 45% | +82% | +18% | +62% | -16% | +90%, 35% |
| 5 | 0.60x | 2.00% | 1.50% | 50% | +94% | +18% | +76% | -19% | +92%, 39% |

Probabilidades en un año (historia completa / media ventaja). La caída se mide desde el pico, al cierre del día.

| Nivel | Caída mediana | Cae 30% o más | Cae 40% o más | Baja 10% del capital inicial | Baja 20% del inicial | Termina perdiendo | Termina 20% abajo o peor | Termina en su punto más bajo* |
|---|---|---|---|---|---|---|---|---|
| 1 | 16% / 19% | 0% / 0.1% | 0% / 0% | 23% / 43% | 2% / 9% | 10% / 33% | 0.6% / 4% | 11% / 19% |
| 2 | 19% / 23% | 0.7% / 5% | 0% / 0% | 30% / 52% | 6% / 19% | 10% / 34% | 1.4% / 8% | 10% / 17% |
| 3 | 22% / 27% | 7% / 27% | 0% / 0.1% | 36% / 58% | 10% / 26% | 10% / 35% | 2.2% / 12% | 9% / 16% |
| 4 | 26% / 30% | 22% / 51% | 0.2% / 2.5% | 42% / 63% | 15% / 34% | 10% / 35% | 2.9% / 16% | 8% / 15% |
| 5 | 29% / 34% | 44% / 74% | 4% / 17% | 48% / 68% | 20% / 41% | 11% / 37% | 3.8% / 19% | 7% / 15% |

*A 2 puntos o menos de su caída máxima, siendo esta igual o mayor a la mediana.
Pasar 50% de caída en 3 años, nivel 5: 0.1% / 4.5%; sin ninguna ventaja, 39%.

- **Freno:** a la mitad del límite opera a medio tamaño; al 75% del límite, a un cuarto.
- **Topes de tamaño:** 5x el capital por estrategia intradía; Hydra (a 1x) 3x en índices y petróleo y 1x en cripto.
- **Subir:** cada mes, si va ganando desde que entró al nivel y la caída es menor a la mitad del límite. **Bajar:** al 75%.
- Escalera mensual con $5,000, mediana a 3 años: $28,200; $6,300 con media ventaja; $20,800 en 2023-2026; $4,000 sin ventaja.
- Con media ventaja el nivel 5 no gana más que el 4 (+18% ambos) y cae más: el 4 es el techo sensato.

## Nivel 0, el arranque (`lab/level0.py`)
Hydra 0.20x, ruptura 0.50%, Noise 0.35%, límite de caída 20%. Se buscó ~30% anual con la menor caída, sin dejar que Noise pese más
que la ruptura, porque Noise se debilitó desde 2023. Un año, 20,000 simulaciones:

| Escenario | Mediana | Caída mediana | Cae 15% o más | Cae 20% o más | Baja 10% del inicial | Termina perdiendo |
|---|---|---|---|---|---|---|
| Historia completa | +28% | 11% | 9% | 0% | 10% | 10% |
| Media ventaja | +9% | 13% | 28% | 0.4% | 24% | 33% |
| Costos al doble o triple | +14% | 12% | 19% | 0.1% | 18% | 24% |
| Solo 2023-2026 | +22% | 10% | 6% | 0% | 10% | 13% |

Repetición 2015-2026: +28% anual, caída 14%, los 12 años positivos (peor +12%).

## Operar "como si hubiera más capital"
**Apalancar el nivel 0** ($5,000 propios, sin freno, un año). Es lo mismo que subir de nivel, no una ventaja aparte:

| Como si fueran | Ganancia mediana: historia / media ventaja | Caída típica | Prob. de caer 50% | Prob. de caer 80% |
|---|---|---|---|---|
| $5,000 | $1,533 / $644 | 11% / 14% | 0% / 0% | 0% / 0% |
| $10,000 | $3,214 / $1,127 | 21% / 27% | 0.3% / 3% | 0% / 0% |
| $15,000 | $4,949 / $1,410 | 31% / 38% | 5% / 19% | 0% / 0% |
| $25,000 | $8,145 / $1,313 | 47% / 57% | 41% / 69% | 1% / 6% |
| $40,000 | $10,596 / -$190 | 66% / 77% | 91% / 98% | 17% / 43% |
| $50,000 | $9,876 / -$1,604 | 76% / 86% | 98% / 100% | 39% / 69% |

El nivel 0 ya usa apalancamiento: ruptura 1.7x y Noise 1.3x en mediana. No modela el cierre forzoso de Capital.com, que empieza
cuando el capital baja a 50% del margen requerido y empeora los casos altos.

**Aportar cada mes** (nivel 0, historia / media ventaja, a un año): $200 al mes llevan la cuenta a $9,076 / $7,893 con $7,400 aportados.

**Cuenta fondeada** (reglas de FTMO 2 fases: +10% y +5%, pérdida máxima 10% total y 5% diaria; EAs permitidos en MT5; México no
aparece en su lista de exclusiones; se paga una cuota, reembolsable con el primer retiro; las cuentas son simuladas). Con la mezcla
del nivel 0 a medio tamaño: pasa 96% / 71%, en 227 / 308 días hábiles, y el cobro medio por intento es 11.7% / 5.1% del tamaño
de la cuenta en el primer año fondeado, con 80% de reparto. Es optimista: FTMO mide la pérdida dentro del día y aquí solo al cierre. Requiere
cuenta Swing (Hydra deja posiciones de noche) y pasar la ruptura y Noise a MT5; Hydra ya tiene versión MT5.

## Mejoras probadas que NO pasaron
Se adoptaban si subían el Sharpe 2015-2022 y ganaban en 5 de 8 años. Ninguna lo logró.
- Ruptura (5): más riesgo con rango angosto, dos salidas, confirmar con US500, ajustar por volatilidad alta o baja.
- Noise (6): promedio de variantes, confirmar con US500, tendencia diaria, volatilidad alta o baja, solo la primera señal.
- Repartir entre variantes vecinas (Noise 4, 8 y 24; ruptura 2, 3 y 6; Hydra rápida, lenta y promedio): igual o peor. Todas
  las variantes intradía ganan, lo que indica que el resultado no depende de un parámetro afortunado.
- Noise en la apertura local de DAX, FTSE, CAC, Nikkei, oro, petróleo y BTC: negativo en los 7 hasta 2022.
- Hydra (7): quitar piezas, fuerza relativa, volatilidad objetivo. La versión actual queda igual o mejor en general, y su Sharpe es
  estable: 0.85 (2006-14), 0.84 (2015-22), 0.88 (2023+).
- Tendencias en 11 materias primas: Sharpe de -0.46 en 2015-22. Un cálculo independiente también da negativo.
- La ruptura en la apertura local de otros mercados (16 combinaciones) y 14 variantes diarias tampoco pasaron.

**Error corregido:** una primera versión de "promedio de variantes" daba Sharpe 1.87 porque borraba los días en que alguna
variante no operó, información que solo se conoce al final del día. Corregido da 1.47, sin mejora.

## Hydra en vivo (26 oct a 29 dic 2026)
+46%. Bajó 10.4% del capital inicial y 17.6% desde su pico. Trades cerrados: +$832 netos, de los cuales $1,006 vienen de 4
posiciones de EURUSD que el dueño cerró a mano. El resto (~$1,460) es ganancia abierta, y 8 de las 9 posiciones apuestan a que
sube el dólar. Si saltaran todos los stops, la cuenta quedaría en ~$6,401 (+28%).
En simulación, Hydra gana 40% o más en 15% de los periodos de 45 días hábiles y pierde en 43%.

## ¿Se puede ganar 1% o más al día? (scalping, metas diarias, fallas de precio)
Pregunta del 2026-12-29. Reglas de selección escritas antes: elegir con 2015-2022 (t > 3, 6 de 8 años), confirmar con 2023-2026.
- Cuentas: 0.55% diario compuesto = +300% anual; 1% = +1,127%; 1.5% = +4,160%.
- `scalp.py`: 17,170 combinaciones (15 mercados, velas de 1 a 30 min, 8 señales a favor y en contra), 548 millones de trades.
  Antes de costos ganan ~50% (moneda al aire). Después de costos, 0% de las de 1 y 2 min y 6% de las de 30 min.
  Pasan 8, todas la misma idea: US100/US500 lejos de su promedio del día, a favor, 15-30 min; es casi lo que ya hace Noise.
- `adelanto.py`: un mercado sí avisa a otro (174 de 1,700 pruebas con t > 3 antes de costos), pero por centésimas de punto base;
  0 después de costos. Por hora del día, 4 de 620 pasan: divisas a las 16:30-18:00 NY; coinciden con el ensanchamiento del
  spread en el cambio de día (los datos solo traen precio de venta), así que no se pueden cobrar.
- `metas.py`: agrandar la mezcla del nivel 2 (sin freno) hasta promediar la meta. Con 0.55% diario: caída típica 43%; con 1%: 67%
  y 92% de probabilidad de caer a la mitad o más; con 1.5%: 85%. Hace falta Sharpe 3.3 / 4.8 / 6.0 para lograrlo con caída de 20%
  (la mezcla tiene ~1.5). Doblar tras perder cumple 1.5% el 97-98% de los días y termina el año perdiendo 96-98% de las veces.
- `meta_dia.py`: cerrar la ruptura al llegar a la meta empeora: de 0.107R por trade (cierre del día) a 0.076R (+3R) y 0.006R (+1R).
- Fallas de precio: los términos de Capital.com (8.12) tratan como abuso explotar cotizaciones erróneas o retrasos y permiten
  quitar las ganancias y suspender la cuenta. Descartado.

## El bot en vivo contra el backtest (`bot/tests/paridad.py`)
El código que opera la cuenta corrió minuto a minuto sobre precios reales de US100 y se comparó con el simulador:
- 2025, decidiendo con el precio del instante: 97% de las rupturas y 99% de los trades de Noise son los mismos
  (ruptura +17.4R contra +17.5R; Noise +1.2R contra -0.9R).
- 2025 y 2026, decidiendo con el cierre de la vela como el backtest: 97% a 100% iguales.
- La prueba descubrió y corrigió un error: un corte de horario dejaba fuera un día del cálculo de Noise.
Falta comprobar con la cuenta real de demo: rapidez, spread y tamaños mínimos de Capital.com.

## Límites
- La ventaja depende de la ejecución a las 9:35, el momento más movido. El spread real de esa hora no está medido.
- El scalper ya había probado otras rupturas en US100 2021-2026, así que ese tramo no es del todo virgen.
- Los spreads de 9 mercados son estimados. El petróleo solo tiene datos hasta 2023. No se probaron US30 ni Russell.
- 115 días de 2023-2026, aprox., quedaron fuera por huecos en los datos, días cortos o feriados.
- El 3:1 fijo salió mejor en el examen y peor en desarrollo. Cambiar por eso sería escoger viendo las respuestas.

## Reproducir
`histdata.py` y `binance_dl.py` bajan los datos; luego `test_engine.py`, `run_dev.py`, `rank_dev.py`, `decide_dev.py`,
`exam.py` y `check.py`, dentro de `lab/`.
