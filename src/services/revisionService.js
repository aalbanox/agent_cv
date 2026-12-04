import { apiRequest, getAuthHeaders } from './apiClient';
export async function consultarRevision(id, signal) {
  const response = await apiRequest(`/api/v1/adaptaciones/${encodeURIComponent(id)}/revision`, { headers: getAuthHeaders(), signal });
  return response.json();
}
