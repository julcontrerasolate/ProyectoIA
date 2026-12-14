// ============================================================
// Visor climático — LÓGICA (lo que hace la página)
//
//  1. Utilidades        formato de números, iconos, colores
//  2. Clima             pide el clima a nuestra API (o directo a Open-Meteo)
//  3. Mapa              mapa del mundo y capas
//  4. Navegación        Mundo › Chile › Ciudad, y cada pantalla del panel
//  5. Panel de ciudad   clima de hoy, próximos 7 días y comunas
//  6. Historial         ¿cómo ha cambiado el clima aquí? (comparación con 10 años)
//  7. Resumen con IA    texto simple escrito por Gemini
//  8. Asistente         preguntas en lenguaje natural
//  9. Países            polígonos clicables del mapamundi
// 10. Tema              claro / oscuro / automático
// 11. Inicio
//
// Los datos (ciudades y comunas) están en datos.js y los mensajes explicativos en textos.js.
// ============================================================


// ---------- 1. Utilidades ----------
const $ = id => document.getElementById(id);                                 // atajo para buscar un elemento por su id
const r0 = x => Math.round(x);
const f1 = v => v == null ? "–" : v.toFixed(1).replace(".", ",");            // 24.5 → "24,5"
const sg = d => (d > 0 ? "+" : "") + d.toFixed(1).replace(".", ",") + " °C"; // 3.5 → "+3,5 °C"
const ayuda = texto => `<p class="ayuda">ⓘ ${texto}</p>`;                    // recuadro explicativo
const larga = f => new Date(f + "T12:00").toLocaleDateString("es-CL", {day: "numeric", month: "long", year: "numeric"});
const dia = f => new Date(f + "T12:00").toLocaleDateString("es-CL", {weekday: "short", day: "numeric"});

// Código de clima de Open-Meteo (WMO) → texto e icono
const desc = c => c === 0 ? "Despejado" : c <= 2 ? "Parcialmente nublado" : c === 3 ? "Nublado" : c <= 48 ? "Niebla" :
  c <= 57 ? "Llovizna" : c <= 67 ? "Lluvia" : c <= 77 ? "Nieve" : c <= 82 ? "Chubascos" : c <= 86 ? "Chubascos de nieve" : "Tormenta";
const icono = c => c === 0 ? "☀️" : c <= 2 ? "⛅" : c === 3 ? "☁️" : c <= 48 ? "🌫️" : c <= 67 ? "🌧️" : c <= 77 ? "❄️" : c <= 86 ? "🌦️" : "⛈️";
const color = t => t < 10 ? "#3b82f6" : t < 19 ? "#0d9488" : t < 27 ? "#f59e0b" : "#dc2626";   // color del globo según la temperatura

// Diferencia entre dos temperaturas, en palabras: "+3,5 °C más cálido", "−1,2 °C más fresco" o "≈ igual"
const chip = d => d == null ? "sin dato" : Math.abs(d) < 0.5 ? "<b>≈ igual</b>"
  : `<b class="${d > 0 ? "sube" : "baja"}">${sg(d)}</b> ${d > 0 ? "más cálido" : "más fresco"}`;


// ---------- 2. Clima ----------
// Primero se intenta con nuestra API (FastAPI): guarda resultados en caché y es el único punto de salida.
// Si no existe (por ejemplo, al abrir el archivo suelto), se consulta Open-Meteo directamente.
const cache = new Map();

async function viaAPI(puntos) {
  const q = new URLSearchParams({lat: puntos.map(p => p[0]).join(","), lon: puntos.map(p => p[1]).join(",")});
  const r = await fetch("/api/clima?" + q);
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

async function directo(puntos) {
  const q = new URLSearchParams({
    latitude: puntos.map(p => p[0]).join(","), longitude: puntos.map(p => p[1]).join(","),
    current: "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
    daily: "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
    timezone: "auto", forecast_days: 7});
  const r = await fetch(`${API}?${q}`);
  if (!r.ok) throw new Error("HTTP " + r.status);
  const j = await r.json();
  return Array.isArray(j) ? j : [j];
}

// puntos: [[lat, lon], ...]  →  un resultado por punto
async function clima(puntos) {
  const key = puntos.join(";"), c = cache.get(key);
  if (c && Date.now() - c.t < 6e5) return c.d;          // guardado por 10 minutos
  let d;
  try { d = await viaAPI(puntos); } catch { d = await directo(puntos); }
  cache.set(key, {t: Date.now(), d});
  return d;
}


// ---------- 3. Mapa ----------
const map = L.map("mapa", {worldCopyJump: true, minZoom: 2}).setView([20, 0], 2);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 18, attribution: "© OpenStreetMap"}).addTo(map);
const capaCiudades = L.layerGroup().addTo(map);   // puntos azules de las ciudades
const capaPuntos = L.layerGroup().addTo(map);     // globos de las comunas o el punto elegido

// Estado actual de la pantalla
//   pais: país elegido · ciudad: índice en CIUDADES · datos: clima de la ciudad y sus comunas
//   tok / hl: marcas para ignorar respuestas atrasadas si la persona ya cambió de lugar
const S = {pais: null, ciudad: null, datos: null, tok: 0, hl: null, lugar: null};


// ---------- 4. Navegación ----------
function migas(partes) {                          // [[texto, función o null], ...]
  const nav = $("migas"); nav.innerHTML = "";
  partes.forEach(([t, fn], i) => {
    if (i) nav.insertAdjacentHTML("beforeend", "<span>›</span>");
    if (fn) { const b = document.createElement("button"); b.textContent = t; b.onclick = fn; nav.append(b); }
    else nav.append(t);
  });
}
const limpiar = () => { capaCiudades.clearLayers(); capaPuntos.clearLayers(); S.tok++; };

function inicio() {
  limpiar(); S.pais = null; S.ciudad = null; S.hl = null; map.flyTo([20, 0], 2);
  migas([["Mundo", null]]);
  $("panel").innerHTML = TEXTOS.inicio;
}

function entrarChile() {
  limpiar(); S.pais = "Chile"; S.ciudad = null; S.hl = null;
  map.flyToBounds(CHILE_BOUNDS, {padding: [10, 10]});
  migas([["Mundo", inicio], ["Chile", null]]);
  CIUDADES.forEach((c, i) => L.circleMarker([c[2], c[3]], {radius: 7, color: "#fff", weight: 2, fillColor: "#2563eb", fillOpacity: 1})
    .bindTooltip(c[0]).on("click", () => ciudad(i)).addTo(capaCiudades));
  $("panel").innerHTML = `<h2>Chile</h2><p class="sub">Elige una ciudad, en el mapa o en esta lista, para ver su clima.</p>` +
    CIUDADES.map((c, i) => `<button class="fila" data-i="${i}"><span>${c[0]}</span><small>${c[1]}</small></button>`).join("");
  $("panel").querySelectorAll(".fila").forEach(b => b.onclick = () => ciudad(+b.dataset.i));
}

function entrarOtro(nombre, capa) {
  limpiar(); S.pais = nombre; S.ciudad = null; S.hl = null;
  map.flyToBounds(capa.getBounds(), {padding: [20, 20], maxZoom: 6});
  migas([["Mundo", inicio], [nombre, null]]);
  $("panel").innerHTML = `<h2>${nombre}</h2><p class="sub">Haz clic en cualquier punto del país para ver su clima.</p>`;
}

function falla() {
  $("panel").innerHTML = `<div class="aviso">No se pudo consultar el clima. Revisa tu conexión e inténtalo de nuevo.</div>`;
}

// Un punto cualquiera del mapa (países que no son Chile, o un punto dentro de Chile)
async function puntoLibre(ll) {
  const tok = ++S.tok; capaPuntos.clearLayers();
  L.marker(ll).addTo(capaPuntos);
  $("panel").innerHTML = `<p class="sub">Consultando el clima…</p>`;
  try {
    const [d] = await clima([[+ll.lat.toFixed(3), +ll.lng.toFixed(3)]]);
    if (tok !== S.tok) return;
    $("panel").innerHTML = detalle("Punto seleccionado", `${ll.lat.toFixed(2)}°, ${ll.lng.toFixed(2)}°`, d) + '<div id="hist"></div>';
    historial(+ll.lat.toFixed(3), +ll.lng.toFixed(3), "este punto");
  } catch { if (tok === S.tok) falla(); }
}

async function ciudad(i) {
  const c = CIUDADES[i], tok = ++S.tok, comunas = COMUNAS[c[0]] || [];
  capaPuntos.clearLayers(); S.ciudad = i;
  map.flyTo([c[2], c[3]], comunas.length ? 11 : 10);
  migas([["Mundo", inicio], ["Chile", entrarChile], [c[0], null]]);
  $("panel").innerHTML = `<p class="sub">Consultando el clima de ${c[0]}…</p>`;
  try {
    S.datos = await clima([[c[2], c[3]], ...comunas.map(m => [m[1], m[2]])]);   // una sola consulta: ciudad + comunas
    if (tok !== S.tok) return;
    comunas.forEach((m, k) => {
      const t = S.datos[k + 1].current.temperature_2m;
      L.marker([m[1], m[2]], {icon: L.divIcon({className: "t-pin", html: `<b style="background:${color(t)}">${r0(t)}°</b>`, iconSize: [34, 20]})})
        .bindTooltip(m[0]).on("click", () => pintar(k)).addTo(capaPuntos);
    });
    pintar(null);
  } catch { if (tok === S.tok) falla(); }
}


// ---------- 5. Panel de una ciudad ----------
// k = null muestra la ciudad; k = número muestra esa comuna
function pintar(k) {
  const c = CIUDADES[S.ciudad], comunas = COMUNAS[c[0]] || [];
  const nombre = k === null ? c[0] : comunas[k][0];
  let html = k === null ? detalle(c[0], c[1], S.datos[0])
    : `<button class="btn" id="volver">← ${c[0]}</button>` + detalle(comunas[k][0], `Comuna de ${c[0]}`, S.datos[k + 1]);
  if (comunas.length) {
    html += `<h3>Comunas de ${c[0]}</h3>` + ayuda(TEXTOS.comunas) + comunas.map((m, j) => {
      const d = S.datos[j + 1];
      return `<button class="fila ${j === k ? "on" : ""}" data-k="${j}"><span>${m[0]}</span><small>${icono(d.current.weather_code)} ${r0(d.current.temperature_2m)}°C · ${r0(d.daily.temperature_2m_min[0])}° / ${r0(d.daily.temperature_2m_max[0])}°</small></button>`;
    }).join("") + `<p class="sub chico" style="margin-top:10px">${TEXTOS.resolucion}</p>`;
  }
  html += '<div id="hist"></div>';                    // aquí se dibuja el historial (sección 6)
  const p = $("panel"); p.innerHTML = html;
  p.querySelectorAll("[data-k]").forEach(b => b.onclick = () => { const j = +b.dataset.k; pintar(j); map.panTo([comunas[j][1], comunas[j][2]]); });
  if ($("volver")) $("volver").onclick = () => pintar(null);
  asistente(c[0]);                                    // caja de preguntas (sección 8)
  historial(k === null ? c[2] : comunas[k][1], k === null ? c[3] : comunas[k][2], nombre);
}

// Tarjeta del clima: temperatura de ahora y tabla de los próximos 7 días
function detalle(titulo, sub, d) {
  const c = d.current, y = d.daily;
  const filas = y.time.map((f, i) => `<tr><td>${dia(f)}</td><td>${icono(y.weather_code[i])} ${desc(y.weather_code[i])}</td>
    <td class="n">${r0(y.temperature_2m_min[i])}° / ${r0(y.temperature_2m_max[i])}°</td><td class="n">💧 ${y.precipitation_probability_max[i] ?? "–"}%</td></tr>`).join("");
  return `<h2>${titulo}</h2><p class="sub">${sub}</p>
    <div class="hoy"><span class="i">${icono(c.weather_code)}</span><span class="t">${r0(c.temperature_2m)}°C</span><span>${desc(c.weather_code)}</span></div>
    <div class="datos"><div>Sensación<b>${r0(c.apparent_temperature)}°C</b></div><div>Humedad<b>${c.relative_humidity_2m}%</b></div><div>Viento<b>${r0(c.wind_speed_10m)} km/h</b></div></div>
    <h3>Próximos 7 días</h3>${ayuda(TEXTOS.pronostico)}
    <table><tbody>${filas}</tbody></table>`;
}


// ---------- 6. Historial: ¿cómo ha cambiado el clima aquí? ----------
// Pide a la API la comparación del lugar con los últimos 10 años (/api/historico) y la dibuja.

// Frase sobre la tendencia, en palabras simples. "Clara" solo si la pendiente supera la variación normal entre años.
function fraseTendencia(t) {
  if (!t) return "";
  const d = t.por_decada;
  if (t.significativa)
    return `<p class="tendencia">${d > 0 ? "📈" : "📉"} En esta época del año las máximas se han ido <b class="${d > 0 ? "sube" : "baja"}">${d > 0 ? "calentando" : "enfriando"}</b>: ${sg(d)} por década en los últimos ${t.n} años.</p>`;
  return `<p class="tendencia">↔️ En esta época del año <b>no hay una tendencia clara</b> en los últimos ${t.n} años (${sg(d)} por década, dentro de la variación normal entre un año y otro). ${TEXTOS.tendenciaCorta}</p>`;
}

// Gráfico de barras: la máxima de esta misma fecha en cada año, la de hoy (naranja) y la línea de tendencia
function barras(anios, hoy, tend) {
  const dat = anios.filter(a => a.tmax != null).map(a => ({e: "'" + String(a.anio).slice(2), v: a.tmax, anio: a.anio}));
  if (hoy != null) dat.push({e: "hoy", v: hoy, h: true});
  if (dat.length < 2) return "";
  const pasados = dat.filter(d => !d.h);
  const ajuste = y => tend.recta.valor0 + tend.recta.pendiente * (y - tend.recta.anio0);   // valor de la recta en el año y
  const vs = dat.map(d => d.v);
  if (tend && pasados.length >= 2) vs.push(ajuste(pasados[0].anio), ajuste(pasados[pasados.length - 1].anio));
  const lo = Math.min(...vs) - 2, hi = Math.max(...vs) + 1, W = 340, bw = W / dat.length;
  const y = v => 100 - (v - lo) / (hi - lo) * 80;
  const cx = i => (i * bw + bw / 2).toFixed(1);
  const rect = dat.map((d, i) => `<rect x="${(i * bw + 3).toFixed(1)}" y="${y(d.v).toFixed(1)}" width="${(bw - 6).toFixed(1)}" height="${(100 - y(d.v)).toFixed(1)}" rx="2" style="fill:${d.h ? "#f59e0b" : "var(--ac)"}"/>
      <text x="${cx(i)}" y="${(y(d.v) - 3).toFixed(1)}" font-size="9" text-anchor="middle" style="fill:var(--fg)">${Math.round(d.v)}°</text>
      <text x="${cx(i)}" y="114" font-size="9" text-anchor="middle" style="fill:var(--mut)">${d.e}</text>`).join("");
  let linea = "";
  if (tend && pasados.length >= 2) {
    const i0 = dat.indexOf(pasados[0]), i1 = dat.indexOf(pasados[pasados.length - 1]);
    linea = `<line x1="${cx(i0)}" y1="${y(ajuste(pasados[0].anio)).toFixed(1)}" x2="${cx(i1)}" y2="${y(ajuste(pasados[pasados.length - 1].anio)).toFixed(1)}" stroke-dasharray="5 4" stroke-width="1.6" style="stroke:var(--fg)"/>`;
  }
  return `<svg viewBox="0 0 ${W} 120" width="100%" role="img" aria-label="Temperatura máxima en esta fecha, año por año">${rect}${linea}</svg>`;
}

// Tabla de esta misma fecha, año por año, con una flecha ↑ ↓ frente al año anterior (incluye hoy)
function tablaFecha(anios, hoy) {
  const filas = anios.map(a => ({e: a.anio, mx: a.tmax, mn: a.tmin}));
  if (hoy.tmax != null) filas.push({e: "Hoy (pronóstico)", mx: hoy.tmax, mn: hoy.tmin});
  const cuerpo = filas.map((a, i) => {
    const prev = i > 0 ? filas[i - 1] : null;
    let cambio = "–";
    if (prev && a.mx != null && prev.mx != null) {
      const d = a.mx - prev.mx;
      cambio = Math.abs(d) < 0.05 ? "→ 0" : `<span class="${d > 0 ? "sube" : "baja"}">${d > 0 ? "↑" : "↓"} ${Math.abs(d).toFixed(1).replace(".", ",")} °C</span>`;
    }
    return `<tr><td>${a.e}</td><td class="n">${f1(a.mx)}°</td><td class="n">${f1(a.mn)}°</td><td class="n">${cambio}</td></tr>`;
  }).join("");
  return `<table><thead><tr><th>Año</th><th class="n">Máx.</th><th class="n">Mín.</th><th class="n">Cambio</th></tr></thead><tbody>${cuerpo}</tbody></table>`;
}

function renderHist(j) {
  const md = j.mismo_dia, v = j.ventana30, hoy = j.hoy, li = [];
  if (hoy.tmax != null && md.pasado && md.pasado.tmax != null)
    li.push(`Hoy (máx. ${f1(hoy.tmax)}°) frente al mismo día de ${md.pasado.anio} (${f1(md.pasado.tmax)}°): ${chip(md.dif_pasado)}.`);
  if (hoy.tmax != null && md.dif_promedio != null)
    li.push(`Frente al promedio de esta fecha en los últimos ${md.n_anios} años (${f1(md.promedio)}°): ${chip(md.dif_promedio)}.`);
  if (v.dif_pasado != null || v.dif_promedio != null)
    li.push(`Últimos 30 días (hasta el ${larga(v.hasta)}): ${chip(v.dif_pasado)} que el mismo período del año pasado y ${chip(v.dif_promedio)} que el promedio de años anteriores.`);
  const c = j.cobertura;
  const filasAnual = j.anual.map(s => `<tr><td>${s.anio}${s.parcial ? " (parcial)" : ""}</td><td class="n">${f1(s.tmedia)} °C</td><td class="n">${s.precip == null ? "–" : Math.round(s.precip)} mm</td></tr>`).join("");
  const ta = j.tendencia_anual;
  const fraseAnual = !ta ? "" : `<p class="sub">Tendencia de la temperatura media anual: <b>${sg(ta.por_decada)} por década</b> (${ta.significativa ? "clara" : "no concluyente"}).</p>`;
  const fechaIni = `${md.anios.length ? md.anios[0].anio : c.desde.slice(0, 4)}-${hoy.fecha.slice(5)}`;
  return `<h3>¿Cómo ha cambiado el clima aquí?</h3>${ayuda(TEXTOS.historial)}
    <div id="resumen-ia" class="resumen-ia"></div>
    ${fraseTendencia(md.tendencia)}
    ${li.length ? "<ul>" + li.map(x => `<li>${x}</li>`).join("") + "</ul>" : '<p class="sub">Aún no hay datos para comparar.</p>'}
    <h4>Máxima en esta fecha, año por año</h4>
    ${barras(md.anios, hoy.tmax, md.tendencia)}
    ${ayuda(TEXTOS.grafico)}
    <details><summary>Ver historial completo</summary>
      <h4>Esta fecha, año por año</h4>${ayuda(TEXTOS.tablaFecha)}${tablaFecha(md.anios, hoy)}
      <h4>Elige otro día</h4>
      <p class="sub chico">Cualquier fecha entre el ${larga(c.desde)} y el ${larga(c.hasta)}:</p>
      <div class="fila-in"><input type="date" id="hfecha" min="${c.desde}" max="${c.hasta}" value="${fechaIni}"><button class="btn" id="hver">Ver ese día</button></div>
      <div id="hdia"></div>
      <h4>Año completo</h4>${ayuda(TEXTOS.tablaAnual)}
      <table><thead><tr><th>Año</th><th class="n">Temp. media</th><th class="n">Lluvia</th></tr></thead><tbody>${filasAnual}</tbody></table>${fraseAnual}
      <p class="sub chico">${TEXTOS.fuenteHistorial}</p>
    </details>`;
}

async function historial(lat, lon, nombre) {
  const id = lat + "," + lon; S.hl = id;               // marca de este lugar: si la persona cambia, se ignora la respuesta
  if (!$("hist")) return;
  $("hist").innerHTML = `<h3>¿Cómo ha cambiado el clima aquí?</h3><p class="sub">Calculando… (la primera vez en cada zona puede tardar unos segundos)</p>`;
  let r;
  try { r = await fetch(`/api/historico?lat=${lat}&lon=${lon}`); }
  catch { if (S.hl === id && $("hist")) $("hist").innerHTML = ""; return; }          // sin API (archivo suelto): no se muestra
  if (S.hl !== id || !$("hist")) return;
  if (r.status === 404) { $("hist").innerHTML = ""; return; }
  if (!r.ok) { $("hist").innerHTML = `<h3>¿Cómo ha cambiado el clima aquí?</h3><p class="sub">No se pudo cargar el historial. Inténtalo de nuevo en un momento.</p>`; return; }
  const j = await r.json();
  if (S.hl !== id || !$("hist")) return;
  $("hist").innerHTML = renderHist(j);
  $("hver").onclick = () => verDia(lat, lon);
  resumenIA(lat, lon, nombre, id);
}

// "Elige otro día": muestra un día cualquiera del historial
async function verDia(lat, lon) {
  const f = $("hfecha").value; if (!f) return;
  const out = $("hdia"); out.textContent = "Consultando…";
  try {
    const q = await fetch(`/api/historico/dia?lat=${lat}&lon=${lon}&fecha=${f}`);
    const d = await q.json().catch(() => ({}));
    if (!q.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Error " + q.status);
    out.innerHTML = `<p><b>${larga(d.fecha)}</b>: máx. ${f1(d.tmax)}° · mín. ${f1(d.tmin)}° · lluvia ${d.precip == null ? "–" : d.precip.toFixed(1).replace(".", ",")} mm.</p>` +
      (d.dif_promedio == null ? "" : `<p class="sub">Frente al promedio de esa fecha en los otros ${d.n_anios} años (${f1(d.promedio_tmax)}°): ${chip(d.dif_promedio)}.</p>`);
  } catch (e) { out.textContent = e.message || "No se pudo consultar ese día."; }
}


// ---------- 7. Resumen con IA ----------
// Texto de 3 o 4 frases, escrito por Gemini a partir de los datos del lugar. Aparece solo, sin preguntar.
// Si la API no tiene Gemini disponible, la caja simplemente se quita.
async function resumenIA(lat, lon, nombre, id) {
  if (!$("resumen-ia")) return;
  const h = await fetch("/healthz").then(r => r.json()).catch(() => null);
  if (S.hl !== id || !$("resumen-ia")) return;
  if (!h || !h.resumen_ia) { $("resumen-ia").remove(); return; }
  $("resumen-ia").innerHTML = `<p class="sub">Preparando un resumen en palabras simples…</p>`;
  try {
    const r = await fetch(`/api/resumen?lat=${lat}&lon=${lon}&lugar=${encodeURIComponent(nombre)}`);
    if (!r.ok) throw new Error("HTTP " + r.status);
    const j = await r.json();
    const caja = $("resumen-ia");
    if (S.hl !== id || !caja) return;
    caja.textContent = "";
    const p = document.createElement("p"); p.textContent = j.texto;                  // textContent: nunca se interpreta como HTML
    const e = document.createElement("div"); e.className = "etiqueta-ia";
    e.textContent = "✨ Generado con IA" + (j.simulado ? " (simulado)" : "") + ". " + TEXTOS.resumenIA;
    caja.append(p, e);
  } catch { if (S.hl === id && $("resumen-ia")) $("resumen-ia").remove(); }
}


// ---------- 8. Asistente ----------
// Caja para preguntar con palabras propias. Solo aparece si la API tiene el asistente listo.
async function asistente(lugar) {
  S.lugar = lugar;
  const j = await fetch("/healthz").then(r => r.json()).catch(() => null);
  if (!j || j.rag !== "listo" || S.lugar !== lugar) return;
  const previo = $("asist"); if (previo) previo.remove();
  $("panel").insertAdjacentHTML("beforeend", `<div id="asist"><h3>Pregúntale al asistente</h3>${ayuda(TEXTOS.asistente)}
    <div class="sugeridas">${PREGUNTAS_SUGERIDAS.map((q, i) => `<button type="button" data-q="${i}">${q}</button>`).join("")}</div>
    <textarea id="preg" rows="2" maxlength="500" placeholder="Escribe tu pregunta…"></textarea>
    <button class="btn" id="enviar">Preguntar</button><div id="resp"></div></div>`);
  $("asist").querySelectorAll("[data-q]").forEach(b => b.onclick = () => { $("preg").value = PREGUNTAS_SUGERIDAS[+b.dataset.q]; preguntar(lugar); });
  $("enviar").onclick = () => preguntar(lugar);
}

async function preguntar(lugar) {
  const q = $("preg").value.trim(); if (q.length < 3) return;
  const out = $("resp"); out.textContent = "Consultando…"; $("enviar").disabled = true;
  try {
    const r = await fetch("/api/preguntar", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({pregunta: q, ciudad: lugar})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Error " + r.status);
    out.textContent = "";
    const t = document.createElement("p"); t.textContent = d.respuesta; t.style.whiteSpace = "pre-wrap"; out.append(t);   // la respuesta se muestra como texto
    const ul = document.createElement("ul");
    (d.fuentes || []).forEach(f => {                      // fuentes: de dónde sale cada cifra
      const li = document.createElement("li"); li.style.fontSize = "12px";
      li.textContent = `[${f.id}] ${f.institucion || f.fuente}, ${f.titulo}${f.pagina ? `, p. ${f.pagina}` : ""} (${f.fecha}) `;
      if (/^https?:\/\//.test(f.url || "")) { const a = document.createElement("a"); a.href = f.url; a.target = "_blank"; a.rel = "noopener"; a.textContent = "abrir"; li.append(a); }
      ul.append(li);
    });
    out.append(ul);
  } catch (e) { out.textContent = e.message || "No se pudo consultar al asistente."; }
  $("enviar").disabled = false;
}


// ---------- 9. Países (polígonos clicables) ----------
// Descarga el contorno de los países y hace que cada uno responda al cursor y al clic.
fetch("https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json")
  .then(r => r.json()).then(t => {
    const base = {color: "#4b5563", weight: .8, fillColor: "#2563eb", fillOpacity: 0}, hover = {fillOpacity: .25};
    L.geoJSON(topojson.feature(t, t.objects.countries), {style: () => base, onEachFeature: (f, l) => {
      const n = f.properties.name, chile = n === "Chile";
      l.bindTooltip(chile ? "Chile — clic para explorar" : n, {sticky: true});
      l.on({mouseover: () => l.setStyle(hover), mouseout: () => l.setStyle(base),
        click: e => { if (S.pais === n) puntoLibre(e.latlng); else chile ? entrarChile() : entrarOtro(n, l); }});
    }}).addTo(map);
  }).catch(() => { $("panel").insertAdjacentHTML("beforeend", `<div class="aviso" style="margin-top:10px">No se pudo cargar el mapa de países (necesita internet).</div>`); });


// ---------- 10. Tema claro / oscuro / automático ----------
// La elección se guarda en el navegador. "Automático" sigue la configuración del sistema.
function aplicarTema(t) {
  const r = document.documentElement;
  if (t === "light" || t === "dark") r.dataset.theme = t; else delete r.dataset.theme;
}
function guardarTema(t) { try { t === "auto" ? localStorage.removeItem("tema") : localStorage.setItem("tema", t); } catch (e) {} }
function temaGuardado() { try { return localStorage.getItem("tema") || "auto"; } catch (e) { return "auto"; } }
$("tema").value = temaGuardado();
$("tema").onchange = e => { aplicarTema(e.target.value); guardarTema(e.target.value); };


// ---------- 11. Inicio ----------
inicio();
