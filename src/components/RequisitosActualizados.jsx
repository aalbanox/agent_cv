import useRecursoPostulante from '../hooks/useRecursoPostulante';
import { consultarAdaptacion } from '../services/cvService';
import DetalleRequisitos from './DetalleRequisitos';

export default function RequisitosActualizados({ adaptacion }) {
  const recurso = useRecursoPostulante(consultarAdaptacion, adaptacion.adaptacionId);
  return (
    <DetalleRequisitos
      explicacion={recurso.datos?.explicacion ?? { inicial: adaptacion.explicacion?.inicial }}
      pendiente={false}
      actualizando={recurso.cargando}
      error={recurso.error?.message}
      reintentar={recurso.recargar}
    />
  );
}
