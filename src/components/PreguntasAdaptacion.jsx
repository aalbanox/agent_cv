import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

export default function PreguntasAdaptacion({ adaptacion, bloqueado }) {
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const { preguntas, adaptacionId, nombreArchivo } = adaptacion;

  const enviar = (event) => {
    event.preventDefault();
    const datos = new FormData(event.currentTarget);
    const respuestas = preguntas
      .map(({ id }) => ({ pregunta_id: id, texto: String(datos.get(id) || '').trim() }))
      .filter(({ texto }) => texto);
    if (respuestas.length === 0 || respuestas.length > 20) {
      setError('Escribe entre 1 y 20 respuestas.');
      return;
    }
    navigate('/progreso', { state: { adaptacionBaseId: adaptacionId, respuestas, nombreArchivo } });
  };

  if (preguntas.length === 0) return null;
  return (
    <section className="postulante-card" aria-labelledby="titulo-preguntas">
      <h2 id="titulo-preguntas">Preguntas de aclaración</h2>
      <p>Responde las que puedas con datos verificables y sin información de contacto. Tus respuestas generan una adaptación nueva.</p>
      <form onSubmit={enviar}>
        <fieldset className="postulante-preguntas" disabled={bloqueado}>
          <legend>Respuestas</legend>
          {preguntas.map(({ id, texto, respuesta }) => (
            <div key={id}>
              <label htmlFor={`pregunta-${id}`}>{texto}</label>
              {respuesta && <p>Respuesta guardada: {respuesta}</p>}
              <textarea id={`pregunta-${id}`} name={id} rows={3} maxLength={2000} />
            </div>
          ))}
          {error && <p className="postulante-error" role="alert">{error}</p>}
          <button className="postulante-control postulante-primario" type="submit">
            Adaptar con mis respuestas
          </button>
        </fieldset>
      </form>
    </section>
  );
}
