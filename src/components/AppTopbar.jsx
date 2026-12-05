import { useRef } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { apiRequest } from '../services/apiClient';
import { cerrarSesion } from '../services/authService';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { safeGetStoredUser } from '../utils/storage';
import { Icon } from './Icon';
import UsoDiario from './UsoDiario';
import useUsoDiario from '../hooks/useUsoDiario';

async function consultarEstado(_, signal) {
  const response = await apiRequest('/api/health', { signal });
  return response.json();
}

function MenuPostulante({ usuario, uso, cerrarMenu, salir }) {
  const nombre = usuario.nombre || usuario.email || 'Mi cuenta';
  const iniciales = nombre.split(/\s+/).slice(0, 2).map((parte) => parte[0]).join('').toUpperCase();

  return (
    <>
      <div className="app-sidebar-heading">
        <Link to="/subir-cv" className="app-brand" onClick={cerrarMenu} aria-label="AgenteCV, inicio">
          <span className="app-brand-mark"><Icon name="spark" /></span>
          <span>Agente<strong>CV</strong></span>
        </Link>
        {cerrarMenu && <button type="button" className="app-icon-button" onClick={cerrarMenu} aria-label="Cerrar menú"><Icon name="close" /></button>}
      </div>
      <nav className="app-navigation" aria-label="Área del postulante">
        <div className="app-nav-group">
          <span>Postulaciones</span>
          <NavLink to="/subir-cv" onClick={cerrarMenu}><Icon name="briefcase" />Adaptar CV</NavLink>
          <NavLink to="/ofertas" onClick={cerrarMenu}><Icon name="file" />Ofertas</NavLink>
          <NavLink to="/historial" onClick={cerrarMenu}><Icon name="history" />Historial</NavLink>
          <NavLink to="/biblioteca" onClick={cerrarMenu}><Icon name="book" />Biblioteca</NavLink>
        </div>
        <div className="app-nav-group">
          <span>Cuenta</span>
          <NavLink to="/mis-datos" onClick={cerrarMenu}><Icon name="shield" />Mis datos</NavLink>
          {usuario.rol === 'administrador' && (
            <NavLink to="/admin/catalogo" onClick={cerrarMenu}><Icon name="lock" />Catálogo y plantillas</NavLink>
          )}
        </div>
      </nav>
      <div className="app-sidebar-footer">
        <UsoDiario uso={uso} />
        <Link to="/mis-datos" className="app-profile" onClick={cerrarMenu}>
          <span className="app-avatar" aria-hidden="true">{iniciales}</span>
          <span className="app-profile-name"><strong>{nombre}</strong><span>{usuario.rol === 'administrador' ? 'Administrador' : 'Postulante'}</span></span>
          <Icon name="chevron" />
        </Link>
        <button type="button" className="app-logout" onClick={salir}><Icon name="logout" />Cerrar sesión</button>
      </div>
    </>
  );
}

export default function AppTopbar() {
  const menu = useRef(null);
  const navigate = useNavigate();
  const usuario = safeGetStoredUser();
  const estado = useRecursoPostulante(consultarEstado);
  const uso = useUsoDiario();
  const activo = estado.datos?.status === 'ok';
  const cerrarMenu = () => menu.current?.close();

  const salir = () => {
    cerrarMenu();
    cerrarSesion();
    navigate('/login', { replace: true });
  };

  return (
    <>
      <aside className="app-sidebar">
        <MenuPostulante usuario={usuario} uso={uso} salir={salir} />
      </aside>
      <dialog className="app-menu-dialog" ref={menu} aria-label="Menú de AgenteCV">
        <MenuPostulante usuario={usuario} uso={uso} cerrarMenu={cerrarMenu} salir={salir} />
      </dialog>
      <header className="app-topbar">
        <button type="button" className="app-icon-button app-menu-button" onClick={() => menu.current?.showModal()} aria-label="Abrir menú">
          <Icon name="menu" />
        </button>
        <div className="app-operacion" role="status">
          <span className={`app-indicador${activo ? ' app-indicador--activo' : ''}`} aria-hidden="true" />
          {estado.cargando ? 'Comprobando conexión…' : activo ? 'Backend activo' : 'Backend sin conexión'}
        </div>
        <Link to="/privacidad" state={{ desdeApp: true }} className="app-privacidad" aria-label="Privacidad y manejo del CV">
          <Icon name="shield" /><span>Privacidad</span>
        </Link>
      </header>
    </>
  );
}
