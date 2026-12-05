import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { listarCV, generarPrevia, publicarEjemplo } from '../services/bibliotecaService';
import { listarCarreras } from '../services/catalogoService';
import AppTopbar from '../components/AppTopbar';
import './Catalogo.css';
import './Biblioteca.css';

export default function Biblioteca() {
  const [cvs, setCvs] = useState([]), [carreras, setCarreras] = useState([]);
  const [cv, setCv] = useState(''), [carrera, setCarrera] = useState(''), [terminos, setTerminos] = useState('');
  const [previa, setPrevia] = useState(null), [acepto, setAcepto] = useState(false);
  const [carga, setCarga] = useState(true), [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState(''), [mensaje, setMensaje] = useState(''), [intento, setIntento] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([listarCV(controller.signal), listarCarreras(controller.signal)])
      .then(([a, b]) => { if (!controller.signal.aborted) { setCvs(a); setCarreras(b); } })
      .catch(e => { if (!controller.signal.aborted) setError(e.message); })
      .finally(() => { if (!controller.signal.aborted) setCarga(false); });
    return () => controller.abort();
  }, [intento]);
  function invalidar() { setPrevia(null); setAcepto(false); setMensaje(''); }
  async function preparar(event) {
    event.preventDefault(); invalidar(); setOcupado(true); setError('');
    try { setPrevia(await generarPrevia({ cv_id: cv, carrera, terminos: terminos.split('\n').map(s => s.trim()).filter(Boolean) })); }
    catch (e) { setError(e.message); } finally { setOcupado(false); }
  }
  async function publicar() {
    if (!previa || !acepto) return;
    setOcupado(true); setError('');
    try { await publicarEjemplo({ previa_id: previa.previa_id, acepto: true }); invalidar(); setTerminos(''); setMensaje('Ejemplo anonimizado publicado.'); }
    catch (e) { setError(e.message); } finally { setOcupado(false); }
  }
  return <><AppTopbar /><main className="catalogo-main biblioteca-main">
    <Link to="/subir-cv">Volver al inicio</Link><h1>Biblioteca de ejemplos</h1>
    <p>Comparte un ejemplo de CV sin información personal. La guía solo usa nombres de sección y catálogo.</p>
    <section className="catalogo-panel">
      {carga && <p role="status">Cargando CV y carreras...</p>}
      {error && <p role="alert" className="catalogo-error">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {!carga && (!cvs.length || !carreras.length) && <><p>No hay CV guardados o carreras activas disponibles.</p><button type="button" onClick={() => { setCarga(true); setError(''); setIntento(n => n + 1); }}>Volver a cargar</button></>}
      {!!cvs.length && !!carreras.length && <form onSubmit={preparar}>
        <label>CV guardado<select required value={cv} disabled={ocupado} onChange={e => { setCv(e.target.value); invalidar(); }}><option value="">Seleccionar</option>{cvs.map(item => <option key={item.cv_id} value={item.cv_id}>{item.nombre_archivo}</option>)}</select></label>
        <label>Carrera<select required value={carrera} disabled={ocupado} onChange={e => { setCarrera(e.target.value); invalidar(); }}><option value="">Seleccionar</option>{carreras.map(item => <option key={item.id} value={item.nombre}>{item.nombre}</option>)}</select></label>
        <label>Términos adicionales que deseas eliminar (uno por línea)<textarea value={terminos} disabled={ocupado} onChange={e => { setTerminos(e.target.value); invalidar(); }} placeholder="Nombres, empresas, lugares..." /></label>
        <button type="submit" disabled={ocupado}>{ocupado ? 'Procesando...' : 'Generar vista previa'}</button>
      </form>}
    </section>
    {previa && <section className="catalogo-panel"><h2>Revisa antes de publicar</h2>
      <p role="note">{previa.aviso}</p><p>La previa vence a los 15 minutos. Si falta eliminar algo, añade términos y genera otra previa.</p>
      <pre className="biblioteca-previa">{previa.texto_anonimizado}</pre>
      <label className="catalogo-check"><input type="checkbox" checked={acepto} disabled={ocupado} onChange={e => setAcepto(e.target.checked)} /> He revisado todo el texto y acepto que no se puede retirar.</label>
      <div className="catalogo-acciones"><button type="button" disabled={!acepto || ocupado} onClick={publicar}>Publicar ejemplo</button><button type="button" disabled={ocupado} onClick={invalidar}>Cancelar</button></div>
    </section>}
  </main></>;
}
