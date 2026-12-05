import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Icon } from '../components/Icon';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import OpcionesAdaptacion from '../components/OpcionesAdaptacion';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { listarCVGuardados, listarOfertasGuardadas, OPCIONES } from '../services/opcionesAdaptacion';
import { prepararSolicitudAdaptacion, validarArchivoCV } from '../utils/solicitudAdaptacion';
import AppTopbar from '../components/AppTopbar';
import './SubirCV.css';
import './Postulante.css';
import './AdaptacionDiseno.css';

export default function SubirCV() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const documentos = useRecursoPostulante(listarCVGuardados);
  const ofertas = useRecursoPostulante(listarOfertasGuardadas);
  const [cvId, setCvId] = useState('');
  const [rigor, setRigor] = useState('moderado');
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
        <header className="upload-intro">
          <span className="upload-eyebrow">Nueva adaptación</span>
          <h1>Configura tu CV objetivo</h1>
          <p>Selecciona las fuentes y ajusta cómo se prepara tu currículum para la oferta.</p>
        </header>

        <div className="upload-privacy">
          <span><Icon name="shield" /></span>
          <div>
            <strong>Privacidad por diseño</strong>
            <p>Antes del análisis se ocultan el nombre de tu cuenta y los datos de contacto reconocidos. La detección no es completa.</p>
          </div>
        </div>

        <form className="upload-form" onSubmit={handleSubmit}>
          <div className="upload-form-content">
            <section className="upload-card" aria-labelledby="upload-sources-title">
              <div className="upload-card-heading">
                <span className="upload-step" aria-hidden="true">01</span>
                <div>
                  <h2 id="upload-sources-title">Fuentes</h2>
                  <p>Tu CV original permanece intacto.</p>
                </div>
              </div>
              <div className="upload-source-grid">
                <div>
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
                </div>
                <div>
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
                </div>
              </div>
              <div className="upload-source-note"><Icon name="lock" /><p>La adaptación se guarda por separado.</p></div>
            </section>

            <OpcionesAdaptacion rigor={rigor} setRigor={setRigor} />
          </div>

          <aside className="upload-summary upload-card" aria-labelledby="upload-summary-title">
            <h2 id="upload-summary-title">Resumen de ejecución</h2>
            <dl>
              <div><dt>CV</dt><dd>{cvId ? 'Guardado' : archivoCV ? archivoCV.name : 'Por seleccionar'}</dd></div>
              <div><dt>Oferta laboral</dt><dd>{ofertaId ? 'Guardada' : ofertaTexto.trim() ? 'Pegada' : 'Por seleccionar'}</dd></div>
              <div><dt>Rigor</dt><dd>{rigor === 'estricto' ? 'Estricto · N0' : 'Moderado · N0–N1'}</dd></div>
            </dl>
            {error && <div className="upload-error" role="alert">{error}</div>}
            <button type="submit" className="upload-submit">
              Iniciar adaptación <Icon name="spark" size={16} />
            </button>
          </aside>
        </form>
      </main>
    </div>
  );
}
