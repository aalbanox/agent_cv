import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import OpcionesAdaptacion from '../components/OpcionesAdaptacion';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { listarCVGuardados, listarOfertasGuardadas, OPCIONES } from '../services/opcionesAdaptacion';
import { prepararSolicitudAdaptacion, validarArchivoCV } from '../utils/solicitudAdaptacion';
import AppTopbar from '../components/AppTopbar';
import './SubirCV.css';
import './Postulante.css';

export default function SubirCV() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const documentos = useRecursoPostulante(listarCVGuardados);
  const ofertas = useRecursoPostulante(listarOfertasGuardadas);
  const [cvId, setCvId] = useState('');
  const [ofertaId, setOfertaId] = useState('');
  const [archivoCV, setArchivoCV] = useState(null);
  const [ofertaTexto, setOfertaTexto] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [error, setError] = useState('');

  const handleFile = (file) => {
    setError('');
    if (!file) return;

    try {
      validarArchivoCV(file);
      setArchivoCV(file);
    } catch (fallo) {
      setArchivoCV(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      setError(fallo.message);
    }
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    handleFile(event.dataTransfer.files[0]);
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    setError('');
    const formulario = new FormData(event.currentTarget);
    const opciones = Object.fromEntries(
      [...Object.keys(OPCIONES), 'carrera_id'].map((nombre) => [nombre, formulario.get(nombre)]),
    );
    const documento = documentos.datos?.find(({ cv_id }) => cv_id === cvId);
    const solicitud = {
      cvId: documento?.cv_id,
      archivoCV: cvId ? null : archivoCV,
      nombreArchivo: documento?.nombre_archivo || archivoCV?.name,
      ofertaId,
      ofertaTexto: ofertaId ? '' : ofertaTexto,
      opciones,
    };
    try {
      prepararSolicitudAdaptacion(solicitud);
      navigate('/progreso', { state: solicitud });
    } catch (fallo) {
      setError(fallo.message);
    }
  };

  return (
    <div className="subir-cv-page">
      <AppTopbar />

      <main className="upload-main">
        <div className="upload-intro">
          <span className="upload-eyebrow">Tu próxima oportunidad</span>
          <h1>Un CV hecho para avanzar.</h1>
          <p>
            Comparte tu currículum y la vacante que te interesa. Prepararemos una versión
            enfocada en lo que busca cada equipo.
          </p>
        </div>

        <form className="upload-form" onSubmit={handleSubmit}>
          <section className="upload-card" aria-labelledby="upload-cv-title">
            <div className="upload-card-heading">
              <span className="upload-step">01</span>
              <div>
                <h2 id="upload-cv-title">Tu currículum</h2>
                <p>Sube un archivo PDF o DOCX de hasta 5 MB.</p>
              </div>
            </div>

            <EstadoRecursoPostulante recurso={documentos} mensajeCarga="Cargando CV guardados…" />
            {documentos.datos?.length > 0 && (
              <div className="upload-option">
                <label htmlFor="cv-guardado">CV guardado</label>
                <select id="cv-guardado" value={cvId} onChange={(event) => { setCvId(event.target.value); setError(''); }}>
                  <option value="">Subir un archivo nuevo</option>
                  {documentos.datos.map((cv) => <option key={cv.cv_id} value={cv.cv_id}>{cv.nombre_archivo}</option>)}
                </select>
              </div>
            )}

            {!cvId && (archivoCV ? (
              <div className="upload-selected-file">
                <span className="upload-file-icon" aria-hidden="true">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                    <polyline points="14 2 14 8 20 8" />
                  </svg>
                </span>
                <span className="upload-file-name">{archivoCV.name}</span>
                <button
                  type="button"
                  className="upload-remove-file"
                  onClick={() => {
                    setArchivoCV(null);
                    if (fileInputRef.current) fileInputRef.current.value = '';
                  }}
                  aria-label={`Quitar ${archivoCV.name}`}
                >
                  Quitar
                </button>
              </div>
            ) : (
              <div
                className={`upload-dropzone${isDragging ? ' upload-dropzone--active' : ''}`}
                onDragEnter={(event) => {
                  event.preventDefault();
                  setIsDragging(true);
                }}
                onDragOver={(event) => event.preventDefault()}
                onDragLeave={(event) => {
                  if (!event.currentTarget.contains(event.relatedTarget)) setIsDragging(false);
                }}
                onDrop={handleDrop}
              >
                <span className="upload-drop-icon" aria-hidden="true">
                  <svg width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                    <polyline points="17 8 12 3 7 8" />
                    <line x1="12" y1="3" x2="12" y2="15" />
                  </svg>
                </span>
                <p className="upload-drop-title">Arrastra tu archivo aquí</p>
                <p className="upload-drop-hint">o</p>
                <input
                  ref={fileInputRef}
                  id="cv-file"
                  className="upload-file-input"
                  type="file"
                  accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                  onChange={(event) => handleFile(event.target.files[0])}
                />
                <label className="upload-browse-button" htmlFor="cv-file">
                  Selecciona un archivo
                </label>
              </div>
            ))}
          </section>

          <section className="upload-card" aria-labelledby="upload-job-title">
            <div className="upload-card-heading">
              <span className="upload-step">02</span>
              <div>
                <h2 id="upload-job-title">La oferta laboral</h2>
                <p>Pega el texto de la oferta o reutiliza una oferta guardada.</p>
              </div>
            </div>

            <EstadoRecursoPostulante recurso={ofertas} mensajeCarga="Cargando ofertas guardadas…" />
            {ofertas.datos?.length > 0 && (
              <div className="upload-option">
                <label htmlFor="oferta-guardada">Oferta guardada</label>
                <select id="oferta-guardada" value={ofertaId} onChange={(event) => { setOfertaId(event.target.value); setError(''); }}>
                  <option value="">Pegar una oferta nueva</option>
                  {ofertas.datos.map(({ id, nombre }) => <option key={id} value={id}>{nombre}</option>)}
                </select>
              </div>
            )}
            {!ofertaId && <div className="upload-field">
              <label htmlFor="job-description">Descripción del puesto</label>
              <textarea
                id="job-description"
                name="ofertaTexto"
                placeholder="Pega aquí las responsabilidades, requisitos y habilidades buscadas..."
                value={ofertaTexto}
                maxLength={100000}
                required
                onChange={(event) => setOfertaTexto(event.target.value)}
              />
            </div>}
          </section>

          <OpcionesAdaptacion />

          {error && <div className="upload-error" role="alert">{error}</div>}

          <div className="upload-submit-row">
            <p>Tu información se utiliza únicamente para preparar esta postulación.</p>
            <button type="submit" className="upload-submit">
              Optimizar mi CV <span aria-hidden="true">→</span>
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
