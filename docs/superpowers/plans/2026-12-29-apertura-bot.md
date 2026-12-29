# Plan: bot Apertura

Diseño: `docs/superpowers/specs/2026-12-29-apertura-design.md`, sección "El bot".

1. `bot/reglas.py`: reglas puras (niveles, calendario, ruptura, Noise, tamaños, vigilancia). Prueba: casos a mano.
2. `bot/apertura.py`: cliente de la cuenta, estado, órdenes, sesión del día, parte de Hydra, STATUS.md.
3. `bot/tests/`: corredor simulado con reloj falso.
   - Paridad: el bot corre minuto a minuto sobre datos reales y sus trades se comparan con el simulador del backtest.
   - Fallas: orden sin respuesta, corrida que se cae, arranque tarde, cuenta equivocada, sin llaves, relevo, bajar de nivel.
4. `.github/workflows/apertura.yml`: arranque horas antes, relevo entre trabajos, estado en la rama `apertura-state`.
5. `GUIA.md`: qué guarda el dueño y dónde.
6. Verificar todo, subir a la rama y pedir permiso para pasarlo a `main` (sin eso GitHub no lo ejecuta).
