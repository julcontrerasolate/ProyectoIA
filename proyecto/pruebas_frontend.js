// Pruebas del frontend (no necesitan navegador, servidor ni internet). Requieren Node.js:
//
//     node pruebas_frontend.js
//
// Cargan los archivos reales de frontend/js/ dentro de un navegador simulado y comprueban lo que dibujan:
// el historial, la tendencia, el gráfico, el resumen con IA, el asistente, la lista de comunas y el tema.
// Se ejecuta desde la carpeta proyecto/ (donde está frontend/).
const fs = require('fs'), vm = require('vm'), path = require('path');
const D = path.join(__dirname, 'frontend') + path.sep;
let ok = 0, mal = 0;
const t = (c, m) => { console.log((c ? 'ok  ' : 'MAL ') + m); c ? ok++ : mal++; };

// ---------- datos de ejemplo con la misma forma que entrega /api/historico ----------
function muestra() {
  const anios = [];
  for (let y = 2016; y <= 2025; y++) { const mx = +(22 + 0.3 * (y - 2016)).toFixed(1); anios.push({anio: y, tmax: mx, tmin: +(mx - 12).toFixed(1), precip: 0, tmax_ventana: mx}); }
  const anual = anios.map(a => ({anio: a.anio, tmedia: +(a.tmax - 6).toFixed(1), precip: 300, dias: 365, parcial: false}));
  anual.push({anio: 2026, tmedia: 17.5, precip: 280, dias: 335, parcial: true});
  const resumen = {
    cobertura: {desde: '2016-01-01', hasta: '2026-12-01', actualizado: '2026-12-07'},
    hoy: {fecha: '2026-12-06', tmax: 28.2, tmin: 14.0},
    mismo_dia: {anios, pasado: anios[9], promedio: 23.4, n_anios: 10, dif_pasado: 3.5, dif_promedio: 4.8,
      tendencia: {por_decada: 3.0, significativa: true, n: 10, recta: {anio0: 2016, valor0: 22.0, pendiente: 0.3}}},
    ventana30: {desde: '2026-11-02', hasta: '2026-12-01', actual: 27.0, anio_pasado: 26.5, promedio: 25.4, dif_pasado: 0.5, dif_promedio: 1.6},
    anual, tendencia_por_decada: 3.0, anios_tendencia: 10, tendencia_anual: {por_decada: 3.0, significativa: true, n: 10},
    fuente: 'Reanálisis ERA5 vía Open-Meteo (celda de ~25 km). El valor de hoy es pronóstico.'};
  const dia = {fecha: '2016-11-06', tmax: 25.1, tmin: 11.2, tmedia: 18.0, precip: 0, promedio_tmax: 24.0, n_anios: 10, dif_promedio: 1.1};
  return {resumen, dia};
}
const API_J = muestra();

// ---------- navegador simulado ----------
let log = [], quitados = new Set(), els = {};
const existe = id => ['mapa', 'migas', 'panel', 'tema'].includes(id) || (log.some(h => h.includes(`id="${id}"`)) && !quitados.has(id));
function elemento(id) {
  if (!els[id]) els[id] = {id, _h: '', textContent: '', value: '', style: {}, dataset: {}, hijos: [], onclick: null, disabled: false,
    get innerHTML() { return this._h; },
    set innerHTML(v) { this._h = v; if (id === 'panel') { log = [v]; quitados = new Set(); } else log.push(v); this.hijos = []; },
    insertAdjacentHTML(_, v) { log.push(v); this._h += v; }, append(...x) { this.hijos.push(...x); }, remove() { quitados.add(id); },
    querySelectorAll() { return []; }};
  return els[id];
}
const document = {getElementById: id => existe(id) ? elemento(id) : null, documentElement: {dataset: {}},
  createElement: tag => ({tag, textContent: '', style: {}, className: '', children: [], append(...x) { this.children.push(...x); },
    set href(v) { this._href = v; }, get href() { return this._href; }})};
const chain = () => new Proxy(function () {}, {get: (_, p) => p === 'then' ? undefined : chain(), apply: () => chain()});
const store = {};
let rutas = {}, llamadas = [];
const fetchSim = async (u, opt) => {
  u = String(u); llamadas.push([u, opt]);
  if (u.includes('world-atlas')) return new Promise(() => {});
  for (const k of Object.keys(rutas)) if (u.startsWith(k)) { const r = rutas[k]; if (r === 'RED') throw new TypeError('Failed to fetch'); return typeof r === 'function' ? r(u, opt) : r; }
  throw new TypeError('sin ruta: ' + u);
};
const resp = (cuerpo, status = 200) => ({ok: status < 300, status, json: async () => cuerpo});
const ctx = vm.createContext({document, L: new Proxy({}, {get: () => () => chain()}), topojson: {feature: () => ({})}, fetch: fetchSim,
  localStorage: {getItem: k => k in store ? store[k] : null, setItem: (k, v) => { store[k] = v; }, removeItem: k => { delete store[k]; }},
  URLSearchParams, Date, Math, console, setTimeout, Promise, Map, encodeURIComponent, JSON});
for (const f of ['js/datos.js', 'js/textos.js', 'js/app.js']) vm.runInContext(fs.readFileSync(D + f, 'utf8'), ctx, {filename: f});
const E = s => vm.runInContext(s, ctx);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const clonar = o => JSON.parse(JSON.stringify(o));

(async () => {
  const panel = elemento('panel');
  // ---- carga ----
  t(E('CIUDADES.length') === 16 && E('COMUNAS.Santiago.length') === 34, 'datos.js: 16 ciudades y 34 comunas de Santiago');
  t(E('typeof TEXTOS.historial') === 'string' && E('PREGUNTAS_SUGERIDAS.length') === 4, 'textos.js: mensajes explicativos y 4 preguntas sugeridas');
  t(panel.innerHTML.includes('Glosario rápido') && panel.innerHTML.includes('Explora el clima'), 'app.js arranca con la pantalla de inicio: instrucciones y glosario');

  // ---- renderHist ----
  ctx.DATOS_API = API_J;
  const html = E('renderHist(DATOS_API.resumen)');
  t(!/undefined|NaN/.test(html), 'historial: sin undefined ni NaN');
  t(html.includes('📈') && html.includes('calentando') && html.includes('+3,0 °C por década'), 'tendencia clara: "se han ido calentando: +3,0 °C por década"');
  t(html.includes('+3,5 °C') && html.includes('más cálido') && html.includes('mismo día de 2025'), 'compara hoy con el mismo día del año pasado (+3,5 °C más cálido)');
  t(html.includes('<line') && html.includes('stroke-dasharray'), 'gráfico: línea de tendencia punteada');
  t((html.match(/<rect/g) || []).length === 11, 'gráfico: 10 años + hoy = 11 barras');
  const tablaF = html.slice(html.indexOf('Esta fecha, año por año'), html.indexOf('Elige otro día'));
  t(tablaF.includes('Hoy (pronóstico)') && tablaF.includes('↑') && (tablaF.match(/<td>20\d\d<\/td>/g) || []).length === 10 && (tablaF.match(/<tr>/g) || []).length === 12,
    'tabla por fecha: encabezado + 10 años + fila de hoy, con flechas ↑');
  t((html.match(/class="ayuda"/g) || []).length >= 4, 'mensajes explicativos presentes (historial, gráfico, tabla por fecha, tabla anual)');
  t(html.includes('id="resumen-ia"') && html.includes('type="date"') && html.includes('value="2016-12-06"'), 'caja del resumen con IA y selector de fecha (parte de hace 10 años)');
  t(html.includes('de la temperatura media anual') && html.includes('(parcial)'), 'tendencia anual y año en curso marcado como parcial');
  const ruido = clonar(API_J.resumen); ruido.mismo_dia.tendencia.significativa = false; ruido.mismo_dia.tendencia.por_decada = 0.4;
  ctx.RUIDO = ruido; const h2 = E('renderHist(RUIDO)');
  t(h2.includes('no hay una tendencia clara') && !h2.includes('📈') && h2.includes('Con solo unos años'), 'tendencia no concluyente: lo dice y NO afirma que se calienta');
  const frio = clonar(API_J.resumen); frio.mismo_dia.tendencia.por_decada = -1.2; ctx.FRIO = frio;
  const h3 = E('renderHist(FRIO)'); t(h3.includes('📉') && h3.includes('enfriando'), 'tendencia clara a la baja: "enfriando"');
  const sinT = clonar(API_J.resumen); sinT.mismo_dia.tendencia = null; sinT.hoy.tmax = null; sinT.mismo_dia.dif_pasado = null; sinT.mismo_dia.dif_promedio = null; ctx.SINT = sinT;
  const h4 = E('renderHist(SINT)'); t(!/undefined|NaN/.test(h4) && !h4.includes('<line') && h4.includes('Últimos 30 días'), 'sin tendencia ni pronóstico de hoy: igual se muestra, sin línea');

  // ---- historial() y resumen con IA ----
  panel.innerHTML = '<div id="hist"></div>';
  rutas = {'/api/historico?': 'RED'}; await E('historial(-33.4, -70.6, "Santiago")'); t(elemento('hist').innerHTML === '', 'sin API (archivo suelto): el bloque se oculta');
  panel.innerHTML = '<div id="hist"></div>'; rutas = {'/api/historico?': resp({}, 404)}; await E('historial(-33.4, -70.6, "Santiago")'); t(elemento('hist').innerHTML === '', 'respuesta 404: se oculta');
  panel.innerHTML = '<div id="hist"></div>'; rutas = {'/api/historico?': resp({}, 502)}; await E('historial(-33.4, -70.6, "Santiago")'); t(elemento('hist').innerHTML.includes('No se pudo cargar el historial'), 'error 502: mensaje claro');
  panel.innerHTML = '<div id="hist"></div>'; llamadas = [];
  rutas = {'/api/historico?': resp(API_J.resumen), '/healthz': resp({resumen_ia: true, rag: 'listo'}),
           '/api/resumen?': resp({texto: 'Hoy está más cálido que el promedio. <img src=x onerror=alert(1)>', simulado: false})};
  await E('historial(-33.4, -70.6, "Santiago")'); await sleep(20);
  const cajaIA = elemento('resumen-ia');
  t(elemento('hist').innerHTML.includes('¿Cómo ha cambiado el clima aquí?'), 'con API: se muestra el historial sin que nadie pregunte');
  t(llamadas.some(([u]) => u.startsWith('/api/resumen?') && u.includes('lugar=Santiago')), 'pide el resumen con IA usando el nombre del lugar');
  t(cajaIA.hijos.length === 2 && cajaIA.hijos[0].textContent.includes('<img src=x onerror=alert(1)>') && cajaIA.hijos[1].textContent.includes('Generado con IA'),
    'resumen con IA: se pone como texto (un HTML inyectado no se interpreta) y lleva la etiqueta "Generado con IA"');
  panel.innerHTML = '<div id="hist"></div>'; rutas['/healthz'] = resp({resumen_ia: false, rag: 'listo'}); llamadas = [];
  await E('historial(-33.4, -70.6, "Santiago")'); await sleep(20);
  t(!existe('resumen-ia') && !llamadas.some(([u]) => u.startsWith('/api/resumen?')), 'sin Gemini disponible: la caja se quita y no se pide el resumen');
  panel.innerHTML = '<div id="hist"></div>'; rutas['/healthz'] = resp({resumen_ia: true}); rutas['/api/resumen?'] = resp({}, 503);
  await E('historial(-33.4, -70.6, "Santiago")'); await sleep(20);
  t(!existe('resumen-ia') && elemento('hist').innerHTML.includes('Año completo'), 'si el resumen falla (503): se quita la caja y el historial queda');
  panel.innerHTML = '<div id="hist"></div>'; let libera; rutas['/api/historico?'] = () => new Promise(r => { libera = r; });
  const p = E('historial(1, 2, "A")'); E('S.hl = "otro"'); libera(resp(API_J.resumen)); await p;
  t(!elemento('hist').innerHTML.includes('Año completo'), 'respuesta atrasada de un lugar anterior: se descarta');
  panel.innerHTML = '<div id="hist"></div>'; rutas = {'/api/historico?': resp(API_J.resumen), '/healthz': resp({resumen_ia: false})}; await E('historial(-33.4, -70.6, "S")');
  rutas['/api/historico/dia?'] = resp(API_J.dia); elemento('hfecha').value = '2016-11-06'; await elemento('hver').onclick();
  t(elemento('hdia').innerHTML.includes('6 de noviembre de 2016') && elemento('hdia').innerHTML.includes('máx.'), 'selector de fecha: muestra el 6 de noviembre de 2016');
  rutas['/api/historico/dia?'] = resp({detail: 'No hay datos para esa fecha.'}, 404); await elemento('hver').onclick();
  t(elemento('hdia').textContent === 'No hay datos para esa fecha.', 'fecha sin datos: muestra el mensaje de la API');

  // ---- asistente ----
  panel.innerHTML = '<div id="hist"></div>'; rutas = {'/healthz': resp({rag: 'listo'})}; await E('asistente("Santiago")');
  t(existe('asist') && panel._h.includes('Pregúntale al asistente') && panel._h.includes('¿Hace más calor hoy que hace 10 años?'), 'asistente: caja con mensaje explicativo y preguntas sugeridas');
  rutas = {'/healthz': resp({rag: 'cargando'})}; panel.innerHTML = ''; await E('asistente("Santiago")'); t(!existe('asist'), 'asistente aún no listo: la caja no aparece');
  panel.innerHTML = '<div id="hist"></div>'; rutas = {'/healthz': resp({rag: 'listo'})}; await E('asistente("Santiago")');
  elemento('preg').value = '¿Hace más calor hoy que hace 10 años?'; llamadas = [];
  rutas['/api/preguntar'] = resp({respuesta: 'Sí: hoy está +3,5 °C [DB1] <b>x</b>', fuentes: [
    {id: 'DB1', institucion: 'Open-Meteo', titulo: 'Historial de 10 anos del lugar', fecha: '2016-01-01 a 2026-12-01', url: 'https://open-meteo.com/en/docs/historical-weather-api'},
    {id: 'F1', institucion: 'X', titulo: 'T', fecha: '2026', url: 'javascript:alert(1)'}]});
  await E('preguntar("Santiago")');
  const cuerpo = JSON.parse(llamadas.find(([u]) => u === '/api/preguntar')[1].body);
  t(cuerpo.ciudad === 'Santiago' && cuerpo.pregunta.startsWith('¿Hace más calor'), 'la pregunta se envía junto con la ciudad');
  const out = elemento('resp');
  t(out.hijos[0].textContent.includes('<b>x</b>'), 'la respuesta se muestra como texto (no como HTML)');
  const items = out.hijos[1].children;
  t(items.length === 2 && items[0].children.length === 1 && items[1].children.length === 0, 'enlaces: solo las URL http(s) llevan "abrir"; una URL javascript: se descarta');

  // ---- ciudad: comunas con mensajes explicativos y el historial automático ----
  const mk = n => ({current: {temperature_2m: 24 + n % 3, apparent_temperature: 25, relative_humidity_2m: 40, weather_code: 2, wind_speed_10m: 10},
    daily: {time: ['2026-12-06', '2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11', '2026-12-12'], weather_code: [0, 1, 2, 3, 61, 80, 95],
      temperature_2m_min: [14, 14, 14, 14, 14, 14, 14], temperature_2m_max: [28, 28, 28, 28, 28, 28, 28], precipitation_probability_max: [0, 0, 5, 10, 60, 70, null]}});
  rutas = {'/api/clima?': resp(Array.from({length: 35}, (_, i) => mk(i))), '/api/historico?': resp(API_J.resumen), '/healthz': resp({rag: 'cargando', resumen_ia: false})};
  llamadas = []; await E('ciudad(6)'); await sleep(30);
  const pm = elemento('panel')._h;
  t(pm.includes('Santiago') && pm.includes('Próximos 7 días') && pm.includes('Cada globo del mapa'), 'ciudad: clima de hoy, 7 días y mensaje explicativo de las comunas');
  t((pm.match(/class="fila/g) || []).length === 34, 'ciudad: lista las 34 comunas de Santiago');
  t(llamadas.some(([u]) => u.startsWith('/api/historico?lat=-33.4489')), 'ciudad: pide el historial automáticamente, sin preguntar nada');
  const mg = elemento('migas').hijos;
  t(mg.length === 3 && mg[0].textContent === 'Mundo' && mg[1].textContent === 'Chile' && mg[2] === 'Santiago', 'barra de ubicación: Mundo › Chile › Santiago');

  // ---- tema ----
  elemento('tema').value = 'dark'; elemento('tema').onchange({target: {value: 'dark'}});
  t(document.documentElement.dataset.theme === 'dark' && store.tema === 'dark', 'tema oscuro: se aplica y se guarda');
  elemento('tema').onchange({target: {value: 'auto'}});
  t(document.documentElement.dataset.theme === undefined && !('tema' in store), 'tema automático: se quita el atributo y la preferencia');

  console.log(`\n${ok} correctas, ${mal} con problemas`);
  process.exitCode = mal ? 1 : 0;
})();
