import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import AppTopbar from '../components/AppTopbar';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { compararVersiones, listarAdaptaciones, listarVersiones } from '../services/historialService';
import { claveRequisito, ESTADOS_REQUISITO } from '../utils/requisitos';
import fechaPostulante from '../utils/fechaPostulante';
import './Postulante.css';

const ESTADOS_ADAPTACION = {
  pendiente: 'Pendiente de revisión',
  lista: 'Lista',
  aprobada: 'Aprobada',
  completada: 'Completada',
};

const TIPOS_DIFERENCIA = { cambiado: 'Texto modificado', agregado: 'Texto añadido', quitado: 'Texto eliminado' };

function tituloAdaptacion(adaptacion) {
  return adaptacion.oferta.puesto?.trim() || adaptacion.cv.nombre_archivo;
}

function PanelVersiones({ adaptacion, seleccion, alternar }) {
  const recurso = useRecursoPostulante(listarVersiones, adaptacion.adaptacion_id);

  return (
    <section className="postulante-versiones" aria-label={`Versiones de ${tituloAdaptacion(adaptacion)}`}>
      <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando versiones…" />
      {recurso.datos?.length === 0 && <p>Esta adaptación todavía no tiene versiones guardadas.</p>}
      {recurso.datos?.length > 0 && (
        <ul className="postulante-lista">
          {recurso.datos.map((version) => {
            const elegida = seleccion.some(({ id }) => id === version.id);
            return (
              <li key={version.id} className="postulante-fila">
                <div>
                  <strong>Versión {version.numero}</strong>
                  <p><time dateTime={version.fecha}>{fechaPostulante(version.fecha)}</time></p>
                </div>
                <button
                  className="postulante-control"
                  type="button"
                  aria-pressed={elegida}
                  disabled={!elegida && seleccion.length === 2}
                  onClick={() => alternar({ ...version, nombre: tituloAdaptacion(adaptacion) })}
                >
                  Seleccionar versión {version.numero}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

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

export default function Historial() {
  const recurso = useRecursoPostulante(listarAdaptaciones);
  const [expandida, setExpandida] = useState('');
  const [seleccion, setSeleccion] = useState([]);
  const [comparacion, setComparacion] = useState(null);

  const alternar = (version) => {
    setComparacion(null);
    setSeleccion((actual) => {
      if (actual.some(({ id }) => id === version.id)) return actual.filter(({ id }) => id !== version.id);
      return actual.length < 2 ? [...actual, version] : actual;
    });
  };

  return (
    <>
      <AppTopbar />
      <main className="postulante-main">
        <header className="postulante-intro">
          <h1>Historial</h1>
          <p>Vuelve a tus adaptaciones o selecciona dos versiones para compararlas.</p>
        </header>
        <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando historial…" />
        {recurso.datos?.length === 0 && (
          <section className="postulante-card">
            <h2>Aún no tienes adaptaciones</h2>
            <Link className="postulante-control" to="/subir-cv">Adaptar un CV</Link>
          </section>
        )}
        {recurso.datos?.length > 0 && (
          <>
            <ul className="postulante-lista" aria-label="Adaptaciones guardadas">
              {recurso.datos.map((adaptacion) => {
                const abierta = expandida === adaptacion.adaptacion_id;
                const panelId = `versiones-${adaptacion.adaptacion_id}`;
                return (
                  <li className="postulante-card" key={adaptacion.adaptacion_id}>
                    <h2>{tituloAdaptacion(adaptacion)}</h2>
                    {adaptacion.oferta.empresa && <p>{adaptacion.oferta.empresa}</p>}
                    <p>{adaptacion.cv.nombre_archivo} · <time dateTime={adaptacion.fecha}>{fechaPostulante(adaptacion.fecha)}</time></p>
                    <p>{ESTADOS_ADAPTACION[adaptacion.estado] || adaptacion.estado} · Versiones guardadas: {adaptacion.total_versiones}</p>
                    <div className="postulante-acciones">
                      <Link className="postulante-control" to="/aprobar" state={{ adaptacionId: adaptacion.adaptacion_id }}>
                        Revisar adaptación
                      </Link>
                      <button
                        className="postulante-control"
                        type="button"
                        aria-expanded={abierta}
                        aria-controls={panelId}
                        onClick={() => setExpandida(abierta ? '' : adaptacion.adaptacion_id)}
                      >
                        {abierta ? 'Ocultar versiones' : 'Ver versiones'}
                      </button>
                    </div>
                    <div id={panelId} hidden={!abierta}>
                      {abierta && <PanelVersiones adaptacion={adaptacion} seleccion={seleccion} alternar={alternar} />}
                    </div>
                  </li>
                );
              })}
            </ul>
            <section className="postulante-card" aria-labelledby="titulo-seleccion">
              <h2 id="titulo-seleccion">Versiones para comparar</h2>
              <p role="status">{seleccion.length} de 2 seleccionadas.</p>
              {seleccion.length > 0 && (
                <ol className="postulante-lista">
                  {seleccion.map((version) => (
                    <li key={version.id} className="postulante-fila">
                      <span>{version.nombre} · Versión {version.numero}</span>
                      <button className="postulante-control" type="button" onClick={() => alternar(version)}>
                        Quitar versión {version.numero}
                      </button>
                    </li>
                  ))}
                </ol>
              )}
              <button className="postulante-control postulante-primario" type="button" disabled={seleccion.length !== 2} onClick={() => setComparacion(seleccion)}>
                Comparar versiones
              </button>
            </section>
          </>
        )}
        {comparacion && <PanelComparacion key={JSON.stringify(comparacion.map(({ id }) => id))} versiones={comparacion} />}
      </main>
    </>
  );
}
