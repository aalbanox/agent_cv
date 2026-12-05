import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import AppTopbar from '../components/AppTopbar';
import EstadoRecursoPostulante from '../components/EstadoRecursoPostulante';
import useRecursoPostulante from '../hooks/useRecursoPostulante';
import {
  consultarEjecuciones, consultarInvitaciones, consultarMetricas, consultarSesion,
  consultarTraza, crearInvitacion, revocarInvitacion,
} from '../services/adminService';
import { CatalogoPanel } from './Catalogo';
import './Postulante.css';
import './Administracion.css';

const SECCIONES = [['metricas', 'Métricas'], ['registros', 'Registros'], ['invitaciones', 'Invitaciones'], ['catalogo', 'Catálogo y plantillas']];
const TIPOS = { adaptacion: 'Adaptaciones', carta: 'Cartas', entrevista: 'Entrevistas' };
const ESTADOS = { en_curso: 'En curso', completada: 'Completada', fallida: 'Fallida' };

const fecha = (valor) => new Date(valor).toLocaleString('es-PE', { hourCycle: 'h23' });
function duracion(ms) {
  if (ms === null || ms === undefined) return 'Sin datos';
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

function Metricas({ dias }) {
  const recurso = useRecursoPostulante(consultarMetricas, dias);
  const datos = recurso.datos;
  return (
    <>
      <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Calculando métricas…" />
      {datos && (
        <>
          <dl className="postulante-perfil">
            <dt>Ejecuciones</dt><dd>{datos.ejecuciones.total}</dd>
            {Object.entries(ESTADOS).map(([clave, nombre]) => (
              <div className="admin-par" key={clave}><dt>{nombre}</dt><dd>{datos.ejecuciones.por_estado[clave]}</dd></div>
            ))}
            {Object.entries(TIPOS).map(([clave, nombre]) => (
              <div className="admin-par" key={clave}><dt>{nombre}</dt><dd>{datos.ejecuciones.por_tipo[clave]}</dd></div>
            ))}
            <dt>Duración media</dt><dd>{duracion(datos.duracion_ms.media)}</dd>
            <dt>Duración p95</dt><dd>{duracion(datos.duracion_ms.p95)}</dd>
            <dt>Costo</dt><dd>Desconocido: la aplicación no recibe el precio de cada proveedor.</dd>
          </dl>
          <h3>Llamadas por proveedor</h3>
          {datos.proveedores.length === 0 && <p>No hay llamadas a proveedores en este periodo.</p>}
          <ul className="postulante-lista">
            {datos.proveedores.map((p) => (
              <li className="postulante-bloque" key={p.proveedor}>
                <h4>{p.proveedor}</h4>
                <p>Llamadas: {p.llamadas}. Fallidas: {p.fallidas}. Como respaldo: {p.como_respaldo}.</p>
                <p>Tokens: {p.tokens === null ? 'sin datos' : `${p.tokens} (informados en ${p.llamadas_con_tokens} de ${p.llamadas} llamadas)`}</p>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function PanelMetricas() {
  const [dias, setDias] = useState(30);
  return (
    <>
      <label className="admin-etiqueta" htmlFor="admin-dias">Periodo</label>
      <select id="admin-dias" className="admin-campo" value={dias} onChange={(event) => setDias(Number(event.target.value))}>
        <option value={7}>Últimos 7 días</option>
        <option value={30}>Últimos 30 días</option>
        <option value={90}>Últimos 90 días</option>
      </select>
      <Metricas key={dias} dias={dias} />
    </>
  );
}

function Traza({ datos }) {
  const { ejecucion, eventos } = datos;
  return (
    <div className="postulante-bloque">
      <h3>Traza {ejecucion.trace_id}</h3>
      <p>{TIPOS[ejecucion.tipo]}: {ESTADOS[ejecucion.estado]}{ejecucion.codigo_error ? ` (${ejecucion.codigo_error})` : ''}. {fecha(ejecucion.fecha)}. Duración: {duracion(ejecucion.duracion_ms)}.</p>
      {eventos.length === 0 && <p>Esta ejecución no registró eventos.</p>}
      <ol>
        {eventos.map((e, indice) => (
          <li key={e.orden ?? indice}>
            <strong>{e.agente}</strong>: {e.estado}, intento {e.intento ?? 'sin dato'}, {duracion(e.duracion_ms)}
            {e.proveedor ? `. Proveedor ${e.proveedor}${e.modelo ? ` (${e.modelo})` : ''}` : ''}
            {e.tokens === null ? '' : `. Tokens: ${e.tokens}`}
          </li>
        ))}
      </ol>
    </div>
  );
}

function PanelRegistros() {
  const recurso = useRecursoPostulante(consultarEjecuciones);
  const [buscado, setBuscado] = useState('');
  const [traza, setTraza] = useState(null);
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);

  const abrir = async (traceId) => {
    setError('');
    setTraza(null);
    if (!traceId.trim()) {
      setError('Escribe un identificador de traza.');
      return;
    }
    setOcupado(true);
    try {
      setTraza(await consultarTraza(traceId.trim()));
    } catch (fallo) {
      setError(fallo.message);
    } finally {
      setOcupado(false);
    }
  };

  return (
    <>
      <form onSubmit={(event) => { event.preventDefault(); abrir(buscado); }}>
        <label className="admin-etiqueta" htmlFor="admin-traza">Identificador de traza</label>
        <input id="admin-traza" className="admin-campo" value={buscado} maxLength={64}
          onChange={(event) => setBuscado(event.target.value)} />
        <button type="submit" className="postulante-control postulante-primario" disabled={ocupado}>
          {ocupado ? 'Buscando…' : 'Buscar traza'}
        </button>
      </form>
      {error && <p className="postulante-error" role="alert">{error}</p>}
      <div aria-live="polite">{traza && <Traza datos={traza} />}</div>
      <h3>Ejecuciones recientes</h3>
      <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando ejecuciones…" />
      {recurso.datos && recurso.datos.ejecuciones.length === 0 && <p>Todavía no hay ejecuciones registradas.</p>}
      <ul className="postulante-lista">
        {recurso.datos?.ejecuciones.map((e) => (
          <li className="postulante-fila" key={e.trace_id}>
            <span>{fecha(e.fecha)}. {TIPOS[e.tipo]}: {ESTADOS[e.estado]}</span>
            <button type="button" className="postulante-control" disabled={ocupado}
              aria-label={`Ver traza del ${fecha(e.fecha)}`} onClick={() => abrir(e.trace_id)}>
              Ver traza
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function estadoInvitacion(invitacion, ahora) {
  if (invitacion.revocada) return 'Revocada';
  if (new Date(invitacion.vencimiento) <= ahora) return 'Vencida';
  return invitacion.usos_hechos >= invitacion.usos_maximos ? 'Agotada' : 'Vigente';
}

function PanelInvitaciones() {
  const recurso = useRecursoPostulante(consultarInvitaciones);
  const [ahora] = useState(() => new Date());
  const [copia, setCopia] = useState(null);
  const [form, setForm] = useState({ codigo: '', usos: 1, vence: '' });
  const [porRevocar, setPorRevocar] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const invitaciones = copia || recurso.datos;

  const ejecutar = async (accion, mensaje) => {
    setOcupado(true);
    setError('');
    setAviso('');
    try {
      await accion();
      setAviso(mensaje);
      setCopia(await consultarInvitaciones());
      return true;
    } catch (fallo) {
      setError(fallo.message);
      return false;
    } finally {
      setOcupado(false);
    }
  };

  const crear = async (event) => {
    event.preventDefault();
    const creada = await ejecutar(() => crearInvitacion({
      codigo: form.codigo.trim(),
      usos_maximos: Number(form.usos),
      vencimiento: new Date(form.vence).toISOString(),
    }), 'Invitación creada.');
    if (creada) setForm({ codigo: '', usos: 1, vence: '' });
  };

  const cambiar = (campo) => (event) => setForm((actual) => ({ ...actual, [campo]: event.target.value }));

  return (
    <>
      <form onSubmit={crear}>
        <label className="admin-etiqueta" htmlFor="inv-codigo">Código (mínimo 4 caracteres)</label>
        <input id="inv-codigo" className="admin-campo" required minLength={4} maxLength={128} autoComplete="off"
          value={form.codigo} onChange={cambiar('codigo')} />
        <label className="admin-etiqueta" htmlFor="inv-usos">Usos máximos</label>
        <input id="inv-usos" className="admin-campo" type="number" required min={1} value={form.usos} onChange={cambiar('usos')} />
        <label className="admin-etiqueta" htmlFor="inv-vence">Vence</label>
        <input id="inv-vence" className="admin-campo" type="datetime-local" required value={form.vence} onChange={cambiar('vence')} />
        <button type="submit" className="postulante-control postulante-primario" disabled={ocupado}>
          {ocupado ? 'Guardando…' : 'Crear invitación'}
        </button>
      </form>
      {error && <p className="postulante-error" role="alert">{error}</p>}
      <p className="postulante-aviso" role="status">{aviso}</p>
      <EstadoRecursoPostulante recurso={recurso} mensajeCarga="Cargando invitaciones…" />
      {invitaciones && invitaciones.length === 0 && <p>Todavía no hay invitaciones.</p>}
      <ul className="postulante-lista">
        {invitaciones?.map((invitacion) => (
          <li className="postulante-bloque" key={invitacion.codigo}>
            <h3>{invitacion.codigo}</h3>
            <p>{estadoInvitacion(invitacion, ahora)}. Usos: {invitacion.usos_hechos} de {invitacion.usos_maximos}. Vence: {fecha(invitacion.vencimiento)}.</p>
            {!invitacion.revocada && (porRevocar === invitacion.codigo ? (
              <div role="alertdialog" aria-label={`Confirmar revocación de ${invitacion.codigo}`}>
                <p>El código dejará de servir para registrarse. No se puede reactivar.</p>
                <div className="postulante-acciones">
                  <button type="button" className="postulante-control" autoFocus disabled={ocupado} onClick={() => setPorRevocar('')}>Conservar</button>
                  <button type="button" className="postulante-control postulante-peligro" disabled={ocupado}
                    onClick={async () => {
                      if (await ejecutar(() => revocarInvitacion(invitacion.codigo), 'Invitación revocada.')) setPorRevocar('');
                    }}>
                    Revocar definitivamente
                  </button>
                </div>
              </div>
            ) : (
              <button type="button" className="postulante-control postulante-borde-peligro" onClick={() => setPorRevocar(invitacion.codigo)}>Revocar</button>
            ))}
          </li>
        ))}
      </ul>
    </>
  );
}

const PANELES = { metricas: PanelMetricas, registros: PanelRegistros, invitaciones: PanelInvitaciones, catalogo: CatalogoPanel };

export default function Administracion() {
  const sesion = useRecursoPostulante(consultarSesion);
  const [parametros, setParametros] = useSearchParams();
  const pedida = parametros.get('seccion');
  const seccion = Object.hasOwn(PANELES, pedida) ? pedida : 'metricas';
  const Panel = PANELES[seccion];
  const titulo = SECCIONES.find(([clave]) => clave === seccion)[1];

  return (
    <>
      <AppTopbar />
      <main className="postulante-main">
        <header className="postulante-intro">
          <h1>Administración</h1>
          <p>Solo muestra metadatos de las ejecuciones, nunca el contenido de un CV o una oferta.</p>
        </header>
        <EstadoRecursoPostulante recurso={sesion} mensajeCarga="Comprobando permisos…" />
        {sesion.datos && sesion.datos.rol !== 'administrador' && (
          <p className="postulante-error" role="alert">Acceso reservado a administradores.</p>
        )}
        {sesion.datos?.rol === 'administrador' && (
          <>
            <div className="postulante-acciones" role="group" aria-label="Sección de administración">
              {SECCIONES.map(([clave, nombre]) => (
                <button key={clave} type="button" className="postulante-control" aria-pressed={seccion === clave}
                  onClick={() => setParametros({ seccion: clave })}>
                  {nombre}
                </button>
              ))}
            </div>
            <section className={seccion === 'catalogo' ? 'admin-catalogo' : 'postulante-card'} aria-label={titulo}>
              {seccion !== 'catalogo' && <h2>{titulo}</h2>}
              <Panel />
            </section>
          </>
        )}
      </main>
    </>
  );
}
