// Preparar y guardar imágenes. Las redes piden JPG: lo demás se convierte aquí, en el navegador.
const TOPE = 8 * 1024 * 1024;
const LADO = 2160; // más grande no se nota y pesa de más

async function aJpg(archivo) {
  let mapa;
  try { mapa = await createImageBitmap(archivo); } catch { throw new Error(`No se pudo abrir «${archivo.name}». Prueba con un JPG o un PNG`); }
  const escala = Math.min(1, LADO / Math.max(mapa.width, mapa.height));
  if (archivo.type === 'image/jpeg' && archivo.size <= TOPE && escala === 1) return archivo;
  const lienzo = Object.assign(document.createElement('canvas'), { width: Math.round(mapa.width * escala), height: Math.round(mapa.height * escala) });
  const pincel = lienzo.getContext('2d');
  pincel.fillStyle = '#fff'; // un PNG transparente saldría con fondo negro
  pincel.fillRect(0, 0, lienzo.width, lienzo.height);
  pincel.drawImage(mapa, 0, 0, lienzo.width, lienzo.height);
  return new Promise((bien) => { lienzo.toBlob(bien, 'image/jpeg', 0.93); });
}

/** Guarda una imagen en el panel y devuelve cómo quedó. */
export async function subirImagen(archivo) {
  const r = await fetch('/api/imagenes', { method: 'POST', headers: { 'X-Agenda': '1' }, body: await aJpg(archivo) });
  const datos = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(datos.error || `No se pudo guardar «${archivo.name}»`);
  return { archivo: datos.archivo, bytes: datos.bytes, nombre: archivo.name };
}

export const verImagen = (i) => `/imagenes/${i.archivo}`;
