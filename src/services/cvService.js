import { apiRequest, getAuthHeaders } from './apiClient';
import { prepararSolicitudAdaptacion } from '../utils/solicitudAdaptacion';

const CHANGE_STATES = new Set(['propuesto', 'aprobado', 'rechazado', 'bloqueado']);
const PROGRESS_STAGES = {
  iniciando: 0,
  analizando: 1,
  reescribiendo: 2,
  verificando: 3,
};

// Informan un reintento o el cambio al proveedor de respaldo sin avanzar de etapa.
const AVISOS_PROGRESO = new Set(['reintento', 'cambio_proveedor']);

const requiredString = (value, label) => {
  if (typeof value !== 'string' || !value.trim()) {
    throw new Error(`La API devolvió un cambio sin ${label}.`);
  }
  return value;
};

const normalizarCambio = (raw) => {
  if (!raw || typeof raw !== 'object') {
    throw new Error('La API devolvió un cambio con formato no válido.');
  }
  const estado = requiredString(raw.estado, 'estado');
  if (!CHANGE_STATES.has(estado)) {
    throw new Error('La API devolvió un estado de cambio no reconocido.');
  }

  return {
    id: requiredString(raw.id, 'identificador'),
    seccion: requiredString(raw.seccion, 'sección'),
    original: requiredString(raw.texto_original, 'texto original'),
    optimizado: requiredString(raw.texto_propuesto, 'texto propuesto'),
    fuente: typeof raw.fuente === 'string' ? raw.fuente : '',
    motivo: typeof raw.motivo === 'string' ? raw.motivo : '',
    nivelFidelidad: typeof raw.nivel_fidelidad === 'number' ? raw.nivel_fidelidad : null,
    razonVerificacion: typeof raw.razon_verificacion === 'string' ? raw.razon_verificacion : '',
    estado,
  };
};

export const normalizarAdaptacion = (raw) => {
  if (
    !raw ||
    typeof raw !== 'object' ||
    typeof raw.adaptacion_id !== 'string' ||
    !raw.adaptacion_id ||
    typeof raw.cv?.nombre_archivo !== 'string' ||
    !Array.isArray(raw.resultado?.cambios)
  ) {
    throw new Error('La API devolvió una adaptación con formato no válido.');
  }

  return {
    adaptacionId: raw.adaptacion_id,
    nombreArchivo: raw.cv.nombre_archivo,
    puesto: typeof raw.resultado.puesto_detectado === 'string'
      ? raw.resultado.puesto_detectado
      : '',
    cambios: raw.resultado.cambios.map(normalizarCambio),
    explicacion: raw.explicacion ?? null,
    preguntas: Array.isArray(raw.preguntas) ? raw.preguntas : [],
    rigor: raw.opciones?.rigor ?? 'moderado',
    redaccionesDisponibles: raw.redacciones_disponibles ?? 0,
    ubicaciones: Array.isArray(raw.ubicaciones) ? raw.ubicaciones : [],
  };
};

const parseSseEvent = (rawEvent) => {
  const data = rawEvent
    .split(/\r?\n/)
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart())
    .join('\n');
  if (!data) return null;

  try {
    return JSON.parse(data);
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error('La API envió un evento de progreso no válido.', { cause: error });
    }
    throw error;
  }
};

export const ejecutarOptimizacionCV = async ({ solicitud, onProgress, signal }) => {
  const { adaptacionBaseId, respuestas } = solicitud;
  const headers = getAuthHeaders();
  const path = adaptacionBaseId
    ? `/api/v1/adaptaciones/${encodeURIComponent(adaptacionBaseId)}/respuestas`
    : '/api/v1/adaptaciones';
  const body = adaptacionBaseId ? JSON.stringify({ respuestas }) : prepararSolicitudAdaptacion(solicitud);
  if (adaptacionBaseId) headers['Content-Type'] = 'application/json';
  const response = await apiRequest(path, { method: 'POST', headers, body, signal });
  if (!response.body) {
    throw new Error('La API no abrió el flujo de progreso.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let completed = null;

  const processEvent = (rawEvent) => {
    const payload = parseSseEvent(rawEvent);
    if (!payload) return;
    if (payload.status === 'error') {
      throw new Error(
        typeof payload.message === 'string'
          ? payload.message
          : 'No se pudo completar la adaptación del CV.',
      );
    }

    if (payload.status === 'completado') {
      if (
        typeof payload.adaptacion_id !== 'string' ||
        !payload.adaptacion_id ||
        !payload.resultado ||
        !Array.isArray(payload.resultado.cambios)
      ) {
        throw new Error('La API terminó sin devolver una adaptación válida.');
      }
      completed = { adaptacionId: payload.adaptacion_id };
      onProgress?.({
        stage: 4,
        status: payload.status,
        message: 'La propuesta está lista para revisar.',
      });
      return;
    }

    if (AVISOS_PROGRESO.has(payload.status)) {
      onProgress?.({ status: payload.status, aviso: typeof payload.message === 'string' ? payload.message : '' });
      return;
    }

    const stage = PROGRESS_STAGES[payload.status];
    if (stage === undefined) {
      throw new Error('La API envió un estado de progreso no reconocido.');
    }
    onProgress?.({
      stage,
      status: payload.status,
      message: typeof payload.message === 'string' ? payload.message : '',
    });
  };

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const events = buffer.split(/\r?\n\r?\n/);
    buffer = events.pop() || '';
    events.forEach(processEvent);

    if (done) {
      if (buffer.trim()) processEvent(buffer);
      break;
    }
  }

  if (!completed) {
    throw new Error('La conexión terminó antes de recibir la propuesta.');
  }
  return completed;
};

const leerJson = async (response, errorMessage) => {
  try {
    return await response.json();
  } catch (error) {
    if (error instanceof SyntaxError) throw new Error(errorMessage, { cause: error });
    throw error;
  }
};

export const consultarAdaptacion = async (adaptacionId, signal) => {
  const response = await apiRequest(
    `/api/v1/adaptaciones/${encodeURIComponent(adaptacionId)}`,
    { headers: getAuthHeaders(), signal },
  );
  return normalizarAdaptacion(
    await leerJson(response, 'La API devolvió una adaptación no válida.'),
  );
};

export const decidirCambio = async (adaptacionId, cambioId, estado) => {
  if (!['aprobado', 'rechazado'].includes(estado)) {
    throw new Error('La decisión seleccionada no es válida.');
  }
  const response = await apiRequest(
    `/api/v1/adaptaciones/${encodeURIComponent(adaptacionId)}/cambios/${encodeURIComponent(cambioId)}`,
    {
      method: 'PATCH',
      headers: {
        ...getAuthHeaders(),
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ estado }),
    },
  );
  return normalizarCambio(
    await leerJson(response, 'La API devolvió una decisión no válida.'),
  );
};

export const ubicarCambio = async (adaptacionId, cambioId, ubicacion) => {
  const response = await apiRequest(
    `/api/v1/adaptaciones/${encodeURIComponent(adaptacionId)}/cambios/${encodeURIComponent(cambioId)}/ubicacion`,
    {
      method: 'PUT',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ ubicacion }),
    },
  );
  return normalizarAdaptacion(
    await leerJson(response, 'La API devolvió una adaptación no válida.'),
  );
};

export const redactarRespuestas = async (adaptacionId, respuestas) => {
  const response = await apiRequest(
    `/api/v1/adaptaciones/${encodeURIComponent(adaptacionId)}/redactar`,
    {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ respuestas }),
    },
  );
  return normalizarAdaptacion(
    await leerJson(response, 'La API devolvió una adaptación no válida.'),
  );
};

/** `seleccion` es `base:<estilo>` o el identificador de una plantilla del catálogo. */
export const exportarAdaptacion = async (adaptacionId, formato, seleccion) => {
  if (!['pdf', 'docx'].includes(formato)) {
    throw new Error('Selecciona PDF o DOCX para exportar.');
  }
  const response = await apiRequest(
    `/api/v1/adaptaciones/${encodeURIComponent(adaptacionId)}/exportar`,
    {
      method: 'POST',
      headers: {
        ...getAuthHeaders(),
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        formato,
        ...(seleccion.startsWith('base:')
          ? { plantilla: seleccion.slice(5) }
          : { plantilla_id: seleccion }),
      }),
    },
  );
  const disposition = response.headers.get('Content-Disposition') || '';
  const encodedName = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const quotedName = disposition.match(/filename="?([^";]+)"?/i)?.[1];
  const nombreArchivo = encodedName
    ? decodeURIComponent(encodedName)
    : quotedName || `cv-optimizado.${formato}`;

  return { blob: await response.blob(), nombreArchivo };
};
