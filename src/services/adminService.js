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

export const consultarSesion = (_, signal) => solicitar('/api/v1/auth/me', { signal });

export const consultarMetricas = (dias, signal) => solicitar(`/admin/metricas?dias=${dias}`, { signal });

export const consultarEjecuciones = (_, signal) => solicitar('/admin/registros', { signal });

export const consultarTraza = (traceId) =>
  solicitar(`/admin/registros?trace_id=${encodeURIComponent(traceId)}`);

export const consultarInvitaciones = (_, signal) => solicitar('/admin/invitaciones', { signal });

export const crearInvitacion = (datos) => solicitar('/admin/invitaciones', { method: 'POST', datos });

export const revocarInvitacion = (codigo) =>
  solicitar(`/admin/invitaciones/${encodeURIComponent(codigo)}`, { method: 'DELETE' });
