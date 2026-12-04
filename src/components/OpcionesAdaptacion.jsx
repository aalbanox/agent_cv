import EstadoRecursoPostulante from './EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { listarCarreras, OPCIONES } from '../services/opcionesAdaptacion';

const CAMPOS = {
  rigor: 'Rigor',
  longitud: 'Longitud',
  idioma: 'Idioma',
  tono: 'Tono',
  enfasis: 'Énfasis',
  nivel_puesto: 'Nivel del puesto',
};

function CampoOpcion({ nombre }) {
  return (
    <div className="upload-option">
      <label htmlFor={`opcion-${nombre}`}>{CAMPOS[nombre]}</label>
      <select id={`opcion-${nombre}`} name={nombre} defaultValue={OPCIONES[nombre][0][0]}>
        {OPCIONES[nombre].map(([valor, etiqueta]) => <option key={valor} value={valor}>{etiqueta}</option>)}
      </select>
    </div>
  );
}

export default function OpcionesAdaptacion() {
  const carreras = useRecursoPostulante(listarCarreras);
  return (
    <section className="upload-card" aria-labelledby="opciones-adaptacion">
      <h2 id="opciones-adaptacion" className="upload-fields-title">Opciones de adaptación</h2>
      <fieldset className="upload-options">
        <legend>Reglas de la adaptación</legend>
        <p>El rigor limita los cambios permitidos y la longitud controla la extensión.</p>
        <div className="upload-options-grid">
          <CampoOpcion nombre="rigor" />
          <CampoOpcion nombre="longitud" />
        </div>
      </fieldset>
      <fieldset className="upload-options">
        <legend>Preferencias de redacción</legend>
        <p>Estas opciones orientan la propuesta.</p>
        <div className="upload-options-grid">
          {['idioma', 'tono', 'enfasis', 'nivel_puesto'].map((nombre) => <CampoOpcion key={nombre} nombre={nombre} />)}
          {carreras.datos?.length > 0 && (
            <div className="upload-option">
              <label htmlFor="opcion-carrera">Carrera</label>
              <select id="opcion-carrera" name="carrera_id" defaultValue="">
                <option value="">Sin especificar</option>
                {carreras.datos.map(({ id, nombre }) => <option key={id} value={id}>{nombre}</option>)}
              </select>
            </div>
          )}
        </div>
        <EstadoRecursoPostulante recurso={carreras} mensajeCarga="Cargando carreras…" />
        {!carreras.cargando && !carreras.error && !carreras.datos?.length && (
          <p>{carreras.datos === null ? 'El catálogo de carreras no está disponible en esta instalación.' : 'Aún no hay carreras en el catálogo.'}</p>
        )}
      </fieldset>
    </section>
  );
}
