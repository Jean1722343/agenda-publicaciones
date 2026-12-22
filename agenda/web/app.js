// Panel de Agenda Publicaciones. Sin librerías: el estado vive en `datos` y cada vista se vuelve a pintar.
// Todo el texto entra con textContent (ver `h`), así que un título nunca puede inyectar HTML.

const $ = (s) => document.querySelector(s);
const ESTADOS = {
  borrador: 'borrador', programada: 'programada', procesando: 'publicando…', publicando: 'publicando…',
  publicada: 'publicada', error: 'no salió', dudosa: 'revisar', atrasada: 'atrasada',
  en_red: 'lista en TikTok', // TikTok la publica por su cuenta a la hora
};
const POR_REVISAR = ['error', 'dudosa', 'atrasada'];

let datos = { cuentas: [], publicaciones: [], redes: {}, nube: false };
let mes = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
const ocultas = new Set(JSON.parse(localStorage.getItem('ocultas') || '[]'));

// ── Utilidades ──────────────────────────────────────────────────────────────

/** Crea un elemento: h('button', { class: 'boton', onclick }, 'Texto', otroElemento) */
function h(tipo, atributos = {}, ...hijos) {
  const e = document.createElement(tipo);
  for (const [k, v] of Object.entries(atributos)) {
    if (v === false || v == null) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'color') e.style.setProperty('--color', v);
    else if (k === 'value' || k === 'checked') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...hijos.flat().filter((x) => x != null && x !== false));
  return e;
}

async function api(metodo, ruta, cuerpo) {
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
function mensaje(texto) {
  $('#mensaje').textContent = texto;
  clearTimeout(reloj);
  reloj = setTimeout(() => { $('#mensaje').textContent = ''; }, 5000);
}

/** Desactiva el botón mientras dura la acción, para que un doble clic no la repita. */
async function ocupado(boton, texto, accion) {
  const antes = boton.textContent;
  boton.disabled = true;
  boton.textContent = texto;
  try { return await accion(); } finally { boton.disabled = false; boton.textContent = antes; }
}

/** Sin AWS todavía se puede agendar en TikTok, que lo programa esta computadora. */
const sePuedeAgendar = () => datos.nube || datos.cuentas.some((c) => c.redes.tiktok);
const cuentaDe = (id) => datos.cuentas.find((c) => c.id === id) || { nombre: id, color: '#777777', redes: {} };
const hora = (f) => new Date(f).toLocaleTimeString('es-MX', { hour: 'numeric', minute: '2-digit' });
const dia = (f) => new Date(f).toLocaleDateString('es-MX', { weekday: 'short', day: 'numeric', month: 'short' });
const mismoDia = (a, b) => new Date(a).toDateString() === new Date(b).toDateString();
const primera = (p) => Object.values(p.redes).map((r) => r.cuando).sort()[0];
const visibles = () => datos.publicaciones.filter((p) => !ocultas.has(p.cuenta));
const estados = (p) => Object.values(p.redes).map((r) => r.estado.estado);
const esBorrador = (p) => estados(p).includes('borrador');
const largo = (t) => t.length; // JavaScript ya cuenta en UTF-16, igual que las redes

/** Fecha → valor de <input type="datetime-local">, en la hora de esta computadora. */
function paraCampo(fecha) {
  const f = new Date(fecha);
  return new Date(f - f.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
const deCampo = (valor) => `${new Date(valor).toISOString().slice(0, 19)}Z`;

const sellos = (p, redes = Object.keys(p.redes)) => h('span', { class: 'sellos' }, redes.map((r) => {
  const e = p.redes[r].estado.estado;
  return h('span', { class: `sello ${e}` }, `${datos.redes[r].nombre}${e === 'borrador' ? '' : ` · ${ESTADOS[e]}`}`);
}));

// ── Vistas ──────────────────────────────────────────────────────────────────

function pintar() {
  const seccion = (location.hash.slice(1).split('?')[0]) || 'calendario';
  document.querySelectorAll('nav a').forEach((a) => {
    a.hash === `#${seccion}` ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
  });
  pintarFiltro();
  pintarAvisos();
  const vista = { calendario, lista, cuentas }[seccion] || calendario;
  $('#vista').replaceChildren(...[!datos.cuentas.length && seccion !== 'cuentas' ? bienvenida() : vista()].flat());
}

function pintarFiltro() {
  $('#filtro').replaceChildren(...datos.cuentas.map((c) => h('label', { color: c.color },
    h('input', {
      type: 'checkbox', checked: !ocultas.has(c.id), onchange: (e) => {
        e.target.checked ? ocultas.delete(c.id) : ocultas.add(c.id);
        localStorage.setItem('ocultas', JSON.stringify([...ocultas]));
        pintar();
      },
    }), h('span', {}, c.nombre))));
}

function pintarAvisos() {
  const avisos = [];
  const revisar = datos.publicaciones.filter((p) => estados(p).some((e) => POR_REVISAR.includes(e)));
  if (revisar.length) {
    avisos.push(h('div', { class: 'aviso mal barra' },
      h('span', {}, revisar.length === 1 ? 'Una publicación necesita que la revises.' : `${revisar.length} publicaciones necesitan que las revises.`),
      revisar.slice(0, 3).map((p) => h('button', { class: 'boton chico', onclick: () => editor(p) }, p.titulo))));
  }
  if (!datos.nube) {
    avisos.push(h('p', { class: 'aviso' }, 'AWS todavía no está conectado: por ahora solo se puede agendar en TikTok. Lo demás se queda en borrador.'));
  }
  if (datos.aviso) avisos.push(h('p', { class: 'aviso' }, datos.aviso));
  $('#avisos').replaceChildren(...avisos);
}

const bienvenida = () => h('div', { class: 'vacio' }, h('h2', {}, 'Empieza por una cuenta'),
  h('p', { class: 'suave' }, 'Una cuenta junta las redes de una misma marca: su Instagram, su Facebook, su YouTube y su TikTok.'),
  h('button', { class: 'boton fuerte', onclick: () => formularioCuenta() }, 'Crear cuenta'));

function calendario() {
  const mover = (n) => () => { mes = new Date(mes.getFullYear(), mes.getMonth() + n, 1); pintar(); };
  const inicio = new Date(mes);
  inicio.setDate(1 - ((mes.getDay() + 6) % 7)); // la semana empieza en lunes
  const semanas = Math.ceil((((mes.getDay() + 6) % 7) + new Date(mes.getFullYear(), mes.getMonth() + 1, 0).getDate()) / 7);

  // Las redes que salen a la misma hora se juntan en una sola cita.
  const citas = visibles().flatMap((p) => {
    const horas = Object.groupBy(Object.keys(p.redes), (r) => p.redes[r].cuando);
    return Object.entries(horas).map(([cuando, redes]) => ({ p, cuando, redes }));
  }).sort((a, b) => a.cuando.localeCompare(b.cuando));

  const celdas = Array.from({ length: semanas * 7 }, (_, i) => {
    const d = new Date(inicio.getFullYear(), inicio.getMonth(), inicio.getDate() + i);
    const clase = `dia${d.getMonth() !== mes.getMonth() ? ' fuera' : ''}${mismoDia(d, new Date()) ? ' hoy' : ''}`;
    return h('div', { class: clase },
      h('button', { class: 'numero', 'aria-label': `Nueva publicación el ${dia(d)}`, onclick: () => editor(null, d) }, String(d.getDate())),
      citas.filter((c) => mismoDia(c.cuando, d)).map(({ p, cuando, redes }) => h('button', {
        class: `cita${redes.every((r) => p.redes[r].estado.estado === 'borrador') ? ' borrador' : ''}`,
        color: cuentaDe(p.cuenta).color, onclick: () => editor(p), title: `${cuentaDe(p.cuenta).nombre}: ${p.titulo}`,
      }, h('span', {}, hora(cuando)), h('b', {}, p.titulo), sellos(p, redes))));
  });
  return [
    h('div', { class: 'barra' }, h('h2', {}, mes.toLocaleDateString('es-MX', { month: 'long', year: 'numeric' })),
      h('button', { class: 'boton', 'aria-label': 'Mes anterior', onclick: mover(-1) }, '←'),
      h('button', { class: 'boton', onclick: () => { mes = new Date(new Date().getFullYear(), new Date().getMonth(), 1); pintar(); } }, 'Hoy'),
      h('button', { class: 'boton', 'aria-label': 'Mes siguiente', onclick: mover(1) }, '→')),
    h('div', { class: 'mes' }, ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'].map((d) => h('div', { class: 'dia-nombre' }, d)), celdas),
  ];
}

function lista() {
  const todas = visibles().sort((a, b) => primera(a).localeCompare(primera(b)));
  const terminada = (p) => Object.values(p.redes).every((r) => r.estado.estado === 'publicada'
    || (r.estado.estado === 'en_red' && new Date(r.cuando) < new Date()));
  const borradores = todas.filter(esBorrador);
  const filas = (ps) => h('div', { class: 'filas' }, ps.map((p) => h('div', { class: 'fila', color: cuentaDe(p.cuenta).color },
    h('span', {}, dia(primera(p)), h('br'), h('small', {}, hora(primera(p)))),
    h('div', {}, h('h3', {}, p.titulo), h('small', {}, h('i', { class: 'punto' }), cuentaDe(p.cuenta).nombre), sellos(p)),
    h('button', { class: 'boton chico', onclick: () => editor(p) }, 'Abrir'))));
  const pendientes = todas.filter((p) => !terminada(p));
  const hechas = todas.filter(terminada).reverse();
  return [
    h('div', { class: 'barra' }, h('h2', {}, 'Por salir'),
      borradores.length > 0 && h('button', { class: 'boton', disabled: !sePuedeAgendar(), onclick: (e) => agendarTodo(e.target, borradores) },
        `Agendar ${borradores.length === 1 ? 'el borrador' : `los ${borradores.length} borradores`}`)),
    pendientes.length ? filas(pendientes) : h('p', { class: 'suave' }, 'No hay nada pendiente.'),
    ...(hechas.length ? [h('h2', {}, 'Publicadas'), filas(hechas)] : []),
  ];
}

async function agendarTodo(boton, borradores) {
  if (!confirm(`¿Agendar ${borradores.length} publicaciones a la hora que tiene cada una?`)) return;
  const fallos = [];
  boton.disabled = true;
  for (const [i, p] of borradores.entries()) {
    boton.textContent = `Subiendo ${i + 1} de ${borradores.length}…`;
    try { await api('POST', `/api/publicaciones/${p.id}/agendar`); } catch (e) { fallos.push(`${p.titulo}: ${e.message}`); }
  }
  await cargar();
  mensaje(fallos.length ? `${fallos.length} no se agendaron. ${fallos[0]}` : 'Todo quedó agendado.');
}

function cuentas() {
  return [
    h('div', { class: 'barra' }, h('h2', {}, 'Cuentas'), h('button', { class: 'boton fuerte', onclick: () => formularioCuenta() }, 'Crear cuenta')),
    ...datos.cuentas.map((c) => h('section', { class: 'tarjeta', color: c.color },
      h('div', { class: 'barra' }, h('h2', {}, h('i', { class: 'punto' }), c.nombre),
        Object.keys(c.redes).length > 0 && h('button', { class: 'boton chico', onclick: (e) => comprobar(e.target, c) }, 'Comprobar'),
        h('button', { class: 'boton chico', onclick: () => formularioCuenta(c) }, 'Editar')),
      Object.entries(datos.redes).map(([red, info]) => h('div', { class: 'conexion' }, h('h3', {}, info.nombre),
        c.redes[red] ? h('span', {}, c.redes[red].usuario) : h('span', { class: 'suave' }, 'Sin conectar'),
        c.redes[red]
          ? h('button', { class: 'boton chico', onclick: () => desconectar(c, red) }, 'Desconectar')
          : h('button', { class: 'boton chico', disabled: !datos.nube && red !== 'tiktok', title: datos.nube || red === 'tiktok' ? null : 'Primero conecta AWS', onclick: () => CONECTAR[red](c) }, 'Conectar'))))),
  ];
}

async function comprobar(boton, c) {
  try {
    const r = await ocupado(boton, 'Comprobando…', () => api('POST', `/api/cuentas/${c.id}/comprobar`));
    const mal = Object.entries(r).filter(([, v]) => v !== 'bien');
    mensaje(mal.length ? mal.map(([red, v]) => `${datos.redes[red].nombre}: ${v}`).join(' · ') : `Todas las redes de ${c.nombre} responden bien.`);
  } catch (e) { mensaje(e.message); }
}

async function desconectar(c, red) {
  if (!confirm(`¿Desconectar ${datos.redes[red].nombre} de ${c.nombre}? Se borra su permiso de AWS.`)) return;
  try { await api('DELETE', `/api/cuentas/${c.id}/${red}`); await cargar(); } catch (e) { mensaje(e.message); }
}

// ── Diálogos ────────────────────────────────────────────────────────────────

/** Abre un formulario. `alEnviar` recibe sus datos; si falla, el error se queda a la vista. */
function abrir({ titulo, cuerpo, boton, alEnviar, izquierda, angosto = true }) {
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
  const d = $('#dialogo');
  d.className = angosto ? 'angosto' : '';
  d.replaceChildren(form);
  if (!d.open) d.showModal();
  return { form, error };
}
const cerrar = () => $('#dialogo').close();
$('#dialogo').addEventListener('close', () => $('#dialogo').replaceChildren()); // detiene el video

const campo = (nombre, name, atributos = {}) => h('label', { class: 'campo' }, nombre, h('input', { name, autocomplete: 'off', required: true, ...atributos }));
const casilla = (name, marcada, titulo, detalle) => h('label', { class: 'marca' },
  h('input', { type: 'checkbox', name, checked: marcada }), h('span', {}, titulo, h('br'), h('small', {}, detalle)));
const opciones = (nombre, name, lista) => h('label', { class: 'campo' }, nombre, h('select', { name }, lista));
const enlace = (url, texto) => h('a', { href: url, target: '_blank', rel: 'noreferrer' }, texto);

function formularioCuenta(c) {
  abrir({
    titulo: c ? 'Editar cuenta' : 'Crear cuenta', boton: 'Guardar',
    cuerpo: [campo('Nombre', 'nombre', { value: c?.nombre || '', maxlength: 60 }),
      campo('Color', 'color', { type: 'color', value: c?.color || '#2f7d6b' }),
      casilla('ia', c?.ia, 'Sus videos están hechos con IA', 'Cada red les pone su etiqueta de contenido con IA.'),
      casilla('ninos', c?.ninos, 'Sus videos son para niños', 'YouTube obliga a declararlo y quita los comentarios.')],
    izquierda: c && h('button', {
      class: 'boton borrar izquierda', type: 'button', onclick: async () => {
        if (!confirm(`¿Borrar la cuenta ${c.nombre} del panel? Tus redes no se tocan.`)) return;
        try { await api('DELETE', `/api/cuentas/${c.id}`); cerrar(); await cargar(); } catch (e) { mensaje(e.message); }
      },
    }, 'Borrar'),
    alEnviar: async (d) => {
      await api(c ? 'PUT' : 'POST', c ? `/api/cuentas/${c.id}` : '/api/cuentas', { ...d, ia: !!d.ia, ninos: !!d.ninos });
      cerrar();
      await cargar();
    },
  });
}

function conectarMeta(c) {
  abrir({
    titulo: `Conectar Meta a ${c.nombre}`, boton: 'Buscar páginas',
    cuerpo: [h('p', {}, 'Conecta la página de Facebook y el Instagram ligado a ella. En docs/conectar-cuentas.md está cómo crear el token.'),
      campo('Token del usuario del sistema', 'token', { type: 'password' })],
    alEnviar: async ({ token }) => {
      const paginas = await api('POST', '/api/meta/paginas', { token });
      if (!paginas.length) throw new Error('Ese token no alcanza ninguna página');
      abrir({
        titulo: `¿Cuál es la página de ${c.nombre}?`, boton: 'Conectar',
        cuerpo: opciones('Página', 'pagina', paginas.map((p) => h('option', { value: p.id },
          `${p.nombre} · ${p.instagram ? `Instagram @${p.instagram}` : 'sin Instagram ligado'}`))),
        alEnviar: async ({ pagina }) => {
          const r = await api('POST', `/api/cuentas/${c.id}/meta`, { token, pagina });
          cerrar();
          await cargar();
          mensaje(r.instagram ? 'Facebook e Instagram quedaron conectados.' : 'Facebook quedó conectado. Esa página no tiene un Instagram ligado.');
        },
      });
    },
  });
}

function conectarTikTok(c) {
  abrir({
    titulo: `Conectar TikTok a ${c.nombre}`, boton: 'Abrir TikTok',
    cuerpo: [h('p', {}, 'Se abre un Chrome aparte, solo para esta cuenta. Inicia sesión ahí con el TikTok correcto: tu contraseña no pasa por este panel.'),
      h('p', { class: 'suave' }, 'La cuenta tiene que poder programar desde la web (creador o empresa).')],
    alEnviar: async () => {
      await api('POST', `/api/cuentas/${c.id}/tiktok/abrir`);
      abrir({
        titulo: 'Inicia sesión en la otra ventana', boton: 'Ya entré y la cerré',
        cuerpo: h('p', {}, 'Cuando veas tu cuenta de TikTok, cierra esa ventana y vuelve aquí. El panel la abrirá un momento para leer el nombre de usuario.'),
        alEnviar: async () => {
          await api('POST', `/api/cuentas/${c.id}/tiktok`);
          cerrar();
          await cargar();
          mensaje('TikTok quedó conectado. Revisa que sea la cuenta correcta.');
        },
      });
    },
  });
}

async function conectarYouTube(c) {
  try {
    location.href = (await api('POST', `/api/cuentas/${c.id}/youtube`)).enlace;
  } catch (e) {
    if (!e.message.includes('app de Google')) return mensaje(e.message);
    abrir({
      titulo: 'Tu app de Google', boton: 'Guardar y seguir',
      cuerpo: [h('p', {}, 'Se hace una sola vez y sirve para todos tus canales. Los pasos están en docs/conectar-cuentas.md.'),
        campo('ID de cliente', 'client_id'), campo('Secreto de cliente', 'client_secret', { type: 'password' })],
      alEnviar: async (d) => { await api('POST', '/api/google/app', d); await conectarYouTube(c); },
    });
  }
}
const CONECTAR = { instagram: conectarMeta, facebook: conectarMeta, tiktok: conectarTikTok, youtube: conectarYouTube };

// ── Editor de publicaciones ─────────────────────────────────────────────────

function editor(p, fecha) {
  if (!datos.cuentas.length) return formularioCuenta();
  let video = p?.video;
  let ident = p?.id; // aparte de `p`: al guardar una nueva por primera vez ya se conoce su id
  const cuando = p ? new Date(primera(p)) : new Date(fecha || Date.now() + 864e5);
  if (!p) cuando.setHours(19, 0, 0, 0);
  const atendida = (red) => p?.redes[red] && !['borrador', 'programada', 'atrasada'].includes(p.redes[red].estado.estado);
  const algunaAtendida = p && Object.keys(p.redes).some(atendida);

  const cajaVideo = h('div', { class: 'columna' });
  const pintarVideo = () => cajaVideo.replaceChildren(...[
    video ? h('video', { src: `/videos/${video.archivo}`, controls: true, preload: 'metadata' }) : soltar('Elige un video MP4 o suéltalo aquí'),
    video && h('small', {}, `${video.nombre} · ${(video.bytes / 1048576).toFixed(1)} MB`),
    video && !algunaAtendida && h('button', { class: 'boton chico', type: 'button', onclick: () => { video = null; pintarVideo(); } }, 'Cambiar video'),
  ].filter(Boolean));

  function soltar(texto) {
    const caja = h('label', {
      class: 'soltar', ondragover: (e) => { e.preventDefault(); caja.classList.add('encima'); },
      ondragleave: () => caja.classList.remove('encima'),
      ondrop: (e) => { e.preventDefault(); recibir(e.dataTransfer.files[0]); },
    }, texto, h('input', { type: 'file', accept: 'video/mp4', 'aria-label': 'Video', onchange: (e) => recibir(e.target.files[0]) }));
    return caja;
  }

  function recibir(archivo) {
    if (!archivo) return;
    const barra = h('progress', { max: 1, value: 0 });
    cajaVideo.replaceChildren(h('div', { class: 'soltar' }, 'Guardando…', barra));
    const x = new XMLHttpRequest(); // fetch no informa del avance de una subida
    x.upload.onprogress = (e) => { barra.value = e.loaded / e.total; };
    x.onloadend = () => {
      let r = {};
      try { r = JSON.parse(x.responseText); } catch { /* se cortó la conexión */ }
      if (x.status === 200) video = { ...r, nombre: archivo.name };
      else error.textContent = r.error || 'No se pudo guardar el video';
      pintarVideo();
    };
    x.open('POST', '/api/videos');
    x.setRequestHeader('X-Agenda', '1');
    x.send(archivo);
  }

  const texto = h('textarea', { name: 'texto', rows: 6, value: p?.texto || '' });
  const fechaGeneral = h('input', { type: 'datetime-local', required: true, value: paraCampo(cuando) });
  const selector = h('select', { name: 'cuenta', disabled: algunaAtendida }, datos.cuentas.map((c) => h('option', { value: c.id }, c.nombre)));
  selector.value = p?.cuenta || datos.cuentas.find((c) => !ocultas.has(c.id))?.id || datos.cuentas[0].id;
  const ia = casilla('ia', p?.ia, 'Hecho con IA', 'La red le pone su etiqueta.');
  const ninos = casilla('ninos', p?.ninos, 'Para niños', 'Solo lo usa YouTube.');

  const zona = h('div', { class: 'columna' });
  const filas = {};
  function pintarRedes(desdeCuenta) {
    const c = cuentaDe(selector.value);
    if (desdeCuenta) { ia.querySelector('input').checked = c.ia; ninos.querySelector('input').checked = c.ninos; }
    zona.replaceChildren(...Object.entries(datos.redes).map(([red, info]) => filaRed(red, info, c)));
    contar();
  }

  function filaRed(red, info, c) {
    const previa = p?.redes[red];
    if (atendida(red)) return filaAtendida(red, info, previa);
    const conectada = c.redes[red];
    const activa = h('input', { type: 'checkbox', checked: p ? !!previa : !!conectada || !datos.nube, disabled: datos.nube && !conectada && !previa, onchange: contar });
    const cuandoRed = h('input', { type: 'datetime-local', 'aria-label': `Hora de ${info.nombre}`, value: paraCampo(previa?.cuando || deCampo(fechaGeneral.value)) });
    cuandoRed.addEventListener('input', () => { cuandoRed.dataset.propia = '1'; });
    if (previa && previa.cuando !== primera(p)) cuandoRed.dataset.propia = '1';
    const propio = h('textarea', { rows: 3, value: previa?.texto || '', 'aria-label': `Texto solo para ${info.nombre}`, placeholder: `Texto solo para ${info.nombre}`, hidden: !previa?.texto, oninput: contar });
    const cuenta = h('span', { class: 'cuenta-letras' });
    filas[red] = { activa, cuando: cuandoRed, propio, cuenta };
    return h('div', { class: 'red' },
      h('label', {}, activa, h('span', {}, info.nombre, ' ', h('small', {}, conectada?.usuario || 'sin conectar'))), cuandoRed,
      h('div', { class: 'ancho barra' }, cuenta, h('button', {
        class: 'boton chico', type: 'button', onclick: (e) => {
          propio.hidden = !propio.hidden;
          if (propio.hidden) propio.value = '';
          e.target.textContent = propio.hidden ? 'Usar otro texto' : 'Usar el texto general';
          contar();
        },
      }, propio.hidden ? 'Usar otro texto' : 'Usar el texto general')),
      h('div', { class: 'ancho' }, propio));
  }

  function filaAtendida(red, info, previa) {
    const e = previa.estado;
    const resolver = (accion) => async (ev) => {
      if (accion === 'reintentar' && e.estado === 'dudosa' && !confirm('¿Ya revisaste que NO se publicó? Si sí salió, quedará repetida.')) return;
      try {
        await ocupado(ev.target, 'Un momento…', () => api('POST', `/api/publicaciones/${p.id}/${red}/${accion}`));
        cerrar();
        await cargar();
        mensaje(accion !== 'reintentar' ? 'Anotado.' : red === 'tiktok' ? 'Se vuelve a intentar ahora.' : 'Sale en un par de minutos.');
      } catch (x) { error.textContent = x.message; }
    };
    const seguro = e.enlace && /^https:\/\//.test(e.enlace);
    return h('div', { class: 'red' }, h('strong', {}, info.nombre), h('span', { class: `sello ${e.estado}` }, `${ESTADOS[e.estado]} · ${dia(previa.cuando)}, ${hora(previa.cuando)}`),
      h('div', { class: 'ancho barra' }, e.error && h('span', {}, e.error), seguro && enlace(e.enlace, 'Ver publicación'),
        ['error', 'dudosa'].includes(e.estado) && h('button', { class: 'boton chico', type: 'button', onclick: resolver('reintentar') }, 'Reintentar'),
        e.estado === 'dudosa' && h('button', { class: 'boton chico', type: 'button', onclick: resolver('publicada') }, 'Sí salió')));
  }

  function contar() {
    for (const [red, f] of Object.entries(filas)) {
      const n = largo((f.propio.value || texto.value).trim());
      f.cuenta.textContent = `${n} de ${datos.redes[red].texto} caracteres`;
      f.cuenta.classList.toggle('pasado', f.activa.checked && n > datos.redes[red].texto);
    }
  }
  texto.addEventListener('input', contar);
  selector.addEventListener('change', () => pintarRedes(true));
  fechaGeneral.addEventListener('input', () => { // mueve las redes a las que no se les puso otra hora
    for (const f of Object.values(filas)) if (!f.cuando.dataset.propia) f.cuando.value = fechaGeneral.value;
  });

  async function guardar() {
    if (!video) throw new Error('Falta el video');
    const d = {
      cuenta: selector.value, titulo: form.elements.titulo.value, texto: texto.value, video,
      ia: form.elements.ia.checked, ninos: form.elements.ninos.checked, redes: {},
    };
    for (const [red, f] of Object.entries(filas)) {
      if (!f.activa.checked) continue;
      if (!f.cuando.value) throw new Error(`Falta la hora de ${datos.redes[red].nombre}`);
      d.redes[red] = { cuando: deCampo(f.cuando.value), texto: f.propio.value };
    }
    if (!Object.keys(d.redes).length && algunaAtendida) { // solo quedan redes ya atendidas: van tal cual
      for (const red of Object.keys(p.redes).filter(atendida)) d.redes[red] = { cuando: p.redes[red].cuando, texto: p.redes[red].texto };
    }
    ident = (await api(ident ? 'PUT' : 'POST', ident ? `/api/publicaciones/${ident}` : '/api/publicaciones', d)).id;
  }

  async function accion(boton, espera, hacer, aviso) {
    error.textContent = '';
    try {
      await ocupado(boton, espera, hacer);
      cerrar();
      mensaje(aviso);
    } catch (e) { error.textContent = e.message; }
    await cargar();
  }

  const programada = p && estados(p).includes('programada');
  const { form, error } = abrir({
    titulo: p ? 'Editar publicación' : 'Nueva publicación', angosto: false,
    boton: sePuedeAgendar() ? 'Agendar' : 'Guardar borrador',
    cuerpo: h('div', { class: 'dos' }, cajaVideo, h('div', { class: 'columna' },
      h('label', { class: 'campo' }, 'Cuenta', selector),
      campo('Título', 'titulo', { value: p?.titulo || '', maxlength: 100 }),
      h('label', { class: 'campo' }, 'Texto y hashtags', texto),
      h('label', { class: 'campo' }, 'Día y hora', fechaGeneral), zona, ia, ninos)),
    izquierda: p && h('div', { class: 'izquierda barra' },
      h('button', {
        class: 'boton borrar', type: 'button', onclick: (e) => confirm(`¿Borrar «${p.titulo}» del panel? No sale en las redes pendientes. Lo ya publicado, y lo que esté listo en TikTok, se quita en la propia red.`)
          && accion(e.target, 'Borrando…', () => api('DELETE', `/api/publicaciones/${p.id}`), 'Publicación borrada.'),
      }, 'Borrar'),
      programada && h('button', {
        class: 'boton', type: 'button', onclick: (e) => accion(e.target, 'Cancelando…', () => api('POST', `/api/publicaciones/${p.id}/cancelar`), 'Cancelada. Quedó como borrador.'),
      }, 'No publicar')),
    alEnviar: async () => {
      await guardar();
      if (sePuedeAgendar()) {
        try { await api('POST', `/api/publicaciones/${ident}/agendar`); } finally { await cargar(); }
      } else await cargar();
      cerrar();
      mensaje(!sePuedeAgendar() ? 'Borrador guardado.'
        : filas.tiktok?.activa.checked ? 'Agendada. Deja el panel abierto hasta que diga «lista en TikTok».'
          : 'Agendada. Sale aunque apagues la computadora.');
    },
  });
  if (sePuedeAgendar()) {
    form.querySelector('.fuerte').before(h('button', {
      class: 'boton', type: 'button', onclick: (e) => form.reportValidity() && accion(e.target, 'Guardando…', guardar, 'Borrador guardado. No se publica hasta que lo agendes.'),
    }, 'Guardar borrador'));
  }
  pintarVideo();
  pintarRedes(!p);
}

// ── Arranque ────────────────────────────────────────────────────────────────

async function cargar() {
  datos = await api('GET', '/api/resumen');
  pintar();
}

$('#nueva').addEventListener('click', () => editor());
window.addEventListener('hashchange', pintar);

const vuelta = new URLSearchParams(location.hash.split('?')[1]); // regreso de Google
if (vuelta.size) {
  history.replaceState(null, '', '#cuentas');
  mensaje(vuelta.get('error') || 'YouTube quedó conectado. Revisa que sea el canal correcto.');
}
cargar().catch((e) => mensaje(e.message));
// Se pone al día solo, sin interrumpir a quien está escribiendo.
setInterval(() => { if (!document.hidden && !$('#dialogo').open) cargar().catch(() => {}); }, 60000);
