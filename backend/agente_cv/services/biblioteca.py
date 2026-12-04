"""N3: anonimización irreversible; no se consulta ni se genera un mapa reversible."""
import re
import unicodedata

from agente_cv.adapters.parser import detect_sections

AVISO = ('La anonimización automática puede ser incompleta. Revisa el texto completo y '
         'elimina cualquier dato identificable antes de aprobar. Una vez publicado, '
         'el ejemplo no se puede retirar, incluso si borras tu cuenta.')

# Se elimina la línea completa para no conservar el contexto de contacto.
CONTACTO = re.compile(
    r'@|\b(?:https?://|ftp://|www\.)|\b[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|edu|pe|io|dev|me|gov|info|co|es|ai|app|invalid|test|example)(?:\b|/)|'
    r'(?<!\d)(?:\+?\d[\s().-]*){7,}(?!\d)|'
    r'\b(?:dni|pasaporte|passport|documento(?: de identidad)?|carnet|carne|ruc|'
    r'direccion|domicilio|address|telefono|celular|movil|whatsapp|e-mail|email|correo|'
    r'linkedin|github|contacto|contact|nombre completo|full name|apellidos?|'
    r'fecha de nacimiento|referencias personales|calle|avenida|av\.|jr\.|jiron|'
    r'urbanizacion|urb|manzana|mz|lote|street|road|postal|zip code)\b|\b(?:av|jr|urb|mz)\.\s|\b(?:direccion|domicilio|nombre|name)\s*:', re.I)


def _normalizar(texto: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', texto.casefold())
                   if not unicodedata.combining(c) and unicodedata.category(c) != 'Cf')


def anonimizar(texto: str, nombre: str, correo: str, terminos: list[str]) -> str:
    # También se retiran componentes del nombre de cuenta, aunque estén separados.
    privados = [nombre, correo, *re.findall(r'[^\W\d_]+', nombre)]
    privados = [_normalizar(t.strip()) for t in privados if t.strip()]
    patrones = [re.compile(r'(?<!\w)' + re.escape(t) + r'(?!\w)') for t in privados]
    lineas = []
    seccion = None
    contenido = False
    for linea in texto.splitlines():
        encabezado = detect_sections(linea)
        if encabezado:
            seccion = encabezado[0]
            if seccion != 'contacto':
                # Encabezados de vocabulario fijo, nunca datos libres del CV.
                lineas.append({'educacion': 'Educación', 'perfil': 'Perfil', 'experiencia': 'Experiencia',
                               'habilidades': 'Habilidades', 'proyectos': 'Proyectos', 'idiomas': 'Idiomas',
                               'certificaciones': 'Certificaciones', 'logros': 'Logros'}[seccion])
            continue
        if seccion is None or seccion == 'contacto':
            continue
        normal = _normalizar(linea)
        if (CONTACTO.search(normal) or any(p.search(normal) for p in patrones)
                or any(_normalizar(t.strip()) in normal for t in terminos if t.strip())):
            continue
        if linea.strip():
            lineas.append(linea.strip())
            contenido = True
    if not contenido:
        raise ValueError('No se reconocen secciones con contenido apto para una previa.')
    return '\n'.join(lineas)
