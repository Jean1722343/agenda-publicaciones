// Panel de Agenda Publicaciones. Sin librerías: el estado vive en `base.js` y cada vista se vuelve a pintar.
import { $, api, avatar, cuandoCae, cuentaDe, cuentasALaVista, estado, grupoDe, h, hora, mensaje, primera, publicacionesDe } from './base.js';
import { cambios, compositor } from './compositor.js';
import { bienvenida, cuentas, formularioCuenta } from './cuentas.js';
import { icono } from './iconos.js';
import { inicio } from './inicio.js';
import { calendario, contenido } from './vistas.js';

const VISTAS = { inicio, calendario, contenido, cuentas };
const NOMBRES = { inicio: 'Inicio', calendario: 'Calendario', contenido: 'Contenido', cuentas: 'Cuentas y redes' };
let ultima = '#inicio'; // a dónde se vuelve al cerrar una publicación

function ruta() {
  const [camino, consulta] = location.hash.slice(1).split('?');
  const [seccion, ident] = camino.split('/');
  return { seccion, ident, consulta: new URLSearchParams(consulta) };
}
const enCompositor = () => ['crear', 'editar'].includes(ruta().seccion);
export const salir = () => { location.hash = ultima; };

export function pintar() {
  const { seccion, ident, consulta } = ruta();
  if (estado.datos.cuentas.length === 1) estado.cuenta = estado.datos.cuentas[0].id;
  if (estado.cuenta && !estado.datos.cuentas.some((c) => c.id === estado.cuenta)) estado.cuenta = '';
  pintarLado(seccion);
  pintarAvisos();
  // Todo el panel toma el color de la cuenta que se está viendo.
  document.body.classList.toggle('de-cuenta', !!estado.cuenta);
  document.body.style.setProperty('--cuenta', estado.cuenta ? cuentaDe(estado.cuenta).color : null);

  const publicacion = seccion === 'editar' && estado.datos.publicaciones.find((p) => p.id === ident);
  const componer = estado.datos.cuentas.length > 0 && (seccion === 'crear' || publicacion);
  if (!componer && VISTAS[seccion]) ultima = `#${seccion}`;
  pintarCabeza(componer, publicacion);
  if (componer) {
    const dia = consulta.get('dia');
    $('#vista').replaceChildren(compositor(publicacion || null, dia ? new Date(`${dia}T12:00`) : null));
  } else {
    $('#vista').replaceChildren(...[!estado.datos.cuentas.length ? bienvenida() : (VISTAS[seccion] || inicio)()].flat());
  }
}

function pintarCabeza(componer, publicacion) {
  const c = estado.cuenta && cuentaDe(estado.cuenta);
  $('#cabeza').replaceChildren(...(componer
    ? [h('button', { class: 'boton cuadro', 'aria-label': 'Volver', onclick: salir }, icono('izquierda')),
      h('h1', { class: 'crece' }, publicacion ? 'Editar publicación' : 'Crear publicación')]
    : [c ? avatar(c, 'grande') : h('span', { class: 'avatar grande todas' }, icono('capas')),
      h('div', { class: 'crece' }, h('h1', {}, c ? c.nombre : 'Todas las cuentas'),
        h('small', {}, c ? resumenRedes(c) : `${estado.datos.cuentas.length} cuentas, cada una con sus redes`)),
      estado.datos.cuentas.length > 0 && h('a', { class: 'boton fuerte', href: '#crear' }, icono('mas'), 'Crear publicación')]));
}

function resumenRedes(c) {
  const n = Object.keys(c.redes).length;
  const todas = Object.keys(estado.datos.redes).length;
  return n === todas ? `Sus ${n} redes están conectadas` : n ? `${n} de ${todas} redes conectadas` : 'Sin redes conectadas';
}

/** Las cuentas a la izquierda: la que se elige decide lo que enseña todo el panel. */
function pintarLado(seccion) {
  const { cuentas: lista } = estado.datos;
  const boton = (id, dibujo, nombre) => {
    const suyas = publicacionesDe(id);
    const mal = suyas.filter((p) => grupoDe(p) === 'revisar').length;
    return h('button', { class: 'cuenta-lado', 'aria-pressed': String(estado.cuenta === id), onclick: () => verCuenta(id) },
      dibujo, h('span', { class: 'crece' }, nombre, id && h('small', { class: 'una-linea' }, proxima(suyas))),
      mal > 0 && h('span', { class: 'cuantas mal', title: `${mal} por revisar`, 'aria-label': `${mal} por revisar` }, String(mal)));
  };
  $('#cuentas-lado').replaceChildren(...[
    lista.length > 1 && boton('', h('span', { class: 'avatar todas' }, icono('capas')), 'Todas'),
    ...lista.map((c) => boton(c.id, avatar(c), c.nombre)),
    h('button', { class: 'cuenta-lado agregar-cuenta', onclick: () => formularioCuenta() }, h('span', { class: 'avatar hueco' }, icono('mas')), 'Agregar cuenta'),
  ].filter(Boolean));
  $('#menu').replaceChildren(...Object.entries(NOMBRES).map(([id, nombre]) => h('a', {
    href: `#${id}`, 'aria-current': id === seccion || (id === 'inicio' && !seccion) ? 'page' : null,
  }, icono(id), nombre)));
}

function proxima(suyas) {
  const sigue = suyas.filter((p) => grupoDe(p) === 'programadas').map(primera).filter((c) => new Date(c) > new Date()).sort()[0];
  return sigue ? `Sale ${cuandoCae(sigue)}, ${hora(sigue)}` : 'Nada programado';
}

function verCuenta(id) {
  if (enCompositor()) {
    if (!dejar()) return;
    salir();
  }
  estado.cuenta = id;
  localStorage.setItem('cuenta', id);
  pintar();
}

function pintarAvisos() {
  const avisos = [];
  const visibles = new Set(cuentasALaVista().map((c) => c.id));
  const revisar = estado.datos.publicaciones.filter((p) => visibles.has(p.cuenta) && grupoDe(p) === 'revisar').length;
  if (revisar && !enCompositor() && !(ruta().seccion === 'contenido' && estado.pestana === 'revisar')) {
    avisos.push(h('div', { class: 'aviso mal' }, icono('alerta'),
      h('span', { class: 'crece' }, revisar === 1 ? 'Una publicación necesita que la revises.' : `${revisar} publicaciones necesitan que las revises.`),
      h('button', { class: 'boton chico', onclick: () => { estado.pestana = 'revisar'; ruta().seccion === 'contenido' ? pintar() : location.hash = '#contenido'; } }, 'Revisar')));
  }
  if (!estado.datos.nube) {
    avisos.push(h('div', { class: 'aviso' }, icono('alerta'), 'AWS todavía no está conectado: por ahora solo se puede agendar en TikTok. Lo demás se queda en borrador.'));
  }
  if (estado.datos.aviso) avisos.push(h('div', { class: 'aviso' }, icono('alerta'), estado.datos.aviso));
  $('#avisos').replaceChildren(...avisos);
}

// ── Arranque ────────────────────────────────────────────────────────────────

/** Trae todo del servidor. El compositor pasa `false` para no perder lo que se está escribiendo. */
export async function cargar(repintar = true) {
  estado.datos = await api('GET', '/api/resumen');
  if (repintar) pintar();
}

/** Pregunta antes de perder lo que no se ha guardado. */
function dejar() {
  if (cambios.hay && !confirm('Tienes cambios sin guardar. ¿Salir de todos modos?')) return false;
  cambios.hay = false;
  return true;
}

let regresando = false;
window.addEventListener('hashchange', () => {
  if (regresando) { regresando = false; return; }
  if (!dejar()) { regresando = true; history.back(); return; }
  pintar();
  scrollTo(0, 0);
});
window.addEventListener('beforeunload', (e) => { if (cambios.hay) e.preventDefault(); });
$('#dialogo').addEventListener('close', () => $('#dialogo').replaceChildren());

const { consulta: vuelta } = ruta(); // regreso de Google
if (vuelta.has('conectado') || vuelta.has('error')) {
  history.replaceState(null, '', '#cuentas');
  mensaje(vuelta.get('error') || 'YouTube quedó conectado. Revisa que sea el canal correcto.');
}
cargar().catch((e) => mensaje(e.message));
// Se pone al día solo, sin interrumpir a quien está escribiendo.
setInterval(() => { if (!document.hidden && !$('#dialogo').open && !enCompositor()) cargar().catch(() => {}); }, 60000);
