const MAX_FILE_SIZE = 5 * 1024 * 1024;
const ALLOWED_EXTENSIONS = ['pdf', 'docx'];

const LEGACY_STATE_MAP = {
  pendiente: 'propuesto',
  aceptado: 'aprobado',
  descartado: 'rechazado',
};

const VALID_CHANGE_STATES = new Set(['propuesto', 'aprobado', 'rechazado', 'bloqueado']);

const getApiBaseUrl = () => {
  const configured = import.meta?.env?.VITE_API_URL;
  return typeof configured === 'string' ? configured.trim().replace(/\/+$/, '') : '';
};

export const normalizarEstadoCambio = (estado) => {
  if (VALID_CHANGE_STATES.has(estado)) return estado;
  return LEGACY_STATE_MAP[estado] || 'propuesto';
};

export const normalizarCambio = (raw, index = 0) => {
  const textoOriginal =
    typeof raw?.texto_original === 'string'
      ? raw.texto_original
      : typeof raw?.original === 'string'
        ? raw.original
        : '';
  const textoPropuesto =
    typeof raw?.texto_propuesto === 'string'
      ? raw.texto_propuesto
      : typeof raw?.optimizado === 'string'
        ? raw.optimizado
        : '';
  const nivel =
    typeof raw?.nivel_fidelidad === 'number' && raw.nivel_fidelidad >= 0 && raw.nivel_fidelidad <= 3
      ? raw.nivel_fidelidad
      : 1;

  return {
    id: typeof raw?.id === 'string' && raw.id ? raw.id : `cambio-${index + 1}`,
    seccion: typeof raw?.seccion === 'string' && raw.seccion ? raw.seccion : 'General',
    texto_original: textoOriginal,
    texto_propuesto: textoPropuesto,
    fuente: typeof raw?.fuente === 'string' && raw.fuente ? raw.fuente : 'Sección del CV',
    motivo: typeof raw?.motivo === 'string' ? raw.motivo : '',
    nivel_fidelidad: nivel,
    estado: normalizarEstadoCambio(raw?.estado),
    razon_verificacion: typeof raw?.razon_verificacion === 'string' ? raw.razon_verificacion : '',
  };
};

export const normalizarResultadoOptimizacion = (raw) => {
  const rawCambios = Array.isArray(raw?.cambios)
    ? raw.cambios
    : Array.isArray(raw?.sugerencias)
      ? raw.sugerencias
      : [];

  return {
    puesto_detectado:
      typeof raw?.puesto_detectado === 'string'
        ? raw.puesto_detectado
        : typeof raw?.puestoDetectado === 'string'
          ? raw.puestoDetectado
          : 'Perfil Objetivo',
    puntaje_ats:
      typeof raw?.puntaje_ats === 'number'
        ? raw.puntaje_ats
        : typeof raw?.puntajeATS === 'number'
          ? raw.puntajeATS
          : 92,
    modoDemo: Boolean(raw?.modoDemo),
    cambios: rawCambios.map((item, index) => normalizarCambio(item, index)),
  };
};

export const crearResultadoDemo = () =>
  normalizarResultadoOptimizacion({
    puesto_detectado: 'Perfil Objetivo',
    puntaje_ats: 92,
    modoDemo: true,
    cambios: [
      {
        id: 'cambio-1',
        seccion: 'Experiencia',
        texto_original: 'Responsable de preparar reportes semanales de ventas.',
        texto_propuesto: 'Automaticé reportes semanales de ventas reduciendo su tiempo de preparación.',
        fuente: 'Sección Experiencia del CV',
        motivo: 'Destaca una acción concreta orientada a eficiencia.',
        nivel_fidelidad: 1,
        estado: 'propuesto',
      },
      {
        id: 'cambio-2',
        seccion: 'Logros',
        texto_original: 'Colaboré con el equipo para mejorar la atención al cliente.',
        texto_propuesto: 'Coordiné mejoras en la atención al cliente junto al equipo operativo.',
        fuente: 'Sección Logros del CV',
        motivo: 'Refuerza liderazgo y claridad sin añadir métricas no verificadas.',
        nivel_fidelidad: 0,
        estado: 'propuesto',
      },
      {
        id: 'cambio-3',
        seccion: 'Habilidades',
        texto_original: 'Conocimientos de análisis y visualización de datos.',
        texto_propuesto: 'Análisis y visualización de datos aplicados a tableros de seguimiento.',
        fuente: 'Sección Habilidades del CV',
        motivo: 'Incluye vocabulario alineado con filtros ATS.',
        nivel_fidelidad: 1,
        estado: 'propuesto',
      },
    ],
  });

export const iniciarOptimizacionCV = async (archivoCV, ofertaTexto, ofertaUrl) => {
  if (
    !archivoCV ||
    typeof archivoCV.name !== 'string' ||
    typeof archivoCV.size !== 'number' ||
    !Number.isFinite(archivoCV.size) ||
    archivoCV.size < 0
  ) {
    throw new Error('Selecciona un archivo de CV.');
  }

  const extension = archivoCV.name.split('.').pop().toLowerCase();
  if (!ALLOWED_EXTENSIONS.includes(extension)) {
    throw new Error('El archivo debe ser PDF o DOCX.');
  }

  if (archivoCV.size > MAX_FILE_SIZE) {
    throw new Error('El archivo no puede superar los 5 MB.');
  }

  const cleanOfertaTexto = typeof ofertaTexto === 'string' ? ofertaTexto.trim() : '';
  const cleanOfertaUrl = typeof ofertaUrl === 'string' ? ofertaUrl.trim() : '';
  if (!cleanOfertaTexto && !cleanOfertaUrl) {
    throw new Error('Pega la descripción de la oferta o introduce su enlace.');
  }

  if (cleanOfertaUrl) {
    try {
      const url = new URL(cleanOfertaUrl);
      if (url.protocol !== 'http:' && url.protocol !== 'https:') {
        throw new Error();
      }
    } catch {
      throw new Error('Introduce un enlace válido que comience con http:// o https://.');
    }
  }

  return {
    trabajoId: `job-${Date.now()}`,
    nombreArchivo: archivoCV.name,
    ofertaTexto: cleanOfertaTexto || `Vacante en ${cleanOfertaUrl}`,
    ofertaUrl: cleanOfertaUrl,
  };
};

export const ejecutarOptimizacionCV = async ({ trabajo, onStage, signal }) => {
  const apiUrl = getApiBaseUrl();
  const canCallApi = Boolean(apiUrl && typeof trabajo?.cvTexto === 'string' && trabajo.cvTexto.trim());

  if (canCallApi) {
    const token = typeof localStorage !== 'undefined' ? localStorage.getItem('token') : '';
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;

    const response = await fetch(`${apiUrl}/api/adaptar`, {
      method: 'POST',
      headers,
      signal,
      body: JSON.stringify({
        cv_texto: trabajo.cvTexto,
        oferta_texto: trabajo.ofertaTexto || '',
      }),
    });

    if (!response.ok || !response.body) {
      throw new Error('No se pudo conectar con el servicio de adaptación.');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const events = buffer.split('\n\n');
      buffer = events.pop() || '';

      for (const rawEvent of events) {
        const dataLine = rawEvent
          .split('\n')
          .find((line) => line.startsWith('data: '));
        if (!dataLine) continue;
        const payload = JSON.parse(dataLine.slice(6));
        if (payload.status === 'error') {
          throw new Error(payload.message || 'Error procesando el CV.');
        }
        if (payload.status === 'completado' && payload.resultado) {
          onStage?.(4);
          return normalizarResultadoOptimizacion({ ...payload.resultado, modoDemo: false });
        }
        const stageMap = { iniciando: 0, analizando: 1, reescribiendo: 2, verificando: 3 };
        if (payload.status in stageMap) {
          onStage?.(stageMap[payload.status]);
        }
      }
    }
  }

  for (let etapa = 1; etapa <= 4; etapa += 1) {
    if (signal?.aborted) {
      throw new DOMException('Abortado', 'AbortError');
    }
    await new Promise((resolve) => setTimeout(resolve, 650));
    onStage?.(etapa);
  }

  return crearResultadoDemo();
};
