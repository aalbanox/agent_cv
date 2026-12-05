import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { guardarDeclaraciones } from '../services/cvService';

export default function PreguntasAdaptacion({ adaptacion, bloqueado, onGuardado }) {
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [guardando, setGuardando] = useState(false);
  const { preguntas, adaptacionId, nombreArchivo } = adaptacion;

  const leer = (form) => {
    const datos = new FormData(form);
    return {
      respuestas: preguntas.map(({ id }) => ({ pregunta_id: id, texto: String(datos.get(id) || '').trim() })),
      incluir: datos.get('incluir') === 'on',
    };
  };

  const guardar = async (event) => {
    event.preventDefault();
    const { respuestas, incluir } = leer(event.currentTarget);
    setError('');
    setAviso('');
    setGuardando(true);
    try {
      onGuardado(await guardarDeclaraciones(adaptacionId, respuestas, incluir));
      setAviso('Respuestas guardadas. Los requisitos ya las muestran.');
    } catch (fallo) {
      setError(fallo?.message || 'No se pudieron guardar las respuestas.');
    } finally {
      setGuardando(false);
    }
  };

  const rehacer = (event) => {
    const respuestas = leer(event.currentTarget.form).respuestas.filter(({ texto }) => texto);
    setAviso('');
    if (respuestas.length === 0 || respuestas.length > 20) {
      setError('Para rehacer la propuesta escribe entre 1 y 20 respuestas.');
      return;
    }
    navigate('/progreso', { state: { adaptacionBaseId: adaptacionId, respuestas, nombreArchivo } });
  };

  if (preguntas.length === 0) return null;
  return (
    <section className="postulante-card" aria-labelledby="titulo-preguntas">
      <h2 id="titulo-preguntas">Preguntas de aclaración</h2>
      <p>Responde solo lo que sea cierto, sin datos de contacto. Guardar no usa la IA ni gasta tu cupo diario.</p>
      <form onSubmit={guardar}>
        <fieldset className="postulante-preguntas" disabled={bloqueado || guardando}>
          <legend>Respuestas</legend>
          {preguntas.map(({ id, texto, respuesta }) => (
            <div key={id}>
              <label htmlFor={`pregunta-${id}`}>{texto}</label>
              <textarea id={`pregunta-${id}`} name={id} rows={3} maxLength={2000} defaultValue={respuesta || ''} />
            </div>
          ))}
          <label className="postulante-incluir">
            <input type="checkbox" name="incluir" defaultChecked={adaptacion.declaracionesEnCv} />
            Incluir en el CV que descargo, tal como las escribí, las respuestas sobre requisitos
          </label>
          {error && <p className="postulante-error" role="alert">{error}</p>}
          {aviso && <p role="status">{aviso}</p>}
          <div className="postulante-acciones-preguntas">
            <button className="postulante-control postulante-primario" type="submit">
              {guardando ? 'Guardando...' : 'Guardar respuestas'}
            </button>
            <button className="postulante-control" type="button" onClick={rehacer}>
              Rehacer la propuesta con IA (gasta 1 uso)
            </button>
          </div>
        </fieldset>
      </form>
    </section>
  );
}
