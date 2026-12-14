# Visor climático (frontend)

Mapamundi interactivo: haz clic en un país y, en Chile, elige una ciudad para ver su clima de hoy, el pronóstico de 7 días y **cómo ha cambiado el clima en los últimos 10 años**. Santiago muestra además sus 34 comunas. Cada parte del panel trae un mensaje que explica qué es.

## Qué hay en cada archivo

| Archivo | Qué contiene | Cuándo lo editas |
|---|---|---|
| `index.html` | Solo la estructura: cabecera, mapa y panel | Casi nunca |
| `estilos.css` | La apariencia: colores (tema claro y oscuro), tamaños y tarjetas. Los colores están en variables al inicio | Para cambiar el diseño |
| `js/datos.js` | Las ciudades de Chile y las comunas de Santiago, con sus coordenadas | Para agregar ciudades o comunas |
| `js/textos.js` | **Todos los mensajes explicativos** y las preguntas sugeridas | Para cambiar un texto |
| `js/app.js` | Lo que hace la página, en secciones numeradas: mapa, clima, historial, resumen con IA, asistente, tema | Para cambiar el comportamiento |
| `js/tema-inicial.js` | Aplica el tema guardado antes de dibujar, para que no parpadee | Nunca |

## Qué ve la persona al elegir un lugar

1. **Clima de hoy** y tabla de los próximos 7 días.
2. **Comunas** (solo Santiago por ahora): un globo en el mapa y una fila por comuna.
3. **¿Cómo ha cambiado el clima aquí?** Aparece solo, sin preguntar:
   - un **resumen en palabras simples** escrito por IA (si Gemini está disponible);
   - la **tendencia** de esta época del año: se dice "se ha ido calentando" solo si es clara; si no, "no hay una tendencia clara";
   - la comparación de hoy con el mismo día de años anteriores y con los últimos 30 días;
   - un **gráfico** de la máxima de esta fecha en cada año, con una línea de tendencia;
   - **Ver historial completo:** la tabla año por año con flechas ↑ ↓, un selector para ver cualquier día y la serie de años completos.
4. **Asistente:** preguntas sugeridas y una caja libre. Responde con los datos del lugar y cita sus fuentes.

## Cómo funciona

Al abrirla desde la API (FastAPI), la página usa `/api/clima`, `/api/historico`, `/api/resumen` y `/api/preguntar`. Si la abres como archivo suelto, solo muestra el clima (consulta [Open-Meteo](https://open-meteo.com/) directo) y no aparecen el historial ni el asistente.

## Ejecutarlo con Docker (recomendado)

Desde `proyecto/`, con Docker Desktop abierto y tu `.env` con `GEMINI_API_KEY`:

```
docker compose up --build
```

Abre <http://localhost:8000>. Documentación de la API: <http://localhost:8000/docs>.

## Ejecutarlo sin Docker

Desde `proyecto/`, con el entorno virtual activo: `uvicorn api:app --reload --port 8000`.

## Notas

- Necesita internet: el mapa (OpenStreetMap), los países y el clima se cargan desde la red.
- Las coordenadas de ciudades y comunas son aproximadas, escritas a mano en `js/datos.js`. Verifícalas antes de mostrarlas como definitivas.
- El historial es un **reanálisis** (ERA5, celdas de ~25 km), no una estación meteorológica, y "hoy" es un **pronóstico**: pueden diferir por el método.
- Con 10 años, una tendencia es una pista, no una prueba.
