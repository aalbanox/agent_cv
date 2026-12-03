import re
import unicodedata

from agente_cv.schemas.comparison import (
    ComparacionInput,
    BrechaDetectada,
    RequisitoEvaluado,
    ResultadoComparacion,
)


class RuleComparator:
    """Comparador determinista de CV y oferta. No utiliza LLM."""

    PESO_OBLIGATORIOS = 60
    PESO_DESEABLES = 25
    PESO_NIVEL_FORMACION = 15

    def compare(self, entrada: ComparacionInput) -> ResultadoComparacion:
        cv = entrada.cv
        oferta = entrada.oferta

        textos_cv = self._obtener_textos_cv(cv)
        textos_normalizados = [self._normalizar(t) for t in textos_cv]

        obligatorios = [
            r for r in oferta.requisitos if r.tipo == "obligatorio"
        ]
        deseables = [
            r for r in oferta.requisitos if r.tipo == "deseable"
        ]

        evaluados = []
        brechas = []

        cumplidos_obligatorios = 0
        cumplidos_deseables = 0

        for requisito in oferta.requisitos:
            termino = requisito.termino
            termino_normalizado = self._normalizar(termino)

            evidencia = next(
                (
                    texto
                    for texto, normalizado in zip(
                        textos_cv, textos_normalizados
                    )
                    if self._contiene_termino(
                        termino_normalizado,
                        normalizado,
                    )
                ),
                None,
            )

            cumple = evidencia is not None

            evaluados.append(
                RequisitoEvaluado(
                    tipo=requisito.tipo,
                    termino=termino,
                    cumple=cumple,
                    evidencia_cv=evidencia,
                )
            )

            if cumple and requisito.tipo == "obligatorio":
                cumplidos_obligatorios += 1
            elif cumple and requisito.tipo == "deseable":
                cumplidos_deseables += 1
            elif not cumple:
                brechas.append(
                    BrechaDetectada(
                        requisito_faltante=termino,
                        seccion_sugerida=self._sugerir_seccion(
                            requisito.categoria
                        ),
                        prioridad=(
                            "alta"
                            if requisito.tipo == "obligatorio"
                            else "media"
                        ),
                    )
                )

        puntaje_obligatorios = self._calcular_puntaje(
            cumplidos_obligatorios,
            len(obligatorios),
            self.PESO_OBLIGATORIOS,
        )

        puntaje_deseables = self._calcular_puntaje(
            cumplidos_deseables,
            len(deseables),
            self.PESO_DESEABLES,
        )

        # El 15 % de nivel y formación queda pendiente de definición.
        puntaje_nivel = 0

        puntaje = min(
            100,
            puntaje_obligatorios + puntaje_deseables + puntaje_nivel,
        )

        return ResultadoComparacion(
            requisitos_evaluados=evaluados,
            brechas=brechas,
            puntaje_inicial=puntaje,
            preguntas_aclaratorias=[],
        )

    @staticmethod
    def _calcular_puntaje(cumplidos: int, total: int, peso: int) -> int:
        if total == 0:
            return 0
        return round((cumplidos / total) * peso)

    @staticmethod
    def _normalizar(texto: str) -> str:
        texto = unicodedata.normalize("NFD", texto.casefold())
        texto = "".join(
            c for c in texto
            if unicodedata.category(c) != "Mn"
        )
        return re.sub(r"\s+", " ", texto).strip()

    @staticmethod
    def _contiene_termino(termino: str, texto: str) -> bool:
        patron = rf"(?<!\w){re.escape(termino)}(?!\w)"
        return re.search(patron, texto) is not None

    @staticmethod
    def _obtener_textos_cv(cv) -> list[str]:
        textos = [
            cv.perfil_resumido,
            *cv.habilidades_detectadas,
            *cv.experiencias_clave,
            *cv.idiomas_detectados,
            *cv.evidencias_verificables,
        ]

        for seccion in cv.secciones:
            textos.append(seccion.nombre)
            textos.append(seccion.contenido)
            textos.extend(seccion.elementos)

        return [texto for texto in textos if texto.strip()]

    @staticmethod
    def _sugerir_seccion(categoria: str) -> str:
        categoria = categoria.casefold()

        if "formacion" in categoria or "educacion" in categoria:
            return "Educación"
        if "idioma" in categoria:
            return "Idiomas"
        if "experiencia" in categoria:
            return "Experiencia"
        if "proyecto" in categoria:
            return "Proyectos"

        return "Habilidades"
