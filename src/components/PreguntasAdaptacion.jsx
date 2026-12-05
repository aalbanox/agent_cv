import { useState } from 'react';
import { redactarRespuestas } from '../services/cvService';
import { FUENTE_DECLARADA } from '../utils/requisitos';

export default function PreguntasAdaptacion({ adaptacion, bloqueado, onAdaptado }) {
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [adaptando, setAdaptando] = useState(false);
  const { preguntas, adaptacionId } = adaptacion;

  const adaptar = async (event) => {
    event.preventDefault();
    const datos = new FormData(event.currentTarget);
    const respuestas = preguntas.map(({ id }) => ({ pregunta_id: id, texto: String(datos.get(id) || '').trim() }));
    setError('');
    setAviso('');
    setAdaptando(true);
    try {
      const nueva = await redactarRespuestas(adaptacionId, respuestas);
      const porDecidir = nueva.cambios.filter((c) => c.fuente === FUENTE_DECLARADA && c.estado === 'propuesto').length;
      setAviso(porDecidir > 0
        ? `Hay ${porDecidir} propuesta(s) con tus respuestas arriba. Apruébalas para incluirlas en tu CV.`
        : 'Respuestas guardadas. No hay propuestas nuevas por aprobar.');
      onAdaptado(nueva);
    } catch (fallo) {
      setError(fallo?.message || 'No se pudieron adaptar las respuestas.');
    } finally {
      setAdaptando(false);
    }
  };

  if (preguntas.length === 0) return null;
  return (
    <section className="postulante-card" aria-labelledby="titulo-preguntas">
      <h2 id="titulo-preguntas">Preguntas de aclaración</h2>
      <p>
        Responde con tus palabras solo lo que sea cierto, sin datos de contacto. La IA lo redacta y lo propone
        arriba para que lo apruebes. No gasta otra adaptación del día.
      </p>
      <form onSubmit={adaptar}>
        <fieldset className="postulante-preguntas" disabled={bloqueado || adaptando}>
          <legend>Respuestas</legend>
          {preguntas.map(({ id, texto, respuesta }) => (
            <div key={id}>
              <label htmlFor={`pregunta-${id}`}>{texto}</label>
              <textarea id={`pregunta-${id}`} name={id} rows={3} maxLength={2000} defaultValue={respuesta || ''} />
            </div>
          ))}
          {error && <p className="postulante-error" role="alert">{error}</p>}
          {aviso && <p role="status">{aviso}</p>}
          <button className="postulante-control postulante-primario" type="submit">
            {adaptando ? 'Redactando tus respuestas...' : 'Adaptar con mis respuestas'}
          </button>
          <p>Redacciones disponibles en esta adaptación: {adaptacion.redaccionesDisponibles}</p>
        </fieldset>
      </form>
    </section>
  );
}
