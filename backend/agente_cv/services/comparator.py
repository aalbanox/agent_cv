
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

    EQUIVALENCIAS = {
        "bases de datos sql": ("sql",),
        "control de versiones con git": ("git",),
        "formacion en ingenieria informatica o carreras afines": (
            "ingenieria informatica",
        ),
        "formacion en ingenieria informatica": (
            "ingenieria informatica",
        ),
        "trabajo en equipo": (
            "trabajar en equipo",
            "trabajo en equipo",
        ),
    }

    def compare(self, entrada: ComparacionInput) -> ResultadoComparacion:
        cv = entrada.cv
        oferta = entrada.oferta

        textos_cv = self._obtener_textos_cv(cv)
        textos_normalizados = [
            self._normalizar(texto) for texto in textos_cv
        ]

        requisitos_formacion = [
            r for r in oferta.requisitos
            if self._es_requisito_formacion(r)
        ]

        requisitos_generales = [
            r for r in oferta.requisitos
            if not self._es_requisito_formacion(r)
        ]

        obligatorios = [
            r for r in requisitos_generales
            if r.tipo == "obligatorio"
        ]

        deseables = [
            r for r in requisitos_generales
            if r.tipo == "deseable"
        ]

        evaluados = []
        brechas = []

        cumplidos_obligatorios = 0
        cumplidos_deseables = 0
        cumplidos_formacion = 0

        for requisito in oferta.requisitos:
            termino = requisito.termino

            evidencia = next(
                (
                    texto
                    for texto, normalizado in zip(
                        textos_cv, textos_normalizados
                    )
                    if self._coincide_requisito(
                        termino, normalizado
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

            if cumple and self._es_requisito_formacion(requisito):
                cumplidos_formacion += 1
            elif cumple and requisito.tipo == "obligatorio":
                cumplidos_obligatorios += 1
            elif cumple and requisito.tipo == "deseable":
                cumplidos_deseables += 1
            else:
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

        componentes = []

        if obligatorios:
            componentes.append((
                self._calcular_puntaje(
                    cumplidos_obligatorios,
                    len(obligatorios),
                    self.PESO_OBLIGATORIOS,
                ),
                self.PESO_OBLIGATORIOS,
            ))

        if deseables:
            componentes.append((
                self._calcular_puntaje(
                    cumplidos_deseables,
                    len(deseables),
                    self.PESO_DESEABLES,
                ),
                self.PESO_DESEABLES,
            ))

        if requisitos_formacion:
            componentes.append((
                self._calcular_puntaje(
                    cumplidos_formacion,
                    len(requisitos_formacion),
                    self.PESO_NIVEL_FORMACION,
                ),
                self.PESO_NIVEL_FORMACION,
            ))

        peso_activo = sum(peso for _, peso in componentes)

        puntaje = (
            round(
                sum(puntos for puntos, _ in componentes)
                / peso_activo * 100
            )
            if peso_activo
            else 0
        )

        return ResultadoComparacion(
            requisitos_evaluados=evaluados,
            brechas=brechas,
            puntaje_inicial=min(100, puntaje),
            preguntas_aclaratorias=[],
        )

    @classmethod
    def _es_requisito_formacion(cls, requisito) -> bool:
        categoria = cls._normalizar(requisito.categoria)
        termino = cls._normalizar(requisito.termino)

        indicadores = (
            "formacion",
            "educacion",
            "nivel academico",
            "nivel educativo",
            "grado academico",
            "titulo profesional",
            "estudios universitarios",
            "estudios tecnicos",
            "bachiller",
            "maestria",
            "doctorado",
        )

        return any(
            indicador in categoria or indicador in termino
            for indicador in indicadores
        )

    @classmethod
    def _coincide_requisito(
        cls,
        termino: str,
        texto_cv_normalizado: str,
    ) -> bool:
        termino_normalizado = cls._normalizar(termino)

        if not termino_normalizado:
            return False

        if termino_normalizado in texto_cv_normalizado:
            return True

        equivalencias = cls.EQUIVALENCIAS.get(
            termino_normalizado, ()
        )

        return any(
            cls._contiene_frase(texto_cv_normalizado, alternativa)
            for alternativa in equivalencias
        )

    @staticmethod
    def _contiene_frase(texto: str, frase: str) -> bool:
        patron = r"(?<!\w)" + re.escape(frase) + r"(?!\w)"
        return re.search(patron, texto) is not None

    @staticmethod
    def _calcular_puntaje(
        cumplidos: int,
        total: int,
        peso: int,
    ) -> int:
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
        texto = re.sub(r"\s+", " ", texto)
        return texto.strip()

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

        return [
            texto for texto in textos
            if texto and texto.strip()
        ]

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
