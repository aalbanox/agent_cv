import json
import re
import unicodedata
from pydantic import BaseModel, Field, field_validator
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import CVAnalizado
from agente_cv.schemas.rewriting import CambioPropuesto, ModoRigor, RespuestaAclaratoria
from agente_cv.schemas.verification import (
    MAX_REINTENTOS_VERIFICADOR,
    CambioVerificado,
    EvaluacionFidelidadLLM,
    ResultadoVerificacion,
    VerificacionInput,
)
from agente_cv.services._llm_helpers import (
    invoke_structured,
    load_system_prompt,
    missing_placeholders,
)

VERIFIER_SYSTEM_INSTRUCTION = load_system_prompt("verifier.txt")
CORRECTION_SYSTEM_INSTRUCTION = load_system_prompt("correction.txt")


class _CorreccionPropuesta(BaseModel):
    texto_propuesto: str = Field(..., min_length=1)
    fuente: str = Field(..., min_length=1)
    motivo: str = Field(default="", max_length=500)

    @field_validator("texto_propuesto", "fuente")
    @classmethod
    def validar_no_vacio(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La corrección debe incluir texto_propuesto y fuente.")
        return cleaned


# Secciones que pueden reunir habilidades listadas en otra parte del CV.
_SECCIONES_DE_SINTESIS = ("habilidad", "competencia", "tecnolog", "herramienta",
                          "resumen", "perfil", "skill", "summary", "profile")


def _plano(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in sin_tildes if not unicodedata.combining(c))


def _menciona(texto: str, termino: str) -> bool:
    patron = rf"(?<![\w+#]){re.escape(_plano(termino))}(?![\w+#])"
    return re.search(patron, _plano(texto)) is not None


def habilidades_trasladadas(
    cambio: CambioPropuesto,
    cv_analizado: CVAnalizado,
    respuestas_usuario: list[RespuestaAclaratoria] | tuple[RespuestaAclaratoria, ...],
) -> list[str]:
    """Habilidades del CV que el cambio añade a un fragmento que no las menciona.

    Que figuren en la lista de habilidades no prueba dónde se usaron.
    """
    if any(clave in _plano(cambio.seccion) for clave in _SECCIONES_DE_SINTESIS):
        return []
    respaldo = " | ".join([cambio.texto_original, *(r.respuesta for r in respuestas_usuario)])
    return [
        habilidad
        for habilidad in cv_analizado.habilidades_detectadas
        if _menciona(cambio.texto_propuesto, habilidad) and not _menciona(respaldo, habilidad)
    ]


def resumir_verificacion(cambios: list[CambioVerificado]) -> ResultadoVerificacion:
    propuestos = sum(1 for cambio in cambios if cambio.estado == "propuesto")
    return ResultadoVerificacion(
        cambios=cambios,
        total_propuestos=propuestos,
        total_bloqueados=len(cambios) - propuestos,
        total_reintentos=sum(cambio.reintentos for cambio in cambios),
    )


class ChangeVerifier:
    """Verificador con niveles 0..3 y flujo de reintentos hasta bloqueo (T13)."""

    def __init__(self, llm: LLMPort, max_reintentos: int = MAX_REINTENTOS_VERIFICADOR):
        if not 0 <= max_reintentos <= MAX_REINTENTOS_VERIFICADOR:
            raise ValueError(
                f"max_reintentos debe estar entre 0 y {MAX_REINTENTOS_VERIFICADOR}."
            )
        self.llm = llm
        self.max_reintentos = max_reintentos

    def verify_change(
        self,
        cambio: CambioPropuesto,
        *,
        texto_enmascarado: str,
        cv_analizado: CVAnalizado,
        respuestas_usuario: list[RespuestaAclaratoria] | tuple[RespuestaAclaratoria, ...] = (),
        rigor: ModoRigor = "moderado",
    ) -> CambioVerificado:
        max_nivel_permitido = 0 if rigor == "estricto" else 1
        actual = cambio

        # Sin anclaje único en el CV no es posible aplicar ni aprobar el cambio.
        if texto_enmascarado.count(actual.texto_original) != 1:
            return CambioVerificado(
                seccion=actual.seccion,
                texto_original=actual.texto_original,
                texto_propuesto=actual.texto_propuesto,
                fuente=actual.fuente,
                motivo=actual.motivo,
                nivel_fidelidad=3,
                reintentos=0,
                estado="bloqueado",
                razon_verificacion="El fragmento original no existe o es ambiguo en el CV enmascarado.",
            )

        ultimo_nivel = 3
        ultima_razon = ""
        sin_respaldo: list[str] = []

        for intento in range(self.max_reintentos + 1):
            faltantes = missing_placeholders(actual.texto_original, actual.texto_propuesto)
            if faltantes:
                evaluacion = EvaluacionFidelidadLLM(
                    nivel_fidelidad=3,
                    es_fiel=False,
                    razon=f"El cambio eliminó marcadores de privacidad: {', '.join(faltantes)}.",
                    afirmaciones_no_respaldadas=faltantes,
                    sugerencia_correccion="Restaurar exactamente los marcadores entre corchetes.",
                )
            elif trasladadas := habilidades_trasladadas(actual, cv_analizado, respuestas_usuario):
                lista = ", ".join(trasladadas)
                evaluacion = EvaluacionFidelidadLLM(
                    nivel_fidelidad=2,
                    es_fiel=False,
                    razon=f"El CV no relaciona estas habilidades con este fragmento: {lista}.",
                    afirmaciones_no_respaldadas=trasladadas,
                    sugerencia_correccion=f"Quitar del texto: {lista}.",
                )
            else:
                evaluacion = self._evaluate_with_llm(
                    actual,
                    cv_analizado=cv_analizado,
                    respuestas_usuario=respuestas_usuario,
                    rigor=rigor,
                )

            ultimo_nivel = evaluacion.nivel_fidelidad
            ultima_razon = evaluacion.razon
            sin_respaldo = list(evaluacion.afirmaciones_no_respaldadas)

            aprobable = (
                evaluacion.nivel_fidelidad <= max_nivel_permitido
                and bool(actual.fuente.strip())
                and not faltantes
            )
            if aprobable:
                return CambioVerificado(
                    seccion=actual.seccion,
                    texto_original=actual.texto_original,
                    texto_propuesto=actual.texto_propuesto,
                    fuente=actual.fuente,
                    motivo=actual.motivo,
                    nivel_fidelidad=evaluacion.nivel_fidelidad,
                    reintentos=intento,
                    estado="propuesto",
                    razon_verificacion=evaluacion.razon,
                )

            if intento < self.max_reintentos:
                actual = self._retry_change(
                    actual,
                    evaluacion=evaluacion,
                    cv_analizado=cv_analizado,
                    respuestas_usuario=respuestas_usuario,
                    max_nivel_permitido=max_nivel_permitido,
                )

        return CambioVerificado(
            seccion=actual.seccion,
            texto_original=actual.texto_original,
            texto_propuesto=actual.texto_propuesto,
            fuente=actual.fuente,
            motivo=actual.motivo,
            nivel_fidelidad=ultimo_nivel,
            reintentos=self.max_reintentos,
            estado="bloqueado",
            razon_verificacion=ultima_razon,
            afirmaciones_no_respaldadas=sin_respaldo,
        )

    def evaluar_texto(
        self,
        *,
        fuente: str,
        texto: str,
        seccion: str,
        cv_analizado: CVAnalizado,
        respuestas_usuario: tuple[RespuestaAclaratoria, ...] = (),
        rigor: ModoRigor = "moderado",
        system_instruction: str | None = None,
    ) -> EvaluacionFidelidadLLM:
        """Verifica texto generado fuera del CV, como carta o preguntas (RN19)."""
        return self._evaluate_with_llm(
            CambioPropuesto(
                seccion=seccion, texto_original=fuente, texto_propuesto=texto, fuente=fuente
            ),
            cv_analizado=cv_analizado,
            respuestas_usuario=respuestas_usuario,
            rigor=rigor,
            system_instruction=system_instruction,
        )

    def verify_all(self, data: VerificacionInput) -> ResultadoVerificacion:
        return resumir_verificacion(
            [
                self.verify_change(
                    cambio,
                    texto_enmascarado=data.texto_enmascarado,
                    cv_analizado=data.cv_analizado,
                    respuestas_usuario=data.respuestas_usuario,
                    rigor=data.rigor,
                )
                for cambio in data.cambios
            ]
        )

    def _evaluate_with_llm(
        self,
        cambio: CambioPropuesto,
        *,
        cv_analizado: CVAnalizado,
        respuestas_usuario: list[RespuestaAclaratoria] | tuple[RespuestaAclaratoria, ...],
        rigor: ModoRigor,
        system_instruction: str | None = None,
    ) -> EvaluacionFidelidadLLM:
        payload = {
            "rigor": rigor,
            "seccion": cambio.seccion,
            "texto_original": cambio.texto_original,
            "texto_propuesto": cambio.texto_propuesto,
            "fuente_declarada": cambio.fuente,
            "evidencias_cv": cv_analizado.evidencias_verificables,
            "habilidades_cv": cv_analizado.habilidades_detectadas,
            "experiencias_cv": cv_analizado.experiencias_clave,
            "respuestas_usuario": [r.model_dump() for r in respuestas_usuario],
        }
        prompt = (
            "Evalúa la fidelidad del siguiente cambio propuesto para un CV.\n"
            f"Datos:\n{json.dumps(payload, ensure_ascii=False)}"
        )
        return invoke_structured(
            self.llm,
            prompt=prompt,
            esquema=EvaluacionFidelidadLLM,
            system_instruction=system_instruction or VERIFIER_SYSTEM_INSTRUCTION,
        )

    def _retry_change(
        self,
        cambio: CambioPropuesto,
        *,
        evaluacion: EvaluacionFidelidadLLM,
        cv_analizado: CVAnalizado,
        respuestas_usuario: list[RespuestaAclaratoria] | tuple[RespuestaAclaratoria, ...],
        max_nivel_permitido: int,
    ) -> CambioPropuesto:
        payload = {
            "seccion": cambio.seccion,
            "texto_original": cambio.texto_original,
            "texto_propuesto_rechazado": cambio.texto_propuesto,
            "fuente_anterior": cambio.fuente,
            "nivel_detectado": evaluacion.nivel_fidelidad,
            "nivel_maximo_permitido": max_nivel_permitido,
            "razon_rechazo": evaluacion.razon,
            "afirmaciones_no_respaldadas": evaluacion.afirmaciones_no_respaldadas,
            "sugerencia_correccion": evaluacion.sugerencia_correccion,
            "evidencias_cv": cv_analizado.evidencias_verificables,
            "respuestas_usuario": [r.model_dump() for r in respuestas_usuario],
        }
        prompt = (
            "Reescribe este cambio para cumplir estrictamente el nivel de fidelidad permitido.\n"
            f"Contexto:\n{json.dumps(payload, ensure_ascii=False)}"
        )
        correccion = invoke_structured(
            self.llm,
            prompt=prompt,
            esquema=_CorreccionPropuesta,
            system_instruction=CORRECTION_SYSTEM_INSTRUCTION,
        )
        return CambioPropuesto(
            seccion=cambio.seccion,
            texto_original=cambio.texto_original,
            texto_propuesto=correccion.texto_propuesto,
            fuente=correccion.fuente,
            motivo=correccion.motivo or cambio.motivo,
        )
