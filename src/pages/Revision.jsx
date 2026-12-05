import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { consultarRevision } from '../services/revisionService';
import AppTopbar from '../components/AppTopbar';
import './Catalogo.css';
import './Biblioteca.css';

export function PanelRevision({ adaptacionId }) {
  const [datos, setDatos] = useState(null), [error, setError] = useState('');
  const [intento, setIntento] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    consultarRevision(adaptacionId, controller.signal)
      .then(d => { if (!controller.signal.aborted) setDatos(d); })
      .catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [adaptacionId, intento]);
  return <section className="catalogo-panel"><h2>Revisión del CV</h2>
    {error && <p role="alert" className="catalogo-error">{error}</p>}
    {!datos && !error && <p role="status">Cargando revisión...</p>}
    {datos && <><p>{datos.origen === 'decidido' ? 'CV con los cambios aprobados.' : 'CV original (todavía no se revisa el texto propuesto).'} No se modifica ningún dato.</p>
      <p>{datos.limitaciones}</p>
      {[["Errores detectados", datos.errores], ["Recomendaciones", datos.recomendaciones]].map(([titulo, lista]) => <div key={titulo}><h3>{titulo}</h3>{lista.length ? <ul>{lista.map((item, i) => <li key={`${item.codigo}-${i}`}>{item.linea && `Línea ${item.linea}: `}{item.mensaje}</li>)}</ul> : <p>No se encontraron {titulo.toLowerCase()} con estas reglas.</p>}</div>)}
    </>}
    <button type="button" onClick={() => { setDatos(null); setError(''); setIntento(n => n + 1); }}>Actualizar revisión</button>
  </section>;
}
export default function Revision() {
  const { adaptacionId } = useParams();
  return <><AppTopbar /><main className="catalogo-main revision-main"><Link to="/aprobar" state={{ adaptacionId }}>Volver a aprobación</Link><h1>Revisión del CV</h1><PanelRevision key={adaptacionId} adaptacionId={adaptacionId} /></main></>;
}
