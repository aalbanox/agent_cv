import { apiRequest, getAuthHeaders } from './apiClient';

const CVS = '/api/v1/cvs';

export async function consultarMisDatos(_, signal) {
  const headers = getAuthHeaders();
  const [perfil, documentos] = await Promise.all([
    apiRequest('/api/v1/auth/me', { headers, signal }),
    apiRequest(CVS, { headers, signal }),
  ]);
  return { perfil: await perfil.json(), documentos: await documentos.json() };
}

export function eliminarCV(id) {
  return apiRequest(`${CVS}/${encodeURIComponent(id)}`, {
    headers: getAuthHeaders(),
    method: 'DELETE',
  });
}

export function eliminarCuenta() {
  return apiRequest('/api/v1/auth/cuenta', {
    headers: getAuthHeaders(),
    method: 'DELETE',
  });
}
