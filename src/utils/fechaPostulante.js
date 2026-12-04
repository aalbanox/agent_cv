const formatoFecha = new Intl.DateTimeFormat('es-PE', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

export default function fechaPostulante(valor) {
  if (!valor) return 'Fecha sin registrar';
  // SQLite puede devolver una fecha UTC sin indicar la zona horaria.
  const fecha = new Date(/Z$|[+-]\d{2}:?\d{2}$/i.test(valor) ? valor : `${valor}Z`);
  return Number.isNaN(fecha.getTime()) ? 'Fecha sin registrar' : formatoFecha.format(fecha);
}
