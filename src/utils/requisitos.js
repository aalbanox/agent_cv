export const FUENTE_DECLARADA = 'Declaración del postulante';

export const ESTADOS_REQUISITO = {
  cumple: 'Cumple',
  parcial: 'Parcial',
  por_debajo: 'Por debajo de lo solicitado',
  sin_evidencia: 'Sin evidencia',
  indeterminado: 'Indeterminado',
  con_menciones: 'Mencionado en parte',
  declarado: 'Declarado por ti',
};

export function claveRequisito({ tipo, dimension, termino }) {
  return JSON.stringify([tipo, dimension, termino]);
}

export function emparejarRequisitos(inicial = [], final = []) {
  const pares = new Map();
  for (const [lado, lista] of [['antes', inicial], ['despues', final]]) {
    for (const requisito of lista) {
      const clave = claveRequisito(requisito);
      const par = pares.get(clave) ?? { clave, termino: requisito.termino, tipo: requisito.tipo };
      par[lado] = requisito;
      pares.set(clave, par);
    }
  }
  return [...pares.values()];
}
