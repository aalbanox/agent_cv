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

export async function listarVersiones(adaptacionId, signal) {
  const { versiones } = await leerHistorial(`${BASE}/${encodeURIComponent(adaptacionId)}/versiones`, signal);
  return versiones;
}

export function compararVersiones([primera, segunda], signal) {
  const parametros = new URLSearchParams({ a: primera.id, b: segunda.id });
  return leerHistorial(`${BASE}/comparar?${parametros}`, signal);
}
