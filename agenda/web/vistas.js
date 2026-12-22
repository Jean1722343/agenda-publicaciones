// El calendario y la lista de contenido.
import { api, avatar, cuandoCae, cuentaDe, cuentasALaVista, dia, estado, filtradas, filtroRedes, grupoDe, h, hora, mensaje, miniatura, mismoDia, primera, sellos, sePuedeAgendar } from './base.js';
import { icono } from './iconos.js';
import { cargar, pintar } from './app.js';

const DIA = (f) => `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, '0')}-${String(f.getDate()).padStart(2, '0')}`;
const mover = (f, dias) => new Date(f.getFullYear(), f.getMonth(), f.getDate() + dias);
const lunes = (f) => mover(f, -((f.getDay() + 6) % 7)); // la semana empieza en lunes

// ── Calendario ──────────────────────────────────────────────────────────────

export function calendario() {
  const semana = estado.periodo === 'semana';
  const hoy = new Date();
  const uno = new Date(estado.dia.getFullYear(), estado.dia.getMonth(), 1);
  const inicio = lunes(semana ? estado.dia : uno);
  const dias = semana ? 7 : Math.ceil((((uno.getDay() + 6) % 7) + new Date(uno.getFullYear(), uno.getMonth() + 1, 0).getDate()) / 7) * 7;
  const ir = (n) => () => {
    estado.dia = !n ? new Date() : semana ? mover(estado.dia, 7 * n) : new Date(uno.getFullYear(), uno.getMonth() + n, 1);
    pintar();
  };
  const periodo = (id, nombre) => h('button', {
    'aria-pressed': String(estado.periodo === id),
    onclick: () => { estado.periodo = id; localStorage.setItem('periodo', id); pintar(); },
  }, nombre);

  // Las redes que salen en el mismo minuto se juntan en una sola cita.
  const citas = filtradas(estado.cuenta).flatMap((p) => Object.entries(Object.groupBy(Object.keys(p.redes).filter((r) => !estado.red || r === estado.red), (r) => `${p.redes[r].cuando.slice(0, 16)}Z`))
    .map(([cuando, redes]) => ({ p, cuando, redes }))).sort((a, b) => a.cuando.localeCompare(b.cuando));

  const celda = (d) => {
    const pasado = d < mover(hoy, 0);
    return h('div', { class: `dia${!semana && d.getMonth() !== uno.getMonth() ? ' fuera' : ''}${mismoDia(d, hoy) ? ' hoy' : ''}` },
      h('div', { class: 'cabeza' }, h('span', { class: 'numero' }, String(d.getDate())),
        !pasado && h('a', { class: 'agregar', href: `#crear?dia=${DIA(d)}`, 'aria-label': `Crear publicación el ${dia(d)}` }, icono('mas'))),
      citas.filter((c) => mismoDia(c.cuando, d)).map(cita));
  };
  const titulo = semana
    ? `${inicio.toLocaleDateString('es-MX', { day: 'numeric', month: 'short' })} – ${mover(inicio, 6).toLocaleDateString('es-MX', { day: 'numeric', month: 'short', year: 'numeric' })}`
    : uno.toLocaleDateString('es-MX', { month: 'long', year: 'numeric' });
  return [
    h('div', { class: 'barra' }, h('h2', {}, titulo), filtroRedes(pintar),
      h('div', { class: 'segmentos', role: 'group', 'aria-label': 'Periodo' }, periodo('semana', 'Semana'), periodo('mes', 'Mes')),
      h('button', { class: 'boton', onclick: ir(0) }, 'Hoy'),
      h('button', { class: 'boton cuadro', 'aria-label': semana ? 'Semana anterior' : 'Mes anterior', onclick: ir(-1) }, icono('izquierda')),
      h('button', { class: 'boton cuadro', 'aria-label': semana ? 'Semana siguiente' : 'Mes siguiente', onclick: ir(1) }, icono('derecha'))),
    h('div', { class: `mes ${estado.periodo}` }, ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'].map((d) => h('div', { class: 'dia-nombre' }, d)),
      Array.from({ length: dias }, (_, i) => celda(mover(inicio, i)))),
  ];
}

function cita({ p, cuando, redes }) {
  const c = cuentaDe(p.cuenta);
  return h('a', { class: `cita ${grupoDe(p)}`, href: `#editar/${p.id}`, title: `${c.nombre}: ${p.titulo}`, color: c.color },
    miniatura(p.video.archivo),
    h('span', { class: 'cita-texto' },
      h('span', { class: 'cita-hora' }, !estado.cuenta && avatar(c, 'mini'), hora(cuando)),
      h('b', {}, p.titulo), sellos(p, redes)));
}

// ── Contenido ───────────────────────────────────────────────────────────────

const PESTANAS = {
  programadas: ['Programadas', 'No hay nada programado. Agenda un borrador o crea una publicación.'],
  borradores: ['Borradores', 'No hay borradores. Lo que guardes sin agendar aparece aquí.'],
  revisar: ['Por revisar', 'Todo en orden: ninguna publicación necesita que la revises.'],
  publicadas: ['Publicadas', 'Todavía no se ha publicado nada desde el panel.'],
};

export function contenido() {
  const todas = filtradas(estado.cuenta);
  const [, vacio] = PESTANAS[estado.pestana];
  const signo = estado.pestana === 'publicadas' ? -1 : 1;
  const grupos = cuentasALaVista().map((c) => [c, todas.filter((p) => p.cuenta === c.id && grupoDe(p) === estado.pestana)
    .sort((a, b) => signo * primera(a).localeCompare(primera(b)))]).filter(([, ps]) => ps.length);
  const forma = (id, nombre) => h('button', {
    'aria-pressed': String(estado.forma === id),
    onclick: () => { estado.forma = id; localStorage.setItem('forma', id); pintar(); },
  }, nombre);
  return [
    h('div', { class: 'barra' }, h('h2', {}, 'Contenido'), filtroRedes(pintar),
      h('div', { class: 'segmentos', role: 'group', 'aria-label': 'Forma' }, forma('galeria', 'Galería'), forma('lista', 'Lista'))),
    h('div', { class: 'pestanas', role: 'group', 'aria-label': 'Estado' }, Object.entries(PESTANAS).map(([id, [nombre]]) => {
      const n = todas.filter((p) => grupoDe(p) === id).length;
      return h('button', { 'aria-pressed': String(id === estado.pestana), onclick: () => { estado.pestana = id; pintar(); } },
        nombre, h('span', { class: `cuantas${id === 'revisar' && n ? ' mal' : ''}` }, String(n)));
    })),
    ...(grupos.length ? grupos.map(([c, ps]) => h('section', { class: 'panel', 'aria-label': c.nombre },
      (!estado.cuenta || estado.pestana === 'borradores') && h('div', { class: 'barra grupo' }, !estado.cuenta && avatar(c, 'chico'),
        h('h3', { class: 'crece' }, estado.cuenta ? 'Nada de esto sale hasta que lo agendes' : c.nombre),
        estado.pestana === 'borradores' && h('button', { class: 'boton', disabled: !sePuedeAgendar(), onclick: (e) => agendarTodo(e.currentTarget, c, ps) },
          ps.length === 1 ? 'Agendar el borrador' : `Agendar los ${ps.length} borradores`)),
      estado.forma === 'galeria' ? h('div', { class: 'galeria' }, ps.map(tarjeta)) : ps.map(fila))) : [h('div', { class: 'vacio' }, icono('contenido'), h('p', { class: 'suave' }, vacio))]),
  ];
}

const tarjeta = (p) => h('a', { class: 'tarjeta', href: `#editar/${p.id}` },
  h('span', { class: 'cartel' }, miniatura(p.video.archivo, 'llena'), sellos(p)),
  h('strong', {}, p.titulo), h('small', {}, `${cuandoCae(primera(p))}, ${hora(primera(p))}`));

export const fila = (p) => h('a', { class: 'fila', href: `#editar/${p.id}` }, miniatura(p.video.archivo),
  h('span', { class: 'crece' }, h('strong', {}, p.titulo), h('small', { class: 'una-linea' }, p.texto)),
  sellos(p), h('span', { class: 'cuando' }, dia(primera(p)), h('small', {}, hora(primera(p)))));

async function agendarTodo(boton, c, borradores) {
  if (!confirm(`¿Agendar ${borradores.length === 1 ? '1 publicación' : `${borradores.length} publicaciones`} de ${c.nombre} a la hora que tiene cada una?`)) return;
  const fallos = [];
  boton.disabled = true;
  for (const [i, p] of borradores.entries()) {
    boton.textContent = `Subiendo ${i + 1} de ${borradores.length}…`;
    try { await api('POST', `/api/publicaciones/${p.id}/agendar`); } catch (e) { fallos.push(`${p.titulo}: ${e.message}`); }
  }
  await cargar();
  mensaje(fallos.length ? `${fallos.length} no se agendaron. ${fallos[0]}` : 'Todo quedó agendado.');
}
