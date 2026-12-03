
import pytest

from agente_cv.adapters.masker import RegexMasker


@pytest.fixture
def masker():
    return RegexMasker()


def test_enmascara_datos_personales(masker):
    original = (
        "Nombre: Juan Perez, "
        "correo: juan@gmail.com, "
        "DNI: 12345678, "
        "telefono: 987654321"
    )

    resultado = masker.mask(original)

    assert "Juan Perez" not in resultado.texto_enmascarado
    assert "juan@gmail.com" not in resultado.texto_enmascarado
    assert "12345678" not in resultado.texto_enmascarado
    assert "987654321" not in resultado.texto_enmascarado

    assert "[PERSONA_1]" in resultado.texto_enmascarado
    assert "[EMAIL_1]" in resultado.texto_enmascarado
    assert "[DNI_1]" in resultado.texto_enmascarado
    assert "[TELEFONO_1]" in resultado.texto_enmascarado


def test_restaura_datos_originales(masker):
    original = (
        "Nombre: Juan Perez, "
        "correo: juan@gmail.com, "
        "DNI: 12345678, "
        "telefono: 987654321"
    )

    resultado = masker.mask(original)

    restaurado = masker.restore(
        resultado.texto_enmascarado,
        resultado.mapa,
    )

    assert restaurado == original


def test_reutiliza_marcadores_para_datos_repetidos(masker):
    original = "Contacto: juan@gmail.com y respaldo: juan@gmail.com"

    resultado = masker.mask(original)

    assert resultado.texto_enmascarado.count("[EMAIL_1]") == 2
    assert len(resultado.mapa) == 1


def test_enmascara_nombre_y_telefono_con_etiquetas_en_ingles(masker):
    original = "Full name: Ada Lovelace\nPhone: +1 (415) 555-2671"

    resultado = masker.mask(original)

    assert "Ada Lovelace" not in resultado.texto_enmascarado
    assert "+1 (415) 555-2671" not in resultado.texto_enmascarado
    assert "Full name: [PERSONA_1]" in resultado.texto_enmascarado
    assert "Phone: [TELEFONO_1]" in resultado.texto_enmascarado
    assert masker.restore(resultado.texto_enmascarado, resultado.mapa) == original


def test_enmascara_etiquetas_de_nombre_y_telefono_en_espanol(masker):
    original = "Apellidos y nombres: Ana María Pérez\nMóvil: 0044 20 7946 0958"

    resultado = masker.mask(original)

    assert "Ana María Pérez" not in resultado.texto_enmascarado
    assert "0044 20 7946 0958" not in resultado.texto_enmascarado
    assert masker.restore(resultado.texto_enmascarado, resultado.mapa) == original


def test_no_modifica_texto_sin_datos_detectables(masker):
    original = "Experiencia: Desarrollador Python durante tres años."

    resultado = masker.mask(original)

    assert resultado.texto_enmascarado == original
    assert resultado.mapa == {}


def test_rechaza_entrada_no_textual(masker):
    with pytest.raises(TypeError):
        masker.mask(None)
