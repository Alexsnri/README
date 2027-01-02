# Protocolo de mejora semanal de Hydra

Una vez por semana (sábado, con los mercados cerrados) una sesión de Claude revisa el bot y, si los datos lo
justifican, lo mejora. Este archivo es su manual: lo que puede y no puede hacer, cómo decidir y qué se ha probado.

## Reglas que nunca se rompen

1. **No tocar dinero real.** El bot opera la cuenta demo. Pasar a real lo decide sólo el dueño.
2. **No subir el riesgo por operación por encima de lo probado** (3% por unidad, 35% total, 15% por tema, tope de tamaño 4x índices+petróleo / 1x cripto) sin
   que pase todo el protocolo y el dueño lo apruebe.
3. **No cerrar, abrir ni mover posiciones a mano** ni tocar las claves (secretos de GitHub).
4. **Un solo cambio de estrategia por semana**, como máximo. Cambiar varias cosas a la vez impide saber cuál ayudó.
5. **Nada entra al bot sin evidencia**: el evaluador, las pruebas y un revisor independiente (ver abajo).
6. **Si algo está roto, arreglarlo tiene prioridad** sobre buscar mejoras.
7. **Anotar todo lo probado en la bitácora**, se adopte o no. Probar muchas ideas hasta que una salga bien por
   casualidad es la forma más común de engañarse; la bitácora lo hace visible.

## Pasos de cada semana

1. **Salud del bot.** Corridas de la semana (`gh api repos/Alexsnri/README/actions/workflows/hydra.yml/runs`):
   ¿hubo fallas?, ¿cada vela diaria se procesó (campo `last_bar` en `state.json` de la rama `hydra-state`)?,
   errores, órdenes rechazadas, posiciones que no abrió el bot, cierres a mano y su comparación en sombra.
   También la tarea "Hydra capital" (`hydra-equity.yml`): `equity.json` debe actualizarse cada ~5 minutos.
2. **Números reales.** Capital, resultado propio del bot, riesgo por tema, piso si saltan todos los stops, costo de
   financiamiento (efectivo diario contra la suma del `journal.csv`), y si los resultados por operación (R) caben
   en lo que da el backtest.
3. **Investigación (opcional).** Elegir como máximo UNA hipótesis del pendiente de abajo (o una nueva con una razón
   clara, no "a ver qué sale"). Datos frescos: `python backtest/download_data.py <carpeta>`. Evaluar:
   `python backtest/evaluate.py <carpeta> '<opciones JSON>' [riesgo] [riesgo_total]`.
4. **Criterios de adopción** (los imprime `evaluate.py`): con 1% de financiamiento, rendimiento mediano mayor,
   peor arranque no más de 1 punto peor, caída mediana no más de 2 puntos peor, más rápida en al menos 11 de 15
   arranques y mejora en ambas mitades de arranques; sin costos, no peor. Además, **los valores vecinos** del
   parámetro también deben mejorar (si sólo funciona un valor exacto, es casualidad).
5. **Revisión independiente.** Antes de adoptar, lanzar un agente revisor (herramienta Agent) que no participó en la
   prueba: que reproduzca los números, busque errores en el código del backtest y del bot, y diga si la mejora es
   real o sobreajuste. Si tiene dudas fundadas, no se adopta.
6. **Implementar y probar.** Cambiar `capital/hydra_capital.py` (y `backtest/evaluate.py` BASE_* para que la base
   sea la nueva configuración), regenerar `capital/seed_learning.json` con `capital/make_seed.py` si cambió la
   estrategia, y correr `HYDRA_TEST_DATA=<carpeta> python capital/tests/run_tests.py <carpeta_temporal>`: todas
   deben pasar. Luego subir a `main`, lanzar una corrida en simulación contra la cuenta
   (`gh api -X POST repos/Alexsnri/README/actions/workflows/hydra.yml/dispatches -f ref=main -F 'inputs[dry_run]=true'`)
   y revisar su registro.
7. **Documentar** en `RESULTADOS.md` (si se adoptó) y en la bitácora de abajo (siempre).
8. **Informe al dueño**, corto y en español: cómo va, qué se revisó, qué se probó, qué cambió y por qué, y cuánto
   falta para las condiciones de dinero real (abajo).

## Condiciones para considerar dinero real (sólo informar; decide el dueño)

6 meses de demo (desde el 26-oct-2026), 60 o más operaciones cerradas, haber pasado una caída de 20% o más con
resultados dentro del rango del backtest, meses sin fallas técnicas, precio real de salida y costos registrados
por operación, estado en un repositorio privado y API key nueva. Empezar en modo Normal (1%), no Turbo.

## Pendiente (ideas a probar, en orden sugerido)

- **Ingeniería:** registrar el precio real de cierre de los stops y el swap por posición (verificar campos de
  `/history/transactions` y `/history/activity` con una corrida en simulación antes de usarlos).
- Semáforo de "listo para dinero real" en `STATUS.md`.
- Stops garantizados de Capital.com en índices y cripto: confirmar su costo en la cuenta y, si es bajo, probar
  si pueden sustituir al tope de tamaño 4x/1x y recuperar rendimiento.

## Bitácora (todo lo probado)

| Fecha | Idea | Resultado | Decisión |
|---|---|---|---|
| oct-2026 | Riesgo por operación 2-8% | Por encima de 4-5% no acelera y hunde la caída | Turbo con 3-4% |
| oct-2026 | 11 mercados más (sin tope por tema) | Empeora | No |
| oct-2026 | Tomar mitad de ganancia a 2R/3R | 23-26% contra 35.8% | No |
| oct-2026 | Stop a la entrada al ir 1R a favor | 31.6% contra 35.8% | No |
| oct-2026 | Fuerza relativa | No mejora | No |
| oct-2026 | Riesgo abierto contando el riesgo actual | Más caída, menos ganancia | No |
| oct-2026 | Pirámide de las Tortugas (2 ATR, 3 unidades, 3%) | 45.2% contra 35.8%, misma caída | **Sí** |
| dic-2026 | Tope de 15% de riesgo por tema | 15/15 arranques mejores con costos | **Sí** |
| dic-2026 | Costo de financiamiento 2-6% en el backtest | Medido real: ~0.7% del nocional al año | Se usa 1% |
| dic-2026 | Riesgo total 25% → 35% (con tope por tema) | Más rápido en 12-15 de 15 | **Sí** |
| dic-2026 | 4-6 mercados más (con tope por tema) | Ninguna combinación mejora | No |
| dic-2026 | Stop pegado 1.5 ATR desde 5R | Más rápido 13/15, menos caída 11/15 | **Sí** |
| dic-2026 | Cerrar todo a 4-10R; no devolver más de 30-50% | Peor o igual | No |
| dic-2026 | Objetivo de volatilidad de la cuenta | Menos caída pero 10 puntos menos de ganancia | No |
| 19-dic-2026 | Ventana de aprendizaje 20 / 40 / 50 (hoy 30) | Con 1% de swap: 53.5% / 54.9% / 54.3% contra 54.6%; más rápida en 7-8 de 15; ninguna cumple | No |
| 19-dic-2026 | Publicación de equity.json: GitHub disparaba el horario cada 4-6 h | Cada corrida ahora lanza la siguiente | Arreglado |
| 26-dic-2026 | Tope de nocional en índices+petróleo y cripto (protección contra saltos) | Actual: en su peor momento llega a ~10x el capital en índices/cripto; un salto de −10% costaría hasta 120% de la cuenta. Tope 3x/1x: −10% costaría hasta 49%, pero el rendimiento baja de 54.6% a 42.3% (con 1% de swap) y la caída típica mejora de −61% a −55% | **Sí, 4x/1x** (el dueño lo eligió el 29-dic) |
| 29-dic-2026 | Lote a pedido del dueño (15 arranques, 1% swap): freno por caída 15%/30%/sin freno; aprendizaje 0.5-1.5x, 0.25-2x, 0-1.5x; pirámide cada 1.5/2.5 ATR y 2/4 unidades; tope de saltos combinado con más riesgo total o por tema | Ninguna cumple: la mejor (freno desde 30%) es más rápida sólo en 9/15 y con más caída; subir el riesgo total o por tema no compensa el costo del tope de saltos (peor Sharpe) | No; la configuración actual queda como óptimo local |
| 2-ene-2027 | Salida de la RSI(2) (hoy: cierre sobre la SMA5 o 10 días): máximo 5/7/15/20 días; media de 3 o 10 días; 15 días + media de 10 | Base con datos frescos y tope 4x/1x: 46.4% / peor 28.0% / caída 57.6%. La mejor (7 días) es más rápida en 11/15 pero con rendimiento mediano menor (45.9%) y no mejora la primera mitad; las medias de 3/10 bajan la caída (~55%) pero ganan menos | No; la salida actual se queda |
