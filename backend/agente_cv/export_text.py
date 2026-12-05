"""Transformaciones deterministas del texto enmascarado antes de exportar."""
from agente_cv.adapters.maquetado import ubicaciones
from agente_cv.adapters.parser import detect_sections

# Cambios nacidos de una respuesta de la persona: no sustituyen texto, se añaden.
FUENTE_DECLARADA = 'Declaración del postulante'
SECCION_DECLARADA = 'Información adicional'
_ENCABEZADOS = {'es': 'INFORMACIÓN ADICIONAL', 'en': 'ADDITIONAL INFORMATION'}


def es_declarado(cambio) -> bool:
    return cambio.fuente == FUENTE_DECLARADA


def apply_approved(texto: str, cambios, *, rigor: str = 'moderado', idioma: str = 'es') -> str:
    if rigor not in {'moderado', 'estricto'}:
        raise ValueError('Rigor desconocido.')
    limit = 0 if rigor == 'estricto' else 1
    spans = []
    anexos = []
    for c in cambios:
        if c.estado not in {'aprobado', 'rechazado', 'bloqueado'}:
            raise ValueError('Todavía hay cambios sin decidir (RN08).')
        if c.estado != 'aprobado':
            continue
        if c.nivel_fidelidad not in range(limit+1) or not c.fuente.strip():
            raise ValueError('El cambio aprobado no cumple las reglas de fidelidad.')
        if es_declarado(c):
            anexos.append((c.seccion, f'- {c.texto_propuesto}'))
            continue
        old = c.texto_original
        if not old or texto.count(old) != 1:
            raise ValueError('El fragmento original no existe o es ambiguo; revisar la propuesta.')
        start = texto.index(old)
        spans.append((start, start+len(old), c.texto_propuesto))
    spans.sort()
    if any(a[1] > b[0] for a,b in zip(spans, spans[1:])):
        raise ValueError('Hay cambios aprobados que se superponen.')
    for start, end, new in reversed(spans):
        texto = texto[:start] + new + texto[end:]
    return _anadir(texto, anexos, idioma) if anexos else texto


def _anadir(texto: str, anexos: list[tuple[str, str]], idioma: str) -> str:
    """Pone cada línea declarada al final de su lugar; sin lugar, en una sección aparte."""
    lugares = ubicaciones(texto)
    lineas = texto.split('\n')
    colocadas: dict[int, list[str]] = {}
    sueltas = []
    for lugar, linea in sorted(anexos):
        if lugar in lugares:
            colocadas.setdefault(lugares[lugar], []).append(linea)
        else:
            sueltas.append(linea)
    for indice in sorted(colocadas, reverse=True):
        lineas[indice + 1:indice + 1] = colocadas[indice]
    if sueltas:
        lineas += ['', _ENCABEZADOS.get(idioma, _ENCABEZADOS['es']), *sueltas]
    return '\n'.join(lineas)


def reordenar_secciones(texto: str, orden: list[str]) -> str:
    """Mueve secciones completas según la plantilla; no añade ni quita líneas.

    Lo anterior al primer encabezado se mantiene arriba. Las secciones que la
    plantilla no menciona conservan su orden relativo, después de las demás.
    """
    if not orden:
        return texto
    cabecera: list[str] = []
    bloques: list[tuple[str, list[str]]] = []
    for linea in texto.splitlines():
        detectada = detect_sections(linea)
        if detectada:
            bloques.append((detectada[0], [linea]))
        elif bloques:
            bloques[-1][1].append(linea)
        else:
            cabecera.append(linea)
    posicion = {nombre: indice for indice, nombre in enumerate(orden)}
    bloques.sort(key=lambda bloque: posicion.get(bloque[0], len(orden)))
    return '\n'.join(cabecera + [linea for _, lineas in bloques for linea in lineas])
