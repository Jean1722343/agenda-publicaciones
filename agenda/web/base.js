// Lo que comparten todas las vistas: el estado, las llamadas al servidor y las piezas pequeñas.
// Todo el texto entra como texto (ver `h`), así que un título nunca puede inyectar HTML.
import { icono } from './iconos.js';
import { verImagen } from './imagenes.js';

export const $ = (s) => document.querySelector(s);

export const ESTADOS = {
  borrador: 'borrador', programada: 'programada', procesando: 'publicando…', publicando: 'publicando…',
  publicada: 'publicada', error: 'no salió', dudosa: 'revisar', atrasada: 'atrasada',
  por_enviar: 'va para tu celular', en_la_app: 'en tu celular', te_toca: 'publícala en tu celular', // TikTok: lo publica la persona
};
export const POR_SALIR = ['programada', 'por_enviar', 'en_la_app', 'te_toca']; // todavía se puede cambiar o cancelar
const POR_REVISAR = ['error', 'dudosa', 'atrasada'];

export const estado = {
  datos: { cuentas: [], publicaciones: [], redes: {}, nube: false },
  cuenta: localStorage.getItem('cuenta') || '', // la cuenta que se está viendo; vacía = todas
  periodo: localStorage.getItem('periodo') || 'mes',
  dia: new Date(),                              // el calendario enseña el mes o la semana de este día
  pestana: 'programadas',
  red: '',                                      // el filtro por red; vacío = todas
  forma: localStorage.getItem('forma') || 'galeria',
};

// ── Elementos ───────────────────────────────────────────────────────────────

/** Crea un elemento: h('button', { class: 'boton', onclick }, 'Texto', otroElemento) */
export function h(tipo, atributos = {}, ...hijos) {
  const e = document.createElement(tipo);
  for (const [k, v] of Object.entries(atributos)) {
    if (v === false || v == null) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'color') e.style.setProperty('--color', v);
    else if (k === 'value' || k === 'checked') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...hijos.flat(2).filter((x) => x != null && x !== false));
  return e;
}

export const enlace = (url, texto) => h('a', { href: url, target: '_blank', rel: 'noreferrer' }, texto);

export const interruptor = (titulo, detalle, atributos) => h('label', { class: 'interruptor' },
  h('span', {}, titulo, detalle && h('small', {}, detalle)), h('input', { type: 'checkbox', role: 'switch', ...atributos }));

/** Las iniciales de la cuenta sobre su color. */
export function avatar(c, clase = '') {
  const palabras = c.nombre.split(/\s+/).filter((p) => p.length > 2);
  const letras = (palabras.length > 1 ? palabras[0][0] + palabras.at(-1)[0] : c.nombre.slice(0, 2)).toUpperCase();
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(c.color.slice(i, i + 2), 16));
  const e = h('span', { class: `avatar ${clase}`, color: c.color, 'aria-hidden': 'true' }, letras);
  e.style.color = r * 0.299 + g * 0.587 + b * 0.114 > 150 ? '#14171c' : '#fff';
  return e;
}

// ── Servidor y avisos ───────────────────────────────────────────────────────

export async function api(metodo, ruta, cuerpo) {
  let r;
  try {
    r = await fetch(ruta, { method: metodo, headers: { 'X-Agenda': '1' }, body: cuerpo && JSON.stringify(cuerpo) });
  } catch {
    throw new Error('El panel está cerrado. Vuelve a abrirlo con iniciar.bat');
  }
  const datos = await r.json();
  if (!r.ok) throw new Error(datos.error);
  return datos;
}

let reloj;
export function mensaje(texto) {
  $('#mensaje').textContent = texto;
  clearTimeout(reloj);
  reloj = setTimeout(() => { $('#mensaje').textContent = ''; }, 6000);
}

/** Desactiva el botón mientras dura la acción, para que un doble clic no la repita. */
export async function ocupado(boton, texto, accion) {
  const antes = [...boton.childNodes];
  boton.disabled = true;
  boton.textContent = texto;
  try { return await accion(); } finally { boton.disabled = false; boton.replaceChildren(...antes); }
}

// ── Fechas ──────────────────────────────────────────────────────────────────

export const hora = (f) => new Date(f).toLocaleTimeString('es-MX', { hour: 'numeric', minute: '2-digit' });
export const dia = (f) => new Date(f).toLocaleDateString('es-MX', { weekday: 'short', day: 'numeric', month: 'short' });
/** «hoy», «mañana» o el día. */
export function cuandoCae(f) {
  const n = Math.round((new Date(f).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5);
  return n === 0 ? 'hoy' : n === 1 ? 'mañana' : n === -1 ? 'ayer' : dia(f);
}
/** Cuánto falta: «en 3 h 12 min». */
export function falta(f) {
  const min = Math.max(0, Math.round((new Date(f) - Date.now()) / 60000));
  if (min < 60) return `en ${min} min`;
  if (min < 1440) return `en ${Math.floor(min / 60)} h ${min % 60} min`;
  return min < 2880 ? `en ${Math.floor(min / 60)} horas` : `en ${Math.round(min / 1440)} días`;
}
export const mismoDia = (a, b) => new Date(a).toDateString() === new Date(b).toDateString();

/** Fecha → valor de <input type="datetime-local">, en la hora de esta computadora. */
export function paraCampo(fecha) {
  const f = new Date(fecha);
  return new Date(f - f.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
export const deCampo = (valor) => `${new Date(valor).toISOString().slice(0, 19)}Z`;

// ── Cuentas y publicaciones ─────────────────────────────────────────────────

/** Sin AWS todavía se puede agendar en TikTok: el video pasa al celular por el cable. */
export const sePuedeAgendar = () => estado.datos.nube || estado.datos.cuentas.some((c) => c.redes.tiktok);
export const cuentaDe = (id) => estado.datos.cuentas.find((c) => c.id === id) || { id, nombre: id, color: '#777777', redes: {} };
export const cuentasALaVista = () => estado.datos.cuentas.filter((c) => !estado.cuenta || c.id === estado.cuenta);
/** Las de una cuenta que además salen en la red del filtro. */
export const filtradas = (id) => publicacionesDe(id).filter((p) => !estado.red || p.redes[estado.red]);
export const publicacionesDe = (id) => estado.datos.publicaciones.filter((p) => !id || p.cuenta === id);
export const primera = (p) => Object.values(p.redes).map((r) => r.cuando).sort()[0];
export const estados = (p) => Object.values(p.redes).map((r) => r.estado.estado);
export const porRevisar = (p) => estados(p).some((e) => POR_REVISAR.includes(e));

/** En qué pestaña de Contenido va una publicación. */
export function grupoDe(p) {
  if (porRevisar(p)) return 'revisar';
  if (estados(p).includes('borrador')) return 'borradores';
  const terminada = Object.values(p.redes).every((r) => r.estado.estado === 'publicada');
  return terminada ? 'publicadas' : 'programadas';
}

/** Los logos de las redes de una publicación. Solo se escribe el estado de las que piden atención. */
export const sellos = (p, redes = Object.keys(p.redes)) => h('span', { class: 'sellos' }, redes.map((r) => {
  const e = p.redes[r].estado.estado;
  const texto = `${estado.datos.redes[r].nombre}: ${ESTADOS[e]}`;
  return h('span', { class: `sello ${e}`, title: texto, role: 'img', 'aria-label': texto },
    icono(r), POR_REVISAR.includes(e) && icono('alerta'), e === 'publicada' && icono('listo'));
}));

/** Botones para ver solo una red. */
export const filtroRedes = (alCambiar) => h('div', { class: 'filtro-redes', role: 'group', 'aria-label': 'Ver solo una red' },
  Object.entries(estado.datos.redes).map(([r, { nombre }]) => h('button', {
    title: estado.red === r ? 'Ver todas las redes' : `Solo ${nombre}`, 'aria-label': `Solo ${nombre}`, 'aria-pressed': String(estado.red === r),
    onclick: () => { estado.red = estado.red === r ? '' : r; alCambiar(); },
  }, icono(r))));

// ── Miniaturas ──────────────────────────────────────────────────────────────

const cuadros = new Map(); // archivo → promesa con la imagen
let turno = Promise.resolve();

/** Un fotograma del video. De uno en uno: varios videos abiertos a la vez dejarían al panel sin conexiones. */
function cuadro(archivo) {
  if (!cuadros.has(archivo)) cuadros.set(archivo, turno = turno.then(() => sacarCuadro(archivo)).catch(() => null));
  return cuadros.get(archivo);
}

async function sacarCuadro(archivo) {
  const v = document.createElement('video');
  const esperar = (evento) => new Promise((bien, mal) => {
    v.addEventListener(evento, bien, { once: true });
    v.addEventListener('error', mal, { once: true });
    setTimeout(mal, 8000);
  });
  try {
    v.muted = true;
    v.preload = 'auto';
    const abierto = esperar('loadedmetadata');
    v.src = `/videos/${archivo}`;
    await abierto;
    const listo = esperar('seeked');
    v.currentTime = v.duration / 4; // al principio suele estar en negro
    await listo;
    const lienzo = h('canvas', { width: 270, height: 480 });
    const escala = Math.max(270 / v.videoWidth, 480 / v.videoHeight);
    const [ancho, alto] = [v.videoWidth * escala, v.videoHeight * escala];
    lienzo.getContext('2d').drawImage(v, (270 - ancho) / 2, (480 - alto) / 2, ancho, alto);
    return lienzo.toDataURL('image/jpeg', 0.8);
  } finally {
    v.removeAttribute('src');
    v.load();
  }
}

const alVerse = new IntersectionObserver((entradas) => entradas.filter((e) => e.isIntersecting).forEach(async ({ target }) => {
  alVerse.unobserve(target);
  const imagen = await cuadro(target.dataset.video);
  if (imagen) target.replaceChildren(h('img', { src: imagen, alt: '' }));
}));

/** Lo que se ve de una publicación: un fotograma del video o la primera imagen, con cuántas son. */
export function miniatura(p, clase = '') {
  if (!p.video) {
    const n = p.imagenes.length;
    return h('span', { class: `miniatura ${clase}` }, h('img', { src: verImagen(p.imagenes[0]), alt: '', loading: 'lazy' }),
      n > 1 && h('span', { class: 'cuantas-son', title: `Carrusel de ${n} imágenes` }, icono('capas'), String(n)));
  }
  const e = h('span', { class: `miniatura ${clase}`, 'data-video': p.video.archivo }, icono('video'));
  alVerse.observe(e);
  return e;
}

// ── Diálogo ─────────────────────────────────────────────────────────────────

/** Abre un formulario. `alEnviar` recibe sus datos; si falla, el error se queda a la vista. */
export function abrir({ titulo, cuerpo, boton, alEnviar, izquierda }) {
  const error = h('p', { class: 'error-form', role: 'alert' });
  const enviar = h('button', { class: 'boton fuerte' }, boton);
  const form = h('form', {
    onsubmit: async (e) => {
      e.preventDefault();
      error.textContent = '';
      try { await ocupado(enviar, 'Un momento…', () => alEnviar(Object.fromEntries(new FormData(form)))); }
      catch (x) { error.textContent = x.message; }
    },
  }, h('h2', {}, titulo), cuerpo, error, h('div', { class: 'pie' }, izquierda,
    h('button', { class: 'boton', type: 'button', onclick: cerrar }, 'Cerrar'), enviar));
  $('#dialogo').replaceChildren(form);
  if (!$('#dialogo').open) $('#dialogo').showModal();
}
export const cerrar = () => $('#dialogo').close();

export const campo = (nombre, name, atributos = {}) => h('label', { class: 'campo' }, nombre,
  h('input', { name, autocomplete: 'off', required: true, ...atributos }));
