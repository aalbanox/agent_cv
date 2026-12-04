import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AppTopbar from '../components/AppTopbar';
import { Icon } from '../components/Icon';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { cerrarSesion } from '../services/authService';
import { listarAdaptaciones } from '../services/historialService';
import { consultarMisDatos, eliminarCuenta, eliminarCV } from '../services/misDatosService';
import fechaPostulante from '../utils/fechaPostulante';
import './Postulante.css';
import './MisDatos.css';

function ConfirmarBorrado({ objetivo, cancelar, confirmar }) {
  const dialogo = useRef(null);
  const [enCurso, setEnCurso] = useState(false);
  const [error, setError] = useState('');
  const esCuenta = objetivo.tipo === 'cuenta';

  useEffect(() => {
    const elemento = dialogo.current;
    elemento.showModal();
    return () => elemento.close();
  }, []);

  const borrar = async () => {
    setEnCurso(true);
    setError('');
    try {
      await confirmar();
    } catch (fallo) {
      setError(fallo.message);
      setEnCurso(false);
    }
  };

  return (
    <dialog
      className="postulante-dialogo"
      ref={dialogo}
      aria-labelledby="titulo-borrado"
      aria-describedby="aviso-borrado"
      onCancel={(event) => {
        event.preventDefault();
        if (!enCurso) cancelar();
      }}
    >
      <h2 id="titulo-borrado">{esCuenta ? 'Eliminar tu cuenta' : 'Eliminar el CV'}</h2>
      <p id="aviso-borrado">
        {esCuenta
          ? 'Se eliminarán tu cuenta, tus CV y sus adaptaciones. Los ejemplos que hayas aportado a la biblioteca permanecerán anonimizados. Esta acción es definitiva.'
          : `Se eliminará ${objetivo.nombre} junto con sus adaptaciones y versiones. Esta acción es definitiva.`}
      </p>
      {error && <p className="postulante-error" role="alert">{error}</p>}
      <div className="postulante-acciones">
        <button className="postulante-control" type="button" onClick={cancelar} disabled={enCurso}>Cancelar</button>
        <button className="postulante-control postulante-peligro" type="button" onClick={borrar} disabled={enCurso}>
          {enCurso ? 'Eliminando…' : esCuenta ? 'Eliminar definitivamente mi cuenta' : 'Eliminar definitivamente el CV'}
        </button>
      </div>
    </dialog>
  );
}

export default function MisDatos() {
  const navigate = useNavigate();
  const tituloCV = useRef(null);
  const recurso = useRecursoPostulante(consultarMisDatos);
  const historial = useRecursoPostulante(listarAdaptaciones);
  const [gestionCV, setGestionCV] = useState(false);
  const [objetivo, setObjetivo] = useState(null);
  const [mensaje, setMensaje] = useState('');
  const { perfil, documentos } = recurso.datos || {};
  const nombre = perfil?.nombre || perfil?.email || 'Mi cuenta';
  const iniciales = nombre.trim().split(/\s+/).slice(0, 2).map((parte) => parte[0]).join('').toUpperCase();
  const rol = perfil?.rol === 'administrador' ? 'Administrador' : 'Postulante';
  const versiones = historial.datos?.reduce((total, adaptacion) => total + adaptacion.total_versiones, 0);

  const confirmar = async () => {
    if (objetivo.tipo === 'cuenta') {
      await eliminarCuenta();
      cerrarSesion();
      navigate('/login', { replace: true });
      return;
    }

    await eliminarCV(objetivo.id);
    setObjetivo(null);
    setMensaje('CV eliminado.');
    recurso.recargar();
    historial.recargar();
    tituloCV.current?.focus();
  };

  return (
    <>
      <AppTopbar />
      <main className="postulante-main cuenta-main">
        <header className="postulante-intro cuenta-intro">
          <span>Mi cuenta</span>
          <h1>Datos y privacidad</h1>
          <p>Consulta tus archivos, tu historial y los datos guardados en tu cuenta.</p>
        </header>
        <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando tus datos…" />
        <p className="postulante-aviso" role="status">{mensaje}</p>

        {perfil && (
          <div className="cuenta-grid">
            <section className="postulante-card" aria-labelledby="titulo-perfil">
              <div className="cuenta-identidad">
                <span className="cuenta-avatar" aria-hidden="true">{iniciales}</span>
                <div>
                  <h2 id="titulo-perfil">{nombre}</h2>
                  <p>{perfil.email}</p>
                  <span className="cuenta-etiqueta">{rol}</span>
                </div>
              </div>
              <dl className="cuenta-resumen">
                <div><dt>Acceso a tus CV y adaptaciones</dt><dd><Icon name="lock" size={15} />Solo tú</dd></div>
              </dl>
            </section>
            <section className="postulante-card" aria-labelledby="titulo-tus-datos">
              <h2 id="titulo-tus-datos">Tus datos</h2>
              <p>Consulta lo que se guarda en tu cuenta y gestiona tus archivos.</p>
              <ul className="cuenta-opciones">
                <li className="cuenta-fila">
                  <span className="cuenta-icono"><Icon name="file" /></span>
                  <div><strong>CV guardados</strong><small>{documentos.length} {documentos.length === 1 ? 'archivo' : 'archivos'}</small></div>
                  <button type="button" className="postulante-control cuenta-enlace" aria-controls="gestion-cvs"
                    aria-expanded={gestionCV} onClick={() => setGestionCV((visible) => !visible)}>
                    {gestionCV ? 'Ocultar CV' : 'Ver y gestionar CV'}
                  </button>
                </li>
                <li className="cuenta-fila">
                  <span className="cuenta-icono"><Icon name="history" /></span>
                  <div><strong>Adaptaciones e historial</strong>
                    {versiones != null && <small>{versiones} {versiones === 1 ? 'versión' : 'versiones'}</small>}
                  </div>
                  <Link className="postulante-control cuenta-enlace" to="/historial">Ver historial</Link>
                </li>
                <li className="cuenta-fila">
                  <span className="cuenta-icono"><Icon name="briefcase" /></span>
                  <div><strong>Ofertas guardadas</strong><small>Disponibles al adaptar un CV</small></div>
                  <Link className="postulante-control cuenta-enlace" to="/subir-cv">Ir a Adaptar CV</Link>
                </li>
              </ul>
            </section>
          </div>
        )}

        <section id="gestion-cvs" className="postulante-card" aria-labelledby="titulo-cvs" hidden={!gestionCV}>
          <h2 id="titulo-cvs" ref={tituloCV} tabIndex={-1}>Gestionar CV guardados</h2>
          {documentos?.length === 0 && (
            <>
              <p>Aún no tienes CV guardados.</p>
              <Link className="postulante-control" to="/subir-cv">Subir un CV</Link>
            </>
          )}
          {documentos?.length > 0 && (
            <ul className="postulante-lista">
              {documentos.map((cv) => (
                <li className="postulante-fila" key={cv.cv_id}>
                  <div>
                    <h3>{cv.nombre_archivo}</h3>
                    <p><time dateTime={cv.fecha}>{fechaPostulante(cv.fecha)}</time></p>
                    <details>
                      <summary>Ver detalles</summary>
                      <p>Secciones detectadas: {cv.secciones_detectadas.join(', ') || 'Sin secciones registradas'}</p>
                    </details>
                  </div>
                  <button
                    className="postulante-control postulante-borde-peligro"
                    type="button"
                    aria-label={`Eliminar CV ${cv.nombre_archivo}`}
                    onClick={() => setObjetivo({ tipo: 'cv', id: cv.cv_id, nombre: cv.nombre_archivo })}
                  >
                    Eliminar CV
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
        {perfil && (
          <section className="postulante-card cuenta-riesgo" aria-labelledby="titulo-cuenta">
            <span className="cuenta-etiqueta">Zona de riesgo</span>
            <h2 id="titulo-cuenta">Eliminar cuenta y todos mis datos</h2>
            <p>Se eliminarán tu cuenta, tus CV, tus ofertas y las adaptaciones asociadas. Esta acción es definitiva.</p>
            <div className="cuenta-aviso-biblioteca">
              <Icon name="book" /><span>Los ejemplos anonimizados que hayas aportado a la biblioteca permanecen.</span>
            </div>
            <button
              className="postulante-control postulante-peligro"
              type="button"
              onClick={() => setObjetivo({ tipo: 'cuenta' })}
            >
              <Icon name="trash" size={16} /> Eliminar mi cuenta
            </button>
          </section>
        )}
        {objetivo && <ConfirmarBorrado objetivo={objetivo} cancelar={() => setObjetivo(null)} confirmar={confirmar} />}
      </main>
    </>
  );
}
