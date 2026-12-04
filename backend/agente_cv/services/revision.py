"""N5: revisión determinista de texto; no corrige ni cambia el CV."""
import re
from agente_cv.adapters.parser import detect_sections

LIMITACIONES = ('Solo reglas básicas de espacios, puntuación repetida y estructura textual. '
                'No revisa palabras contra un diccionario, tildes, gramática, nombres propios, '
                'ni garantiza compatibilidad ATS o diseño del archivo.')


def revisar(texto: str) -> dict:
    errores, recomendaciones = [], []
    def agregar(lista, codigo, mensaje, linea=None):
        lista.append({'codigo': codigo, 'mensaje': mensaje, 'linea': linea})
    if not texto.strip():
        agregar(errores, 'TEXTO_VACIO', 'El documento no contiene texto.')
    for numero, linea in enumerate(texto.splitlines(), 1):
        if re.search(r'(?<=\S)[ \t]{2,}(?=\S)', linea):
            agregar(errores, 'ESPACIOS_REPETIDOS', 'Hay espacios consecutivos entre elementos.', numero)
        if re.search(r'\s+[,;]', linea):
            agregar(errores, 'ESPACIO_PUNTUACION', 'Hay un espacio antes de una coma o punto y coma.', numero)
        if re.search(r'[,;]{2,}', linea):
            agregar(errores, 'PUNTUACION_REPETIDA', 'Hay comas o puntos y coma repetidos.', numero)
    secciones = [s for s in detect_sections(texto) if s != 'contacto']
    if not secciones:
        agregar(recomendaciones, 'SIN_SECCIONES', 'Usa encabezados de sección reconocibles para facilitar la lectura ATS.')
    for seccion, nombre in [('experiencia', 'Experiencia'), ('educacion', 'Educación'), ('habilidades', 'Habilidades')]:
        if seccion not in secciones:
            agregar(recomendaciones, 'SECCION_' + seccion.upper(), f'Considera una sección de {nombre} si tienes datos reales pertinentes.')
    if any(len(linea) > 160 for linea in texto.splitlines()):
        agregar(recomendaciones, 'LINEAS_LARGAS', 'Considera dividir los párrafos largos en frases o viñetas claras.')
    if any('|' in linea for linea in texto.splitlines()):
        agregar(recomendaciones, 'SEPARADORES', 'Revisa separadores y posibles columnas; prefiere un formato lineal ATS.')
    return {'errores': errores, 'recomendaciones': recomendaciones, 'limitaciones': LIMITACIONES}
