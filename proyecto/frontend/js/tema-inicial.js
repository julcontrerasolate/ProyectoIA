// Aplica el tema guardado (claro u oscuro) ANTES de que se dibuje la página, para que no parpadee.
// La elección la guarda el selector de la cabecera (ver "Tema" en app.js).
try {
  const guardado = localStorage.getItem("tema");
  if (guardado === "light" || guardado === "dark") document.documentElement.dataset.theme = guardado;
} catch (e) { /* si el navegador bloquea el almacenamiento, se usa el tema del sistema */ }
