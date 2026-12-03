import { apiRequest } from './apiClient';

const leerRespuestaAuth = async (response) => {
  let data;
  try {
    data = await response.json();
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error('La API devolvió una respuesta de autenticación no válida.', { cause: error });
    }
    throw error;
  }

  if (
    typeof data?.token !== 'string' ||
    !data.token ||
    !data.usuario ||
    typeof data.usuario !== 'object'
  ) {
    throw new Error('La API devolvió una respuesta de autenticación incompleta.');
  }
  return data;
};

export const loginUsuario = async (email, password) => {
  const cleanEmail = typeof email === 'string' ? email.trim() : '';
  if (!cleanEmail || !cleanEmail.includes('@') || typeof password !== 'string' || password.length < 8) {
    throw new Error('Credenciales inválidas. La contraseña debe tener al menos 8 caracteres.');
  }

  const response = await apiRequest('/api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ correo: cleanEmail, contrasena: password }),
  });
  return leerRespuestaAuth(response);
};

export const registrarUsuario = async (nombre, email, password, codigoInvitacion = '') => {
  const cleanNombre = typeof nombre === 'string' ? nombre.trim() : '';
  const cleanEmail = typeof email === 'string' ? email.trim() : '';
  const cleanCodigo = typeof codigoInvitacion === 'string' ? codigoInvitacion.trim() : '';

  if (!cleanNombre || !cleanEmail || !cleanEmail.includes('@') || typeof password !== 'string' || password.length < 8) {
    throw new Error('Completa todos los campos (contraseña mín. 8 caracteres).');
  }
  if (!cleanCodigo) throw new Error('El código de invitación es obligatorio.');

  const response = await apiRequest('/api/v1/auth/registro', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      nombre: cleanNombre,
      correo: cleanEmail,
      contrasena: password,
      codigo_invitacion: cleanCodigo,
    }),
  });
  return leerRespuestaAuth(response);
};

export const cerrarSesion = () => {
  if (typeof localStorage !== 'undefined') {
    localStorage.removeItem('token');
    localStorage.removeItem('usuario');
  }
  if (typeof sessionStorage !== 'undefined') {
    sessionStorage.removeItem('adaptacionActualId');
    sessionStorage.removeItem('trabajoActual');
    sessionStorage.removeItem('resultadoOptimizacion');
  }
};
