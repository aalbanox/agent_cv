import re
from collections.abc import Awaitable, Callable
from functools import partial

from pydantic import BaseModel, Field

from agente_cv.adapters.masker import RegexMasker
from agente_cv.ports.llm import LLMPort
from agente_cv.ports.masker import MaskerPort
from agente_cv.schemas.analysis import (
    CVAnalisisInput,
    CVAnalizado,
    IdiomaDocumento,
    OfertaAnalizada,
    OfertaInput,
)
from agente_cv.schemas.comparison import ComparacionInput, ResultadoComparacion
from agente_cv.schemas.options import OpcionesAdaptacion
from agente_cv.schemas.rewriting import ModoRigor, ReescrituraInput, RespuestaAclaratoria
from agente_cv.schemas.verification import CambioVerificado, ResultadoVerificacion, VerificacionInput
from agente_cv.services.analyzers import CVAnalyzer, OfferAnalyzer
from agente_cv.services.comparator import RuleComparator
from agente_cv.services.orchestrator import Coordinacion, LimitesEjecucion, OrchestratorService
from agente_cv.services.rewriter import SectionRewriter
from agente_cv.services.verifier import ChangeVerifier, resumir_verificacion

ProgressCallback = Callable[[str, str], Awaitable[None]]


class CambioAdaptacionSalida(BaseModel):
    """Cambio verificado listo para consumo de API y UI."""

    id: str
    seccion: str
    texto_original: str
    texto_propuesto: str
    fuente: str
    motivo: str = ""
    nivel_fidelidad: int = Field(..., ge=0, le=3)
    reintentos: int = Field(..., ge=0, le=2)
    estado: str
    razon_verificacion: str = ""


class ResultadoPipelineAdaptacion(BaseModel):
    """Salida consolidada del flujo de análisis, reescritura y verificación."""

    puesto_detectado: str = ""
    comparacion_inicial: ResultadoComparacion | None = None
    puntaje_inicial: int | None = None
    empresa_detectada: str = ""
    oferta: OfertaAnalizada
    cv: CVAnalizado
    cambios: list[CambioAdaptacionSalida] = Field(default_factory=list)
    advertencias: list[str] = Field(default_factory=list)
    preguntas_verificacion: list[str] = Field(default_factory=list)
    total_propuestos: int = 0
    total_bloqueados: int = 0
    total_reintentos: int = 0
    # Solo para reutilizar el análisis (D3); no se entrega al cliente.
    analisis_enmascarado: dict | None = None


class AdaptationPipelineService:
    """Agente principal: enmascara, delega en el orquestador y consolida."""

    def __init__(
        self,
        llm: LLMPort,
        masker: MaskerPort | None = None,
        limites: LimitesEjecucion | None = None,
    ):
        self.masker = masker if masker is not None else RegexMasker()
        self.orchestrator = OrchestratorService(limites)
        self.offer_analyzer = OfferAnalyzer(llm)
        self.cv_analyzer = CVAnalyzer(llm)
        self.rewriter = SectionRewriter(llm)
        self.verifier = ChangeVerifier(llm)
        self.comparator = RuleComparator()

    def run_sync(
        self,
        *,
        cv_texto: str,
        oferta_texto: str,
        rigor: ModoRigor = "moderado",
        idioma: IdiomaDocumento = "es",
    ) -> ResultadoPipelineAdaptacion:
        """Variante sin plazos para la evaluación manual fuera de la API."""
        enmascarado = self.masker.mask(cv_texto)
        cv_enmascarado = enmascarado.texto_enmascarado
        oferta_enmascarada, mapa_oferta = self._enmascarar_oferta(oferta_texto)

        oferta_analizada = self.offer_analyzer.analyze(OfertaInput(texto=oferta_enmascarada))
        cv_analizado = self.cv_analyzer.analyze(
            CVAnalisisInput(texto_enmascarado=cv_enmascarado)
        )
        comparacion = self.comparator.compare(
            ComparacionInput(cv=cv_analizado, oferta=oferta_analizada)
        )
        reescritura = self.rewriter.rewrite(
            ReescrituraInput(
                texto_enmascarado=cv_enmascarado,
                cv_analizado=cv_analizado,
                oferta_analizada=oferta_analizada,
                idioma=idioma,
                rigor=rigor,
            )
        )
        verificacion = self.verifier.verify_all(
            VerificacionInput(
                texto_enmascarado=cv_enmascarado,
                cv_analizado=cv_analizado,
                cambios=reescritura.cambios,
                rigor=rigor,
            )
        )
        resultado = _build_result(
            oferta_analizada, cv_analizado, reescritura.advertencias, verificacion, comparacion
        )
        return self._restore_result(resultado, {**enmascarado.mapa, **mapa_oferta})

    async def run(
        self,
        *,
        cv_texto: str,
        oferta_texto: str,
        rigor: ModoRigor = "moderado",
        idioma: IdiomaDocumento = "es",
        on_progress: ProgressCallback | None = None,
        opciones: OpcionesAdaptacion | None = None,
        respuestas: list[RespuestaAclaratoria] | None = None,
        guia_carrera: str = "",
        analisis_previo: tuple[OfertaAnalizada, CVAnalizado] | None = None,
    ) -> ResultadoPipelineAdaptacion:
        """Análisis en paralelo; reescritura y verificación en secuencia (RN10)."""
        opciones = opciones or OpcionesAdaptacion(rigor=rigor, idioma=idioma)
        coordinacion = self.orchestrator.iniciar()
        enmascarado = self.masker.mask(cv_texto)
        cv_enmascarado = enmascarado.texto_enmascarado
        oferta_enmascarada, mapa_oferta = self._enmascarar_oferta(oferta_texto)

        async def avisar(etapa: str, mensaje: str) -> None:
            if on_progress:
                await on_progress(etapa, mensaje)

        await avisar("analizando", "Analizando oferta laboral y estructura del CV...")
        if analisis_previo is not None:
            oferta_analizada, cv_analizado = analisis_previo
        else:
            analisis = await coordinacion.en_paralelo(
                {
                    "analizador_oferta": partial(
                        self.offer_analyzer.analyze, OfertaInput(texto=oferta_enmascarada)
                    ),
                    "analizador_cv": partial(
                        self.cv_analyzer.analyze,
                        CVAnalisisInput(texto_enmascarado=cv_enmascarado),
                    ),
                }
            )
            oferta_analizada = analisis["analizador_oferta"]
            cv_analizado = analisis["analizador_cv"]
        comparacion = self.comparator.compare(
            ComparacionInput(cv=cv_analizado, oferta=oferta_analizada)
        )

        await avisar("reescribiendo", "Generando propuestas por sección con trazabilidad...")
        entrada = ReescrituraInput(
            texto_enmascarado=cv_enmascarado,
            cv_analizado=cv_analizado,
            oferta_analizada=oferta_analizada,
            brechas=comparacion.brechas,
            respuestas_usuario=respuestas or [],
            idioma=opciones.idioma,
            longitud=opciones.longitud,
            rigor=opciones.rigor,
            tono=opciones.tono,
            enfasis=opciones.enfasis,
            nivel_puesto=opciones.nivel_puesto,
            guia_carrera=guia_carrera,
        )
        reescritura = await self._reescribir(coordinacion, entrada)

        await avisar("verificando", "Verificando fidelidad de cada cambio propuesto...")
        verificacion = await self._verificar(
            coordinacion,
            VerificacionInput(
                texto_enmascarado=cv_enmascarado,
                cv_analizado=cv_analizado,
                cambios=reescritura.cambios,
                respuestas_usuario=respuestas or [],
                rigor=opciones.rigor,
            ),
        )
        verificacion, avisos = aplicar_longitud(verificacion, opciones.longitud)
        resultado = _build_result(
            oferta_analizada,
            cv_analizado,
            [*reescritura.advertencias, *avisos],
            verificacion,
            comparacion,
        )
        restaurado = self._restore_result(resultado, {**enmascarado.mapa, **mapa_oferta})
        restaurado.analisis_enmascarado = {
            "oferta": oferta_analizada.model_dump(mode="json"),
            "cv": cv_analizado.model_dump(mode="json"),
        }
        return restaurado

    async def _reescribir(self, coordinacion: Coordinacion, entrada: ReescrituraInput):
        propuestas = []
        for seccion in self.rewriter.secciones(entrada):
            cambios = await coordinacion.ejecutar(
                "reescritor", partial(self.rewriter.rewrite_section, seccion, entrada)
            )
            propuestas.append((seccion, cambios))
        return self.rewriter.consolidar(entrada, propuestas)

    async def _verificar(
        self, coordinacion: Coordinacion, entrada: VerificacionInput
    ) -> ResultadoVerificacion:
        verificados = []
        for cambio in entrada.cambios:
            verificados.append(
                await coordinacion.ejecutar(
                    "verificador",
                    partial(
                        self.verifier.verify_change,
                        cambio,
                        texto_enmascarado=entrada.texto_enmascarado,
                        cv_analizado=entrada.cv_analizado,
                        respuestas_usuario=entrada.respuestas_usuario,
                        rigor=entrada.rigor,
                    ),
                )
            )
        return resumir_verificacion(verificados)

    def _enmascarar_oferta(self, texto: str) -> tuple[str, dict[str, str]]:
        return enmascarar_oferta(self.masker, texto)

    def _restore_result(
        self,
        resultado: ResultadoPipelineAdaptacion,
        mapa: dict[str, str],
    ) -> ResultadoPipelineAdaptacion:
        def restaurar_valores(valor):
            if isinstance(valor, str):
                return self.masker.restore(valor, mapa)
            if isinstance(valor, list):
                return [restaurar_valores(item) for item in valor]
            if isinstance(valor, dict):
                return {clave: restaurar_valores(item) for clave, item in valor.items()}
            return valor

        return ResultadoPipelineAdaptacion.model_validate(
            restaurar_valores(resultado.model_dump())
        )


def enmascarar_oferta(masker: MaskerPort, texto: str) -> tuple[str, dict[str, str]]:
    """Enmascara la oferta con marcadores propios, sin chocar con los del CV (RN04)."""
    enmascarado = masker.mask(texto)
    resultado = enmascarado.texto_enmascarado
    mapa: dict[str, str] = {}
    for marcador, original in enmascarado.mapa.items():
        propio = "[OFERTA_" + marcador.lstrip("[")
        resultado = resultado.replace(marcador, propio)
        mapa[propio] = original
    return resultado, mapa


def aplicar_longitud(
    verificacion: ResultadoVerificacion, longitud: str
) -> tuple[ResultadoVerificacion, list[str]]:
    """Hace cumplir la longitud pedida: `corta` no alarga y `detallada` no recorta."""
    if longitud == "original":
        return verificacion, []
    cambios: list[CambioVerificado] = []
    avisos: list[str] = []
    for cambio in verificacion.cambios:
        diferencia = len(cambio.texto_propuesto) - len(cambio.texto_original)
        incumple = diferencia > 0 if longitud == "corta" else diferencia < 0
        if incumple and cambio.estado == "propuesto":
            razon = f"La propuesta no respeta la longitud «{longitud}» elegida."
            cambio = cambio.model_copy(
                update={"estado": "bloqueado", "razon_verificacion": razon}
            )
            avisos.append(f"[{cambio.seccion}] {razon}")
        cambios.append(cambio)
    return resumir_verificacion(cambios), avisos


def _preguntas_por_bloqueo(cambios: list[CambioVerificado]) -> list[str]:
    """Pide el dato que falta en vez de inventarlo (RF19, RN07)."""
    preguntas: list[str] = []
    for cambio in cambios:
        for dato in cambio.afirmaciones_no_respaldadas:
            if re.fullmatch(r"\[[A-Z0-9_]+\]", dato.strip()):
                continue
            pregunta = (
                f"En «{cambio.seccion}» se descartó una afirmación sin respaldo: «{dato}». "
                "Si es cierta, explica con un dato concreto dónde la aplicaste."
            )
            if pregunta not in preguntas:
                preguntas.append(pregunta)
    return preguntas


def _build_result(
    oferta_analizada: OfertaAnalizada,
    cv_analizado: CVAnalizado,
    advertencias: list[str],
    verificacion: ResultadoVerificacion,
    comparacion_inicial: ResultadoComparacion | None = None,
) -> ResultadoPipelineAdaptacion:
    cambios_salida = [
        _to_output_change(idx, cambio)
        for idx, cambio in enumerate(verificacion.cambios, start=1)
    ]
    return ResultadoPipelineAdaptacion(
        puesto_detectado=oferta_analizada.puesto or "Perfil Objetivo",
        empresa_detectada=oferta_analizada.empresa,
        oferta=oferta_analizada,
        cv=cv_analizado,
        comparacion_inicial=comparacion_inicial,
        puntaje_inicial=(
            comparacion_inicial.puntaje_inicial if comparacion_inicial is not None else None
        ),
        cambios=cambios_salida,
        advertencias=advertencias,
        preguntas_verificacion=_preguntas_por_bloqueo(
            [c for c in verificacion.cambios if c.estado == "bloqueado"]
        ),
        total_propuestos=verificacion.total_propuestos,
        total_bloqueados=verificacion.total_bloqueados,
        total_reintentos=verificacion.total_reintentos,
    )


def _to_output_change(index: int, cambio: CambioVerificado) -> CambioAdaptacionSalida:
    return CambioAdaptacionSalida(
        id=f"cambio-{index}",
        seccion=cambio.seccion,
        texto_original=cambio.texto_original,
        texto_propuesto=cambio.texto_propuesto,
        fuente=cambio.fuente,
        motivo=cambio.motivo,
        nivel_fidelidad=cambio.nivel_fidelidad,
        reintentos=cambio.reintentos,
        estado=cambio.estado,
        razon_verificacion=cambio.razon_verificacion,
    )
