import { useEffect, useState } from 'react';
import { consultarUsoDiario, EVENTO_USO_DIARIO } from '../services/usoDiarioService';
import { segundosHastaRenovacion } from '../utils/cuentaRegresiva';
import useRecursoPostulante from './useRecursoPostulante';

export default function useUsoDiario() {
  const { datos, cargando, recargar } = useRecursoPostulante(consultarUsoDiario);
  const [reloj, setReloj] = useState(() => performance.now());

  useEffect(() => {
    window.addEventListener(EVENTO_USO_DIARIO, recargar);
    window.addEventListener('focus', recargar);
    return () => {
      window.removeEventListener(EVENTO_USO_DIARIO, recargar);
      window.removeEventListener('focus', recargar);
    };
  }, [recargar]);

  useEffect(() => {
    if (!datos) return undefined;
    const pulso = window.setInterval(() => setReloj(performance.now()), 250);
    const espera = segundosHastaRenovacion(datos.ahora, datos.renueva, performance.now() - datos.recibidoEn);
    const renovar = window.setTimeout(recargar, espera * 1000 + 150);
    return () => {
      window.clearInterval(pulso);
      window.clearTimeout(renovar);
    };
  }, [datos, recargar]);

  const segundos = datos ? segundosHastaRenovacion(datos.ahora, datos.renueva, reloj - datos.recibidoEn) : null;
  return { datos, cargando, segundos, recargar };
}
