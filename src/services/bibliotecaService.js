import { apiRequest, getAuthHeaders } from './apiClient';

async function solicitar(path, method = 'GET', data, signal) {
  const response = await apiRequest(path, {
    method, signal,
    headers: { ...getAuthHeaders(), ...(data ? { 'Content-Type': 'application/json' } : {}) },
    ...(data ? { body: JSON.stringify(data) } : {}),
  });
  return response.json();
}
export const listarCV = signal => solicitar('/api/v1/cvs', 'GET', undefined, signal);
export const generarPrevia = data => solicitar('/api/v1/biblioteca/previa', 'POST', data);
export const publicarEjemplo = data => solicitar('/api/v1/biblioteca/ejemplos', 'POST', data);
