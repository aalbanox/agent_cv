import test from 'node:test';
import assert from 'node:assert/strict';
import { prepararSolicitudAdaptacion } from '../src/utils/solicitudAdaptacion.js';
import { mensajeErrorApi } from '../src/utils/erroresApi.js';
import { emparejarRequisitos } from '../src/utils/requisitos.js';

test('envía documentos guardados, opciones y carrera en multipart', () => {
  const formulario = prepararSolicitudAdaptacion({
    cvId: 'cv-1',
    ofertaId: 'oferta-1',
    opciones: { rigor: 'estricto', idioma: 'en', longitud: 'corta', carrera_id: 'carrera-1', ajeno: 'ignorado' },
  });
  assert.deepEqual(Object.fromEntries(formulario), {
    cv_id: 'cv-1', oferta_id: 'oferta-1', rigor: 'estricto',
    longitud: 'corta', idioma: 'en', carrera_id: 'carrera-1',
  });
});

test('mantiene la carga con archivo nuevo y oferta escrita', () => {
  const archivo = new File(['contenido sintético'], 'cv-prueba.docx');
  const formulario = prepararSolicitudAdaptacion({ archivoCV: archivo, ofertaTexto: '  Oferta de prueba  ' });
  assert.equal(formulario.get('cv_archivo').name, 'cv-prueba.docx');
  assert.equal(formulario.get('oferta_texto'), 'Oferta de prueba');
  assert.throws(() => prepararSolicitudAdaptacion({ archivoCV: archivo, cvId: 'otro', ofertaId: 'x' }), /archivo o un CV/);
  assert.throws(() => prepararSolicitudAdaptacion({ cvId: 'x', ofertaId: 'x', ofertaTexto: 'doble' }), /oferta guardada/);
});

test('traduce la validación y conserva los mensajes legibles de cupo', () => {
  assert.equal(mensajeErrorApi(422, {
    detail: [{ loc: ['body', 'respuestas', 0, 'texto'], type: 'string_too_long', ctx: { max_length: 2000 } }],
  }), 'Texto: máximo 2000 caracteres.');
  assert.match(mensajeErrorApi(429, { detail: 'Too Many Requests' }), /límite de solicitudes/);
  assert.equal(mensajeErrorApi(429, { error: { mensaje: 'Cupo diario agotado.' } }), 'Cupo diario agotado.');
});

test('empareja requisitos por identidad y conserva la falta de evidencia', () => {
  const python = { termino: 'Python', tipo: 'obligatorio', dimension: 'habilidad' };
  const sql = { termino: 'SQL', tipo: 'deseable', dimension: 'habilidad' };
  const resultado = emparejarRequisitos([{ ...python, estado: 'sin_evidencia' }], [
    { ...sql, estado: 'indeterminado' }, { ...python, estado: 'cumple' },
  ]);
  assert.equal(resultado[0].antes.estado, 'sin_evidencia');
  assert.equal(resultado[0].despues.estado, 'cumple');
  assert.equal(resultado[1].antes, undefined);
  assert.equal(resultado[1].despues.estado, 'indeterminado');
});
