import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import AppTopbar from '../components/AppTopbar';
import ServerWaitNotice from '../components/ServerWaitNotice';
import {
  consultarCarta,
  consultarEntrevista,
  crearEntrevista,
  generarCarta,
  guardarCarta,
  pedirComentarios,
} from '../services/extrasService';
import './Preparacion.css';

const leerAdaptacionId = (state) => {
  if (typeof state?.adaptacionId === 'string') return state.adaptacionId;
  try {
    return sessionStorage.getItem('adaptacionActualId') || '';
  } catch {
    return '';
  }
};

function useRecurso(consultar, adaptacionId) {
  const [dato, setDato] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [errorCarga, setErrorCarga] = useState('');
  const [intento, setIntento] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    consultar(adaptacionId, controller.signal)
      .then(setDato)
      .catch((error) => {
        if (error?.name !== 'AbortError') setErrorCarga(error.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setCargando(false);
      });
    return () => controller.abort();
  }, [consultar, adaptacionId, intento]);

  const reintentar = useCallback(() => {
    setCargando(true);
    setErrorCarga('');
    setIntento((actual) => actual + 1);
  }, []);

  return { dato, setDato, cargando, errorCarga, reintentar };
}

function useAvisoSinGuardar(pendiente, onPendiente) {
  useEffect(() => {
    onPendiente(pendiente);
    if (!pendiente) return undefined;
    const avisar = (event) => event.preventDefault();
    window.addEventListener('beforeunload', avisar);
    return () => window.removeEventListener('beforeunload', avisar);
  }, [pendiente, onPendiente]);
}

function EstadoCarga({ cargando, error, onReintentar, etiqueta }) {
  if (cargando) return <p className="prep-nota" role="status">Cargando {etiqueta}...</p>;
  if (!error) return null;
  return (
    <div className="prep-error" role="alert">
      <p>{error}</p>
      <button type="button" className="prep-boton" onClick={onReintentar}>Reintentar</button>
    </div>
  );
}

function Pendientes({ preguntas }) {
  if (!preguntas?.length) return null;
  return (
    <div className="prep-aviso">
      <p>Quedó fuera por falta de respaldo:</p>
      <ul>
        {preguntas.map((pregunta) => <li key={pregunta}>{pregunta}</li>)}
      </ul>
    </div>
  );
}

function PanelCarta({ adaptacionId, onPendiente }) {
  const { dato: carta, setDato: setCarta, cargando, errorCarga, reintentar } =
    useRecurso(consultarCarta, adaptacionId);
  const [borrador, setBorrador] = useState(null);
  const [accion, setAccion] = useState('');
  const [error, setError] = useState(null);
  const [aviso, setAviso] = useState('');
  const [confirmando, setConfirmando] = useState(false);

  const texto = borrador ?? carta?.texto ?? '';
  const sinGuardar = borrador !== null && borrador !== carta?.texto;
  const ocupado = accion !== '';
  useAvisoSinGuardar(sinGuardar, onPendiente);

  const ejecutar = async (nombre, tarea) => {
    setAccion(nombre);
    setError(null);
    setAviso('');
    try {
      await tarea();
    } catch (fallo) {
      setError(fallo);
    } finally {
      setAccion('');
    }
  };

  const generar = () => ejecutar('generar', async () => {
    setConfirmando(false);
    setCarta(await generarCarta(adaptacionId));
    setBorrador(null);
    setAviso('Borrador listo. Revísalo antes de usarlo.');
  });

  const pedirGeneracion = () => {
    if (carta && (sinGuardar || carta.editada)) setConfirmando(true);
    else generar();
  };

  const guardar = () => ejecutar('guardar', async () => {
    setCarta(await guardarCarta(adaptacionId, texto));
    setBorrador(null);
    setAviso('Cambios guardados.');
  });

  const copiar = () => ejecutar('copiar', async () => {
    try {
      await navigator.clipboard.writeText(texto);
    } catch {
      throw new Error('No se pudo copiar. Selecciona el texto y cópialo manualmente.');
    }
    setAviso('Texto copiado.');
  });

  return (
    <section className="prep-panel" aria-labelledby="prep-carta-titulo">
      <h2 id="prep-carta-titulo">Carta de presentación</h2>
      <p className="prep-nota">
        Cada párrafo generado se contrasta con tu CV. La carta es un borrador: revísala antes de enviarla.
      </p>

      <EstadoCarga cargando={cargando} error={errorCarga} onReintentar={reintentar} etiqueta="la carta" />

      {!cargando && !errorCarga && !carta && (
        <>
          <p className="prep-nota">Todavía no hay una carta para esta propuesta.</p>
          <button type="button" className="prep-boton prep-boton--principal" onClick={generar} disabled={ocupado}>
            {accion === 'generar' ? 'Generando carta...' : 'Generar carta'}
          </button>
        </>
      )}

      {carta && (
        <>
          {carta.desactualizada && (
            <p className="prep-aviso">Tu propuesta cambió después de crear esta carta. Genérala de nuevo.</p>
          )}
          {carta.editada && (
            <p className="prep-aviso">Editaste el texto. Tus cambios no pasaron por la verificación.</p>
          )}
          {carta.parrafos_descartados > 0 && (
            <p className="prep-aviso">
              Párrafos descartados por falta de respaldo: {carta.parrafos_descartados}.
            </p>
          )}
          <label className="prep-etiqueta" htmlFor="prep-carta-texto">Texto de la carta</label>
          <textarea
            id="prep-carta-texto"
            className="prep-texto prep-texto--carta"
            value={texto}
            maxLength={8000}
            lang={carta.idioma}
            onChange={(event) => setBorrador(event.target.value)}
            disabled={ocupado}
          />
          <Pendientes preguntas={carta.preguntas} />
          {confirmando ? (
            <div className="prep-aviso" role="alertdialog" aria-labelledby="prep-confirmar">
              <p id="prep-confirmar">Generar de nuevo reemplaza el texto que editaste.</p>
              <div className="prep-acciones">
                <button type="button" className="prep-boton prep-boton--principal" onClick={generar}>
                  Reemplazar texto
                </button>
                <button type="button" className="prep-boton" onClick={() => setConfirmando(false)} autoFocus>
                  Conservar texto
                </button>
              </div>
            </div>
          ) : (
            <div className="prep-acciones">
              <button type="button" className="prep-boton" onClick={pedirGeneracion} disabled={ocupado}>
                {accion === 'generar' ? 'Generando carta...' : 'Generar de nuevo'}
              </button>
              <button type="button" className="prep-boton" onClick={copiar} disabled={ocupado || !texto.trim()}>
                Copiar texto
              </button>
              <button
                type="button"
                className="prep-boton prep-boton--principal"
                onClick={guardar}
                disabled={ocupado || !sinGuardar || !texto.trim()}
              >
                {accion === 'guardar' ? 'Guardando...' : 'Guardar cambios'}
              </button>
            </div>
          )}
        </>
      )}

      {accion === 'generar' && <ServerWaitNotice />}
      {aviso && <p className="prep-exito" role="status">{aviso}</p>}
      {error && (
        <div className="prep-error" role="alert">
          <p>{error.message}</p>
          <Pendientes preguntas={error.api?.preguntas} />
          {error.status === 409 && (
            <Link to="/aprobar" state={{ adaptacionId }} className="prep-enlace">
              Revisar los cambios pendientes
            </Link>
          )}
        </div>
      )}
    </section>
  );
}

const respuestasPorPregunta = (entrevista) =>
  Object.fromEntries((entrevista?.respuestas ?? []).map((r) => [r.pregunta_id, r.texto]));

function PanelEntrevista({ adaptacionId, onPendiente }) {
  const { dato: entrevista, setDato: setEntrevista, cargando, errorCarga, reintentar } =
    useRecurso(consultarEntrevista, adaptacionId);
  const [edicion, setEdicion] = useState({});
  const [accion, setAccion] = useState('');
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [confirmando, setConfirmando] = useState(false);

  const respuestas = { ...respuestasPorPregunta(entrevista), ...edicion };
  const completadas = (entrevista?.preguntas ?? [])
    .map((p) => ({ pregunta_id: p.id, texto: (respuestas[p.id] ?? '').trim() }))
    .filter((r) => r.texto);
  const ocupado = accion !== '';
  const guardadas = respuestasPorPregunta(entrevista);
  useAvisoSinGuardar(
    Object.entries(edicion).some(([id, texto]) => texto.trim() !== (guardadas[id] ?? '')),
    onPendiente,
  );

  const ejecutar = async (nombre, tarea, mensaje) => {
    setAccion(nombre);
    setError('');
    setAviso('');
    try {
      setEntrevista(await tarea());
      setEdicion({});
      setAviso(mensaje);
    } catch (fallo) {
      setError(fallo.message);
    } finally {
      setAccion('');
    }
  };

  const crear = () => {
    setConfirmando(false);
    ejecutar('crear', () => crearEntrevista(adaptacionId), 'Preguntas listas.');
  };

  const pedirCambio = () => {
    if (completadas.length > 0) setConfirmando(true);
    else crear();
  };

  const comentar = (event) => {
    event.preventDefault();
    ejecutar(
      'comentar',
      () => pedirComentarios(adaptacionId, entrevista.entrevista_id, completadas),
      'Comentarios actualizados.',
    );
  };

  return (
    <section className="prep-panel" aria-labelledby="prep-entrevista-titulo">
      <h2 id="prep-entrevista-titulo">Práctica de entrevista</h2>
      <p className="prep-nota">
        Las preguntas salen de tu CV y de los requisitos que no tienen evidencia. No escribas datos de contacto.
      </p>

      <EstadoCarga cargando={cargando} error={errorCarga} onReintentar={reintentar} etiqueta="la práctica" />

      {!cargando && !errorCarga && !entrevista && (
        <>
          <p className="prep-nota">Todavía no hay preguntas para esta propuesta.</p>
          <button type="button" className="prep-boton prep-boton--principal" onClick={crear} disabled={ocupado}>
            {accion === 'crear' ? 'Preparando preguntas...' : 'Preparar preguntas'}
          </button>
        </>
      )}

      {entrevista && (
        <form onSubmit={comentar}>
          <ol className="prep-preguntas">
            {entrevista.preguntas.map((pregunta) => {
              const comentario = entrevista.retroalimentacion.find((c) => c.pregunta_id === pregunta.id);
              const campo = `prep-r-${pregunta.id}`;
              return (
                <li key={pregunta.id}>
                  <label htmlFor={campo} className="prep-pregunta">{pregunta.texto}</label>
                  <p className="prep-origen" id={`${campo}-origen`}>
                    {pregunta.brecha
                      ? `Requisito sin evidencia: ${pregunta.brecha}`
                      : `Según tu CV: «${pregunta.cita}»`}
                  </p>
                  <textarea
                    id={campo}
                    className="prep-texto"
                    aria-describedby={`${campo}-origen`}
                    value={respuestas[pregunta.id] ?? ''}
                    maxLength={2000}
                    onChange={(event) => setEdicion((actual) => ({ ...actual, [pregunta.id]: event.target.value }))}
                    disabled={ocupado}
                  />
                  {comentario && (
                    <dl className="prep-comentario">
                      <dt>Lo que funciona</dt>
                      <dd>{comentario.fortaleza}</dd>
                      <dt>Qué mejorar</dt>
                      <dd>{comentario.mejora}</dd>
                    </dl>
                  )}
                </li>
              );
            })}
          </ol>
          {entrevista.comentarios_descartados > 0 && (
            <p className="prep-aviso">
              Comentarios descartados por falta de respaldo: {entrevista.comentarios_descartados}.
            </p>
          )}
          {confirmando ? (
            <div className="prep-aviso" role="alertdialog" aria-labelledby="prep-confirmar-preguntas">
              <p id="prep-confirmar-preguntas">Las preguntas nuevas reemplazan a estas y a tus respuestas.</p>
              <div className="prep-acciones">
                <button type="button" className="prep-boton prep-boton--principal" onClick={crear}>
                  Reemplazar preguntas
                </button>
                <button type="button" className="prep-boton" onClick={() => setConfirmando(false)} autoFocus>
                  Conservar preguntas
                </button>
              </div>
            </div>
          ) : (
            <div className="prep-acciones">
              <button type="button" className="prep-boton" onClick={pedirCambio} disabled={ocupado}>
                {accion === 'crear' ? 'Preparando preguntas...' : 'Cambiar preguntas'}
              </button>
              <button type="submit" className="prep-boton prep-boton--principal" disabled={ocupado || completadas.length === 0}>
                {accion === 'comentar' ? 'Revisando respuestas...' : 'Pedir comentarios'}
              </button>
            </div>
          )}
        </form>
      )}

      {ocupado && <ServerWaitNotice />}
      {aviso && <p className="prep-exito" role="status">{aviso}</p>}
      {error && <p className="prep-error" role="alert">{error}</p>}
    </section>
  );
}

export default function Preparacion() {
  const location = useLocation();
  const [adaptacionId] = useState(() => leerAdaptacionId(location.state));
  const pendientes = useRef({});
  const marcarCarta = useCallback((valor) => { pendientes.current.carta = valor; }, []);
  const marcarEntrevista = useCallback((valor) => { pendientes.current.entrevista = valor; }, []);

  const confirmarSalida = (event) => {
    if (Object.values(pendientes.current).some(Boolean)
      && !window.confirm('Hay texto sin guardar. ¿Salir y perderlo?')) {
      event.preventDefault();
    }
  };

  if (!adaptacionId) return <Navigate to="/subir-cv" replace />;

  return (
    <div className="prep-page">
      <AppTopbar />
      <main className="prep-main">
        <Link to="/aprobar" state={{ adaptacionId }} className="prep-enlace" onClick={confirmarSalida}>
          Volver a la propuesta
        </Link>
        <h1>Prepara tu postulación</h1>
        <PanelCarta adaptacionId={adaptacionId} onPendiente={marcarCarta} />
        <PanelEntrevista adaptacionId={adaptacionId} onPendiente={marcarEntrevista} />
      </main>
    </div>
  );
}
