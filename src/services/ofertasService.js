import { apiRequest, getAuthHeaders } from './apiClient';

async function solicitar(ruta, { method = 'GET', datos, signal } = {}) {
  const response = await apiRequest(ruta, {
    method,
    signal,
    headers: { ...getAuthHeaders(), ...(datos ? { 'Content-Type': 'application/json' } : {}) },
    ...(datos ? { body: JSON.stringify(datos) } : {}),
  });
  return response.status === 204 ? null : response.json();
}

export async function consultarOfertas(_, signal) {
  const [ofertas, cvs] = await Promise.all([
    solicitar('/api/v1/ofertas', { signal }),
    solicitar('/api/v1/cvs', { signal }),
  ]);
  return { ofertas, cvs };
}

export const guardarOferta = (datos) => solicitar('/api/v1/ofertas', { method: 'POST', datos });

export const guardarLote = (ofertas) =>
  solicitar('/api/v1/ofertas/lote', { method: 'POST', datos: { ofertas } });

export const borrarOferta = (id) =>
  solicitar(`/api/v1/ofertas/${encodeURIComponent(id)}`, { method: 'DELETE' });

export const ordenarOfertas = (cvId, ofertaIds) =>
  solicitar('/api/v1/ranking', { method: 'POST', datos: { cv_id: cvId, oferta_ids: ofertaIds } });
