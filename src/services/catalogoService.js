import { apiRequest, getAuthHeaders } from './apiClient';

export async function solicitarCatalogo(ruta, method = 'GET', datos, signal) {
  const response = await apiRequest(ruta, {
    method, signal,
    headers: { ...getAuthHeaders(), ...(datos ? { 'Content-Type': 'application/json' } : {}) },
    ...(datos ? { body: JSON.stringify(datos) } : {}),
  });
  return response.status === 204 ? null : response.json();
}

export const listarCarreras = (signal) => solicitarCatalogo('/api/v1/carreras', 'GET', undefined, signal);
export const listarPlantillas = (carrera, signal) => solicitarCatalogo(
  `/api/v1/plantillas${carrera ? `?carrera=${encodeURIComponent(carrera)}` : ''}`, 'GET', undefined, signal,
);
