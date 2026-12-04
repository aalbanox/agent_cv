import { useEffect, useState } from 'react';
import AppTopbar from '../components/AppTopbar';
import { solicitarCatalogo } from '../services/catalogoService';
import './Catalogo.css';

const VACIA_CARRERA = { nombre: '', palabras_clave: '', competencias: '', activa: true };
const VACIA_PLANTILLA = { nombre: '', carrera: '', nivel: 'sin_especificar', clave_exportador: 'clasica', orden_secciones: '' };
const SECCIONES = 'perfil, experiencia, educacion, habilidades, proyectos, idiomas, certificaciones, logros, contacto';
const lista = (valor) => valor.split(',').map(x => x.trim()).filter(Boolean);

function Editor({ tipo, carreras = [], onActualizado }) {
  const esCarrera = tipo === 'carreras';
  const inicial = esCarrera ? VACIA_CARRERA : VACIA_PLANTILLA;
  const [datos, setDatos] = useState([]);
  const [form, setForm] = useState(inicial);
  const [id, setId] = useState('');
  const [carga, setCarga] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [mensaje, setMensaje] = useState('');
  const [recarga, setRecarga] = useState(0);
  const ruta = `/admin/${tipo}`;
  useEffect(() => {
    const control = new AbortController();
    solicitarCatalogo(ruta, 'GET', undefined, control.signal).then(setDatos).catch(e => {
      if (e.name !== 'AbortError') setError(e.message);
    }).finally(() => { if (!control.signal.aborted) setCarga(false); });
    return () => control.abort();
  }, [ruta, recarga]);
  function actualizar(campo, valor) { setForm(actual => ({ ...actual, [campo]: valor })); }
  function editar(fila) {
    setId(fila.id);
    setForm(esCarrera ? { nombre: fila.nombre, palabras_clave: fila.palabras_clave.join(', '), competencias: fila.competencias.join(', '), activa: fila.activa } :
      { nombre: fila.nombre, carrera: fila.carrera, nivel: fila.nivel, clave_exportador: fila.clave_exportador, orden_secciones: fila.orden_secciones.join(', ') });
    setMensaje('');
  }
  function refrescar() { setCarga(true); setRecarga(n => n + 1); onActualizado?.(); }
  async function guardar(e) {
    e.preventDefault(); setOcupado(true); setError(''); setMensaje('');
    const payload = esCarrera ? { ...form, palabras_clave: lista(form.palabras_clave), competencias: lista(form.competencias) } : { ...form, orden_secciones: lista(form.orden_secciones) };
    try {
      await solicitarCatalogo(id ? `${ruta}/${id}` : ruta, id ? 'PUT' : 'POST', payload);
      setForm(inicial); setId(''); setMensaje('Guardado.'); refrescar();
    } catch (e) { setError(e.message); } finally { setOcupado(false); }
  }
  async function quitar(fila) {
    if (!window.confirm(esCarrera ? '¿Desactivar esta carrera?' : '¿Eliminar esta plantilla?')) return;
    setOcupado(true); setError(''); setMensaje('');
    try { await solicitarCatalogo(`${ruta}/${fila.id}`, 'DELETE'); if (id === fila.id) { setId(''); setForm(inicial); } setMensaje(esCarrera ? 'Carrera desactivada.' : 'Plantilla eliminada.'); refrescar(); }
    catch (e) { setError(e.message); } finally { setOcupado(false); }
  }
  return <section className="catalogo-panel">
    <h2>{esCarrera ? 'Carreras' : 'Plantillas ATS'}</h2>
    {carga && <p role="status">Cargando...</p>}
    {error && <p role="alert" className="catalogo-error">{error}</p>}
    {mensaje && <p role="status">{mensaje}</p>}
    {!carga && !error && !datos.length && <p>Todavía no hay {tipo}.</p>}
    <ul className="catalogo-lista">{datos.map(fila => <li key={fila.id}>
      <span>{fila.nombre}{esCarrera && !fila.activa ? ' (inactiva)' : !esCarrera ? ` — ${fila.carrera}` : ''}</span>
      <div><button type="button" disabled={ocupado} onClick={() => editar(fila)}>Editar</button>{(!esCarrera || fila.activa) && <button type="button" disabled={ocupado} onClick={() => quitar(fila)}>{esCarrera ? 'Desactivar' : 'Eliminar'}</button>}</div>
    </li>)}</ul>
    <form onSubmit={guardar}>
      <h3>{id ? 'Editar' : 'Crear'} {esCarrera ? 'carrera' : 'plantilla'}</h3>
      <label>Nombre<input required maxLength={255} value={form.nombre} onChange={e => actualizar('nombre', e.target.value)} /></label>
      {esCarrera ? <>
        <label>Palabras clave (separadas por comas)<textarea value={form.palabras_clave} onChange={e => actualizar('palabras_clave', e.target.value)} /></label>
        <label>Competencias (separadas por comas)<textarea value={form.competencias} onChange={e => actualizar('competencias', e.target.value)} /></label>
        <label className="catalogo-check"><input type="checkbox" checked={form.activa} onChange={e => actualizar('activa', e.target.checked)} /> Activa</label>
      </> : <>
        <label>Carrera<select required value={form.carrera} onChange={e => actualizar('carrera', e.target.value)}><option value="">Seleccionar</option>{carreras.filter(c => c.activa || c.nombre === form.carrera).map(c => <option key={c.id} value={c.nombre}>{c.nombre}</option>)}</select></label>
        <label>Nivel<select value={form.nivel} onChange={e => actualizar('nivel', e.target.value)}>{['sin_especificar', 'practicante', 'junior', 'semi_senior', 'senior'].map(n => <option key={n} value={n}>{n.replaceAll('_', ' ')}</option>)}</select></label>
        <label>Estilo<select value={form.clave_exportador} onChange={e => actualizar('clave_exportador', e.target.value)}><option value="clasica">Clásica</option><option value="compacta">Compacta</option></select></label>
        <label>Orden de secciones (separadas por comas)<textarea placeholder={SECCIONES} value={form.orden_secciones} onChange={e => actualizar('orden_secciones', e.target.value)} /></label>
        <p className="catalogo-nota">Secciones válidas: {SECCIONES}. Las no indicadas se conservan.</p>
      </>}
      <div className="catalogo-acciones"><button type="submit" disabled={ocupado}>{ocupado ? 'Guardando...' : 'Guardar'}</button>{id && <button type="button" onClick={() => { setId(''); setForm(inicial); }}>Cancelar</button>}</div>
    </form>
  </section>;
}

// Centeno puede reutilizar este componente en su pantalla de administración.
export function CatalogoPanel() {
  const [carreras, setCarreras] = useState([]);
  const [error, setError] = useState('');
  const [recarga, setRecarga] = useState(0);
  useEffect(() => {
    const control = new AbortController();
    solicitarCatalogo('/admin/carreras', 'GET', undefined, control.signal).then(setCarreras).catch(e => { if (e.name !== 'AbortError') setError(e.message); });
    return () => control.abort();
  }, [recarga]);
  return <>{error && <p role="alert">{error}</p>}<Editor tipo="carreras" onActualizado={() => setRecarga(n => n + 1)} /><Editor tipo="plantillas" carreras={carreras} /></>;
}

export default function Catalogo() {
  const [estado, setEstado] = useState({ carga: true });
  useEffect(() => {
    const control = new AbortController();
    solicitarCatalogo('/api/v1/auth/me', 'GET', undefined, control.signal).then(u => setEstado({ admin: u.rol === 'administrador' })).catch(e => { if (e.name !== 'AbortError') setEstado({ error: e.message }); });
    return () => control.abort();
  }, []);
  return <><AppTopbar /><main className="catalogo-main"><h1>Catálogo y plantillas</h1>{estado.carga ? <p role="status">Cargando permisos...</p> : estado.error ? <p role="alert">{estado.error}</p> : estado.admin ? <CatalogoPanel /> : <p role="alert">Acceso reservado a administradores.</p>}</main></>;
}
