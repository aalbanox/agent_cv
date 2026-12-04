from io import BytesIO

import pytest
from docx import Document
from cryptography.fernet import Fernet
from agente_cv.adapters.parser import DocumentParser
from agente_cv.services.biblioteca import anonimizar
from agente_cv.services.revision import revisar


@pytest.mark.parametrize('linea', ['Correo: ficticio@example.invalid', '9 876 543 21', '+1 (555) 123-4567',
    'Documento: AB123456', '12345678', 'https://sitio.invalid/a', 'portfolio.example.com',
    'Av. Inventada 123', 'Domicilio: Calle Falsa', 'Ana FICTICIA', 'ÁNA', 'Proyecto Empresa X-1'])
def test_elimina_datos(linea):
    original = f'Cabecera privada\nExperiencia\n{linea}\nPruebas de software\nContacto\nDato privado\nHabilidades\nPython'
    limpio = anonimizar(original, 'Ana Ficticia', 'cuenta@example.invalid', ['Empresa X-1'])
    assert limpio == 'Experiencia\nPruebas de software\nHabilidades\nPython'
    assert linea not in limpio


@pytest.mark.parametrize('texto', ['Sin encabezado\nPython', 'Contacto\nCelular: 999999999', 'Experiencia\nAna'])
def test_sin_secciones_utiles(texto):
    with pytest.raises(ValueError):
        anonimizar(texto, 'Ana', 'cuenta@example.invalid', [])


def test_desde_documento_original_sin_mapa():
    doc = Document()
    for linea in ['Persona sintética', 'Proyectos', 'Pruebas de software', 'Correo: usuario@example.invalid']:
        doc.add_paragraph(linea)
    b = BytesIO(); doc.save(b)
    cipher = Fernet(Fernet.generate_key())
    original = DocumentParser().parse(cipher.decrypt(cipher.encrypt(b.getvalue())), 'cv.docx')
    assert anonimizar(original.texto, 'Persona sintética', '', []) == 'Proyectos\nPruebas de software'


def test_revision_separa_y_no_modifica():
    texto = 'Experiencia\nPruebas  automatizadas , y análisis;;\nHabilidades\nPython'
    resultado = revisar(texto)
    assert {e['codigo'] for e in resultado['errores']} == {'ESPACIOS_REPETIDOS', 'ESPACIO_PUNTUACION', 'PUNTUACION_REPETIDA'}
    assert all(e['linea'] == 2 for e in resultado['errores'])
    assert {r['codigo'] for r in resultado['recomendaciones']} == {'SECCION_EDUCACION'}
    assert 'diccionario' in resultado['limitaciones']
    assert texto == 'Experiencia\nPruebas  automatizadas , y análisis;;\nHabilidades\nPython'


def test_revision_limpia():
    resultado = revisar('Experiencia\nPruebas\nEducación\nCurso\nHabilidades\nPython')
    assert not resultado['errores'] and not resultado['recomendaciones']
