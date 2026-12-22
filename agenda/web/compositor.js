// La página para crear o editar una publicación, con la vista previa de cada red al lado.
import { api, avatar, cuentaDe, deCampo, dia, enlace, estado, estados, ESTADOS, h, hora, mensaje, ocupado, paraCampo, primera, sePuedeAgendar } from './base.js';
import { icono } from './iconos.js';
import { cargar, salir } from './app.js';

const largo = (t) => t.length; // JavaScript ya cuenta en UTF-16, igual que las redes

/** Hay cambios sin guardar: `app.js` pregunta antes de salir. */
export const cambios = { hay: false };

export function compositor(p, fecha) {
  const { redes: REDES, cuentas, nube } = estado.datos;
  const atendida = (red) => p?.redes[red] && !['borrador', 'programada', 'atrasada'].includes(p.redes[red].estado.estado);
  const atendidas = Object.keys(p?.redes || {}).filter(atendida);
  let ident = p?.id; // aparte de `p`: al guardar una nueva por primera vez ya se conoce su id
  let video = p?.video;
  let cuenta = cuentaDe(p?.cuenta || estado.cuenta || cuentas[0].id);
  let vista = 'instagram'; // la red de la vista previa
  let solapa = '';         // el texto que se edita: '' es el de todas las redes
  const porRed = {};       // red → { activa, cuando, propia, texto }
  cambios.hay = false;

  const cuando = p ? new Date(primera(p)) : fecha || new Date(Date.now() + 864e5);
  if (!p) cuando.setHours(19, 0, 0, 0);
  const editables = () => Object.keys(REDES).filter((r) => !atendida(r));
  const activas = () => editables().filter((r) => porRed[r].activa);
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
  const iaTiktok = h('input', { type: 'checkbox', role: 'switch', checked: !!(p?.ia_tiktok ?? p?.ia), onchange: tocar });
  const ninos = h('input', { type: 'checkbox', role: 'switch', checked: !!p?.ninos, onchange: tocar });

  // ── Cuenta y redes ──
  const zonaCuentas = h('div', { class: 'elegir-cuenta', role: 'group', 'aria-label': 'Cuenta' });
  const zonaRedes = h('div', { class: 'elegir-redes', role: 'group', 'aria-label': 'Redes' });

  function elegirCuenta(c, porDefecto) {
    cuenta = c;
    for (const red of editables()) {
      const previa = p?.cuenta === c.id && p.redes[red];
      porRed[red] = {
        activa: previa ? true : !(p && p.cuenta === c.id) && !!disponible(red),
        cuando: previa ? paraCampo(previa.cuando) : general.value,
        propia: !!previa && previa.cuando !== primera(p),
        texto: porRed[red]?.texto ?? (previa?.texto || ''),
      };
    }
    if (porDefecto) { ia.checked = c.ia; iaTiktok.checked = c.ia_tiktok ?? c.ia; ninos.checked = c.ninos; }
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
        type: 'checkbox', checked: f.activa, disabled: !disponible(red), onchange: () => {
          tocar();
          f.activa = casilla.checked;
          if (f.activa) vista = red;
          pintarTodo();
        },
      });
      return h('label', { class: 'red' }, icono(red), h('span', { class: 'crece' }, REDES[red].nombre,
        h('small', { class: 'una-linea', title: cuenta.redes[red]?.usuario }, cuenta.redes[red]?.usuario || 'Sin conectar')), casilla);
    }));
  }

  // ── Redes que ya se atendieron ──
  const accionRed = (red, accion) => async (ev) => {
    if (accion === 'reintentar' && p.redes[red].estado.estado === 'dudosa' && !confirm('¿Ya revisaste que NO se publicó? Si sí salió, quedará repetida.')) return;
    try {
      await ocupado(ev.currentTarget, 'Un momento…', () => api('POST', `/api/publicaciones/${p.id}/${red}/${accion}`));
      await terminar(accion !== 'reintentar' ? 'Anotado.' : red === 'tiktok' ? 'Se vuelve a intentar ahora.' : 'Sale en un par de minutos.');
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

  // ── Video ──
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

  function pintarVideo() {
    const elegir = h('input', { type: 'file', accept: 'video/mp4', 'aria-label': 'Elegir video', onchange: () => recibir(elegir.files[0]) });
    if (video) {
      if (!reproductor.src.endsWith(video.archivo)) reproductor.src = `/videos/${video.archivo}#t=1`;
      zonaVideo.replaceChildren(h('div', { class: 'archivo' }, icono('video'),
        h('div', { class: 'crece' }, h('strong', {}, video.nombre), h('small', {}, video.bytes < 1048576 ? `${Math.ceil(video.bytes / 1024)} KB` : `${(video.bytes / 1048576).toFixed(1)} MB`)),
        ...(atendidas.length ? [] : [h('label', { class: 'boton chico tapado' }, 'Cambiar video', elegir)])));
    } else {
      zonaVideo.replaceChildren(h('label', { class: 'soltar' }, icono('video'), h('strong', {}, 'Suelta tu video aquí o elígelo'),
        h('small', {}, 'MP4 vertical, hasta 1 GB'), elegir));
    }
    pintarPrevia();
  }
  zonaVideo.addEventListener('dragover', (e) => { e.preventDefault(); zonaVideo.classList.add('encima'); });
  zonaVideo.addEventListener('dragleave', () => zonaVideo.classList.remove('encima'));
  zonaVideo.addEventListener('drop', (e) => {
    e.preventDefault();
    zonaVideo.classList.remove('encima');
    if (!atendidas.length) recibir(e.dataTransfer.files[0]);
  });

  function recibir(archivo) {
    if (!archivo) return;
    error.textContent = '';
    const barra = h('progress', { max: 1, value: 0, 'aria-label': 'Avance' });
    zonaVideo.replaceChildren(h('div', { class: 'archivo' }, icono('video'), h('div', { class: 'crece' }, h('strong', {}, `Guardando ${archivo.name}`), barra)));
    const x = new XMLHttpRequest(); // fetch no informa del avance de una subida
    x.upload.onprogress = (e) => { barra.value = e.loaded / e.total; };
    x.onloadend = () => {
      let r = {};
      try { r = JSON.parse(x.responseText); } catch { /* se cortó la conexión */ }
      if (x.status === 200) { video = { ...r, nombre: archivo.name }; tocar(); }
      else error.textContent = r.error || 'No se pudo guardar el video';
      pintarVideo();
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
    if (video && !pantalla.contains(reproductor)) pantalla.replaceChildren(reproductor, encima, reproducir);
    else if (!video) pantalla.replaceChildren(h('div', { class: 'sin-video' }, icono('video'), 'Aquí verás tu video'), encima);
  }

  const pintarTodo = () => { pintarCuentas(); pintarRedes(); pintarTexto(); pintarHoras(); pintarPrevia(); };

  // ── Guardar y agendar ──
  async function guardar() {
    if (!video) throw new Error('Falta el video');
    const d = { cuenta: cuenta.id, titulo: titulo.value, texto: texto.value, video, ia: ia.checked, ia_tiktok: iaTiktok.checked, ninos: ninos.checked, redes: {} };
    for (const red of activas()) {
      const f = porRed[red];
      if (!f.cuando) throw new Error(`Falta la hora de ${REDES[red].nombre}`);
      d.redes[red] = { cuando: deCampo(f.cuando), texto: f.texto };
    }
    if (!Object.keys(d.redes).length) { // solo quedan redes ya atendidas: van tal cual
      for (const red of atendidas) d.redes[red] = { cuando: p.redes[red].cuando, texto: p.redes[red].texto };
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
  const agendar = accion('Subiendo el video…', async () => {
    const conTikTok = porRed.tiktok?.activa;
    await guardar();
    await api('POST', `/api/publicaciones/${ident}/agendar`);
    return conTikTok ? 'Agendada. TikTok queda listo cuando diga «lista en TikTok».' : 'Agendada. Sale aunque apagues la computadora.';
  });

  const seccion = (nombre, ...dentro) => h('section', { class: 'panel paso' }, nombre && h('h3', {}, nombre), dentro);
  const form = h('form', { class: 'compositor', onsubmit: (e) => e.preventDefault() },
    h('div', { class: 'formulario' },
      atendidas.length > 0 && seccion('Cómo va', atendidas.map(filaAtendida)),
      seccion('Publicar en', zonaCuentas, editables().length > 0 && zonaRedes),
      seccion('Video', zonaVideo),
      seccion('Detalles', h('label', { class: 'campo' }, 'Título', titulo, h('small', {}, 'Es el título en YouTube. En las demás redes solo te sirve para encontrarla.')),
        h('div', { class: 'campo' }, 'Texto', solapas, zonaTexto, contador)),
      editables().length > 0 && seccion('Cuándo', h('label', { class: 'campo' }, 'Día y hora', general),
        h('label', { class: 'interruptor' }, h('span', {}, 'Una hora distinta por red'), separar), zonaHoras),
      seccion('Etiquetas', h('label', { class: 'interruptor' }, h('span', {}, 'Hecho con IA', h('small', {}, 'Etiqueta en Instagram y YouTube.')), ia),
        h('label', { class: 'interruptor' }, h('span', {}, 'Hecho con IA en TikTok', h('small', {}, 'TikTok la pide si algo hecho con IA parece real.')), iaTiktok),
        h('label', { class: 'interruptor' }, h('span', {}, 'Para niños', h('small', {}, 'Solo lo usa YouTube, y quita los comentarios.')), ninos))),
    h('aside', { class: 'previa', 'aria-label': 'Vista previa' }, h('div', { class: 'barra' }, h('h3', { class: 'crece' }, 'Vista previa'), verRedes), pantalla),
    h('div', { class: 'pie fijo' }, error,
      p && h('button', {
        class: 'boton borrar', type: 'button', onclick: (e) => confirm(`¿Borrar «${p.titulo}» del panel? No sale en las redes pendientes. Lo ya publicado, y lo que esté listo en TikTok, se quita en la propia red.`)
          && accion('Borrando…', () => api('DELETE', `/api/publicaciones/${p.id}`).then(() => ''), 'Publicación borrada.', false)(e),
      }, 'Borrar'),
      p && estados(p).includes('programada') && h('button', {
        class: 'boton', type: 'button', onclick: accion('Cancelando…', () => api('POST', `/api/publicaciones/${p.id}/cancelar`).then(() => ''), 'Cancelada. Quedó como borrador.', false),
      }, 'No publicar'),
      h('span', { class: 'crece' }),
      h('button', { class: 'boton', type: 'button', onclick: salir }, 'Cerrar'),
      h('button', { class: `boton${sePuedeAgendar() ? '' : ' fuerte'}`, type: 'button', onclick: accion('Guardando…', () => guardar(), 'Borrador guardado. No se publica hasta que lo agendes.') }, 'Guardar borrador'),
      sePuedeAgendar() && h('button', { class: 'boton fuerte', type: 'button', onclick: agendar }, 'Agendar')));

  elegirCuenta(cuenta, !p);
  pintarVideo();
  return form;
}
