// La página para crear o editar una publicación, con la vista previa de cada red al lado.
import { api, avatar, cuentaDe, deCampo, dia, enlace, estado, estados, ESTADOS, h, hora, mensaje, ocupado, paraCampo, POR_SALIR, primera, sePuedeAgendar } from './base.js';
import { icono } from './iconos.js';
import { subirImagen, verImagen } from './imagenes.js';
import { cargar, salir } from './app.js';

const largo = (t) => t.length; // JavaScript ya cuenta en UTF-16, igual que las redes

/** Hay cambios sin guardar: `app.js` pregunta antes de salir. */
export const cambios = { hay: false };

export function compositor(p, fecha) {
  const { redes: REDES, cuentas, nube } = estado.datos;
  const atendida = (red) => p?.redes[red] && !['borrador', 'atrasada', ...POR_SALIR].includes(p.redes[red].estado.estado);
  const atendidas = Object.keys(p?.redes || {}).filter(atendida);
  let ident = p?.id; // aparte de `p`: al guardar una nueva por primera vez ya se conoce su id
  let video = p?.video;
  let imagenes = p?.imagenes || []; // o video o imágenes; cada red puede llevar las suyas en `porRed`
  let solapaImagenes = '';          // las que se editan: '' son las de todas las redes
  let foto = 0;                     // la que enseña la vista previa
  let cuenta = cuentaDe(p?.cuenta || estado.cuenta || cuentas[0].id);
  let vista = 'instagram'; // la red de la vista previa
  let solapa = '';         // el texto que se edita: '' es el de todas las redes
  const porRed = {};       // red → { activa, cuando, propia, texto, imagenes }
  cambios.hay = false;

  const cuando = p ? new Date(primera(p)) : fecha || new Date(Date.now() + 864e5);
  if (!p) cuando.setHours(19, 0, 0, 0);
  const editables = () => Object.keys(REDES).filter((r) => !atendida(r));
  const activas = () => editables().filter((r) => porRed[r].activa);
  const conImagenes = () => imagenes.length > 0;
  const cabe = (red) => !conImagenes() || REDES[red].imagenes > 0; // YouTube solo acepta videos
  const imagenesDe = (red) => (porRed[red] ? porRed[red].imagenes : p?.redes[red]?.imagenes) || imagenes;
  const disponible = (red) => !nube || cuenta.redes[red] || (p?.redes[red] && p.cuenta === cuenta.id);
  const textoDe = (red) => ((porRed[red] ? porRed[red].texto : p?.redes[red]?.texto) || texto.value).trim();
  const tocar = () => { cambios.hay = true; };

  // ── Campos ──
  const error = h('p', { class: 'error-form', role: 'alert' });
  const titulo = h('input', { name: 'titulo', required: true, maxlength: 100, autocomplete: 'off', value: p?.titulo || '', oninput: () => { tocar(); pintarPrevia(); } });
  const texto = h('textarea', { rows: 7, value: p?.texto || '', 'aria-label': 'Texto para todas las redes', placeholder: 'Escribe el texto y los hashtags', oninput: () => { tocar(); contar(); pintarPrevia(); } });
  const general = h('input', {
    type: 'datetime-local', required: true, value: paraCampo(cuando), oninput: () => { // mueve las redes a las que no se les puso otra hora
      tocar();
      for (const f of Object.values(porRed)) if (!f.propia) f.cuando = general.value;
      pintarHoras();
    },
  });
  const separar = h('input', {
    type: 'checkbox', role: 'switch', onchange: () => {
      tocar();
      if (!separar.checked) for (const f of Object.values(porRed)) Object.assign(f, { cuando: general.value, propia: false });
      pintarHoras();
    },
  });
  const ia = h('input', { type: 'checkbox', role: 'switch', checked: !!p?.ia, onchange: tocar });
  const ninos = h('input', { type: 'checkbox', role: 'switch', checked: !!p?.ninos, onchange: tocar });

  // ── Cuenta y redes ──
  const zonaCuentas = h('div', { class: 'elegir-cuenta', role: 'group', 'aria-label': 'Cuenta' });
  const zonaRedes = h('div', { class: 'elegir-redes', role: 'group', 'aria-label': 'Redes' });

  function elegirCuenta(c, porDefecto) {
    cuenta = c;
    for (const red of editables()) {
      const previa = p?.cuenta === c.id && p.redes[red];
      porRed[red] = {
        activa: previa ? true : !(p && p.cuenta === c.id) && !!disponible(red) && cabe(red),
        cuando: previa ? paraCampo(previa.cuando) : general.value,
        propia: !!previa && previa.cuando !== primera(p),
        texto: porRed[red]?.texto ?? (previa?.texto || ''),
        imagenes: porRed[red]?.imagenes ?? previa?.imagenes ?? null,
      };
    }
    if (porDefecto) { ia.checked = c.ia; ninos.checked = c.ninos; }
    separar.checked = Object.values(porRed).some((f) => f.propia);
    pintarTodo();
  }

  function pintarCuentas() {
    zonaCuentas.replaceChildren(...cuentas.map((c) => h('button', {
      type: 'button', class: 'ficha', 'aria-pressed': String(c.id === cuenta.id), disabled: atendidas.length > 0,
      onclick: () => { if (c.id !== cuenta.id) { tocar(); elegirCuenta(c, true); } },
    }, avatar(c, 'chico'), c.nombre)));
  }

  function pintarRedes() {
    zonaRedes.replaceChildren(...editables().map((red) => {
      const f = porRed[red];
      const casilla = h('input', {
        type: 'checkbox', checked: f.activa, disabled: !disponible(red) || !cabe(red), onchange: () => {
          tocar();
          f.activa = casilla.checked;
          if (f.activa) vista = red;
          pintarTodo();
        },
      });
      return h('label', { class: 'red' }, icono(red), h('span', { class: 'crece' }, REDES[red].nombre,
        h('small', { class: 'una-linea', title: cuenta.redes[red]?.usuario }, !cabe(red) ? 'Solo acepta videos' : cuenta.redes[red]?.usuario || 'Sin conectar')), casilla);
    }));
  }

  // ── Redes que ya se atendieron ──
  const accionRed = (red, accion) => async (ev) => {
    if (accion === 'reintentar' && p.redes[red].estado.estado === 'dudosa' && !confirm('¿Ya revisaste que NO se publicó? Si sí salió, quedará repetida.')) return;
    try {
      await ocupado(ev.currentTarget, 'Un momento…', () => api('POST', `/api/publicaciones/${p.id}/${red}/${accion}`));
      await terminar(accion !== 'reintentar' ? 'Anotado.' : 'Sale en un par de minutos.');
    } catch (x) { error.textContent = x.message; }
  };
  const filaAtendida = (red) => {
    const { estado: e, cuando: salida } = p.redes[red];
    return h('div', { class: 'conexion' }, icono(red),
      h('div', { class: 'crece' }, h('strong', {}, REDES[red].nombre, ' ', h('span', { class: `como ${e.estado}` }, ESTADOS[e.estado])),
        h('small', {}, e.error || `${dia(salida)}, ${hora(salida)}`)),
      /^https:\/\//.test(e.enlace || '') && enlace(e.enlace, 'Ver publicación'),
      e.estado === 'dudosa' && h('button', { class: 'boton chico', type: 'button', onclick: accionRed(red, 'publicada') }, 'Sí salió'),
      ['error', 'dudosa'].includes(e.estado) && h('button', { class: 'boton chico', type: 'button', onclick: accionRed(red, 'reintentar') }, 'Reintentar'));
  };

  // ── Video o imágenes ──
  const zonaVideo = h('div', { class: 'zona-video' });
  const reproductor = h('video', { preload: 'metadata', playsinline: true, loop: true });
  const reproducir = h('button', { type: 'button', class: 'reproducir', onclick: () => (reproductor.paused ? reproductor.play() : reproductor.pause()) });
  const pintarBoton = () => {
    reproducir.setAttribute('aria-label', reproductor.paused ? 'Reproducir' : 'Pausar');
    reproducir.replaceChildren(icono(reproductor.paused ? 'reproducir' : 'pausa'));
    reproducir.classList.toggle('andando', !reproductor.paused);
  };
  ['play', 'pause'].forEach((e) => reproductor.addEventListener(e, pintarBoton));
  pintarBoton();

  function pintarMedio() {
    const elegir = h('input', { type: 'file', multiple: true, accept: 'video/mp4,image/*', 'aria-label': 'Elegir un video o imágenes', onchange: () => recibir(elegir.files) });
    if (conImagenes()) zonaVideo.replaceChildren(...pintarImagenes());
    else if (video) {
      if (!reproductor.src.endsWith(video.archivo)) reproductor.src = `/videos/${video.archivo}#t=1`;
      zonaVideo.replaceChildren(h('div', { class: 'archivo' }, icono('video'),
        h('div', { class: 'crece' }, h('strong', {}, video.nombre), h('small', {}, video.bytes < 1048576 ? `${Math.ceil(video.bytes / 1024)} KB` : `${(video.bytes / 1048576).toFixed(1)} MB`)),
        ...(atendidas.length ? [] : [h('label', { class: 'boton chico tapado' }, 'Cambiar', elegir)])));
    } else {
      zonaVideo.replaceChildren(h('label', { class: 'soltar' }, icono('video'), h('strong', {}, 'Suelta aquí tu video o tus imágenes'),
        h('small', {}, 'Un MP4 vertical de hasta 1 GB, una imagen, o varias para un carrusel'), elegir));
    }
    pintarPrevia();
  }
  zonaVideo.addEventListener('dragover', (e) => { e.preventDefault(); zonaVideo.classList.add('encima'); });
  zonaVideo.addEventListener('dragleave', () => zonaVideo.classList.remove('encima'));
  zonaVideo.addEventListener('drop', (e) => {
    e.preventDefault();
    zonaVideo.classList.remove('encima');
    if (!atendidas.length) recibir(e.dataTransfer.files);
  });

  /** Las imágenes de una red o de todas, en el orden en que salen. */
  function pintarImagenes() {
    const conSolapa = [...activas(), ...atendidas].filter((r) => cabe(r));
    if (solapaImagenes && !conSolapa.includes(solapaImagenes)) solapaImagenes = '';
    const red = solapaImagenes;
    const propias = red ? (porRed[red] ? porRed[red].imagenes : p.redes[red].imagenes) : null;
    const lista = red ? propias || [] : imagenes;
    const fijas = red ? atendida(red) : atendidas.length > 0; // lo que ya salió no se cambia
    const poner = (nuevas) => {
      tocar();
      if (red) porRed[red].imagenes = nuevas.length ? nuevas : null; else imagenes = nuevas;
      if (!conImagenes()) for (const f of Object.values(porRed)) f.imagenes = null;
      foto = 0;
      pintarMedio(); pintarRedes(); pintarTexto(); pintarHoras();
    };
    const mover = (i, a) => { const n = [...lista]; n.splice(a, 0, ...n.splice(i, 1)); poner(n); };
    const solapa = (id, ...dentro) => h('button', { type: 'button', 'aria-pressed': String(red === id), onclick: () => { solapaImagenes = id; if (id) vista = id; foto = 0; pintarMedio(); } }, dentro);
    const elegir = h('input', { type: 'file', multiple: true, accept: 'image/*', 'aria-label': 'Agregar imágenes', onchange: () => recibir(elegir.files) });
    const boton = (nombre, dibujo, hacer, apagado) => h('button', { type: 'button', 'aria-label': nombre, title: nombre, disabled: apagado, onclick: hacer }, icono(dibujo));
    const tope = red ? REDES[red].imagenes : Math.min(...activas().filter((r) => cabe(r) && !porRed[r].imagenes).map((r) => REDES[r].imagenes));
    return [
      conSolapa.length > 1 && h('div', { class: 'pestanas chicas', role: 'group', 'aria-label': 'Imágenes para' }, solapa('', 'Todas las redes'),
        conSolapa.map((r) => solapa(r, icono(r), h('span', { class: 'nombre-red' }, REDES[r].nombre), (porRed[r] || p.redes[r]).imagenes && h('span', { class: 'cuantas' }, 'propias')))),
      red && !propias && h('p', { class: 'suave' }, `${REDES[red].nombre} usa las de todas las redes.${fijas ? '' : ' Agrega aquí si quieres otras solo para ella.'}`),
      h('ol', { class: 'imagenes' }, lista.map((i, n) => h('li', {}, h('img', { src: verImagen(i), alt: `Imagen ${n + 1}: ${i.nombre}`, onclick: () => { if (red) vista = red; foto = n; pintarPrevia(); } }),
        h('span', { class: 'cuantas' }, String(n + 1)),
        !fijas && h('div', { class: 'orden' }, boton('Mover antes', 'izquierda', () => mover(n, n - 1), n === 0), boton('Mover después', 'derecha', () => mover(n, n + 1), n === lista.length - 1),
          boton('Quitar', 'quitar', () => poner(lista.filter((x) => x !== i)))))),
      !fijas && h('li', { class: 'soltar' }, icono('mas'), h('small', {}, 'Agregar'), elegir)),
      lista.length > tope && h('p', { class: 'error-form' }, `Son ${lista.length} y el tope es de ${tope}.`),
    ].filter(Boolean);
  }

  async function recibirImagenes(archivos) {
    const red = solapaImagenes;
    const nuevas = [];
    const barra = h('progress', { max: archivos.length, value: 0, 'aria-label': 'Avance' });
    zonaVideo.replaceChildren(h('div', { class: 'archivo' }, icono('imagen'), h('div', { class: 'crece' }, h('strong', {}, archivos.length === 1 ? 'Guardando la imagen' : `Guardando ${archivos.length} imágenes`), barra)));
    try {
      for (const a of archivos) { nuevas.push(await subirImagen(a)); barra.value = nuevas.length; }
    } catch (x) { error.textContent = x.message; }
    if (nuevas.length) {
      tocar();
      if (red) porRed[red].imagenes = [...(porRed[red].imagenes || []), ...nuevas];
      else imagenes = [...imagenes, ...nuevas];
      video = null;
      reproductor.pause();
      for (const r of editables()) if (!cabe(r)) porRed[r].activa = false;
    }
    pintarMedio(); pintarRedes(); pintarTexto(); pintarHoras();
  }

  function recibir(lista) {
    const archivos = [...lista];
    if (!archivos.length) return;
    error.textContent = '';
    if (archivos.every((a) => a.type.startsWith('image/'))) return recibirImagenes(archivos);
    if (archivos.length > 1 || conImagenes()) { error.textContent = 'Elige un solo video, o solo imágenes'; return; }
    const [archivo] = archivos;
    const barra = h('progress', { max: 1, value: 0, 'aria-label': 'Avance' });
    zonaVideo.replaceChildren(h('div', { class: 'archivo' }, icono('video'), h('div', { class: 'crece' }, h('strong', {}, `Guardando ${archivo.name}`), barra)));
    const x = new XMLHttpRequest(); // fetch no informa del avance de una subida
    x.upload.onprogress = (e) => { barra.value = e.loaded / e.total; };
    x.onloadend = () => {
      let r = {};
      try { r = JSON.parse(x.responseText); } catch { /* se cortó la conexión */ }
      if (x.status === 200) { video = { ...r, nombre: archivo.name }; tocar(); }
      else error.textContent = r.error || 'No se pudo guardar el video';
      pintarMedio();
    };
    x.open('POST', '/api/videos');
    x.setRequestHeader('X-Agenda', '1');
    x.send(archivo);
  }

  // ── Texto ──
  const solapas = h('div', { class: 'pestanas chicas', role: 'group', 'aria-label': 'Texto para' });
  const zonaTexto = h('div', { class: 'zona-texto' });
  const contador = h('small', { class: 'contador' });

  function pintarTexto() {
    if (solapa && !porRed[solapa]?.activa) solapa = '';
    const boton = (id, ...dentro) => h('button', {
      type: 'button', 'aria-pressed': String(solapa === id), onclick: () => { solapa = id; if (id) vista = id; pintarTexto(); pintarPrevia(); },
    }, dentro);
    solapas.replaceChildren(boton('', 'Todas las redes'), ...activas().map((r) => boton(r, icono(r), h('span', { class: 'nombre-red' }, REDES[r].nombre), porRed[r].texto.trim() && h('span', { class: 'cuantas' }, 'propio'))));
    if (!solapa) zonaTexto.replaceChildren(texto);
    else {
      const f = porRed[solapa];
      const propio = h('textarea', {
        rows: 7, value: f.texto, 'aria-label': `Texto solo para ${REDES[solapa].nombre}`, placeholder: `${REDES[solapa].nombre} usa el texto de todas. Escribe aquí si quieres uno distinto.`,
        oninput: () => { tocar(); f.texto = propio.value; contar(); pintarPrevia(); },
      });
      zonaTexto.replaceChildren(propio);
    }
    contar();
  }

  function contar() {
    const redes = solapa ? [solapa] : activas().filter((r) => !porRed[r].texto.trim());
    const [justa] = redes.sort((a, b) => REDES[a].texto - REDES[b].texto);
    const n = justa ? largo(textoDe(justa)) : largo(texto.value.trim());
    contador.textContent = justa ? `${n} de ${REDES[justa].texto} caracteres` : `${n} caracteres`;
    contador.classList.toggle('pasado', !!justa && n > REDES[justa].texto);
  }

  // ── Horas ──
  const zonaHoras = h('div', { class: 'horas' });
  function pintarHoras() {
    zonaHoras.replaceChildren(...(separar.checked ? activas().map((red) => {
      const f = porRed[red];
      const entrada = h('input', { type: 'datetime-local', required: true, value: f.cuando, oninput: () => { tocar(); Object.assign(f, { cuando: entrada.value, propia: true }); } });
      return h('label', { class: 'hora-red' }, icono(red), h('span', {}, REDES[red].nombre), entrada);
    }) : []));
  }

  // ── Vista previa ──
  const verRedes = h('div', { class: 'ver-redes', role: 'group', 'aria-label': 'Vista previa en' });
  const encima = h('div', { class: 'encima-video' });
  const pantalla = h('div', { class: 'pantalla' });

  function pintarPrevia() {
    const posibles = [...activas(), ...atendidas];
    if (!posibles.includes(vista)) vista = posibles[0] || 'instagram';
    verRedes.replaceChildren(...posibles.map((r) => h('button', {
      type: 'button', 'aria-label': REDES[r].nombre, title: REDES[r].nombre, 'aria-pressed': String(r === vista), onclick: () => { vista = r; pintarPrevia(); },
    }, icono(r))));
    const usuario = cuenta.redes[vista]?.usuario || cuenta.nombre;
    const nombre = h('span', { class: 'quien' }, vista !== 'tiktok' && avatar(cuenta, 'mini'), ['youtube', 'tiktok'].includes(vista) ? `@${usuario}` : usuario);
    const pie = h('p', {}, vista === 'youtube' ? titulo.value || 'Tu título' : textoDe(vista) || 'Tu texto aparece aquí');
    encima.replaceChildren(h('div', { class: 'lateral' }, vista === 'tiktok' && avatar(cuenta, 'chico'), icono('corazon'), icono('comentario'), icono('enviar')),
      h('div', { class: 'abajo' }, nombre, pie));
    if (conImagenes()) pantalla.replaceChildren(...pintarFoto(), encima);
    else if (video && !pantalla.contains(reproductor)) pantalla.replaceChildren(reproductor, encima, reproducir);
    else if (!video) pantalla.replaceChildren(h('div', { class: 'sin-video' }, icono('video'), 'Aquí verás cómo queda'), encima);
  }

  /** La imagen que toca, con sus flechas: así se desliza el carrusel en la red. */
  function pintarFoto() {
    const lista = imagenesDe(vista);
    foto = Math.min(foto, lista.length - 1);
    const ir = (n) => () => { foto = n; pintarPrevia(); };
    const flecha = (nombre, dibujo, n) => h('button', { type: 'button', class: `flecha ${dibujo}`, 'aria-label': nombre, onclick: ir(n) }, icono(dibujo));
    return [h('img', { class: 'foto', src: verImagen(lista[foto]), alt: `Imagen ${foto + 1} de ${lista.length}` }),
      lista.length > 1 && h('span', { class: 'cual' }, `${foto + 1}/${lista.length}`),
      foto > 0 && flecha('Imagen anterior', 'izquierda', foto - 1),
      foto < lista.length - 1 && flecha('Imagen siguiente', 'derecha', foto + 1)].filter(Boolean);
  }

  const pintarTodo = () => { pintarCuentas(); pintarRedes(); pintarTexto(); pintarHoras(); pintarMedio(); };

  // ── Guardar y agendar ──
  async function guardar() {
    if (!video && !conImagenes()) throw new Error('Falta el video o la imagen');
    const d = { cuenta: cuenta.id, titulo: titulo.value, texto: texto.value, video: conImagenes() ? null : video, imagenes: conImagenes() ? imagenes : null, ia: ia.checked, ninos: ninos.checked, redes: {} };
    for (const red of activas()) {
      const f = porRed[red];
      if (!f.cuando) throw new Error(`Falta la hora de ${REDES[red].nombre}`);
      d.redes[red] = { cuando: deCampo(f.cuando), texto: f.texto, imagenes: f.imagenes };
    }
    if (!Object.keys(d.redes).length) { // solo quedan redes ya atendidas: van tal cual
      for (const red of atendidas) d.redes[red] = { cuando: p.redes[red].cuando, texto: p.redes[red].texto, imagenes: p.redes[red].imagenes };
    }
    ident = (await api(ident ? 'PUT' : 'POST', ident ? `/api/publicaciones/${ident}` : '/api/publicaciones', d)).id;
    cambios.hay = false;
  }

  async function terminar(aviso) {
    cambios.hay = false;
    await cargar(false);
    mensaje(aviso);
    salir();
  }

  const accion = (espera, hacer, aviso, revisar = true) => async (e) => {
    const boton = e.currentTarget;
    error.textContent = '';
    if (revisar && !form.reportValidity()) return;
    try {
      const dicho = await ocupado(boton, espera, hacer);
      await terminar(dicho || aviso);
    } catch (x) {
      error.textContent = x.message;
      await cargar(false).catch(() => {}); // pudo guardarse a medias: el resto del panel tiene que saberlo
    }
  };
  const agendar = accion('Subiendo…', async () => {
    const conTikTok = porRed.tiktok?.activa;
    await guardar();
    await api('POST', `/api/publicaciones/${ident}/agendar`);
    if (!conTikTok) return 'Agendada. Sale aunque apagues la computadora.';
    return estado.datos.nube ? 'Agendada. El de TikTok llega solo a tu celular.' : 'Agendada. Conecta tu celular por USB para pasarle el de TikTok.';
  });

  const seccion = (nombre, ...dentro) => h('section', { class: 'panel paso' }, nombre && h('h3', {}, nombre), dentro);
  const form = h('form', { class: 'compositor', onsubmit: (e) => e.preventDefault() },
    h('div', { class: 'formulario' },
      atendidas.length > 0 && seccion('Cómo va', atendidas.map(filaAtendida)),
      seccion('Publicar en', zonaCuentas, editables().length > 0 && zonaRedes),
      seccion('Video o imágenes', zonaVideo),
      seccion('Detalles', h('label', { class: 'campo' }, 'Título', titulo, h('small', {}, 'Es el título en YouTube. En las demás redes solo te sirve para encontrarla.')),
        h('div', { class: 'campo' }, 'Texto', solapas, zonaTexto, contador)),
      editables().length > 0 && seccion('Cuándo', h('label', { class: 'campo' }, 'Día y hora', general),
        h('label', { class: 'interruptor' }, h('span', {}, 'Una hora distinta por red'), separar), zonaHoras),
      seccion('Etiquetas', h('label', { class: 'interruptor' }, h('span', {}, 'Hecho con IA', h('small', {}, 'Etiqueta en Instagram y YouTube.')), ia),
        h('label', { class: 'interruptor' }, h('span', {}, 'Para niños', h('small', {}, 'Solo lo usa YouTube, y quita los comentarios.')), ninos))),
    h('aside', { class: 'previa', 'aria-label': 'Vista previa' }, h('div', { class: 'barra' }, h('h3', { class: 'crece' }, 'Vista previa'), verRedes), pantalla),
    h('div', { class: 'pie fijo' }, error,
      p && h('button', {
        class: 'boton borrar', type: 'button', onclick: (e) => confirm(`¿Borrar «${p.titulo}» del panel? No sale en las redes pendientes. Lo ya publicado se quita en la propia red.`)
          && accion('Borrando…', () => api('DELETE', `/api/publicaciones/${p.id}`).then(() => ''), 'Publicación borrada.', false)(e),
      }, 'Borrar'),
      p && estados(p).some((e) => POR_SALIR.includes(e)) && h('button', {
        class: 'boton', type: 'button', onclick: accion('Cancelando…', () => api('POST', `/api/publicaciones/${p.id}/cancelar`).then(() => ''), 'Cancelada. Quedó como borrador.', false),
      }, 'No publicar'),
      h('span', { class: 'crece' }),
      h('button', { class: 'boton', type: 'button', onclick: salir }, 'Cerrar'),
      h('button', { class: `boton${sePuedeAgendar() ? '' : ' fuerte'}`, type: 'button', onclick: accion('Guardando…', () => guardar(), 'Borrador guardado. No se publica hasta que lo agendes.') }, 'Guardar borrador'),
      sePuedeAgendar() && h('button', { class: 'boton fuerte', type: 'button', onclick: agendar }, 'Agendar')));

  elegirCuenta(cuenta, !p);
  return form;
}
