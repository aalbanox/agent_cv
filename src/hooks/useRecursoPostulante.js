import { useCallback, useEffect, useState } from 'react';

export default function useRecursoPostulante(cargar, argumento) {
  const [resultado, setResultado] = useState({ datos: null, error: null, cargando: true });
  const [intento, setIntento] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    Promise.resolve()
      .then(() => {
        if (!controller.signal.aborted) return cargar(argumento, controller.signal);
      })
      .then((datos) => {
        if (!controller.signal.aborted) setResultado({ datos, error: null, cargando: false });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setResultado({ datos: null, error, cargando: false });
      });
    return () => controller.abort();
  }, [cargar, argumento, intento]);

  const recargar = useCallback(() => {
    setResultado({ datos: null, error: null, cargando: true });
    setIntento((valor) => valor + 1);
  }, []);

  return { ...resultado, recargar };
}
