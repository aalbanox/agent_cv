import test from 'node:test';
import assert from 'node:assert/strict';
import { formatearCuentaRegresiva, segundosHastaRenovacion } from '../src/utils/cuentaRegresiva.js';

test('el contador usa la hora del servidor y no queda negativo al renovar', () => {
  const ahora = '2026-12-04T20:17:44-05:00';
  const renueva = '2026-12-05T05:00:00Z';
  assert.equal(formatearCuentaRegresiva(segundosHastaRenovacion(ahora, renueva)), '03:42:16');
  assert.equal(formatearCuentaRegresiva(segundosHastaRenovacion(ahora, renueva, 1000)), '03:42:15');
  assert.equal(formatearCuentaRegresiva(segundosHastaRenovacion(ahora, renueva, 4 * 60 * 60 * 1000)), '00:00:00');
});
