import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  consultarAdaptacion,
  decidirCambio,
  exportarAdaptacion,
  ubicarCambio,
} from '../services/cvService';
import { listarPlantillas } from '../services/catalogoService';
import { guardarDescarga } from '../utils/guardarDescarga';
import AppTopbar from '../components/AppTopbar';
import DetalleRequisitos from '../components/DetalleRequisitos';
import PreguntasAdaptacion from '../components/PreguntasAdaptacion';
import RequisitosActualizados from '../components/RequisitosActualizados';
import { FUENTE_DECLARADA } from '../utils/requisitos';
import './Aprobar.css';
import './Postulante.css';

const isFinalState = (estado) => ['aprobado', 'rechazado', 'bloqueado'].includes(estado);
const canApprove = (cambio, rigor) =>
  cambio.estado !== 'bloqueado' &&
  typeof cambio.nivelFidelidad === 'number' &&
  cambio.nivelFidelidad <= (rigor === 'estricto' ? 0 : 1) &&
  Boolean(cambio.fuente.trim());

const getStateLabel = (cambio, rigor) => {
  if (cambio.estado === 'aprobado') return 'Cambio aceptado';
  if (cambio.estado === 'rechazado') return 'Cambio descartado';
  if (cambio.estado === 'bloqueado' || !canApprove(cambio, rigor)) return 'No se puede aprobar';
  return 'Pendiente de revisión';
};

const cleanFilename = (name, formato) =>
  name.replace(/[<>:"/\\|?*]+/g, '-').trim() || `cv-optimizado.${formato}`;

export default function Aprobar() {
  const navigate = useNavigate();
  const location = useLocation();
  const [adaptacionId] = useState(() => {
    if (typeof location.state?.adaptacionId === 'string') return location.state.adaptacionId;
    try {
      return sessionStorage.getItem('adaptacionActualId') || '';
    } catch {
      return '';
    }
  });
  const [adaptacion, setAdaptacion] = useState(null);
  const [cambios, setCambios] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [pendingChangeIds, setPendingChangeIds] = useState([]);
  const [isAcceptingAll, setIsAcceptingAll] = useState(false);
  const [actionError, setActionError] = useState('');
  const [revisionRequisitos, setRevisionRequisitos] = useState(0);
  const [formato, setFormato] = useState('pdf');
  const [isExporting, setIsExporting] = useState(false);
  const [plantillas, setPlantillas] = useState([]);
  const [plantillaId, setPlantillaId] = useState('base:clasica');
  const [errorExportacion, setErrorExportacion] = useState('');
  const [exportacionExitosa, setExportacionExitosa] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    // Sin catálogo disponible se exporta con la plantilla clásica.
    listarPlantillas(undefined, controller.signal).then(setPlantillas).catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!adaptacionId) {
      navigate('/subir-cv', { replace: true });
      return undefined;
    }

    const controller = new AbortController();

    consultarAdaptacion(adaptacionId, controller.signal)
      .then((result) => {
        setAdaptacion(result);
        setCambios(result.cambios);
      })
      .catch((error) => {
        if (error?.name !== 'AbortError') {
          setLoadError(error?.message || 'No se pudo cargar la propuesta.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, [adaptacionId, navigate, loadAttempt]);

  const retryLoad = () => {
    setIsLoading(true);
    setLoadError('');
    setLoadAttempt((attempt) => attempt + 1);
  };

  const persistirDecision = async (cambioId, estado) => {
    setPendingChangeIds((current) => [...new Set([...current, cambioId])]);
    try {
      const updated = await decidirCambio(adaptacionId, cambioId, estado);
      setCambios((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setRevisionRequisitos((numero) => numero + 1);
      setExportacionExitosa(false);
      setErrorExportacion('');
    } finally {
      setPendingChangeIds((current) => current.filter((id) => id !== cambioId));
    }
  };

  const handleDecision = async (cambioId, estado) => {
    setActionError('');
    try {
      await persistirDecision(cambioId, estado);
    } catch (error) {
      setActionError(error?.message || 'No se pudo guardar la decisión.');
    }
  };

  const mover = async (cambioId, ubicacion) => {
    setActionError('');
    setPendingChangeIds((current) => [...new Set([...current, cambioId])]);
    try {
      const nueva = await ubicarCambio(adaptacionId, cambioId, ubicacion);
      setAdaptacion(nueva);
      setCambios(nueva.cambios);
      setExportacionExitosa(false);
    } catch (error) {
      setActionError(error?.message || 'No se pudo guardar la ubicación.');
    } finally {
      setPendingChangeIds((current) => current.filter((id) => id !== cambioId));
    }
  };

  const aceptarTodas = async () => {
    setActionError('');
    setIsAcceptingAll(true);
    const porAprobar = cambios.filter(
      (cambio) => cambio.estado === 'propuesto' && canApprove(cambio, adaptacion?.rigor),
    );

    try {
      for (const cambio of porAprobar) {
        await persistirDecision(cambio.id, 'aprobado');
      }
    } catch (error) {
      setActionError(error?.message || 'No se pudieron guardar todas las decisiones.');
    } finally {
      setIsAcceptingAll(false);
    }
  };

  const handleNewCV = () => {
    try {
      sessionStorage.removeItem('adaptacionActualId');
    } catch {
      setActionError('No se pudo limpiar el identificador de la propuesta anterior.');
    }
    navigate('/subir-cv');
  };

  const handleExport = async () => {
    setErrorExportacion('');
    setExportacionExitosa(false);
    setIsExporting(true);

    try {
      const { blob, nombreArchivo } = await exportarAdaptacion(adaptacionId, formato, plantillaId);
      guardarDescarga(blob, cleanFilename(nombreArchivo, formato));
      setExportacionExitosa(true);
    } catch (error) {
      setErrorExportacion(error?.message || 'No se pudo exportar la propuesta.');
    } finally {
      setIsExporting(false);
    }
  };

  const aprobados = cambios.filter((cambio) => cambio.estado === 'aprobado').length;
  const porDecidir = cambios.some((cambio) => !isFinalState(cambio.estado));
  const puedeExportar = !porDecidir && pendingChangeIds.length === 0 && !isAcceptingAll;
  const pendientesAprobables = cambios.some(
    (cambio) => cambio.estado === 'propuesto' && canApprove(cambio, adaptacion?.rigor),
  );

  return (
    <div className="aprobar-page">
      <AppTopbar />

      <main className="aprobar-main">
        <section className="aprobar-intro" aria-labelledby="aprobar-title">
          <span className="aprobar-eyebrow">Revisión de la propuesta</span>
          <div className="aprobar-heading-row">
            <div>
              <h1 id="aprobar-title">
                {adaptacion?.puesto || 'Cambios propuestos para tu CV'}
              </h1>
              <p className="aprobar-file-name">
                {adaptacion
                  ? <>Propuesta basada en <strong>{adaptacion.nombreArchivo}</strong></>
                  : 'Carga una propuesta para revisar sus cambios.'}
              </p>
            </div>
          </div>

          {!isLoading && !loadError && adaptacion && (
            <div className="aprobar-overview">
              <p aria-live="polite">
                <strong>{aprobados} de {cambios.length}</strong> cambios aprobados
              </p>
              <button
                type="button"
                className="aprobar-accept-all"
                onClick={aceptarTodas}
                disabled={!pendientesAprobables || isAcceptingAll || pendingChangeIds.length > 0}
              >
                {isAcceptingAll ? 'Guardando...' : 'Aceptar propuestas pendientes'}
              </button>
            </div>
          )}
        </section>

        {isLoading && (
          <p className="aprobar-feedback" role="status">Cargando la propuesta guardada...</p>
        )}

        {loadError && (
          <div className="aprobar-feedback aprobar-feedback--error" role="alert">
            <p>{loadError}</p>
            <button type="button" onClick={retryLoad}>
              Reintentar carga
            </button>
          </div>
        )}

        {!isLoading && !loadError && actionError && (
          <p className="aprobar-feedback aprobar-feedback--error" role="alert">{actionError}</p>
        )}

        {!isLoading && !loadError && adaptacion && cambios.length === 0 && (
          <p className="aprobar-empty" role="status">
            La adaptación no generó cambios para revisar.
          </p>
        )}

        {!isLoading && !loadError && (
          <section className="aprobar-suggestions" aria-label="Cambios propuestos">
            {cambios.map((cambio) => {
              const isPending = pendingChangeIds.includes(cambio.id) || isAcceptingAll;
              const blocked = !canApprove(cambio, adaptacion?.rigor);
              const accepted = cambio.estado === 'aprobado';
              const rejected = cambio.estado === 'rechazado';

              return (
                <article
                  className={`aprobar-card aprobar-card--${cambio.estado}`}
                  key={cambio.id}
                >
                  <header className="aprobar-card-header">
                    <span className="aprobar-section-label">
                      {cambio.fuente === FUENTE_DECLARADA ? 'Línea nueva con tu respuesta' : cambio.seccion}
                    </span>
                    <span className={`aprobar-state aprobar-state--${cambio.estado}`}>
                      {getStateLabel(cambio, adaptacion?.rigor)}
                    </span>
                  </header>

                  <div className="aprobar-comparison">
                    <div className="aprobar-version">
                      <span className="aprobar-version-label">
                        {cambio.fuente === FUENTE_DECLARADA ? 'Tu respuesta' : 'Texto original'}
                      </span>
                      <p className="aprobar-original">{cambio.original}</p>
                    </div>
                    <div className="aprobar-version aprobar-version--optimized">
                      <span className="aprobar-version-label">Versión propuesta</span>
                      <p className="aprobar-optimized">{cambio.optimizado}</p>
                    </div>
                  </div>

                  {cambio.motivo && (
                    <p className="aprobar-reason">
                      <strong>Motivo:</strong> {cambio.motivo}
                    </p>
                  )}
                  {cambio.estado === 'bloqueado' && cambio.razonVerificacion && (
                    <p className="aprobar-reason">{cambio.razonVerificacion}</p>
                  )}

                  {cambio.fuente === FUENTE_DECLARADA && cambio.estado !== 'bloqueado' && (
                    <label className="aprobar-ubicacion">
                      Se añadirá en
                      <select value={cambio.seccion} disabled={isPending}
                        onChange={(event) => mover(cambio.id, event.target.value)}>
                        {adaptacion?.ubicaciones.map((lugar) => <option key={lugar} value={lugar}>{lugar}</option>)}
                      </select>
                    </label>
                  )}

                  <div className="aprobar-card-actions">
                    <button
                      type="button"
                      className={`aprobar-accept${accepted ? ' is-selected' : ''}`}
                      onClick={() => handleDecision(cambio.id, 'aprobado')}
                      aria-pressed={accepted}
                      disabled={blocked || isPending}
                    >
                      {isPending && !isAcceptingAll ? 'Guardando...' : 'Aprobar cambio'}
                    </button>
                    <button
                      type="button"
                      className={`aprobar-discard${rejected ? ' is-selected' : ''}`}
                      onClick={() => handleDecision(cambio.id, 'rechazado')}
                      aria-pressed={rejected}
                      disabled={isPending || cambio.estado === 'bloqueado'}
                    >
                      Rechazar
                    </button>
                  </div>
                </article>
              );
            })}
          </section>
        )}

        {!isLoading && !loadError && adaptacion && (
          <>
            <div className="postulante-revision">
              {!porDecidir && revisionRequisitos > 0 && pendingChangeIds.length === 0 && !isAcceptingAll
                ? <RequisitosActualizados key={revisionRequisitos} adaptacion={adaptacion} />
                : <DetalleRequisitos explicacion={adaptacion.explicacion} pendiente={porDecidir} />}
              <PreguntasAdaptacion
                adaptacion={adaptacion}
                bloqueado={pendingChangeIds.length > 0 || isAcceptingAll || isExporting}
                onAdaptado={(nueva) => {
                  setAdaptacion(nueva);
                  setCambios(nueva.cambios);
                  setRevisionRequisitos(0);
                  setExportacionExitosa(false);
                }}
              />
            </div>
            <div className="aprobar-export-options">
              <label htmlFor="aprobar-format">Formato de descarga</label>
              <select
                id="aprobar-format"
                value={formato}
                onChange={(event) => setFormato(event.target.value)}
                disabled={isExporting}
              >
                <option value="pdf">PDF</option>
                <option value="docx">Word (DOCX)</option>
              </select>
              <label htmlFor="aprobar-plantilla">Plantilla</label>
              <select id="aprobar-plantilla" value={plantillaId} disabled={isExporting}
                onChange={(event) => setPlantillaId(event.target.value)}>
                <option value="base:clasica">Clásica (formato universitario)</option>
                <option value="base:moderna">Moderna (con color)</option>
                <option value="base:compacta">Compacta (menos páginas)</option>
                {plantillas.map((p) => <option key={p.id} value={p.id}>{p.nombre} ({p.carrera})</option>)}
              </select>
            </div>

            <p className="aprobar-export-hint" id="aprobar-export-hint">
              {porDecidir
                ? 'Decide cada cambio antes de exportar.'
                : aprobados === 0
                  ? 'El archivo conservará el contenido original del CV.'
                  : 'La descarga incluirá los cambios aprobados.'}
            </p>

            <p className="aprobar-next">
              <Link to="/preparacion" state={{ adaptacionId }}>
                Preparar carta y entrevista
              </Link>
              <Link to={`/adaptaciones/${encodeURIComponent(adaptacionId)}/revision`}>
                Revisar formato del CV
              </Link>
            </p>

            <footer className="aprobar-actions">
              <button type="button" className="aprobar-new-cv" onClick={handleNewCV}>
                Subir otro CV
              </button>
              <button
                type="button"
                className="aprobar-download"
                onClick={handleExport}
                disabled={!puedeExportar || isExporting}
                aria-describedby="aprobar-export-hint"
              >
                {isExporting ? 'Generando archivo...' : `Descargar CV en ${formato.toUpperCase()}`}
              </button>
            </footer>
          </>
        )}

        {exportacionExitosa && (
          <p className="aprobar-download-success" role="status">
            La descarga del CV se inició correctamente.
          </p>
        )}
        {errorExportacion && (
          <p className="aprobar-download-error" role="alert">{errorExportacion}</p>
        )}
      </main>
    </div>
  );
}
