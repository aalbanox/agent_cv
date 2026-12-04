import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AppTopbar from '../components/AppTopbar';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { cerrarSesion } from '../services/authService';
import { consultarMisDatos, eliminarCuenta, eliminarCV } from '../services/misDatosService';
import fechaPostulante from '../utils/fechaPostulante';
import './Postulante.css';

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
  const [objetivo, setObjetivo] = useState(null);
  const [mensaje, setMensaje] = useState('');
  const { perfil, documentos } = recurso.datos || {};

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
    tituloCV.current?.focus();
  };

  return (
    <>
      <AppTopbar />
      <main className="postulante-main">
        <header className="postulante-intro">
          <h1>Mis datos</h1>
          <p>Consulta tu perfil y administra los CV guardados en tu cuenta.</p>
        </header>
        <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando tus datos…" />
        <p className="postulante-aviso" role="status">{mensaje}</p>
        {perfil && (
          <section className="postulante-card" aria-labelledby="titulo-perfil">
            <h2 id="titulo-perfil">Perfil</h2>
            <dl className="postulante-perfil">
              <dt>Nombre</dt><dd>{perfil.nombre}</dd>
              <dt>Correo electrónico</dt><dd>{perfil.email}</dd>
            </dl>
          </section>
        )}
        <section className="postulante-card" aria-labelledby="titulo-cvs">
          <h2 id="titulo-cvs" ref={tituloCV} tabIndex={-1}>CV guardados</h2>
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
          <section className="postulante-card" aria-labelledby="titulo-cuenta">
            <h2 id="titulo-cuenta">Eliminar cuenta</h2>
            <p>Esta acción borra tu cuenta y sus documentos guardados.</p>
            <button
              className="postulante-control postulante-borde-peligro"
              type="button"
              onClick={() => setObjetivo({ tipo: 'cuenta' })}
            >
              Eliminar mi cuenta
            </button>
          </section>
        )}
        {objetivo && <ConfirmarBorrado objetivo={objetivo} cancelar={() => setObjetivo(null)} confirmar={confirmar} />}
      </main>
    </>
  );
}
