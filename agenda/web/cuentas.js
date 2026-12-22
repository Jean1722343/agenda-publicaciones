// Las cuentas y la conexión de cada red.
import { abrir, api, avatar, campo, cerrar, cuentasALaVista, dia, estado, h, hora, interruptor, mensaje, ocupado, primera, publicacionesDe, grupoDe } from './base.js';
import { icono } from './iconos.js';
import { cargar } from './app.js';

const COMO_SALE = {
  instagram: 'Sale desde AWS, con la computadora apagada', facebook: 'Sale desde AWS, con la computadora apagada',
  youtube: 'Sale desde AWS, con la computadora apagada', tiktok: 'Esta computadora lo programa en TikTok hasta 10 días antes',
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
  const { nube, redes } = estado.datos;
  return h('section', { class: 'panel cuenta', 'aria-label': c.nombre },
    h('div', { class: 'barra' }, avatar(c, 'grande'),
      h('div', { class: 'crece' }, h('h3', {}, c.nombre),
        h('small', {}, sigue ? `Sigue: ${sigue.titulo}, ${dia(primera(sigue))} a las ${hora(primera(sigue))}` : 'No tiene nada programado')),
      Object.keys(c.redes).length > 0 && h('button', { class: 'boton', onclick: (e) => comprobar(e.currentTarget, c) }, 'Comprobar conexión'),
      h('button', { class: 'boton', onclick: () => formularioCuenta(c) }, 'Editar')),
    h('div', { class: 'conexiones' }, Object.entries(redes).map(([red, info]) => {
      const conectada = c.redes[red];
      const falta = !nube && red !== 'tiktok';
      return h('div', { class: 'conexion' }, icono(red),
        h('div', { class: 'crece' }, h('strong', {}, conectada ? conectada.usuario : info.nombre),
          h('small', {}, conectada ? COMO_SALE[red] : falta ? 'Primero conecta AWS' : 'Sin conectar')),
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
      interruptor('Sus videos están hechos con IA', 'Instagram y YouTube les ponen su etiqueta.', { name: 'ia', checked: !!c?.ia }),
      interruptor('Etiqueta de IA en TikTok', 'TikTok la pide si algo hecho con IA parece real.', { name: 'ia_tiktok', checked: !!(c?.ia_tiktok ?? c?.ia) }),
      interruptor('Sus videos son para niños', 'YouTube obliga a declararlo y quita los comentarios.', { name: 'ninos', checked: !!c?.ninos })],
    izquierda: c && h('button', {
      class: 'boton borrar izquierda', type: 'button', onclick: async () => {
        if (!confirm(`¿Borrar la cuenta ${c.nombre} del panel? Tus redes no se tocan.`)) return;
        try { await api('DELETE', `/api/cuentas/${c.id}`); cerrar(); await cargar(); } catch (e) { mensaje(e.message); }
      },
    }, 'Borrar'),
    alEnviar: async (d) => {
      await api(c ? 'PUT' : 'POST', c ? `/api/cuentas/${c.id}` : '/api/cuentas', { ...d, ia: !!d.ia, ia_tiktok: !!d.ia_tiktok, ninos: !!d.ninos });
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
