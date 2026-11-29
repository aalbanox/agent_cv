from json import JSONDecodeError
import re
from pathlib import Path
from typing import Any, Sequence, Type, TypeVar
from pydantic import BaseModel
from pydantic import ValidationError
from agente_cv.ports.llm import InvalidLLMResponse, LLMPort

T = TypeVar("T", bound=BaseModel)

PLACEHOLDER_RE = re.compile(r"\[[A-Z0-9_]{2,}\]")
SYSTEM_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


class StructuredOutputError(RuntimeError):
    """El LLM no produjo una respuesta que cumpla el esquema solicitado."""


def load_system_prompt(filename: str) -> str:
    return (SYSTEM_PROMPTS_DIR / filename).read_text(encoding="utf-8").strip()


def invoke_structured(
    llm: LLMPort,
    *,
    prompt: str,
    esquema: Type[T],
    system_instruction: str,
) -> T:
    """Invoca LLMPort, reintenta una respuesta inválida y valida el esquema Pydantic."""
    last_error: Exception | None = None
    for attempt in range(2):
        retry_prompt = prompt
        if attempt:
            retry_prompt += (
                "\n\nLa respuesta anterior no cumplió el esquema requerido. "
                "Corrige el resultado y responde únicamente con un objeto JSON válido "
                "que cumpla todos los campos y tipos del esquema."
            )

        try:
            raw: Any = llm.generar(
                prompt=retry_prompt,
                esquema=esquema,
                system_instruction=system_instruction,
            )
        except InvalidLLMResponse as exc:
            last_error = exc
            continue

        try:
            if isinstance(raw, esquema):
                return raw
            if isinstance(raw, str):
                return esquema.model_validate_json(raw)
            return esquema.model_validate(raw)
        except (
            ValidationError,
            JSONDecodeError,
            TypeError,
        ) as exc:
            last_error = exc

    raise StructuredOutputError(
        f"El LLM no devolvió una respuesta válida para {esquema.__name__} "
        "tras 2 intentos."
    ) from last_error


def dedupe_strings(values: Sequence[str]) -> list[str]:
    """Elimina duplicados preservando el orden (comparación insensible a mayúsculas)."""
    seen: set[str] = set()
    result: list[str] = []
    for item in values:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def missing_placeholders(original: str, proposed: str) -> list[str]:
    """Detecta placeholders de enmascarado presentes en original y ausentes en proposed."""
    expected = PLACEHOLDER_RE.findall(original)
    return [token for token in expected if token not in proposed]
