import { apiRequest, getAuthHeaders } from './apiClient';

export const EVENTO_USO_DIARIO = 'agentecv:actualizar-uso-diario';

export function avisarCambioDeUso() {
  window.dispatchEvent(new Event(EVENTO_USO_DIARIO));
}

export async function consultarUsoDiario(_, signal) {
  const respuesta = await apiRequest('/api/v1/uso-diario', { headers: getAuthHeaders(), signal, cache: 'no-store' });
  const { usadas, limite, ahora, renueva } = await respuesta.json();
  if (!Number.isInteger(usadas) || usadas < 0 || !Number.isInteger(limite) || limite <= 0 ||
      !(Date.parse(renueva) > Date.parse(ahora))) {
    throw new Error('Uso diario no disponible.');
  }

  return { usadas, limite, ahora, renueva, recibidoEn: performance.now() };
}
