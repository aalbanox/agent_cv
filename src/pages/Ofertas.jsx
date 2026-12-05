import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AppTopbar from '../components/AppTopbar';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { borrarOferta, consultarOfertas, guardarLote, guardarOferta, ordenarOfertas } from '../services/ofertasService';
import './Postulante.css';
import './Ofertas.css';

const ESTADOS = { con_evidencia: 'Con evidencia', sin_evidencia: 'Sin evidencia', por_debajo: 'Por debajo del nivel pedido' };
const GLOBAL = { completo: 'Se guardaron todas las ofertas.', parcial: 'Solo se guardó una parte del lote.', fallido: 'No se guardó ninguna oferta.' };

function Formulario({ alGuardar }) {
  const [tipo, setTipo] = useState('texto');
  const [contenido, setContenido] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [fallos, setFallos] = useState([]);

  const enviar = async (event) => {
    event.preventDefault();
    setError('');
    setAviso('');
    setFallos([]);
    const valor = contenido.trim();
    if (!valor) {
      setError('Escribe la oferta o el enlace antes de guardar.');
      return;
    }
    const enlaces = tipo === 'lote' ? valor.split('\n').map((linea) => linea.trim()).filter(Boolean) : [];
    if (enlaces.length > 5) {
      setError('El lote admite como máximo 5 enlaces.');
      return;
    }
    setEnviando(true);
    try {
      if (tipo === 'lote') {
        const lote = await guardarLote(enlaces.map((enlace) => ({ tipo: 'enlace', contenido: enlace })));
        setAviso(`${GLOBAL[lote.estado]} (${lote.guardadas} de ${lote.total})`);
        const fallidos = lote.resultados.filter((r) => r.estado === 'fallida');
        setFallos(fallidos.map((r) => ({ enlace: enlaces[r.indice], mensaje: r.error.mensaje })));
        setContenido(fallidos.map((r) => enlaces[r.indice]).join('\n'));
      } else {
        await guardarOferta({ tipo, contenido: valor });
        setAviso('Oferta guardada.');
        setContenido('');
      }
      await alGuardar();
    } catch (fallo) {
      setError(fallo.message);
    } finally {
      setEnviando(false);
    }
  };

  const etiqueta = tipo === 'texto' ? 'Texto de la oferta' : tipo === 'enlace' ? 'Enlace público de la oferta' : 'Enlaces, uno por línea (máximo 5)';

  return (
    <section className="postulante-card" aria-labelledby="titulo-nueva">
      <h2 id="titulo-nueva">Guardar ofertas</h2>
      <div className="postulante-acciones" role="group" aria-label="Forma de ingreso">
        {[['texto', 'Pegar texto'], ['enlace', 'Un enlace'], ['lote', 'Varios enlaces']].map(([valor, nombre]) => (
          <button key={valor} type="button" className="postulante-control" aria-pressed={tipo === valor} disabled={enviando}
            onClick={() => { setTipo(valor); setContenido(''); setError(''); setAviso(''); setFallos([]); }}>
            {nombre}
          </button>
        ))}
      </div>
      <form onSubmit={enviar}>
        <label className="ofertas-etiqueta" htmlFor="oferta-contenido">{etiqueta}</label>
        {tipo === 'enlace' ? (
          <input id="oferta-contenido" className="ofertas-campo" type="url" inputMode="url" value={contenido}
            disabled={enviando} onChange={(event) => setContenido(event.target.value)} />
        ) : (
          <textarea id="oferta-contenido" className="ofertas-campo ofertas-campo--largo" value={contenido} maxLength={100000}
            disabled={enviando} onChange={(event) => setContenido(event.target.value)} />
        )}
        {error && <p className="postulante-error" role="alert">{error}</p>}
        <p className="postulante-aviso" role="status">{aviso}</p>
        {fallos.length > 0 && (
          <ul className="postulante-error">
            {fallos.map((fallo) => <li key={fallo.enlace}>{fallo.enlace}: {fallo.mensaje}</li>)}
          </ul>
        )}
        <button className="postulante-control postulante-primario" type="submit" disabled={enviando}>
          {enviando ? 'Guardando…' : 'Guardar'}
        </button>
      </form>
    </section>
  );
}

function Orden({ resultado }) {
  return (
    <div aria-live="polite">
      <p><strong>Orden preliminar según la evidencia del CV.</strong> No es un puntaje ni una probabilidad de contratación.</p>
      {resultado.orden_incierto && <p>El orden puede cambiar: hay requisitos sin evidencia suficiente para decidir.</p>}
      <ol className="postulante-lista">
        {resultado.ofertas.map((oferta) => (
          <li className="postulante-bloque" key={oferta.oferta_id}>
            <h3>{oferta.posicion}. {oferta.puesto || 'Oferta sin título'}</h3>
            <details className="ofertas-detalle">
              <summary>Ver evidencia por requisito</summary>
              <ul>
                {oferta.requisitos.map((r) => (
                  <li key={`${r.tipo}-${r.termino}`}>
                    <strong>{r.termino}</strong> ({r.tipo}): {ESTADOS[r.estado]}
                    {r.evidencia && <span className="ofertas-evidencia">«{r.evidencia}»</span>}
                  </li>
                ))}
              </ul>
            </details>
          </li>
        ))}
      </ol>
      {resultado.sin_analizar.length > 0 && (
        <p>Sin analizar, fuera del orden: {resultado.sin_analizar.map((o) => o.puesto || 'Oferta sin título').join('; ')}. Adapta un CV a cada una para incluirla.</p>
      )}
    </div>
  );
}

export default function Ofertas() {
  const navigate = useNavigate();
  const recurso = useRecursoPostulante(consultarOfertas);
  const [copia, setCopia] = useState(null);
  const [cvElegido, setCvElegido] = useState('');
  const [marcadas, setMarcadas] = useState([]);
  const [porBorrar, setPorBorrar] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [resultado, setResultado] = useState(null);
  const ultimaRecarga = useRef(0);
  const datos = copia || recurso.datos;
  const cvId = cvElegido || datos?.cvs[0]?.cv_id || '';

  // Refresca sin desmontar el formulario, para conservar sus avisos.
  const refrescar = async () => {
    const turno = ++ultimaRecarga.current;
    try {
      const recientes = await consultarOfertas();
      // Una respuesta atrasada no pisa a otra pedida después.
      if (turno === ultimaRecarga.current) setCopia(recientes);
    } catch (fallo) {
      setError(fallo.message);
    }
  };

  const borrar = async (id) => {
    setOcupado(true);
    setError('');
    try {
      await borrarOferta(id);
      setPorBorrar('');
      setMarcadas((lista) => lista.filter((x) => x !== id));
      setResultado(null);
      await refrescar();
    } catch (fallo) {
      setError(fallo.message);
    } finally {
      setOcupado(false);
    }
  };

  const ordenar = async () => {
    setOcupado(true);
    setError('');
    setResultado(null);
    try {
      setResultado(await ordenarOfertas(cvId, marcadas));
    } catch (fallo) {
      setError(fallo.message);
    } finally {
      setOcupado(false);
    }
  };

  return (
    <>
      <AppTopbar />
      <main className="postulante-main">
        <header className="postulante-intro">
          <h1>Ofertas</h1>
          <p>Guarda ofertas, adapta un CV a cada una y compáralas según la evidencia de tu CV.</p>
        </header>
        <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando tus ofertas…" />
        {datos && (
          <>
            <Formulario alGuardar={refrescar} />
            <section className="postulante-card" aria-labelledby="titulo-guardadas">
              <h2 id="titulo-guardadas">Ofertas guardadas</h2>
              {datos.cvs.length === 0 ? (
                <>
                  <p>Para adaptar u ordenar ofertas necesitas un CV guardado.</p>
                  <Link className="postulante-control" to="/subir-cv">Subir un CV</Link>
                </>
              ) : (
                <>
                  <label className="ofertas-etiqueta" htmlFor="ofertas-cv">CV que se usará</label>
                  <select id="ofertas-cv" className="ofertas-campo" value={cvId}
                    onChange={(event) => { setCvElegido(event.target.value); setResultado(null); }}>
                    {datos.cvs.map((cv) => <option key={cv.cv_id} value={cv.cv_id}>{cv.nombre_archivo}</option>)}
                  </select>
                </>
              )}
              {datos.ofertas.length === 0 && <p>Aún no tienes ofertas guardadas.</p>}
              <ul className="postulante-lista">
                {datos.ofertas.map((oferta) => (
                  <li className="postulante-bloque" key={oferta.id}>
                    <label className="ofertas-marca">
                      <input type="checkbox" checked={marcadas.includes(oferta.id)}
                        onChange={(event) => {
                          setResultado(null);
                          setMarcadas((lista) => event.target.checked ? [...lista, oferta.id] : lista.filter((x) => x !== oferta.id));
                        }} />
                      <span>{oferta.puesto || 'Oferta sin título'}</span>
                    </label>
                    <p>{oferta.extracto}</p>
                    <p>{oferta.adaptaciones === 1 ? '1 adaptación' : `${oferta.adaptaciones} adaptaciones`}</p>
                    {porBorrar === oferta.id ? (
                      <div role="alertdialog" aria-label="Confirmar borrado de la oferta">
                        <p>Se borrará la oferta junto con sus adaptaciones y versiones. No se puede deshacer.</p>
                        <div className="postulante-acciones">
                          <button type="button" className="postulante-control" autoFocus disabled={ocupado} onClick={() => setPorBorrar('')}>Conservar oferta</button>
                          <button type="button" className="postulante-control postulante-peligro" disabled={ocupado} onClick={() => borrar(oferta.id)}>Borrar definitivamente</button>
                        </div>
                      </div>
                    ) : (
                      <div className="postulante-acciones">
                        <button type="button" className="postulante-control postulante-primario" disabled={!cvId}
                          onClick={() => navigate('/progreso', {
                            state: { cvId, ofertaId: oferta.id, opciones: {}, nombreArchivo: datos.cvs.find((cv) => cv.cv_id === cvId)?.nombre_archivo },
                          })}>
                          Adaptar mi CV
                        </button>
                        <button type="button" className="postulante-control postulante-borde-peligro" onClick={() => setPorBorrar(oferta.id)}>Borrar</button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </section>
            <section className="postulante-card" aria-labelledby="titulo-orden">
              <h2 id="titulo-orden">Comparar ofertas marcadas</h2>
              <p>Marca al menos dos ofertas. Se usan los análisis ya guardados, sin consumir tu límite diario.</p>
              {error && <p className="postulante-error" role="alert">{error}</p>}
              <button type="button" className="postulante-control postulante-primario" onClick={ordenar}
                disabled={ocupado || !cvId || marcadas.length < 2}>
                {ocupado ? 'Procesando…' : 'Ordenar ofertas'}
              </button>
              {resultado && <Orden resultado={resultado} />}
            </section>
          </>
        )}
      </main>
    </>
  );
}
