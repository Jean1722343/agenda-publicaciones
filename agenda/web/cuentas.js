// Las cuentas y la conexión de cada red.
import { abrir, api, avatar, campo, cerrar, cuentasALaVista, dia, estado, h, hora, interruptor, mensaje, ocupado, primera, publicacionesDe, grupoDe } from './base.js';
import { icono } from './iconos.js';
import { cargar } from './app.js';

const COMO_SALE = {
  instagram: 'Sale desde AWS, con la computadora apagada', facebook: 'Sale desde AWS, con la computadora apagada',
  youtube: 'Sale desde AWS, con la computadora apagada', tiktok: 'Lo publicas tú con un botón, desde la app de tu celular',
};

export const bienvenida = () => h('div', { class: 'vacio' }, icono('cuentas'), h('h2', {}, 'Empieza por una cuenta'),
  h('p', { class: 'suave' }, 'Una cuenta junta las redes de una misma marca: su Instagram, su Facebook, su YouTube y su TikTok. Cada una se ve por separado.'),
  h('button', { class: 'boton fuerte', onclick: () => formularioCuenta() }, 'Crear cuenta'));

export function cuentas() {
  if (!estado.datos.cuentas.length) return [bienvenida()];
  return [
    h('div', { class: 'barra' }, h('h2', {}, estado.cuenta ? 'Redes conectadas' : 'Todas las cuentas'),
      h('button', { class: 'boton', onclick: () => formularioCuenta() }, icono('mas'), 'Agregar cuenta')),
    ...cuentasALaVista().map(tarjeta),
  ];
}

function tarjeta(c) {
  const sigue = publicacionesDe(c.id).filter((p) => grupoDe(p) === 'programadas' && new Date(primera(p)) > new Date())
    .sort((a, b) => primera(a).localeCompare(primera(b)))[0];
  const { nube, redes, celular } = estado.datos;
  return h('section', { class: 'panel cuenta', 'aria-label': c.nombre },
    h('div', { class: 'barra' }, avatar(c, 'grande'),
      h('div', { class: 'crece' }, h('h3', {}, c.nombre),
        h('small', {}, sigue ? `Sigue: ${sigue.titulo}, ${dia(primera(sigue))} a las ${hora(primera(sigue))}` : 'No tiene nada programado')),
      Object.keys(c.redes).some((r) => r !== 'tiktok') && h('button', { class: 'boton', onclick: (e) => comprobar(e.currentTarget, c) }, 'Comprobar conexión'),
      h('button', { class: 'boton', onclick: () => formularioCuenta(c) }, 'Editar')),
    h('div', { class: 'conexiones' }, Object.entries(redes).map(([red, info]) => {
      const conectada = c.redes[red];
      const falta = !nube && red !== 'tiktok';
      return h('div', { class: 'conexion' }, icono(red),
        h('div', { class: 'crece' }, h('strong', {}, conectada ? conectada.usuario : info.nombre),
          h('small', {}, conectada ? COMO_SALE[red] + (red === 'tiktok' && celular ? `. Visto ${dia(celular)}, ${hora(celular)}` : '') : falta ? 'Primero conecta AWS' : 'Sin conectar')),
        conectada
          ? h('button', { class: 'boton chico', 'aria-label': `Desconectar ${info.nombre}`, onclick: () => desconectar(c, red) }, 'Desconectar')
          : h('button', { class: 'boton chico', 'aria-label': `Conectar ${info.nombre}`, disabled: falta, onclick: () => CONECTAR[red](c) }, 'Conectar'));
    })));
}

async function comprobar(boton, c) {
  try {
    const r = await ocupado(boton, 'Comprobando…', () => api('POST', `/api/cuentas/${c.id}/comprobar`));
    const mal = Object.entries(r).filter(([, v]) => v !== 'bien');
    mensaje(mal.length ? mal.map(([red, v]) => `${estado.datos.redes[red].nombre}: ${v}`).join(' · ') : `Todas las redes de ${c.nombre} responden bien.`);
  } catch (e) { mensaje(e.message); }
}

async function desconectar(c, red) {
  if (!confirm(`¿Desconectar ${estado.datos.redes[red].nombre} de ${c.nombre}? Tendrás que volver a conectarla para publicar ahí.`)) return;
  try { await api('DELETE', `/api/cuentas/${c.id}/${red}`); await cargar(); } catch (e) { mensaje(e.message); }
}

export function formularioCuenta(c) {
  abrir({
    titulo: c ? 'Editar cuenta' : 'Agregar cuenta', boton: 'Guardar',
    cuerpo: [campo('Nombre', 'nombre', { value: c?.nombre || '', maxlength: 60 }),
      campo('Color', 'color', { type: 'color', value: c?.color || '#1f6fe0' }),
      interruptor('Lo que publica está hecho con IA', 'Instagram y YouTube le ponen su etiqueta.', { name: 'ia', checked: !!c?.ia }),
      interruptor('Sus videos son para niños', 'YouTube obliga a declararlo y quita los comentarios.', { name: 'ninos', checked: !!c?.ninos })],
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
        cuerpo: h('label', { class: 'campo' }, 'Página', h('select', { name: 'pagina' }, paginas.map((p) => h('option', { value: p.id },
          `${p.nombre} · ${p.instagram ? `Instagram @${p.instagram}` : 'sin Instagram ligado'}`)))),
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
    titulo: `TikTok de ${c.nombre}`, boton: 'Usar mi celular',
    cuerpo: [h('p', {}, 'Lo que agendes para TikTok llega solo a la app Agenda de tu celular. A su hora te avisa y lo publicas con un botón.'),
      h('p', { class: 'suave' }, 'En docs/celular.md está cómo instalar la app y emparejarla, una sola vez, con el cable.'),
      campo('Usuario de TikTok', 'usuario', { maxlength: 25 })],
    alEnviar: async ({ usuario }) => {
      await api('POST', `/api/cuentas/${c.id}/tiktok`, { usuario });
      cerrar();
      await cargar();
      mensaje('Listo. Lo de TikTok se publica desde tu celular.');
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
