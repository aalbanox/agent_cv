// Servicio de autenticación: usa backend cuando VITE_API_URL está configurado y
// mantiene simulación local explícita mientras se integra T05.

const getApiBaseUrl = () => {
  const configured = import.meta?.env?.VITE_API_URL;
  return typeof configured === 'string' ? configured.trim().replace(/\/+$/, '') : '';
};

export const loginUsuario = async (email, password) => {
  const cleanEmail = typeof email === 'string' ? email.trim() : '';
  if (!cleanEmail || !cleanEmail.includes('@') || typeof password !== 'string' || password.length < 8) {
    throw new Error('Credenciales inválidas. La contraseña debe tener al menos 8 caracteres.');
  }

  const apiUrl = getApiBaseUrl();
  if (apiUrl && import.meta?.env?.VITE_AUTH_ENDPOINT_READY === 'true') {
    const response = await fetch(`${apiUrl}/api/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ correo: cleanEmail, contrasena: password }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || 'Correo o contraseña incorrectos.');
    }
    return response.json();
  }

  await new Promise((resolve) => setTimeout(resolve, 400));
  return {
    token: 'demo-local-session-token',
    usuario: { email: cleanEmail, rol: 'postulante', modoDemo: true },
  };
};

export const registrarUsuario = async (nombre, email, password, codigoInvitacion = '') => {
  const cleanNombre = typeof nombre === 'string' ? nombre.trim() : '';
  const cleanEmail = typeof email === 'string' ? email.trim() : '';
  const cleanCodigo = typeof codigoInvitacion === 'string' ? codigoInvitacion.trim() : '';

  if (!cleanNombre || !cleanEmail || !cleanEmail.includes('@') || typeof password !== 'string' || password.length < 8) {
    throw new Error('Completa todos los campos (contraseña mín. 8 caracteres).');
  }

  if (!cleanCodigo) {
    throw new Error('El código de invitación es obligatorio.');
  }

  const apiUrl = getApiBaseUrl();
  if (apiUrl && import.meta?.env?.VITE_AUTH_ENDPOINT_READY === 'true') {
    const response = await fetch(`${apiUrl}/api/v1/auth/registro`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        nombre: cleanNombre,
        correo: cleanEmail,
        contrasena: password,
        codigo_invitacion: cleanCodigo || null,
      }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || 'No se pudo crear la cuenta.');
    }
    return response.json();
  }

  await new Promise((resolve) => setTimeout(resolve, 400));
  return {
    mensaje: 'Cuenta creada correctamente',
    token: 'demo-local-session-token',
    usuario: {
      nombre: cleanNombre,
      email: cleanEmail,
      rol: 'postulante',
      codigoInvitacion: cleanCodigo,
      modoDemo: true,
    },
  };
};

export const cerrarSesion = () => {
  if (typeof localStorage === 'undefined') return;
  localStorage.removeItem('token');
  localStorage.removeItem('usuario');
};
