import { apiRequest, getAuthHeaders } from './apiClient';

const ruta = (adaptacionId, recurso) =>
  `/api/v1/adaptaciones/${encodeURIComponent(adaptacionId)}/${recurso}`;

const enviar = async (path, method, cuerpo) => {
  const response = await apiRequest(path, {
    method,
    headers: { ...getAuthHeaders(), ...(cuerpo && { 'Content-Type': 'application/json' }) },
    ...(cuerpo && { body: JSON.stringify(cuerpo) }),
  });
  return response.json();
};

// "Todavía no existe" es un estado normal de la pantalla, no un fallo.
const consultar = async (path, codigoVacio, signal) => {
  try {
    const response = await apiRequest(path, { headers: getAuthHeaders(), signal });
    return await response.json();
  } catch (error) {
    if (error.api?.codigo === codigoVacio) return null;
    throw error;
  }
};

export const consultarCarta = (id, signal) => consultar(ruta(id, 'carta'), 'SIN_CARTA', signal);

export const generarCarta = (id) => enviar(ruta(id, 'carta'), 'POST');

export const guardarCarta = (id, texto) => enviar(ruta(id, 'carta'), 'PUT', { texto });

export const consultarEntrevista = (id, signal) =>
  consultar(ruta(id, 'entrevista'), 'SIN_ENTREVISTA', signal);

export const crearEntrevista = (id) => enviar(ruta(id, 'entrevista'), 'POST');

export const pedirComentarios = (id, entrevistaId, respuestas) =>
  enviar(ruta(id, 'entrevista'), 'POST', { entrevista_id: entrevistaId, respuestas });
