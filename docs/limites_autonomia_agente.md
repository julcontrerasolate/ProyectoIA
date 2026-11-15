# Límites de autonomía: Agente de logística y envíos

## Herramientas y nivel de riesgo

- consultar_estado_envio_detallado: bajo (solo lee el estado de un envío; no modifica nada).
- calcular_costo_envio: bajo (solo calcula un costo; no ejecuta acciones externas).
- generar_reembolso: alto (mueve dinero de forma irreversible).

## Herramientas que requieren aprobación humana

- generar_reembolso: un error de pedido o monto no se puede deshacer. Un supervisor debe responder "s" en `esperar_aprobacion` (15 s); cualquier otra respuesta o el timeout deniega el reembolso.
- Las otras dos no la requieren: son de solo lectura o cálculo, y exigirla no reduciría ningún riesgo real.

## Revisión de trazas

- Frecuencia: semanal sobre `trazas_agente.jsonl`, y tras cualquier cambio de prompt, herramientas o modelo.
- Qué se busca:
  - Reembolsos ejecutados sin aprobación registrada.
  - Herramientas repetidas muchas veces seguidas.
  - Argumentos fuera de lo razonable (montos altos, valores negativos).
  - Respuestas finales que contradicen la observación de la herramienta.
  - Promesas del agente que el sistema no cumple.

## Qué hacer ante un comportamiento inesperado

1. Desactivar la herramienta involucrada (quitarla de `herramientas`).
2. Localizar las interacciones en la traza por `session_id` y `timestamp`.
3. Revisar el docstring de la herramienta y el prompt.
4. Corregir y repetir las mismas entradas.
5. Reactivar y vigilar las siguientes trazas.
6. Si se movió dinero por error, avisar al responsable para corregirlo manualmente.

## Evidencia

- 9 trazas: 6 de `calcular_costo_envio` y 3 de `generar_reembolso` (2 denegadas, 1 aprobada).
- `esperar_aprobacion` está definida (línea 66) y llamada dentro de `generar_reembolso` (línea 173).
- Limitaciones conocidas: las aprobaciones se guardan solo en memoria (`registro_aprobaciones`), la traza no distingue rechazo de timeout, y el reembolso es simulado (sin pasarela de pago real).
