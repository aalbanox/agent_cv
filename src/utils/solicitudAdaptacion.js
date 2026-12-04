export const MAX_FILE_SIZE = 5 * 1024 * 1024;

export function validarArchivoCV(archivo) {
  if (!archivo || typeof archivo.name !== 'string' || !Number.isFinite(archivo.size) || archivo.size < 0) {
    throw new Error('Selecciona un archivo de CV.');
  }
  if (!/\.(pdf|docx)$/i.test(archivo.name)) throw new Error('El archivo debe ser PDF o DOCX.');
  if (archivo.size > MAX_FILE_SIZE) throw new Error('El archivo no puede superar los 5 MB.');
}

export function prepararSolicitudAdaptacion({ archivoCV, cvId, ofertaTexto, ofertaId, opciones = {} }) {
  if (Boolean(archivoCV) === Boolean(cvId)) throw new Error('Selecciona un archivo o un CV guardado.');
  if (archivoCV) validarArchivoCV(archivoCV);

  const texto = typeof ofertaTexto === 'string' ? ofertaTexto.trim() : '';
  if (Boolean(texto) === Boolean(ofertaId)) throw new Error('Pega la descripción o elige una oferta guardada.');
  if (texto.length > 100_000) throw new Error('La descripción de la oferta no puede superar los 100 000 caracteres.');

  const datos = new FormData();
  if (cvId) datos.append('cv_id', cvId);
  else datos.append('cv_archivo', archivoCV);
  if (ofertaId) datos.append('oferta_id', ofertaId);
  else datos.append('oferta_texto', texto);

  for (const campo of ['rigor', 'longitud', 'idioma', 'tono', 'enfasis', 'nivel_puesto', 'carrera_id']) {
    if (typeof opciones[campo] === 'string' && opciones[campo]) datos.append(campo, opciones[campo]);
  }
  return datos;
}
