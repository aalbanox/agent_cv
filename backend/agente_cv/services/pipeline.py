import asyncio
from collections.abc import Awaitable, Callable
from pydantic import BaseModel, Field

from agente_cv.ports.llm import LLMPort
from agente_cv.adapters.masker import RegexMasker
from agente_cv.ports.masker import MaskerPort
from agente_cv.schemas.analysis import (
    CVAnalisisInput,
    CVAnalizado,
    IdiomaDocumento,
    OfertaAnalizada,
    OfertaInput,
)
from agente_cv.schemas.rewriting import ModoRigor, ReescrituraInput
from agente_cv.schemas.verification import CambioVerificado, VerificacionInput
from agente_cv.services.analyzers import CVAnalyzer, OfferAnalyzer
from agente_cv.schemas.comparison import ComparacionInput, ResultadoComparacion
from agente_cv.services.rewriter import SectionRewriter
from agente_cv.services.verifier import ChangeVerifier
from agente_cv.services.comparator import RuleComparator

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
    total_propuestos: int = 0
    total_bloqueados: int = 0
    total_reintentos: int = 0


class AdaptationPipelineService:
    """Coordina T07 -> T12 -> T13 usando únicamente LLMPort."""

    def __init__(self,llm: LLMPort,masker: MaskerPort | None = None,):
        self.masker = masker if masker is not None else RegexMasker()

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

        enmascarado = self.masker.mask(cv_texto)
        cv_enmascarado = enmascarado.texto_enmascarado

        oferta_analizada = self.offer_analyzer.analyze(
            OfertaInput(texto=oferta_texto)
        )

        cv_analizado = self.cv_analyzer.analyze(
            CVAnalisisInput(texto_enmascarado=cv_enmascarado)
        )

        resultado = self._finish_pipeline(
            cv_texto=cv_enmascarado,
            oferta_analizada=oferta_analizada,
            cv_analizado=cv_analizado,
            rigor=rigor,
            idioma=idioma,
        )

        return self._restore_result(resultado, enmascarado.mapa)


    async def run(
        self,
        *,
        cv_texto: str,
        oferta_texto: str,
        rigor: ModoRigor = "moderado",
        idioma: IdiomaDocumento = "es",
        on_progress: ProgressCallback | None = None,
    ) -> ResultadoPipelineAdaptacion:
        enmascarado = self.masker.mask(cv_texto)

        return await self.run_masked(
            cv_texto_enmascarado=enmascarado.texto_enmascarado,
            mapa=enmascarado.mapa,
            oferta_texto=oferta_texto,
            rigor=rigor,
            idioma=idioma,
            on_progress=on_progress,
        )

    async def run_masked(
        self,
        *,
        cv_texto_enmascarado: str,
        mapa: dict[str, str],
        oferta_texto: str,
        rigor: ModoRigor = "moderado",
        idioma: IdiomaDocumento = "es",
        on_progress: ProgressCallback | None = None,
    ) -> ResultadoPipelineAdaptacion:
        """Procesa un CV previamente enmascarado y restaura con su mapa original."""

        if not isinstance(cv_texto_enmascarado, str) or not cv_texto_enmascarado.strip():
            raise ValueError("El CV enmascarado no puede estar vacío.")

        if not isinstance(mapa, dict):
            raise ValueError("El mapa de enmascaramiento no es válido.")

        if on_progress:
            await on_progress("analizando", "Analizando oferta laboral y estructura del CV...")

        oferta_task = asyncio.to_thread(
            self.offer_analyzer.analyze,
            OfertaInput(texto=oferta_texto),
        )
        cv_task = asyncio.to_thread(
            self.cv_analyzer.analyze,
            CVAnalisisInput(texto_enmascarado=cv_texto_enmascarado),
        )

        oferta_analizada, cv_analizado = await asyncio.gather(
            oferta_task,
            cv_task,
        )

        comparacion_inicial = self.comparator.compare(
            ComparacionInput(
                cv=cv_analizado,
                oferta=oferta_analizada,
            )
        )

        if on_progress:
            await on_progress(
                "reescribiendo",
                "Generando propuestas por sección con trazabilidad...",
            )

        reescritura = await asyncio.to_thread(
            self.rewriter.rewrite,
            ReescrituraInput(
                texto_enmascarado=cv_texto_enmascarado,
                cv_analizado=cv_analizado,
                oferta_analizada=oferta_analizada,
                idioma=idioma,
                rigor=rigor,
            ),
        )

        if on_progress:
            await on_progress(
                "verificando",
                "Verificando fidelidad de cada cambio propuesto...",
            )

        verificacion = await asyncio.to_thread(
            self.verifier.verify_all,
            VerificacionInput(
                texto_enmascarado=cv_texto_enmascarado,
                cv_analizado=cv_analizado,
                cambios=reescritura.cambios,
                rigor=rigor,
            ),
        )

        resultado = _build_result(
            oferta_analizada,
            cv_analizado,
            reescritura.advertencias,
            verificacion,
            comparacion_inicial,
        )

        return self._restore_result(resultado, mapa)

    def _finish_pipeline(
        self,
        *,
        cv_texto: str,
        oferta_analizada: OfertaAnalizada,
        cv_analizado: CVAnalizado,
        rigor: ModoRigor,
        idioma: IdiomaDocumento,
    ) -> ResultadoPipelineAdaptacion:
        comparacion_inicial = self.comparator.compare(
            ComparacionInput(
                cv=cv_analizado,
                oferta=oferta_analizada,
            )
        )
        reescritura = self.rewriter.rewrite(
            ReescrituraInput(
                texto_enmascarado=cv_texto,
                cv_analizado=cv_analizado,
                oferta_analizada=oferta_analizada,
                idioma=idioma,
                rigor=rigor,
            )
        )
        verificacion = self.verifier.verify_all(
            VerificacionInput(
                texto_enmascarado=cv_texto,
                cv_analizado=cv_analizado,
                cambios=reescritura.cambios,
                rigor=rigor,
            )
        )
        return _build_result(
            oferta_analizada,
            cv_analizado,
            reescritura.advertencias,
            verificacion,
            comparacion_inicial,
        )

    def _restore_result(
        self,
        resultado: ResultadoPipelineAdaptacion,
        mapa: dict[str, str],
    ) -> ResultadoPipelineAdaptacion:

        datos = resultado.model_dump()

        def restaurar_valores(valor):
            if isinstance(valor, str):
                return self.masker.restore(valor, mapa)

            if isinstance(valor, list):
                return [restaurar_valores(item) for item in valor]

            if isinstance(valor, dict):
                return {
                    clave: restaurar_valores(item)
                    for clave, item in valor.items()
                }

            return valor

        datos_restaurados = restaurar_valores(datos)

        return ResultadoPipelineAdaptacion.model_validate(datos_restaurados)

def _build_result(
    oferta_analizada: OfertaAnalizada,
    cv_analizado: CVAnalizado,
    advertencias: list[str],
    verificacion,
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
        comparacion_inicial.puntaje_inicial
        if comparacion_inicial is not None
        else None
    ),
        cambios=cambios_salida,
        advertencias=advertencias,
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
