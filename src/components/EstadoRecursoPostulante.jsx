export default function EstadoRecursoPostulante({ recurso, mensajeCarga }) {
  if (recurso.cargando) return <p role="status">{mensajeCarga}</p>;
  if (!recurso.error) return null;

  return (
    <div className="postulante-error" role="alert">
      <p>{recurso.error.message}</p>
      <button className="postulante-control" type="button" onClick={recurso.recargar}>Reintentar</button>
    </div>
  );
}
