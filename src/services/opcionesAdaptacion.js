import { apiRequest, getAuthHeaders } from './apiClient';

export const OPCIONES = {
  rigor: [['moderado', 'Moderado'], ['estricto', 'Estricto']],
  longitud: [['original', 'Similar al original'], ['corta', 'Corta'], ['detallada', 'Detallada']],
  idioma: [['es', 'Español'], ['en', 'Inglés']],
  tono: [['neutro', 'Neutro'], ['formal', 'Formal'], ['directo', 'Directo']],
  enfasis: [['equilibrado', 'Equilibrado'], ['experiencia', 'Experiencia'], ['habilidades', 'Habilidades'], ['proyectos', 'Proyectos'], ['formacion', 'Formación']],
  nivel_puesto: [['sin_especificar', 'Sin especificar'], ['practicante', 'Practicante'], ['junior', 'Junior'], ['semi_senior', 'Semi sénior'], ['senior', 'Sénior']],
};

async function leerLista(path, signal) {
  const respuesta = await apiRequest(path, { headers: getAuthHeaders(), signal });
  return respuesta.json();
}

export function listarCVGuardados(_, signal) {
  return leerLista('/api/v1/cvs', signal);
}

export async function listarOfertasGuardadas(_, signal) {
  let ofertas;
  try {
    const datos = await leerLista('/api/v1/ofertas', signal);
    ofertas = Array.isArray(datos) ? datos : datos.ofertas;
  } catch (error) {
    if (error.status !== 404) throw error;
    const historial = await leerLista('/api/v1/adaptaciones', signal);
    ofertas = historial.adaptaciones.map(({ oferta }) => oferta);
  }
  const unicas = new Map();
  for (const oferta of ofertas) {
    const id = oferta.id ?? oferta.oferta_id;
    if (!id || unicas.has(id)) continue;
    const nombre = oferta.puesto?.trim() || oferta.texto?.trim().slice(0, 80) || 'Oferta guardada';
    unicas.set(id, { id, nombre: oferta.empresa ? `${nombre} · ${oferta.empresa}` : nombre });
  }
  return [...unicas.values()];
}

export async function listarCarreras(_, signal) {
  try {
    const datos = await leerLista('/api/v1/carreras', signal);
    const carreras = Array.isArray(datos) ? datos : datos.carreras;
    return carreras.map(({ id, carrera_id, nombre }) => ({ id: id ?? carrera_id, nombre }));
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
}
