# Bot Apertura: cómo encenderlo

Opera una **segunda cuenta demo** de Capital.com, separada de la de Hydra. Corre gratis en GitHub, sin PC.
**Las llaves las pegas tú en GitHub. No se las mandes a nadie, tampoco a Claude por el chat.**

## 1. Crea la segunda cuenta (3 min)
1. Regístrate en capital.com **con un correo distinto** al de la cuenta de Hydra y cambia a **Demo**.
   Si fuera el mismo usuario, los dos bots podrían estorbarse: por eso este se niega a operar en ese caso.
2. No abras ninguna operación. El bot deja el saldo en $5,000 la primera vez.

## 2. Saca la llave (3 min)
1. Activa la verificación en dos pasos: **Configuración → Seguridad**.
2. **Configuración → Integraciones API → Generar nueva clave**, con una contraseña personalizada nueva.
3. Copia la llave: solo se muestra una vez.

## 3. Pégala en GitHub (2 min)
En github.com/Alexsnri/README: **Settings → Secrets and variables → Actions → New repository secret**. Crea estos tres
(son distintos a los de Hydra; no cambies los de Hydra):

| Nombre | Valor |
|---|---|
| `APERTURA_API_KEY` | la llave del paso 2 |
| `APERTURA_IDENTIFIER` | el correo de la cuenta nueva |
| `APERTURA_API_PASSWORD` | la contraseña personalizada del paso 2 |

Desde ese momento arranca solo. Para no esperar: **Actions → Apertura bot → Run workflow**.

## Dónde ver cómo va
- App de Capital.com, con la cuenta nueva: posiciones en vivo.
- GitHub, rama `apertura-state`, archivo `STATUS.md`: nivel, capital, caída, trades, avisos y si ya cumple para subir.

## Subir o bajar de nivel
El bot **nunca sube solo**. Pídeselo a Claude ("sube al nivel 1") o edita `trading-bot/apertura/nivel.json` en `main`:
pon el nivel nuevo y suma 1 a `pedido`. Se aplica en la siguiente corrida. Por protección, sí baja un nivel solo si la caída
llega al 75% del límite del nivel.

## Detenerlo
**Actions → Apertura bot → ··· → Disable workflow**, y cierra en Capital.com lo que quede abierto.

## Qué puede fallar
- GitHub es gratis pero no garantiza puntualidad. Si el bot llega tarde a una señal, no la persigue y lo anota en avisos.
- Si se cae a media sesión, cada posición conserva su stop en Capital.com y otro trabajo la retoma.
- El repositorio es público: cualquiera puede ver las reglas y los resultados, pero no las llaves.

## Pruebas (antes de cambiar el bot)
Desde `bot/tests`: `python fallas.py`, `python hydra.py YAHOO` y `python paridad.py DATOS 2025 [exacto]`.
