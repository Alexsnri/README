# Bot Apertura: diseño y reglas del backtest

Estado: respuestas del dueño recogidas. El bot NO se construye hasta que el dueño vea los resultados.

## Qué y para qué
Bot intradía para Capital.com (cuenta demo nueva de $5,000, aparte de Hydra) que opera la ruptura del rango de
apertura de Nueva York y cierra todo el mismo día. Meta: la mayor ganancia sin pasar de 25% de caída.

## Lo que decidió el dueño
- Riesgo de 1% por trade. Compra y venta en corto. Entradas hasta las 12:00 NY; todo cerrado a las 15:55 NY.
- Quedarse con unos 3 mercados, escogidos entre divisas, índices, metales, petróleo y BTC.
- Tomar en cuenta la tendencia mayor, si mejora el resultado.
- Al llegar a 3R, probar no cerrar y subir el stop para proteger la ganancia.
- Unos 3 trades al día como meta flexible: más si hay buenas señales, sin forzar.
- Deciden los datos: ventana, tipo de entrada, stop, mover el stop, entrada contraria, riesgo simultáneo, noticias.
- Si la ruptura no pasa, usar otra estrategia intradía que sí pase.
- Correr en GitHub al inicio, con las llaves protegidas; servidor de paga más adelante. Que siga aprendiendo.

## No hace
No sube el riesgo para recuperar pérdidas. No opera dinero real. No toca la cuenta de Hydra.

## Enfoques
1. Laboratorio nuevo con las reglas exactas del dueño y, si algo pasa, bot sobre el código del scalper (elegido).
2. Encender el scalper tal cual: no prueba la idea del dueño.
3. Agregar la ruptura a Hydra: Hydra corre con velas diarias y horarios que GitHub retrasa.

## Reglas del backtest (escritas antes de ver resultados)
- Datos: velas de 1 minuto 2015-2026 (HistData; BTC de Binance desde 2017).
- **Desarrollo: 2015-2022. Examen final: 2023-2026, se abre una sola vez** y sin cambiar nada después.
- Ruptura, 288 variantes por mercado: ventana 9:00-9:30, 9:30-9:45 o 9:30-10:00; entrada al tocar o al cierre de
  5 min; stop al otro lado o a la mitad; salida 3R fijo, cierre del día, o 3R y luego stop móvil a 1R;
  stop a la entrada en +1R sí/no; tendencia ninguna, 1 h, 4 h o diaria (EMA 20 contra 50).
- Plan B, Noise Area: 16 variantes por mercado (m 1.0/1.25; stop 2/3 ATR; las 4 tendencias).
- Costos: spread de Capital.com x1.25, más medio spread de deslizamiento en stops y en entradas al toque.
  Estrés: spread x2. Si stop y objetivo caen en el mismo minuto, cuenta como stop.
- Por mercado se elige la variante con mejor t promediada con sus vecinas (cambiando un solo parámetro).
- Pasa a examen si en desarrollo: ganancia promedio > +0.05R, t > 2, positiva con spread x2, al menos 60% de las
  variantes positivas y al menos 5/8 de los años positivos. Máximo 3, uno por grupo correlacionado.
- Aprueba el examen si: ganancia promedio > 0, sigue positiva con spread x2, y la cartera a 1% cae menos de 25%.
- Entrada contraria, noticias y riesgo simultáneo se deciden solo con datos de desarrollo.

Aviso: el scalper ya vio US100, US500, oro, EURUSD, GBPUSD y BTC de 2021 a 2026, así que para esos mercados el
examen no es del todo virgen. Para Noise Area en US100, lo realmente nuevo es 2015-2020.

## Fijado antes de abrir el examen (solo con datos 2015-2022)
- Candidatos: **ORB US100** (9:00-9:30, entrada al cierre de vela de 5 min, stop al otro lado, stop a la entrada en
  +1R, salida al cierre, sin filtro de tendencia), **Noise US100** (m 1.0, 2 ATR) y **Noise US500** (m 1.0, 3 ATR).
  Los tres son del mismo grupo (índices de EE. UU.); ninguna divisa, metal, petróleo o cripto pasó.
- Sin entrada contraria. No opera en días de Fed; sí en días de empleo.
- A 1% por trade la caída en desarrollo fue de 29-34%, arriba del tope de 25%: se examina también a 0.5%.
