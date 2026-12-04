const LOCAL_API_URL = 'http://127.0.0.1:8000';

export const getApiBaseUrl = () => {
  const configured = import.meta.env.VITE_API_URL;
  if (typeof configured === 'string' && configured.trim()) {
    return configured.trim().replace(/\/+$/, '');
  }
  if (import.meta.env.DEV) return LOCAL_API_URL;
  throw new Error('Configura VITE_API_URL para conectar con la API.');
};

const readErrorMessage = (response, body) => {
  if (!body.trim()) return `La API respondió con el código ${response.status}.`;

  try {
    const parsed = JSON.parse(body);
    if (typeof parsed.detail === 'string') return parsed.detail;
    if (typeof parsed.message === 'string') return parsed.message;
  } catch {
    return body;
  }

  return body;
};

const buildApiError = async (response) => {
  const body = await response.text();
  const error = new Error(readErrorMessage(response, body));
  error.status = response.status;
  try {
    error.api = JSON.parse(body).error;
  } catch {
    error.api = undefined;
  }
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
    throw await buildApiError(response);
  }
  return response;
};

export const getAuthHeaders = () => {
  const token = typeof localStorage === 'undefined' ? null : localStorage.getItem('token');
  if (!token) throw new Error('Inicia sesión para continuar.');
  return { Authorization: `Bearer ${token}` };
};
