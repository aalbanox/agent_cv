const CAMPOS = {
  archivo: 'Archivo',
  cv_archivo: 'Archivo de CV',
  cv_id: 'CV',
  oferta_texto: 'Oferta',
  oferta_id: 'Oferta guardada',
  carrera_id: 'Carrera',
  respuestas: 'Respuestas',
  texto: 'Texto',
  formato: 'Formato',
  idioma: 'Idioma',
  longitud: 'Longitud',
  rigor: 'Rigor',
  nombre: 'Nombre',
  correo: 'Correo',
  contrasena: 'Contraseña',
  codigo_invitacion: 'Código de invitación',
};

function detalleCampo({ loc, type, ctx }) {
  const campo = [...(loc || [])].reverse().map((parte) => CAMPOS[parte]).find(Boolean);
  if (!campo) return '';
  if (type === 'missing') return `${campo}: completa este campo.`;
  if (type === 'string_too_long' && ctx?.max_length) return `${campo}: máximo ${ctx.max_length} caracteres.`;
  if (type === 'string_too_short' && ctx?.min_length) return `${campo}: mínimo ${ctx.min_length} caracteres.`;
  return `${campo}: revisa el valor ingresado.`;
}

export function mensajeErrorApi(estado, cuerpo) {
  const mensaje = [cuerpo?.error?.mensaje, cuerpo?.detail, cuerpo?.message]
    .find((valor) => typeof valor === 'string' && valor.trim());
  if (estado === 422 && Array.isArray(cuerpo?.detail)) {
    const campos = [...new Set(cuerpo.detail.map(detalleCampo).filter(Boolean))];
    return campos.join(' ') || 'Revisa los datos ingresados e inténtalo de nuevo.';
  }
  if (estado === 429) {
    return mensaje && mensaje !== 'Too Many Requests'
      ? mensaje
      : 'Llegaste al límite de solicitudes. Espera antes de volver a intentarlo.';
  }
  return mensaje || (estado === 422
    ? 'Revisa los datos ingresados e inténtalo de nuevo.'
    : `La API respondió con el código ${estado}.`);
}
