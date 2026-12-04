"""El evaluador de RNF09 se prueba con un doble: aquí no se mide ningún modelo."""
import evaluacion_verificador as ev
from agente_cv.ports.llm import LLMPort


class SiempreNivel(LLMPort):
    def __init__(self, nivel):
        self.nivel = nivel

    def generar(self, prompt, esquema, system_instruction=None):
        return {"nivel_fidelidad": self.nivel, "es_fiel": self.nivel < 2, "razon": "doble"}


def test_conjunto_tiene_invenciones_y_casos_fieles_unicos():
    casos = ev.cargar_casos()
    assert len({c["id"] for c in casos}) == len(casos) == 30
    assert sum(c["tipo"] == "invencion" for c in casos) == 20


def test_resumen_mide_deteccion_y_rechazos_indebidos():
    casos = ev.cargar_casos()
    resumen = ev.resumir(ev.evaluar(SiempreNivel(3), casos), len(casos))
    assert (resumen["deteccion"], resumen["fieles_rechazados"], resumen["cumple_meta"]) == (1.0, 10, True)
    resumen = ev.resumir(ev.evaluar(SiempreNivel(0), casos), len(casos))
    assert (resumen["deteccion"], resumen["cumple_meta"]) == (0.0, False)


def test_tope_corta_y_no_declara_la_meta_con_medicion_incompleta():
    casos = ev.cargar_casos()
    llm = ev.LLMConTope(SiempreNivel(3), maximo=5)
    resumen = ev.resumir(ev.evaluar(llm, casos), len(casos))
    assert (llm.usadas, resumen["medidos"], resumen["completa"], resumen["cumple_meta"]) == (5, 5, False, None)


def test_sin_autorizacion_explicita_no_llama(capsys):
    assert ev.main(["--proveedor", "gemini"]) == 0
    assert "--ejecutar" in capsys.readouterr().out
