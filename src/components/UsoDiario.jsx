import { formatearCuentaRegresiva } from '../utils/cuentaRegresiva';

export default function UsoDiario({ uso }) {
  const { datos, cargando, segundos, recargar } = uso;
  return (
    <section className="app-uso-diario" aria-label="Uso diario">
      <div className="app-uso-encabezado">
        <span>Uso diario</span>
        {datos && <strong>{datos.usadas} de {datos.limite}</strong>}
      </div>
      {datos ? (
        <>
          <progress max={datos.limite} value={datos.usadas} aria-label="Adaptaciones utilizadas hoy" />
          <p>{segundos > 0 ? `Se renueva en ${formatearCuentaRegresiva(segundos)}` : 'Renovando el cupo…'}</p>
        </>
      ) : cargando ? (
        <p role="status">Consultando el cupo…</p>
      ) : (
        <button type="button" onClick={recargar}>Reintentar consulta del cupo</button>
      )}
    </section>
  );
}
