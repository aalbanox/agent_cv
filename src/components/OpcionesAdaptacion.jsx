import EstadoRecursoPostulante from './EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { listarCarreras, OPCIONES } from '../services/opcionesAdaptacion';
import { Icon } from './Icon';

const CAMPOS = {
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

export default function OpcionesAdaptacion({ rigor, setRigor }) {
  const carreras = useRecursoPostulante(listarCarreras);
  return (
    <>
      <section className="upload-card" aria-labelledby="opciones-adaptacion">
        <div className="upload-card-heading">
          <span className="upload-step" aria-hidden="true">02</span>
          <div>
            <h2 id="opciones-adaptacion">Personalización</h2>
            <p>La longitud controla la extensión. El resto orienta la redacción.</p>
          </div>
        </div>
        <div className="upload-options-grid">
          {Object.keys(CAMPOS).map((nombre) => <CampoOpcion key={nombre} nombre={nombre} />)}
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
      </section>
      <section className="upload-card" aria-labelledby="titulo-rigor">
        <div className="upload-card-heading">
          <span className="upload-step" aria-hidden="true">03</span>
          <div>
            <h2 id="titulo-rigor">Rigor del verificador</h2>
            <p>Elige qué nivel de reformulación podrá llegar a tu revisión.</p>
          </div>
        </div>
        <fieldset className="upload-rigor">
          <legend>Rigor</legend>
          <div className="upload-source-grid">
            {OPCIONES.rigor.map(([valor, etiqueta]) => (
              <label key={valor}>
                <input type="radio" name="rigor" value={valor} checked={rigor === valor} onChange={() => setRigor(valor)} />
                <Icon name={valor === 'estricto' ? 'shield' : 'spark'} />
                <strong>{etiqueta}</strong>
                <small>{valor === 'estricto' ? 'Solo acepta el nivel 0' : 'Acepta niveles 0 y 1'}</small>
              </label>
            ))}
          </div>
        </fieldset>
      </section>
    </>
  );
}
