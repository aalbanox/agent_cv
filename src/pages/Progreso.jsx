import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { cerrarSesion } from '../services/authService';
import { ejecutarOptimizacionCV } from '../services/cvService';
import { safeGetStoredUser } from '../utils/storage';
import ServerWaitNotice from '../components/ServerWaitNotice';
import './Progreso.css';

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
  const usuario = safeGetStoredUser();
  const [solicitud] = useState(() => {
    const state = location.state;
    return state?.archivoCV && typeof state?.ofertaTexto === 'string'
      ? state
      : null;
  });
  const adaptacionId = location.state?.adaptacionId || '';
  const isComplete = Boolean(adaptacionId);
  const nombreArchivo = location.state?.nombreArchivo || solicitud?.archivoCV.name;
  const [etapa, setEtapa] = useState(0);
  const [mensaje, setMensaje] = useState(MENSAJE_CONEXION);
  const [isLoading, setIsLoading] = useState(!isComplete);
  const [storageWarning, setStorageWarning] = useState('');
  const [error, setError] = useState('');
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
      setError('');
      setEtapa(0);
      setMensaje(MENSAJE_CONEXION);

      try {
        const result = await ejecutarOptimizacionCV({
          archivoCV: solicitud.archivoCV,
          ofertaTexto: solicitud.ofertaTexto,
          signal: controller.signal,
          onProgress: ({ stage, message: progressMessage }) => {
            if (!active) return;
            setEtapa(stage);
            if (progressMessage) setMensaje(progressMessage);
          },
        });
        if (!active) return;

        navigate('/progreso', {
          replace: true,
          state: { adaptacionId: result.adaptacionId, nombreArchivo: solicitud.archivoCV.name },
        });
        try {
          sessionStorage.setItem('adaptacionActualId', result.adaptacionId);
        } catch {
          setStorageWarning('La propuesta está lista, pero no se conservará si recargas esta página.');
        }
      } catch (requestError) {
        if (!active || requestError?.name === 'AbortError') return;
        setError(requestError?.message || 'No se pudo completar la adaptación del CV.');
      } finally {
        if (active) setIsLoading(false);
      }
    }, 0);

    return () => {
      active = false;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [isComplete, solicitud, navigate, retryCount]);

  const handleLogout = () => {
    cerrarSesion();
    navigate('/login', { replace: true });
  };

  const progreso = isComplete ? 100 : Math.round((etapa / ETAPAS.length) * 100);

  return (
    <div className="progreso-page">
      <header className="progreso-topbar">
        <Link to="/" className="progreso-brand" aria-label="AgenteCV, inicio">
          <span className="progreso-brand-mark" aria-hidden="true">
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
          <span className="progreso-brand-name">AgenteCV</span>
        </Link>

        <div className="progreso-account">
          <span className="progreso-account-email">{usuario.email || 'Mi cuenta'}</span>
          <button type="button" className="progreso-logout" onClick={handleLogout}>
            Cerrar sesión
          </button>
        </div>
      </header>

      <main className="progreso-main">
        <section className="progreso-panel" aria-labelledby="progreso-title">
          <span className="progreso-eyebrow">{isComplete ? 'Lista para revisar' : 'Adaptación en curso'}</span>
          <h1 id="progreso-title">Preparando tu propuesta.</h1>
          <p className="progreso-intro" aria-live="polite">
            {nombreArchivo ? `Archivo: ${nombreArchivo}. ${isComplete ? 'La propuesta está lista para revisar.' : mensaje}` : 'No hay una solicitud activa.'}
          </p>
          {isLoading && !isComplete && mensaje === MENSAJE_CONEXION && <ServerWaitNotice />}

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
              <p>{error}</p>
              <button
                type="button"
                onClick={() => setRetryCount((current) => current + 1)}
              >
                Reintentar adaptación
              </button>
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
