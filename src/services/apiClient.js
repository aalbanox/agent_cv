import { mensajeErrorApi } from '../utils/erroresApi';

export const EVENTO_SESION_VENCIDA = 'agentecv:sesion-vencida';

const LOCAL_API_URL = 'http://127.0.0.1:8000';

export const getApiBaseUrl = () => {
  const configured = import.meta.env.VITE_API_URL;
  if (typeof configured === 'string' && configured.trim()) {
    return configured.trim().replace(/\/+$/, '');
  }
  if (import.meta.env.DEV) return LOCAL_API_URL;
  throw new Error('Configura VITE_API_URL para conectar con la API.');
};

const buildApiError = async (response) => {
  const cuerpo = await response.json().catch(() => null);
  const error = new Error(mensajeErrorApi(response.status, cuerpo));
  error.status = response.status;
  error.api = cuerpo?.error;
  return error;
};

export const apiRequest = async (path, options = {}) => {
  let response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, options);
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        'No se pudo conectar con la API local. Comprueba que el backend esté iniciado.',
        { cause: error },
      );
    }
    throw error;
  }

  if (!response.ok) {
    const error = await buildApiError(response);
    const autorizacion = new Headers(options.headers).get('Authorization');
    if (response.status === 401 && autorizacion && typeof window !== 'undefined' &&
        autorizacion === `Bearer ${window.localStorage.getItem('token')}`) {
      window.dispatchEvent(new Event(EVENTO_SESION_VENCIDA));
    }
    throw error;
  }
  return response;
};

export const getAuthHeaders = () => {
  const token = typeof localStorage === 'undefined' ? null : localStorage.getItem('token');
  if (!token) throw new Error('Inicia sesión para continuar.');
  return { Authorization: `Bearer ${token}` };
};
