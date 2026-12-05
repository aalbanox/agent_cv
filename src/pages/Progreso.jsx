import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import AppTopbar from '../components/AppTopbar';
import { ejecutarOptimizacionCV } from '../services/cvService';
import { avisarCambioDeUso } from '../services/usoDiarioService';
import ServerWaitNotice from '../components/ServerWaitNotice';
import './Progreso.css';
import './Postulante.css';

const MENSAJE_CONEXION = 'Conectando con el servidor…';

const ETAPAS = [
  'Recibiendo la solicitud',
  'Analizando la oferta y el CV',
  'Generando propuestas',
  'Verificando los cambios',
];

export default function Progreso() {
  const navigate = useNavigate();
  const location = useLocation();
  const [solicitud] = useState(() => {
    const state = location.state;
    return state?.archivoCV || state?.cvId || state?.adaptacionBaseId ? state : null;
  });
  const adaptacionId = location.state?.adaptacionId || '';
  const isComplete = Boolean(adaptacionId);
  const nombreArchivo = location.state?.nombreArchivo || solicitud?.nombreArchivo || solicitud?.archivoCV?.name;
  const [etapa, setEtapa] = useState(0);
  const [mensaje, setMensaje] = useState(MENSAJE_CONEXION);
  const [aviso, setAviso] = useState('');
  const [isLoading, setIsLoading] = useState(!isComplete);
  const [storageWarning, setStorageWarning] = useState('');
  const [error, setError] = useState(null);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    if (isComplete) return undefined;

    if (!solicitud) {
      navigate('/subir-cv', { replace: true });
      return undefined;
    }

    let active = true;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setIsLoading(true);
      setError(null);
      setEtapa(0);
      setMensaje(MENSAJE_CONEXION);
      setAviso('');

      try {
        const result = await ejecutarOptimizacionCV({
          solicitud,
          signal: controller.signal,
          onProgress: ({ stage, status, message: progressMessage, aviso: nuevoAviso }) => {
            if (!active) return;
            if (nuevoAviso) {
              setAviso(nuevoAviso);
              return;
            }
            if (status === 'iniciando') avisarCambioDeUso();
            setEtapa(stage);
            if (progressMessage) setMensaje(progressMessage);
          },
        });
        if (!active) return;

        navigate('/progreso', {
          replace: true,
          state: { adaptacionId: result.adaptacionId, nombreArchivo },
        });
        try {
          sessionStorage.setItem('adaptacionActualId', result.adaptacionId);
        } catch {
          setStorageWarning('La propuesta está lista, pero no se conservará si recargas esta página.');
        }
      } catch (requestError) {
        if (!active || requestError?.name === 'AbortError') return;
        setError(requestError);
      } finally {
        if (active) {
          avisarCambioDeUso();
          setIsLoading(false);
        }
      }
    }, 0);

    return () => {
      active = false;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [isComplete, solicitud, nombreArchivo, navigate, retryCount]);

  const progreso = isComplete ? 100 : Math.round((etapa / ETAPAS.length) * 100);

  return (
    <div className="progreso-page">
      <AppTopbar />

      <main className="progreso-main">
        <section className="progreso-panel" aria-labelledby="progreso-title">
          <span className="progreso-eyebrow">{isComplete ? 'Lista para revisar' : 'Adaptación en curso'}</span>
          <h1 id="progreso-title">Preparando tu propuesta.</h1>
          <p className="progreso-intro" aria-live="polite">
            {nombreArchivo ? `Archivo: ${nombreArchivo}. ` : ''}{isComplete ? 'La propuesta está lista para revisar.' : mensaje}
          </p>
          {isLoading && !isComplete && mensaje === MENSAJE_CONEXION && <ServerWaitNotice />}
          <p className="progreso-aviso" role="status">{isLoading && !isComplete ? aviso : ''}</p>

          <div
            className="progreso-meter"
            role="progressbar"
            aria-label="Progreso de adaptación"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progreso}
          >
            <div className="progreso-meter-track">
              <div className="progreso-meter-fill" style={{ width: `${progreso}%` }} />
            </div>
            <span className="progreso-meter-value">{progreso}%</span>
          </div>

          <ol className="progreso-stages" aria-live="polite">
            {ETAPAS.map((titulo, index) => {
              const isDone = index < etapa || isComplete;
              const isCurrent = index === etapa && isLoading;
              const status = isDone ? 'completed' : isCurrent ? 'current' : 'pending';

              return (
                <li className={`progreso-stage progreso-stage--${status}`} key={titulo}>
                  <span className="progreso-stage-indicator" aria-hidden="true">
                    {isDone ? (
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                    ) : isCurrent ? (
                      <span className="progreso-spinner" />
                    ) : (
                      <span>{String(index + 1).padStart(2, '0')}</span>
                    )}
                  </span>
                  <span className="progreso-stage-title">{titulo}</span>
                  <span className="progreso-stage-status">
                    {isDone ? 'Completado' : isCurrent ? 'En curso' : 'Pendiente'}
                  </span>
                </li>
              );
            })}
          </ol>

          {error && (
            <div className="progreso-error" role="alert">
              <p>{error.message || 'No se pudo completar la adaptación del CV.'}</p>
              {error.status !== 422 && (
                <button type="button" onClick={() => setRetryCount((current) => current + 1)}>
                  Reintentar adaptación
                </button>
              )}
              <Link
                className="postulante-control"
                to={solicitud?.adaptacionBaseId ? '/aprobar' : '/subir-cv'}
                state={solicitud?.adaptacionBaseId ? { adaptacionId: solicitud.adaptacionBaseId } : null}
              >
                {solicitud?.adaptacionBaseId ? 'Volver a la revisión' : 'Volver a carga y opciones'}
              </Link>
            </div>
          )}

          {storageWarning && <p className="progreso-storage-warning" role="status">{storageWarning}</p>}

          {isComplete && (
            <div className="progreso-complete" role="status">
              <p>La API guardó la propuesta para este CV.</p>
              <button
                type="button"
                onClick={() => navigate('/aprobar', { state: { adaptacionId } })}
              >
                Revisar cambios <span aria-hidden="true">→</span>
              </button>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
