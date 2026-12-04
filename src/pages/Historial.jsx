import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon';
import AppTopbar from '../components/AppTopbar';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { compararVersiones, consultarVersion, descargarVersion, listarHistorialVersiones } from '../services/historialService';
import { claveRequisito, ESTADOS_REQUISITO } from '../utils/requisitos';
import { guardarDescarga } from '../utils/guardarDescarga';
import fechaPostulante from '../utils/fechaPostulante';
import './Postulante.css';
import './Historial.css';

const IDIOMAS = { es: 'Español', en: 'Inglés' };
const LONGITUDES = { original: 'Longitud original', corta: 'Corta', detallada: 'Detallada' };

const TIPOS_DIFERENCIA = { cambiado: 'Texto modificado', agregado: 'Texto añadido', quitado: 'Texto eliminado' };

function PanelComparacion({ versiones }) {
  const recurso = useRecursoPostulante(compararVersiones, versiones);
  const comparacion = recurso.datos;
  const titulo = useRef(null);

  useEffect(() => {
    titulo.current?.focus();
  }, []);

  return (
    <section className="postulante-card" aria-labelledby="titulo-comparacion">
      <h2 id="titulo-comparacion" ref={titulo} tabIndex={-1}>Comparación</h2>
      <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Comparando versiones…" />
      {comparacion && (
        <>
          <div className="postulante-columnas">
            {versiones.map((version, indice) => (
              <div key={version.id}>
                <strong>{indice === 0 ? 'Primera versión' : 'Segunda versión'}</strong>
                <p>{version.nombre} · Versión {version.numero}</p>
                <details>
                  <summary>Leer texto de la versión {version.numero}</summary>
                  <p className="postulante-lineas">{(indice === 0 ? comparacion.a : comparacion.b).contenido}</p>
                </details>
              </div>
            ))}
          </div>
          <h3>Diferencias de texto</h3>
          {comparacion.diferencias.length === 0 && <p>Las dos versiones tienen el mismo texto.</p>}
          {comparacion.diferencias.length > 0 && (
            <ol className="postulante-lista">
              {comparacion.diferencias.map((bloque, indice) => (
                <li key={indice} className="postulante-bloque">
                  <h4>{TIPOS_DIFERENCIA[bloque.tipo] || 'Diferencia de texto'}</h4>
                  <div className="postulante-columnas">
                    <div><strong>Primera versión</strong><p className="postulante-lineas">{bloque.antes.join('\n') || 'Sin texto'}</p></div>
                    <div><strong>Segunda versión</strong><p className="postulante-lineas">{bloque.despues.join('\n') || 'Sin texto'}</p></div>
                  </div>
                </li>
              ))}
            </ol>
          )}
          <h3>Requisitos</h3>
          {!comparacion.misma_oferta && <p>Los requisitos se comparan entre versiones de la misma oferta.</p>}
          {comparacion.misma_oferta && comparacion.requisitos.length === 0 && <p>No hay requisitos registrados para comparar.</p>}
          {comparacion.misma_oferta && comparacion.requisitos.length > 0 && (
            <ul className="postulante-lista">
              {comparacion.requisitos.map((requisito) => (
                <li key={claveRequisito(requisito)} className="postulante-bloque">
                  <h4>{requisito.termino}</h4>
                  <div className="postulante-columnas">
                    <p>Primera versión: {ESTADOS_REQUISITO[requisito.estado_a] || 'Sin registro'}</p>
                    <p>Segunda versión: {ESTADOS_REQUISITO[requisito.estado_b] || 'Sin registro'}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

function tituloAdaptacion(adaptacion) {
  const puesto = adaptacion.oferta.puesto?.trim() || adaptacion.cv.nombre_archivo;
  return [puesto, adaptacion.oferta.empresa?.trim()].filter(Boolean).join(' · ');
}

function construirFilas(adaptaciones = []) {
  return adaptaciones.flatMap((adaptacion) => {
    const base = {
      adaptacionId: adaptacion.adaptacion_id,
      nombre: tituloAdaptacion(adaptacion),
      archivo: adaptacion.cv.nombre_archivo,
    };
    if (!adaptacion.versiones?.length) {
      return [{ ...base, fecha: adaptacion.fecha, numero: null }];
    }
    return adaptacion.versiones.map((version, indice) => ({ ...base, ...version, actual: indice === 0 }));
  }).sort((primera, segunda) => segunda.fecha.localeCompare(primera.fecha) || segunda.numero - primera.numero);
}

function VistaPrevia({ version, cerrar, descargar, descargando, errorDescarga }) {
  const dialogo = useRef(null);
  const recurso = useRecursoPostulante(consultarVersion, version);
  useEffect(() => {
    const elemento = dialogo.current;
    elemento.showModal();
    return () => elemento.close();
  }, []);

  return (
    <dialog className="postulante-dialogo historial-dialogo" ref={dialogo} aria-labelledby="titulo-version"
      onCancel={(event) => { event.preventDefault(); cerrar(); }}>
      <header className="historial-dialogo-cabecera">
        <div>
          <h2 id="titulo-version">Versión {version.numero}</h2>
          <p>{version.nombre}</p>
        </div>
        <button className="historial-icono-accion" type="button" onClick={cerrar} aria-label="Cerrar vista de versión">
          <Icon name="close" />
        </button>
      </header>
      <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando la versión…" />
      {recurso.datos && <p className="historial-contenido">{recurso.datos.contenido}</p>}
      {errorDescarga && <p className="postulante-error" role="alert">{errorDescarga}</p>}
      <div className="postulante-acciones">
        {recurso.datos && (
          <>
            <button className="postulante-control" type="button" disabled={descargando}
              onClick={() => descargar(version, 'pdf')}>Descargar PDF</button>
            <button className="postulante-control" type="button" disabled={descargando}
              onClick={() => descargar(version, 'docx')}>Descargar DOCX</button>
          </>
        )}
        <Link className="postulante-control" to="/aprobar" state={{ adaptacionId: version.adaptacionId }}>
          Revisar adaptación
        </Link>
      </div>
    </dialog>
  );
}

export default function Historial() {
  const recurso = useRecursoPostulante(listarHistorialVersiones);
  const [modoComparar, setModoComparar] = useState(false);
  const [seleccion, setSeleccion] = useState([]);
  const [comparacion, setComparacion] = useState(null);
  const [vista, setVista] = useState(null);
  const [descargando, setDescargando] = useState('');
  const [errorDescarga, setErrorDescarga] = useState('');
  const filas = construirFilas(recurso.datos ?? []);
  const versiones = filas.filter((fila) => fila.id);

  const alternarComparacion = () => {
    setModoComparar(!modoComparar);
    setSeleccion([]);
    setComparacion(null);
  };

  const alternarVersion = (version) => {
    setComparacion(null);
    setSeleccion((actual) => {
      if (actual.some(({ id }) => id === version.id)) return actual.filter(({ id }) => id !== version.id);
      return actual.length < 2 ? [...actual, version] : actual;
    });
  };

  const descargar = async (version, formato) => {
    setErrorDescarga('');
    setDescargando(version.id);
    try {
      guardarDescarga(await descargarVersion(version, formato), `cv-version-${version.numero}.${formato}`);
    } catch (fallo) {
      setErrorDescarga(fallo.message);
    } finally {
      setDescargando('');
    }
  };

  return (
    <>
      <AppTopbar />
      <main className="postulante-main historial-main">
        <header className="historial-cabecera">
          <div>
            <span>Trazabilidad</span>
            <h1>Historial de versiones</h1>
            <p>Consulta las versiones guardadas y las decisiones de cada adaptación.</p>
          </div>
          {!recurso.cargando && !recurso.error && versiones.length > 0 && (
            <button className="postulante-control historial-comparar" type="button"
              aria-expanded={modoComparar} aria-controls="historial-seleccion" onClick={alternarComparacion}>
              <Icon name="history" />{modoComparar ? 'Cerrar comparación' : 'Comparar versiones'}
            </button>
          )}
        </header>

        <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando historial…" />
        <div id="historial-seleccion" hidden={!modoComparar}>
          {modoComparar && (
            <section className="postulante-card historial-seleccion" aria-label="Seleccionar dos versiones">
              <p role="status">
                {versiones.length < 2 ? 'Necesitas dos versiones guardadas para comparar.' : `Selecciona dos versiones. ${seleccion.length} de 2 seleccionadas.`}
              </p>
              <button className="postulante-control postulante-primario" type="button" disabled={seleccion.length !== 2}
                onClick={() => setComparacion(seleccion)}>
                Mostrar diferencias
              </button>
            </section>
          )}
        </div>
        {comparacion && <PanelComparacion key={JSON.stringify(comparacion.map(({ id }) => id))} versiones={comparacion} />}
        {!vista && errorDescarga && <p className="postulante-error" role="alert">{errorDescarga}</p>}
        {recurso.datos?.length === 0 && (
          <section className="postulante-card">
            <h2>Aún no tienes adaptaciones</h2>
            <Link className="postulante-control" to="/subir-cv">Adaptar un CV</Link>
          </section>
        )}
        {filas.length > 0 && (
          <ul className="postulante-card historial-lista" aria-label="Versiones y adaptaciones guardadas">
            {filas.map((fila) => {
              const incluida = seleccion.some(({ id }) => id === fila.id);
              const etiqueta = `${fila.nombre}, versión ${fila.numero}`;
              return (
                <li className={`historial-fila${incluida ? ' historial-fila--seleccionada' : ''}`} key={fila.id || fila.adaptacionId}>
                  {modoComparar && fila.id && (
                    <label className="historial-check">
                      <input type="checkbox" aria-label={`Comparar ${etiqueta}`} checked={incluida}
                        disabled={!incluida && seleccion.length === 2} onChange={() => alternarVersion(fila)} />
                    </label>
                  )}
                  <span className="historial-version" aria-hidden="true">{fila.numero ? `v${fila.numero}` : '–'}</span>
                  <div className="historial-detalle">
                    <strong>{fila.nombre}</strong>
                    <small>
                      <time dateTime={fila.fecha}>{fechaPostulante(fila.fecha)}</time>
                      {' · '}{fila.id ? `${IDIOMAS[fila.idioma] || fila.idioma} · ${LONGITUDES[fila.longitud] || fila.longitud}` : fila.archivo}
                    </small>
                  </div>
                  <div className="historial-acciones">
                    {fila.id ? (
                      <>
                        <span className={`historial-estado${fila.actual ? ' historial-estado--actual' : ''}`}>{fila.actual ? 'Actual' : 'Anterior'}</span>
                        <button className="historial-icono-accion" type="button" aria-label={`Ver ${etiqueta}`} title="Ver versión"
                          onClick={() => { setErrorDescarga(''); setVista(fila); }}><Icon name="eye" /></button>
                        <button className="historial-icono-accion" type="button" aria-label={`Descargar PDF de ${etiqueta}`} title="Descargar PDF"
                          disabled={Boolean(descargando)} onClick={() => descargar(fila, 'pdf')}><Icon name="download" /></button>
                      </>
                    ) : (
                      <>
                        <span className="historial-estado">{recurso.datos.some(({ versiones: datos }) => !Array.isArray(datos)) ? 'Adaptación' : 'Sin versión'}</span>
                        <Link className="postulante-control" to="/aprobar" state={{ adaptacionId: fila.adaptacionId }}>Revisar adaptación</Link>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {vista && <VistaPrevia version={vista} cerrar={() => setVista(null)}
          descargar={descargar} descargando={Boolean(descargando)} errorDescarga={errorDescarga} />}
      </main>
    </>
  );
}