# Resultados del backtest y análisis del reto $5,000 → $1,000,000

**Datos:** velas diarias de enero 2005 a octubre 2026 (21.8 años) de 13 mercados disponibles en Exness.
Incluyen spread y comisión estimados. Las señales se calculan al cierre y se ejecutan al día siguiente.
Empieza con $5,000.

## Sistema completo (con aprendizaje)

| Riesgo/trade | Riesgo abierto máx. | Capital final | Rend. anual | Peor caída | Sharpe | ¿Llega a $1M? |
|---|---|---|---|---|---|---|
| 0.5% | 6% | $42,379 | 10.3% | −22% | 0.74 | No |
| 1% | 10% | $78,416 | 13.5% | −28% | 0.62 | No |
| 2% | 15% | $246,163 | 19.6% | −43% | 0.64 | No |
| **3% (modo Reto)** | **20%** | **$1,741,768** | **30.8%** | **−47%** | **0.74** | **Sí, en marzo 2024 (19 años)** |
| 5% | 30% | $3,715,762 | 35.5% | −68% | 0.70 | Sí, en abril 2021 (16 años) |

Con 0.5% de riesgo: 2,963 trades, 45% ganadores, factor de beneficio 1.39. Ganaron las tres estrategias:
Donchian +0.21R por trade en promedio, Momentum +0.12R y RSI(2) +0.11R.

Rendimiento con 0.5% de riesgo por año: 15 de 21 años cerraron positivos. El peor fue 2011 (−4.2%) y el
mejor 2017 (+41%). Primera mitad del periodo: 8.9% anual; segunda mitad: 12.1% anual. El sistema no se
deterioró con el tiempo, lo cual es buena señal de que no está sobreajustado.

## Monte Carlo: ¿qué tan probable es llegar a $1M en 10 años?

4,000 simulaciones con los trades reales del backtest en orden aleatorio, unos 136 trades por año:

| Riesgo/trade | Capital mediano a 10 años | Prob. de llegar a $1M | Prob. de caer ≥ 50% en el camino |
|---|---|---|---|
| 0.5% | $12,493 | 0% | 0% |
| 1% | $29,820 | 0% | 0% |
| 2% | $147,893 | 2.5% | 1.2% |
| 3% | $587,098 | 37.9% | 17.9% |
| 5% | $6,056,993 | 83.9% | 85.0% |
| 8% | $53,565,115 | 92.7% | 100% |

El Monte Carlo trata los trades como independientes, así que es **optimista**: en la vida real los trades
se agrupan en rachas y las caídas son mayores, como muestra el backtest completo de arriba.

## ¿Cuál es la forma más rápida de llegar? (modo Turbo)

Probé distintos niveles de riesgo arrancando en 5 fechas distintas (2006, 2009, 2012, 2015 y 2018), para que
el resultado no dependa de un solo buen año de inicio:

| Riesgo/trade | Rend. anual mediano | Rend. anual en el peor arranque | Caída máx. mediana | Años a $1M (mediana) |
|---|---|---|---|---|
| 2% | 22.8% | 15.8% | −40% | 26 |
| 3% (Reto) | 28.4% | 25.1% | −52% | 21 |
| **4% (Turbo)** | **35.8%** | **18.9%** | **−59%** | **17** |
| 5% | 35.7% | 21.1% | −69% | 17 |
| 6% | 38.8% | 18.7% | −76% | 16 |
| 8% | 38.5% | 17.4% | −86% | 16 |

Hay un **límite de velocidad**. Pasando de 4%, el crecimiento casi no mejora (a lo mucho un año menos), pero
las caídas pasan de −59% a −86%. Es el criterio de Kelly en acción: más allá del punto óptimo, cada pérdida
cuesta más de lo que suma cada ganancia. La velocidad máxima de un sistema la pone su calidad (el ratio de
Sharpe), no el apalancamiento. Por eso Turbo usa 4%.

Agregar 11 mercados más (cruces de yen, NZD, CHF, Japón, Reino Unido, ETH, gas natural y Brent) **empeoró**
los resultados, así que el bot se queda con los 13 originales.

## Técnicas de grandes traders: cuáles sirven y cuáles no

Cada técnica se probó sobre el modo Turbo, arrancando en 2006, 2009, 2012, 2015 y 2018:

| Técnica (de quién viene) | Rend. anual mediano | Peor arranque | Caída típica | ¿Se adoptó? |
|---|---|---|---|---|
| Turbo base (4%) | 35.8% | 18.9% | −59% | — |
| Tomar la mitad de la ganancia a 2R ("asegurar ganancias") | 23.0% | 11.1% | −71% | No: corta a las ganadoras |
| Tomar la mitad a 3R | 26.0% | 15.9% | −72% | No |
| Stop a la entrada al ir 1R a favor (Paul Tudor Jones) | 31.6% | 18.1% | −63% | No |
| Fuerza relativa: sólo lo más fuerte (Antonacci) | 35.6% | 14.3% | −64% | No: no mejora |
| Liberar el riesgo de las ganadoras para abrir otras | 29.6% | 20.3% | −75% | No: más caídas, menos ganancia |
| **Pirámide: sumar a las ganadoras cada 2 ATR, hasta 3 unidades, 3% por unidad (Tortugas / Livermore)** | **45.2%** | **24.5%** | **−58%** | **Sí** |

La pirámide ganó en todo y en ambas mitades de la historia (30.7% y 47.4% anual contra 27.4% y 32.3%), con la
misma caída máxima (−59%) y mejor Sharpe (0.75 contra 0.66). Con ella, la mediana a $1M pasa de 17 a 14 años.
El modo Turbo del bot de Capital.com ya la usa.

## Revisión de diciembre 2026 (5 semanas en demo, 4 revisores independientes)

**Error encontrado en el bot real:** sumaba `balance + profitLoss`, pero en Capital.com `balance` ya incluye la
ganancia abierta. Lo abierto se contaba dos veces: el bot reportaba $8,979 (+79.6%) cuando el capital real era
de unos $6,650 (+33%). Se comprobó reconstruyendo la cuenta día por día con precios de mercado: el capital
reportado seguía "efectivo + 2.04 × ganancia abierta". Por eso el bot arriesgó de más (~3.9% por unidad en vez de
3%) y las caídas se veían del doble. Corregido; el historial se recalculó con una estimación.

**Tope de riesgo por tema (adoptado):** las posiciones que ganan si el dólar sube (vender EUR, GBP, AUD, oro,
plata, BTC; comprar USDJPY o USDCAD) cuentan como una sola apuesta, con tope de 15% de riesgo inicial; lo mismo
para "dólar abajo" y para "riesgo" (índices y petróleo). 15 arranques (cada año de 2006 a 2020):

| Financiamiento (swap) | Sin tope | Tope 15% por tema | Arranques en que mejora (rend. / caída / Sharpe) |
|---|---|---|---|
| 0% | 41.9% anual, caída −58%, Sharpe 0.77 | 56.4% anual, caída −56%, Sharpe 0.90 | 15 / 12 / 15 de 15 |
| 3% anual del nocional | 18.4% anual, caída −66%, Sharpe 0.50 | 28.4% anual, caída −62%, Sharpe 0.63 | 15 / 15 / 15 de 15 |

**Costos de financiamiento:** el backtest original no los incluía. Con 2-6% anual del nocional, el rendimiento
anual mediano baja de ~45% a entre 6% y 27%. El bot ahora guarda el efectivo diario para medir el costo real.

**Robustez del bot (corregido):** guarda el estado tras cada orden, recupera órdenes que quedaron sin registrar si
una corrida se cae, se niega a reiniciar si no puede cargar su estado, procesa cada vela diaria una sola vez (corre
cada 2 horas por los retrasos de GitHub), une la vela corta del domingo con la del lunes como en los datos del
backtest, hace todas las salidas antes que las pirámides y las entradas, cierra a mercado si el stop nuevo ya quedó
atrás del precio, y fija las versiones de las librerías.

**Más rápido: riesgo total de 25% a 35% (adoptado).** Con el tope de 15% por tema, el riesgo extra sólo puede ir a
apuestas distintas (otro tema), no a más de lo mismo. Mismos 15 arranques, 3% por unidad:

| Riesgo total | Rend. anual mediano (sin swap / swap 3%) | Peor arranque (sin / 3%) | Caída máx. mediana (sin / 3%) | Más rápido que 25% |
|---|---|---|---|---|
| 25% | 56.4% / 28.4% | 40.0% / 14.6% | −56% / −62% | — |
| 30% | 61.5% / 34.2% | 41.5% / 12.0% | −60% / −65% | 14 y 11 de 15 |
| **35%** | **60.8% / 34.7%** | **50.3% / 13.0%** | **−60% / −65%** | **15 y 12 de 15** |
| 40% | 61.4% / 32.4% | 44.1% / 11.7% | −60% / −65% | 12 y 13 de 15 |
| 45% | 63.1% / 34.7% | 36.9% / 9.3% | −59% / −64% | 13 y 12 de 15 |

Subir el riesgo por operación (4% o 5%) no aceleró y sí hundió más las caídas (−72% a −82%). El precio de ir más
rápido: unos 3 puntos más de caída típica.

**Resultado propio del bot:** el resumen separa lo que gana o pierde el bot de las operaciones manuales y los cobros
del bróker (que sí afectan el capital de la cuenta y, por lo tanto, el tamaño de las operaciones del bot).

**No devolver tanta ganancia (adoptado, dic-2026):** cuando una operación de tendencia ya va 5 veces lo que
arriesgó (5R), su stop móvil se pega a 1.5 ATR en lugar de 2.5-3 ATR. 15 arranques, configuración actual:

| Variante | Rend. anual mediano (sin / con swap 3%) | Peor arranque (con swap) | Más rápido / menos caída que la actual (con swap) |
|---|---|---|---|
| Actual | 60.8% / 34.7% | 13.0% | — |
| Pegar el stop a 1.5 ATR desde 3R | 56.3% / 28.1% | 12.9% | 1 / 2 de 15 |
| **Pegar el stop a 1.5 ATR desde 5R** | **69.0% / 36.9%** | **19.3%** | **13 / 11 de 15** |
| Pegar el stop a 1 ATR desde 5R | 65.5% / 33.1% | 15.9% | 10 / 14 de 15 |
| Pegar el stop a 1.5 ATR desde 6R | 63.5% / 35.8% | 21.0% | 11 / 10 de 15 |
| Cerrar todo a 4R | 63.7% / 32.7% | 16.1% | 9 / 8 de 15 |
| Cerrar todo a 10R | 66.0% / 35.3% | 17.5% | 12 / 9 de 15 |
| No devolver más de 40% tras 3R | 61.2% / 30.7% | 8.2% | 4 / 2 de 15 |

Pegar el stop demasiado pronto (3-4R) corta las tendencias antes de que crezcan; a partir de 5R ayuda.

**Cierres a mano:** si cierras a mano una posición del bot, la detecta (con velas de 1 hora revisa que el precio no
haya tocado su stop desde la corrida anterior), la anota como "cerrada a mano" con el precio de ese momento y sí
aprende de ella. Además la sigue "en sombra", sin dinero, con sus propias reglas hasta donde él la habría cerrado, y
el resumen compara tu cierre contra el suyo. Con suficientes comparaciones se podrá probar si conviene adoptar tu
criterio como regla.

**Costo de financiamiento real (medido, dic-2026):** del 1 al 17 de diciembre el efectivo de la cuenta bajó unos
$1.40 diarios por swaps y comisiones, ~0.7% anual del nocional; mucho menos que el 3% supuesto en las pruebas. Con 1%
anual, la configuración actual da 53.9% anual mediano (peor arranque 37.3%, caída típica −61%).

**Objetivo de volatilidad de la cuenta (probado, NO adoptado):** escalar el riesgo según la volatilidad de los
últimos 60 días. Con 1% de swap, el objetivo 30% (0.5-1x) baja la caída típica de −61% a −57% (menor caída en 15 de 15
arranques), pero el rendimiento mediano cae de 53.9% a 44.0% y el Sharpe no mejora (0.8 contra 0.9). Es cambiar
velocidad por calma, no una mejora; queda como opción (`vol_target` en el backtest) si se prefiere menos caída.

**Riesgo de saltos de precio (medido, 26-dic-2026):** los stops limitan la pérdida sólo si se ejecutan. En un
salto de índices o cripto (noche, fin de semana) la pérdida depende del tamaño total de esas posiciones. En su peor
momento, la configuración actual llega a ~10 veces el capital en índices y cripto (pirámides + aprendizaje). Peor
caso medido en 15 arranques, con 1% de swap:

| Tope de nocional (índices / cripto) | Rend. anual mediano | Caída típica | Pérdida si saltan −10% | Pérdida si saltan −20% |
|---|---|---|---|---|
| Sin tope (actual) | 54.6% | −61% | hasta 120% | hasta 240% |
| 6x / 2x | 49.9% | −63% | hasta 95% | hasta 189% |
| 5x / 1.5x | 48.8% | −61% | hasta 78% | hasta 157% |
| 4x / 1x | 45.8% | −58% | hasta 60% | hasta 120% |
| 3x / 1x | 42.3% | −55% | hasta 49% | hasta 98% |
| 2x / 0.5x | 22.7% | −55% | hasta 32% | hasta 64% |

Saltos de −10% en un día ya ocurrieron (2008, marzo de 2020); de −20%, una vez (1987). Opción `notional_cap` en el
backtest. **Activado en el bot el 29-dic-2026 con 4x / 1x** (elección del dueño).

**Hydra contra invertir en acciones (29-dic-2026, corregido: 2006-2025 en días hábiles; Hydra con 1% de swap):**

Una primera versión de esta tabla contaba los fines de semana de bitcoin como días de mercado y subestimaba todas las
ganancias anuales; ésta es la corregida.

| Estrategia | Anual | Caída máx. | Sharpe | Peor año | 1M MXN / 1M USD con 5,000 MXN al mes (mediana) |
|---|---|---|---|---|---|
| S&P 500 comprar y mantener | 10.8% | −55% | 0.62 | −37% | 7.2 / 32 años |
| La empresa más grande de EE.UU. al cierre de cada año (Exxon, Apple, Microsoft) | 17.3% | −37% | 0.70 | −26% | 5.7 / 22.5 años |
| Hydra actual | 58.5% | −61% | 1.06 | −30% | 2.7 / 8.6 años |
| Hydra tope 4x/1x | 48.0% | −58% | 0.97 | −26% | 3.0 / 10.2 años |
| 50% Hydra 4x/1x + 50% la más grande | 37.7% | −35% | 1.13 | −10% | 3.8 / 12.7 años |
| 50% Hydra 4x/1x + 50% S&P 500 | 33.3% | −38% | 1.08 | −10% | 4.1 / 14 años |
| 50% Hydra actual + 50% S&P 500 | 38.5% | −38% | 1.15 | −12% | 3.8 / 12.5 años |

La estrategia de "la número uno" le ganó al S&P 500 en 2006-2025 gracias a la era de Apple, pero los estudios de
largo plazo de Research Affiliates (Arnott) encuentran que la empresa más grande suele quedar por debajo del mercado
en la década siguiente; en 2026 la número uno (Nvidia) va −27%.

**Pendiente:** registrar el precio real de cierre cuando salta un stop (hoy se anota el nivel del stop) y los swaps
por posición; requiere verificar los campos de `/history/transactions` con la cuenta.

## Conclusión

- El sistema tiene ventaja real y consistente: es rentable en 21 años y en ambas mitades del periodo.
- Convertir $5,000 en $1,000,000 es multiplicar por 200. Ningún sistema serio lo hace en uno o dos años
  sin una probabilidad altísima de quemar la cuenta. Con el modo Reto (3%), históricamente tomó alrededor de
  19 años, con una caída de casi la mitad en el camino. A 10 años, la probabilidad es cercana a 1 de 3.
- Subir a 5% u 8% acelera la meta en el papel, pero casi garantiza caídas de más del 50%. En demo no
  cuesta nada probarlo; con dinero real es como se quiebran las cuentas.
- El rendimiento pasado no garantiza el futuro. Los CFDs con apalancamiento pueden hacerte perder todo el
  capital. Deja que la demo corra varios meses antes de pensar en dinero real.
