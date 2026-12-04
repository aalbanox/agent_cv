import { Link, NavLink, useNavigate } from 'react-router-dom';
import { cerrarSesion } from '../services/authService';
import { safeGetStoredUser } from '../utils/storage';

export default function AppTopbar() {
  const navigate = useNavigate();
  const usuario = safeGetStoredUser();

  const handleLogout = () => {
    cerrarSesion();
    navigate('/login', { replace: true });
  };

  return (
    <header className="app-topbar">
      <Link to="/subir-cv" className="app-brand" aria-label="AgenteCV, subir CV">
        <span className="app-brand-mark" aria-hidden="true">
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="8" y1="13" x2="16" y2="13" />
            <line x1="8" y1="17" x2="13" y2="17" />
          </svg>
        </span>
        <span className="app-brand-name">AgenteCV</span>
      </Link>

      <nav className="app-navigation" aria-label="Área del postulante">
        <NavLink to="/subir-cv">Adaptar CV</NavLink>
        <NavLink to="/historial">Historial</NavLink>
        <NavLink to="/mis-datos">Mis datos</NavLink>
      </nav>

      <div className="app-account">
        <span className="app-account-email">{usuario.email || 'Mi cuenta'}</span>
        <button type="button" className="app-logout" onClick={handleLogout}>
          Cerrar sesión
        </button>
      </div>
    </header>
  );
}
