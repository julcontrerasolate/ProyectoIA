// ============================================================
// Datos geográficos: las ciudades de Chile y las comunas de Santiago.
// Las coordenadas están escritas a mano y son APROXIMADAS: sirven para consultar el clima, pero conviene
// verificarlas con una fuente oficial antes de presentarlas como definitivas.
//
// Para agregar las comunas de otra ciudad, añade una entrada a COMUNAS con el mismo formato:
//   Valparaíso: [["Viña del Mar", -33.0245, -71.5518], ...]
// ============================================================

// Cada ciudad: [nombre, región, latitud, longitud]
const CIUDADES = [
["Arica","Arica y Parinacota",-18.4783,-70.3126],["Iquique","Tarapacá",-20.2307,-70.1357],
["Antofagasta","Antofagasta",-23.6509,-70.3975],["Copiapó","Atacama",-27.3668,-70.3314],
["La Serena","Coquimbo",-29.9027,-71.2520],["Valparaíso","Valparaíso",-33.0472,-71.6127],
["Santiago","Metropolitana",-33.4489,-70.6693],["Rancagua","O'Higgins",-34.1708,-70.7444],
["Talca","Maule",-35.4264,-71.6554],["Chillán","Ñuble",-36.6063,-72.1034],
["Concepción","Biobío",-36.8201,-73.0444],["Temuco","La Araucanía",-38.7359,-72.5904],
["Valdivia","Los Ríos",-39.8196,-73.2452],["Puerto Montt","Los Lagos",-41.4693,-72.9424],
["Coyhaique","Aysén",-45.5712,-72.0685],["Punta Arenas","Magallanes",-53.1638,-70.9171]];
// Cada comuna: [nombre, latitud, longitud]
const COMUNAS = {Santiago: [
["Cerrillos",-33.495,-70.7117],["Cerro Navia",-33.4217,-70.7317],["Conchalí",-33.3833,-70.675],
["El Bosque",-33.5667,-70.6767],["Estación Central",-33.4533,-70.6783],["Huechuraba",-33.3667,-70.6333],
["Independencia",-33.4167,-70.66],["La Cisterna",-33.53,-70.6617],["La Florida",-33.5226,-70.5985],
["La Granja",-33.5367,-70.625],["La Pintana",-33.5833,-70.6333],["La Reina",-33.445,-70.535],
["Las Condes",-33.4083,-70.567],["Lo Barnechea",-33.35,-70.5167],["Lo Espejo",-33.5183,-70.6917],
["Lo Prado",-33.4433,-70.7233],["Macul",-33.4883,-70.5967],["Maipú",-33.5167,-70.7667],
["Ñuñoa",-33.4569,-70.5975],["Pedro Aguirre Cerda",-33.4917,-70.675],["Peñalolén",-33.485,-70.54],
["Providencia",-33.4314,-70.6093],["Pudahuel",-33.4417,-70.765],["Puente Alto",-33.6117,-70.5758],
["Quilicura",-33.3667,-70.7333],["Quinta Normal",-33.4333,-70.6833],["Recoleta",-33.4067,-70.64],
["Renca",-33.4,-70.7167],["San Bernardo",-33.5925,-70.7],["San Joaquín",-33.495,-70.625],
["San Miguel",-33.4967,-70.65],["San Ramón",-33.5367,-70.6417],["Santiago Centro",-33.4372,-70.6506],
["Vitacura",-33.39,-70.57]]};
// Rectángulo que encuadra a Chile continental (para hacer zoom al elegirlo)
const CHILE_BOUNDS = [[-56,-76],[-17.5,-66.5]];
// Respaldo: si la página no está servida por nuestra API, el clima se pide directo a Open-Meteo
const API = "https://api.open-meteo.com/v1/forecast";
