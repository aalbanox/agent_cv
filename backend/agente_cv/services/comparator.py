import re
import unicodedata
from typing import Literal

from agente_cv.schemas.analysis import CVAnalizado
from agente_cv.schemas.comparison import (
    BrechaDetectada,
    ComparacionInput,
    DimensionComparacion,
    RequisitoEvaluado,
    ResultadoComparacion,
)


DimensionPuntaje = Literal[
    "obligatorio",
    "deseable",
    "nivel_experiencia",
    "formacion",
]


class RuleComparator:
    """Comparador determinista de CV y oferta. No utiliza LLM."""

    PESOS = {
        "obligatorio": 60.0,
        "deseable": 25.0,
        "nivel_experiencia": 7.5,
        "formacion": 7.5,
    }

    _NIVELES_EXPERIENCIA = (
        (2, re.compile(r"\bsemi[\s-]?senior\b|\bmid[\s-]?level\b|\bintermedio\b")),
        (3, re.compile(r"\b(?:senior|sr)\b")),
        (1, re.compile(r"\b(?:junior|jr|entry[\s-]?level)\b")),
        (0, re.compile(r"\b(?:practicante|pasante|trainee|intern)\b")),
    )
    _NIVELES_FORMACION = (
        (4, re.compile(r"\b(?:doctorado|doctorate|phd)\b")),
        (3, re.compile(r"\b(?:maestria|master|mba|msc|magister)\b")),
        (
            2,
            re.compile(
                r"\b(?:bachiller|licenciatura|licenciado|ingenieria|"
                r"bachelor|undergraduate|grado universitario|"
                r"titulo profesional|educacion superior|universitario)\b"
            ),
        ),
        (1, re.compile(r"\b(?:tecnico|tecnologo|associate)\b")),
        (0, re.compile(r"\b(?:secundaria|high school)\b")),
    )
    _ANIOS_EXPERIENCIA = re.compile(
        r"\b(\d+)\+?\s*(?:anos?|years?)\s*"
        r"(?:(?:de|of)\s*)?experienc(?:ia|e)\b"
    )
    _CATEGORIAS_FORMACION = re.compile(
        r"\b(?:educacion|formacion|estudios|academic|education|degree)(?:\b|_)"
    )
    _CATEGORIAS_NIVEL = re.compile(r"\b(?:nivel|seniority)(?:\b|_)")

    def compare(self, entrada: ComparacionInput) -> ResultadoComparacion:
        cv = entrada.cv
        oferta = entrada.oferta
        textos_cv = self._obtener_textos_cv(cv)
        evidencias = self._obtener_evidencias_cv(cv)

        evaluados: list[RequisitoEvaluado] = []
        brechas: list[BrechaDetectada] = []
        preguntas: list[str] = []

        for requisito in oferta.requisitos:
            dimension = self._clasificar_dimension(requisito.categoria, requisito.termino)
            if dimension == "formacion":
                puntaje, evidencia, pregunta = self._comparar_nivel(
                    requisito.termino,
                    evidencias["formacion"],
                    self._NIVELES_FORMACION,
                    "formación",
                )
            elif dimension == "nivel_experiencia":
                puntaje, evidencia, pregunta = self._comparar_experiencia(
                    requisito.termino,
                    evidencias["experiencia"],
                )
            else:
                evidencia = self._buscar_evidencia(requisito.termino, textos_cv)
                # Sin mención en el CV no se afirma incumplimiento (D2).
                puntaje = 100 if evidencia is not None else None
                pregunta = None

            evaluado = RequisitoEvaluado(
                tipo=requisito.tipo,
                termino=requisito.termino,
                dimension=dimension,
                cumple=None if puntaje is None else puntaje == 100,
                puntaje=puntaje,
                evidencia_cv=evidencia,
            )
            evaluados.append(evaluado)

            if pregunta:
                preguntas.append(pregunta)
            if not pregunta and puntaje != 100:
                brechas.append(
                    BrechaDetectada(
                        requisito_faltante=requisito.termino,
                        seccion_sugerida=self._sugerir_seccion(
                            requisito.categoria,
                            dimension,
                        ),
                        prioridad=(
                            "alta" if requisito.tipo == "obligatorio" else "media"
                        ),
                    )
                )

        puntaje = self._calcular_puntaje(evaluados)
        if not oferta.requisitos:
            preguntas.append(
                "La oferta no contiene requisitos evaluables para calcular el puntaje."
            )

        return ResultadoComparacion(
            requisitos_evaluados=evaluados,
            brechas=brechas,
            puntaje_inicial=puntaje,
            preguntas_aclaratorias=preguntas,
        )

    @classmethod
    def _clasificar_dimension(
        cls,
        categoria: str,
        termino: str,
    ) -> DimensionComparacion:
        categoria_normalizada = cls._normalizar(categoria)
        termino_normalizado = cls._normalizar(termino)

        if cls._CATEGORIAS_FORMACION.search(categoria_normalizada):
            return "formacion"
        if cls._nivel_explicito(termino_normalizado) is not None:
            return "nivel_experiencia"
        if cls._ANIOS_EXPERIENCIA.search(termino_normalizado):
            return "nivel_experiencia"
        if cls._CATEGORIAS_NIVEL.search(categoria_normalizada):
            return "nivel_experiencia"
        if cls._nivel_formacion(termino_normalizado) is not None:
            return "formacion"
        return "requisito"

    @classmethod
    def _comparar_nivel(
        cls,
        termino: str,
        evidencias: list[str],
        niveles: tuple[tuple[int, re.Pattern], ...],
        nombre_dimension: str,
    ) -> tuple[int | None, str | None, str | None]:
        esperado = cls._extraer_nivel(cls._normalizar(termino), niveles)
        if esperado is None:
            return (
                None,
                None,
                f"No se pudo determinar el nivel de {nombre_dimension} requerido "
                f"en la oferta: «{termino}».",
            )

        encontrado = cls._mejor_evidencia(esperado[0], evidencias, niveles)
        if encontrado is None:
            return (
                None,
                None,
                f"El CV no contiene evidencia explícita suficiente para confirmar "
                f"el nivel de {nombre_dimension} de «{termino}».",
            )

        diferencia = encontrado[0] - esperado[0]
        puntaje = 100 if diferencia >= 0 else 50 if diferencia == -1 else 0
        return puntaje, encontrado[1], None

    @classmethod
    def _comparar_experiencia(
        cls,
        termino: str,
        evidencias: list[str],
    ) -> tuple[int | None, str | None, str | None]:
        esperado = cls._ANIOS_EXPERIENCIA.search(cls._normalizar(termino))
        if esperado is None:
            return cls._comparar_nivel(
                termino,
                evidencias,
                cls._NIVELES_EXPERIENCIA,
                "experiencia",
            )

        anios_requeridos = int(esperado.group(1))
        candidatos = [
            (int(coincidencia.group(1)), texto)
            for texto in evidencias
            if (
                coincidencia := cls._ANIOS_EXPERIENCIA.search(
                    cls._normalizar(texto)
                )
            )
        ]
        if not candidatos:
            return (
                None,
                None,
                f"El CV no contiene una cantidad explícita de años de experiencia "
                f"para contrastar «{termino}».",
            )

        anios_candidato, evidencia = max(candidatos, key=lambda candidato: candidato[0])
        diferencia = anios_candidato - anios_requeridos
        puntaje = 100 if diferencia >= 0 else 50 if diferencia == -1 else 0
        return puntaje, evidencia, None

    @classmethod
    def _mejor_evidencia(
        cls,
        nivel_requerido: int,
        evidencias: list[str],
        niveles: tuple[tuple[int, re.Pattern], ...],
    ) -> tuple[int, str] | None:
        candidatos = []
        for evidencia in evidencias:
            nivel = cls._extraer_nivel(
                cls._normalizar(evidencia),
                niveles,
            )
            if nivel is not None:
                candidatos.append((nivel[0], evidencia))
        if not candidatos:
            return None

        superiores = [
            candidato for candidato in candidatos if candidato[0] >= nivel_requerido
        ]
        if superiores:
            return max(superiores, key=lambda candidato: candidato[0])
        return max(candidatos, key=lambda candidato: candidato[0])

    @staticmethod
    def _extraer_nivel(
        texto: str,
        niveles: tuple[tuple[int, re.Pattern], ...],
    ) -> tuple[int, str] | None:
        for nivel, patron in niveles:
            if patron.search(texto):
                return nivel, texto
        return None

    @classmethod
    def _nivel_explicito(cls, texto: str) -> tuple[int, str] | None:
        return cls._extraer_nivel(texto, cls._NIVELES_EXPERIENCIA)

    @classmethod
    def _nivel_formacion(cls, texto: str) -> tuple[int, str] | None:
        return cls._extraer_nivel(texto, cls._NIVELES_FORMACION)

    @classmethod
    def _calcular_puntaje(
        cls,
        evaluados: list[RequisitoEvaluado],
    ) -> int | None:
        grupos: dict[DimensionPuntaje, list[RequisitoEvaluado]] = {
            "obligatorio": [],
            "deseable": [],
            "nivel_experiencia": [],
            "formacion": [],
        }
        for requisito in evaluados:
            grupo: DimensionPuntaje
            if requisito.dimension == "requisito":
                grupo = requisito.tipo
            else:
                grupo = requisito.dimension
            grupos[grupo].append(requisito)

        grupos_activos = [grupo for grupo in grupos.values() if grupo]
        if not grupos_activos:
            return None
        if any(
            requisito.puntaje is None
            for grupo in grupos_activos
            for requisito in grupo
        ):
            return None

        peso_activo = sum(
            cls.PESOS[dimension]
            for dimension, grupo in grupos.items()
            if grupo
        )
        puntaje_ponderado = sum(
            (
                sum(requisito.puntaje or 0 for requisito in grupo)
                / len(grupo)
                / 100
            )
            * cls.PESOS[dimension]
            for dimension, grupo in grupos.items()
            if grupo
        )
        return round(puntaje_ponderado / peso_activo * 100)

    @classmethod
    def _normalizar(cls, texto: str) -> str:
        texto = unicodedata.normalize("NFD", texto.casefold())
        texto = "".join(
            caracter
            for caracter in texto
            if unicodedata.category(caracter) != "Mn"
        )
        return re.sub(r"\s+", " ", texto).strip()

    @classmethod
    def _contiene_termino(cls, termino: str, texto: str) -> bool:
        patron = rf"(?<!\w){re.escape(termino)}(?!\w)"
        return re.search(patron, texto) is not None

    @classmethod
    def _buscar_evidencia(cls, termino: str, textos: list[str]) -> str | None:
        termino_normalizado = cls._normalizar(termino)
        return next(
            (
                texto
                for texto in textos
                if cls._contiene_termino(
                    termino_normalizado,
                    cls._normalizar(texto),
                )
            ),
            None,
        )

    @classmethod
    def _obtener_textos_cv(cls, cv: CVAnalizado) -> list[str]:
        textos = [
            cv.perfil_resumido,
            *cv.habilidades_detectadas,
            *cv.experiencias_clave,
            *cv.idiomas_detectados,
            *cv.evidencias_verificables,
        ]
        for seccion in cv.secciones:
            textos.extend(
                [seccion.nombre, seccion.contenido, *seccion.elementos]
            )
        return [texto for texto in textos if texto.strip()]

    @classmethod
    def _obtener_evidencias_cv(cls, cv: CVAnalizado) -> dict[str, list[str]]:
        evidencias = cv.evidencias_verificables
        return {
            "experiencia": [texto for texto in evidencias if texto.strip()],
            "formacion": [
                texto
                for texto in evidencias
                if texto.strip()
                and not re.search(
                    r"\b(?:en curso|estudiando|cursando|currently studying|"
                    r"currently enrolled|in progress|ongoing|student)\b",
                    cls._normalizar(texto),
                )
            ],
        }

    @classmethod
    def _sugerir_seccion(
        cls,
        categoria: str,
        dimension: DimensionComparacion,
    ) -> str:
        categoria = cls._normalizar(categoria)
        if dimension == "formacion" or re.search(
            r"\b(?:formacion|educacion)\b", categoria
        ):
            return "Educación"
        if "idioma" in categoria:
            return "Idiomas"
        if dimension == "nivel_experiencia" or "experiencia" in categoria:
            return "Experiencia"
        if "proyecto" in categoria:
            return "Proyectos"
        return "Habilidades"
