import { useEffect } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { EVENTO_SESION_VENCIDA } from '../services/apiClient';
import { cerrarSesion } from '../services/authService';

export default function RutaProtegida({ children }) {
  const navigate = useNavigate();
  const token = localStorage.getItem('token');

  useEffect(() => {
    const salir = () => {
      cerrarSesion();
      navigate('/login', { replace: true, state: { sesionVencida: true } });
    };
    const sincronizar = (event) => {
      if (event.storageArea === localStorage && (event.key === 'token' || event.key === null) &&
          !localStorage.getItem('token')) salir();
    };
    window.addEventListener(EVENTO_SESION_VENCIDA, salir);
    window.addEventListener('storage', sincronizar);
    return () => {
      window.removeEventListener(EVENTO_SESION_VENCIDA, salir);
      window.removeEventListener('storage', sincronizar);
    };
  }, [navigate]);

  return token ? <div className="app-workspace">{children}</div> : <Navigate to="/login" replace />;
}
