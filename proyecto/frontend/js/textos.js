// ============================================================
// Mensajes explicativos que ve la persona.
// Están separados de la lógica para poder editarlos sin riesgo: cambia el texto entre comillas
// (o entre comillas invertidas ` `) y recarga la página.
// ============================================================

const TEXTOS = {

  // Qué es cada parte del panel (aparecen como recuadros con una barra de color a la izquierda)
  pronostico:
    "Arriba ves el clima de ahora. La tabla muestra, para cada uno de los próximos 7 días, el estado del cielo, " +
    "la temperatura mínima y máxima, y la probabilidad de lluvia (💧). Fuente: Open-Meteo.",

  comunas:
    "Cada globo del mapa y cada fila de esta lista muestran la temperatura actual de una comuna, con su " +
    "mínima y máxima de hoy. Haz clic en una para ver su detalle.",

  historial:
    "Aquí comparamos el clima de hoy con el de este mismo día en los últimos 10 años, para ver si hace más calor " +
    "o más frío que antes. Un día suelto no prueba nada: lo que importa es la tendencia de todos los años juntos.",

  resumenIA:
    "Resumen escrito por inteligencia artificial (Gemini) a partir de los datos de más abajo. " +
    "Puede equivocarse: revisa siempre las cifras.",

  grafico:
    "Cada barra es la temperatura máxima de este mismo día en un año distinto. La barra naranja es la de hoy " +
    "(un pronóstico). La línea punteada es la tendencia de los años: si sube hacia la derecha, esta época se está calentando.",

  tablaFecha:
    "Esta misma fecha en cada año, del más antiguo al más reciente. Las flechas muestran si la temperatura subió " +
    "(↑) o bajó (↓) respecto del año anterior. Cambia mucho de un año a otro, y eso es normal.",

  tablaAnual:
    "Temperatura media y lluvia total de cada año completo. Mirar años enteros reduce el ruido de los días sueltos.",

  asistente:
    "Pregunta con tus propias palabras, por ejemplo cuánto ha cambiado el clima aquí. El asistente responde con " +
    "los datos de este lugar y dice de dónde sale cada cifra.",

  // Advertencias sobre cómo leer los datos
  fuenteHistorial:
    "Reanálisis ERA5 vía Open-Meteo (celdas de unos 25 km). No es una estación meteorológica. " +
    "El valor de hoy es un pronóstico, así que puede diferir un poco por el método.",

  resolucion:
    "El modelo tiene una resolución de varios kilómetros: comunas vecinas muestran valores muy parecidos.",

  // Cuando la tendencia no es clara (se usa con el número de años)
  tendenciaCorta:
    "Con solo unos años de datos, una tendencia es una pista y no una prueba.",

  // Panel inicial (cuando aún no se eligió ningún lugar)
  inicio: `
    <h2>Explora el clima</h2>
    <p class="sub">Descubre cómo está el clima hoy y cómo ha cambiado en los últimos 10 años.</p>
    <ol class="pasos">
      <li>Haz clic en un <b>país</b> del mapa. Prueba con <b>Chile</b>.</li>
      <li>Elige una <b>ciudad</b>: verás su clima de hoy y de los próximos 7 días. En Santiago también verás sus comunas.</li>
      <li>Baja en el panel para ver <b>cómo ha cambiado el clima aquí</b> y para preguntarle al asistente.</li>
    </ol>
    <div class="aviso">En los demás países, un clic muestra el clima de ese punto del mapa.</div>
    <details>
      <summary>Glosario rápido</summary>
      <dl>
        <dt>Pronóstico</dt><dd>Lo que se espera que pase en los próximos días, según un modelo del clima.</dd>
        <dt>Historial</dt><dd>Lo que ya pasó en años anteriores en ese lugar. Aquí viene de una reconstrucción del clima (reanálisis), no de una estación.</dd>
        <dt>Tendencia</dt><dd>Hacia dónde se mueven los datos con los años: subiendo, bajando o sin cambio claro.</dd>
        <dt>Promedio de la fecha</dt><dd>Lo normal para esta época del año en ese lugar, según los últimos 10 años.</dd>
      </dl>
    </details>`,
};

// Preguntas que se pueden tocar para probar el asistente
const PREGUNTAS_SUGERIDAS = [
  "¿Hace más calor hoy que hace 10 años?",
  "¿Esta época del año se está calentando?",
  "¿Va a llover esta semana?",
  "¿Cómo era el clima este mismo día en 2016?",
];
