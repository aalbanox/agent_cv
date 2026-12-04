export function segundosHastaRenovacion(ahoraServidor, renovacion, transcurridoMs = 0) {
  const diferencia = Date.parse(renovacion) - Date.parse(ahoraServidor);
  return Math.max(0, Math.ceil((diferencia - Math.max(0, transcurridoMs)) / 1000));
}

export function formatearCuentaRegresiva(segundos) {
  const horas = Math.floor(segundos / 3600);
  const minutos = Math.floor((segundos % 3600) / 60);
  return [horas, minutos, segundos % 60].map((valor) => String(valor).padStart(2, '0')).join(':');
}
