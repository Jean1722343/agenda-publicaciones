// La primera pantalla: qué sigue, cómo va cada cuenta y qué salió.
import { avatar, cuandoCae, cuentaDe, cuentasALaVista, dia, ESTADOS, enlace, estado, falta, grupoDe, h, hora, miniatura, POR_SALIR, primera, publicacionesDe } from './base.js';
import { icono } from './iconos.js';
import { fila } from './vistas.js';

const PENDIENTES = [...POR_SALIR, 'atrasada'];
const seccion = (titulo, ...dentro) => h('section', { class: 'panel bloque', 'aria-label': titulo }, h('h2', {}, titulo), dentro);

/** Lo que falta por salir, en orden, con la hora de la próxima red. */
function pendientes(id) {
  return publicacionesDe(id).filter((p) => grupoDe(p) !== 'borradores').flatMap((p) => {
    const horas = Object.values(p.redes).filter((r) => PENDIENTES.includes(r.estado.estado) && new Date(r.cuando) > new Date()).map((r) => r.cuando).sort();
    return horas.length ? [{ p, cuando: horas[0] }] : [];
  }).sort((a, b) => a.cuando.localeCompare(b.cuando));
}

export function inicio() {
  const cola = pendientes(estado.cuenta);
  const salieron = publicacionesDe(estado.cuenta).filter((p) => grupoDe(p) === 'publicadas')
    .sort((a, b) => primera(b).localeCompare(primera(a))).slice(0, 4);
  return [h('div', { class: 'inicio' },
    h('div', { class: 'columna' }, cola.length ? siguiente(cola[0]) : nada(),
      cola.length > 1 && seccion('Después', cola.slice(1, 6).map(({ p }) => fila(p)), cola.length > 6 && h('a', { class: 'ver-mas', href: '#calendario' }, `Ver las ${cola.length} en el calendario`))),
    h('div', { class: 'columna' }, seccion(estado.cuenta ? 'Sus redes' : 'Tus cuentas', cuentasALaVista().flatMap((c) => (estado.cuenta ? redes(c) : cuenta(c)))),
      salieron.length > 0 && seccion('Ya salieron', salieron.map(publicada))))];
}

function siguiente({ p, cuando }) {
  const c = cuentaDe(p.cuenta);
  return h('section', { class: 'panel siguiente', 'aria-label': 'Lo que sigue' },
    miniatura(p.video.archivo, 'llena'),
    h('div', { class: 'siguiente-datos' },
      h('h2', {}, `Sale ${cuandoCae(cuando)} a las ${hora(cuando)}`), h('p', { class: 'falta' }, falta(cuando)),
      h('h3', {}, p.titulo), !estado.cuenta && h('span', { class: 'quien' }, avatar(c, 'chico'), c.nombre),
      h('ul', { class: 'salidas' }, Object.entries(p.redes).sort(([, a], [, b]) => a.cuando.localeCompare(b.cuando)).map(([red, r]) => h('li', {},
        icono(red), h('span', { class: 'crece' }, estado.datos.redes[red].nombre),
        h('span', { class: `como ${r.estado.estado}` }, ['programada', 'en_la_app'].includes(r.estado.estado) ? hora(r.cuando) : ESTADOS[r.estado.estado])))),
      h('a', { class: 'boton', href: `#editar/${p.id}` }, 'Abrir')));
}

const nada = () => h('div', { class: 'vacio' }, icono('calendario'), h('h2', {}, 'No hay nada programado'),
  h('p', { class: 'suave' }, 'Crea una publicación o agenda un borrador, y aquí verás cuándo sale.'),
  h('a', { class: 'boton fuerte', href: '#crear' }, icono('mas'), 'Crear publicación'));

/** Una cuenta y hasta qué día tiene videos: lo que dice cuándo hay que hacer más. */
function cuenta(c) {
  const cola = pendientes(c.id);
  const ultima = cola.map(({ p }) => Object.values(p.redes).map((r) => r.cuando).sort().at(-1)).sort().at(-1);
  return h('div', { class: 'renglon' }, avatar(c), h('div', { class: 'crece' }, h('strong', {}, c.nombre),
    h('small', {}, ultima ? `Tiene videos hasta el ${dia(ultima)}` : 'No tiene nada programado')),
  h('span', { class: 'cuantas', title: 'Por salir', 'aria-label': `${cola.length} por salir` }, String(cola.length)));
}

const redes = (c) => Object.entries(estado.datos.redes).map(([red, info]) => h('div', { class: 'renglon' }, icono(red),
  h('div', { class: 'crece' }, h('strong', {}, info.nombre), h('small', { class: 'una-linea' }, c.redes[red]?.usuario || 'Sin conectar')),
  c.redes[red] ? h('span', { class: 'como publicada' }, 'Conectada') : h('a', { class: 'boton chico', href: '#cuentas' }, 'Conectar')));

const publicada = (p) => h('div', { class: 'renglon' }, miniatura(p.video.archivo),
  h('div', { class: 'crece' }, h('strong', {}, p.titulo), h('small', {}, `${cuandoCae(primera(p))}, ${hora(primera(p))}`)),
  h('span', { class: 'ligas' }, Object.entries(p.redes).filter(([, r]) => /^https:\/\//.test(r.estado.enlace || '')).map(([red, r]) => {
    const e = enlace(r.estado.enlace, icono(red));
    e.setAttribute('aria-label', `Ver en ${estado.datos.redes[red].nombre}`);
    return e;
  })));
