import { emparejarRequisitos, ESTADOS_REQUISITO } from '../utils/requisitos';

function EstadoRequisito({ titulo, requisito, sinResultado }) {
  return (
    <div>
      <strong>{titulo}</strong>
      <p>{requisito ? ESTADOS_REQUISITO[requisito.estado] || 'Indeterminado' : sinResultado}</p>
      {requisito?.evidencia && <p>Evidencia: {requisito.evidencia}</p>}
      {requisito?.terminos_hallados?.length > 0 && <p>Tu CV menciona: {requisito.terminos_hallados.join(', ')}</p>}
      {requisito?.terminos_sin_mencion?.length > 0 && <p>Sin mención: {requisito.terminos_sin_mencion.join(', ')}</p>}
      {requisito?.explicacion && <p>{requisito.explicacion}</p>}
    </div>
  );
}

export default function DetalleRequisitos({ explicacion, pendiente, actualizando, error, reintentar }) {
  const final = pendiente ? null : explicacion?.final;
  const pares = emparejarRequisitos(explicacion?.inicial?.requisitos, final?.requisitos);
  return (
    <section className="postulante-card postulante-requisitos" aria-labelledby="titulo-requisitos">
      <h2 id="titulo-requisitos">Requisitos de la oferta</h2>
      {pares.length === 0 && <p>No hay requisitos analizados para mostrar.</p>}
      {pendiente && <p>La revisión final estará disponible cuando decidas todos los cambios.</p>}
      {actualizando && <p role="status">Actualizando los requisitos de la versión final…</p>}
      {error && (
        <div className="postulante-error" role="alert">
          <p>{error}</p>
          <button className="postulante-control" type="button" onClick={reintentar}>Volver a consultar requisitos</button>
        </div>
      )}
      {pares.length > 0 && (
        <ul className="postulante-lista">
          {pares.map(({ clave, termino, tipo, antes, despues }) => (
            <li className="postulante-bloque" key={clave}>
              <h3>{termino}</h3>
              <p>{tipo === 'obligatorio' ? 'Obligatorio' : tipo === 'deseable' ? 'Deseable' : 'Requisito'}</p>
              <div className="postulante-columnas">
                <EstadoRequisito titulo="Antes" requisito={antes} sinResultado="Sin registro" />
                <EstadoRequisito titulo="Después" requisito={despues} sinResultado={pendiente || actualizando ? 'Pendiente' : 'Sin registro'} />
              </div>
              {(despues?.declaracion || antes?.declaracion) && (
                <p><strong>Declarado por ti:</strong> {despues?.declaracion || antes.declaracion}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
