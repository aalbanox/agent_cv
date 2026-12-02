import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Callable, Literal, Optional, Type, TypeVar
from uuid import uuid4
from pydantic import BaseModel, ValidationError

from agente_cv.ports.llm import InvalidLLMResponse, LLMPort

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ProviderAttempt:
    call_id: str
    attempt: int
    provider: Literal["gemini", "groq"]
    model: str
    schema_name: str
    outcome: Literal["success", "invalid_response", "error"]
    error_type: str | None = None


def _contexto_error(exc: Exception) -> str:
    contexto = []
    codigo = getattr(exc, "status_code", None)
    if not isinstance(codigo, int):
        codigo = getattr(exc, "code", None)
    if isinstance(codigo, int):
        contexto.append(f"HTTP {codigo}")

    estado = getattr(exc, "status", None)
    if isinstance(estado, str) and estado:
        contexto.append(f"estado {estado}")

    if isinstance(exc, ValidationError):
        errores = exc.errors(include_input=False)
        campos = sorted(
            {
                ".".join(str(parte) for parte in error["loc"])
                for error in errores
                if error.get("loc")
            }
        )
        tipos = sorted({error["type"] for error in errores if error.get("type")})
        if campos:
            contexto.append("campos " + ", ".join(campos))
        if tipos:
            contexto.append("validación " + ", ".join(tipos))

    return "; ".join(contexto) if contexto else "sin código o estado disponible"


class LLMAdapter(LLMPort):
    """Adaptador de LLM con Gemini como proveedor principal y Groq como respaldo (T06)."""

    def __init__(
        self,
        *,
        gemini_api_key: Optional[str] = None,
        groq_api_key: Optional[str] = None,
        gemini_model: Optional[str] = None,
        groq_model: Optional[str] = None,
        client_gemini: Any = None,
        client_groq: Any = None,
        on_provider_attempt: Callable[[ProviderAttempt], None] | None = None,
    ):
        self._on_provider_attempt = on_provider_attempt
        self.gemini_api_key = (
            gemini_api_key if gemini_api_key is not None else os.getenv("GEMINI_API_KEY")
        )
        self.groq_api_key = (
            groq_api_key if groq_api_key is not None else os.getenv("GROQ_API_KEY")
        )
        self.gemini_model = gemini_model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.groq_model = groq_model or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

        self.client_gemini = client_gemini
        if self.client_gemini is None and self.gemini_api_key:
            from google import genai

            self.client_gemini = genai.Client(api_key=self.gemini_api_key)

        self.client_groq = client_groq
        if self.client_groq is None and self.groq_api_key:
            from groq import Groq

            self.client_groq = Groq(api_key=self.groq_api_key)

    def generar(
        self,
        prompt: str,
        esquema: Type[T],
        system_instruction: Optional[str] = None,
    ) -> dict[str, Any]:
        if not self.client_gemini and not self.client_groq:
            raise ValueError(
                "No se han configurado proveedores LLM (GEMINI_API_KEY o GROQ_API_KEY)."
            )

        call_id = uuid4().hex
        attempt = 0
        errores: list[str] = []
        respuestas_invalidas: list[InvalidLLMResponse] = []

        if self.client_gemini is not None:
            attempt += 1
            try:
                raw_text = self._generar_con_gemini(prompt, esquema, system_instruction)
                resultado = self._parse_and_validate(raw_text, esquema)
            except InvalidLLMResponse as exc:
                self._record_attempt(
                    call_id=call_id,
                    attempt=attempt,
                    provider="gemini",
                    model=self.gemini_model,
                    schema=esquema,
                    outcome="invalid_response",
                    error=exc,
                )
                logger.warning("Respuesta inválida del proveedor Gemini.")
                respuestas_invalidas.append(exc)
                errores.append("Gemini: respuesta inválida")
            except Exception as exc:
                self._record_attempt(
                    call_id=call_id,
                    attempt=attempt,
                    provider="gemini",
                    model=self.gemini_model,
                    schema=esquema,
                    outcome="error",
                    error=exc,
                )
                logger.warning(
                    "Fallo en proveedor principal Gemini: %s (%s)",
                    type(exc).__name__,
                    _contexto_error(exc),
                )
                errores.append(f"Gemini: {type(exc).__name__}")
            else:
                self._record_attempt(
                    call_id=call_id,
                    attempt=attempt,
                    provider="gemini",
                    model=self.gemini_model,
                    schema=esquema,
                    outcome="success",
                )
                return resultado

        if self.client_groq is not None:
            attempt += 1
            try:
                raw_text = self._generar_con_groq(prompt, esquema, system_instruction)
                resultado = self._parse_and_validate(raw_text, esquema)
            except InvalidLLMResponse as exc:
                self._record_attempt(
                    call_id=call_id,
                    attempt=attempt,
                    provider="groq",
                    model=self.groq_model,
                    schema=esquema,
                    outcome="invalid_response",
                    error=exc,
                )
                logger.warning("Respuesta inválida del proveedor Groq.")
                respuestas_invalidas.append(exc)
                errores.append("Groq: respuesta inválida")
            except Exception as exc:
                self._record_attempt(
                    call_id=call_id,
                    attempt=attempt,
                    provider="groq",
                    model=self.groq_model,
                    schema=esquema,
                    outcome="error",
                    error=exc,
                )
                logger.warning(
                    "Fallo en proveedor de respaldo Groq: %s (%s)",
                    type(exc).__name__,
                    _contexto_error(exc),
                )
                errores.append(f"Groq: {type(exc).__name__}")
            else:
                self._record_attempt(
                    call_id=call_id,
                    attempt=attempt,
                    provider="groq",
                    model=self.groq_model,
                    schema=esquema,
                    outcome="success",
                )
                return resultado

        if respuestas_invalidas:
            raise InvalidLLMResponse(
                "Los proveedores LLM devolvieron respuestas que no cumplen el esquema."
            ) from respuestas_invalidas[-1]
        raise RuntimeError(
            "Todos los proveedores LLM fallaron (" + "; ".join(errores) + ")."
        )

    def _record_attempt(
        self,
        call_id: str,
        attempt: int,
        provider: Literal["gemini", "groq"],
        model: str,
        schema: Type[BaseModel],
        outcome: Literal["success", "invalid_response", "error"],
        error: Exception | None = None,
    ) -> None:
        if self._on_provider_attempt is None:
            return
        self._on_provider_attempt(
            ProviderAttempt(
                call_id=call_id,
                attempt=attempt,
                provider=provider,
                model=model,
                schema_name=schema.__name__,
                outcome=outcome,
                error_type=type(error).__name__ if error is not None else None,
            )
        )

    def _generar_con_gemini(
        self,
        prompt: str,
        esquema: Type[T],
        system_instruction: Optional[str],
    ) -> str:
        try:
            from google.genai import types

            config: Any = types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=esquema,
                system_instruction=system_instruction,
            )
        except ImportError:
            config = {
                "response_mime_type": "application/json",
                "response_schema": esquema,
                "system_instruction": system_instruction,
            }

        response = self.client_gemini.models.generate_content(
            model=self.gemini_model,
            contents=prompt,
            config=config,
        )
        return response.text

    def _generar_con_groq(
        self,
        prompt: str,
        esquema: Type[T],
        system_instruction: Optional[str],
    ) -> str:
        schema_json = json.dumps(esquema.model_json_schema(), ensure_ascii=False)
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append(
            {
                "role": "user",
                "content": (
                    "Responde EXCLUSIVAMENTE con un objeto JSON válido que cumpla este "
                    f"esquema JSON:\n{schema_json}\n\nSolicitud:\n{prompt}"
                ),
            }
        )
        chat_completion = self.client_groq.chat.completions.create(
            messages=messages,
            model=self.groq_model,
            response_format={"type": "json_object"},
        )
        return chat_completion.choices[0].message.content

    @staticmethod
    def _parse_and_validate(raw_text: str, esquema: Type[T]) -> dict[str, Any]:
        if not raw_text or not isinstance(raw_text, str):
            raise InvalidLLMResponse("La respuesta del LLM está vacía.")
        try:
            data = json.loads(raw_text)
            validated = esquema.model_validate(data)
        except (json.JSONDecodeError, ValidationError, TypeError) as exc:
            raise InvalidLLMResponse(
                f"La respuesta del LLM no cumple el esquema {esquema.__name__}."
            ) from exc
        return validated.model_dump()
