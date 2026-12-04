import { apiRequest, getAuthHeaders } from './apiClient';

const BASE = '/api/v1/adaptaciones';

async function leerHistorial(path, signal) {
  const response = await apiRequest(path, { headers: getAuthHeaders(), signal });
  return response.json();
}

export async function listarAdaptaciones(_, signal) {
  const { adaptaciones } = await leerHistorial(BASE, signal);
  return adaptaciones;
}

export async function listarHistorialVersiones(_, signal) {
  const { adaptaciones } = await leerHistorial(`${BASE}?incluir_versiones=true`, signal);
  return adaptaciones;
}

function rutaVersion({ adaptacionId, id }) {
  return `${BASE}/${encodeURIComponent(adaptacionId)}/versiones/${encodeURIComponent(id)}`;
}

export function consultarVersion(version, signal) {
  return leerHistorial(rutaVersion(version), signal);
}

export async function descargarVersion(version, formato) {
  const parametros = new URLSearchParams({ formato });
  const response = await apiRequest(`${rutaVersion(version)}/archivo?${parametros}`, {
    headers: getAuthHeaders(),
  });
  return response.blob();
}

export function compararVersiones([primera, segunda], signal) {
  const parametros = new URLSearchParams({ a: primera.id, b: segunda.id });
  return leerHistorial(`${BASE}/comparar?${parametros}`, signal);
}
