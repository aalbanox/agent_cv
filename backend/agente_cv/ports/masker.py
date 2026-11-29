from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class MaskedText:
    """Resultado de enmascarar datos personales antes de invocar un LLM o persistir."""

    texto_enmascarado: str
    mapa: dict[str, str] = field(default_factory=dict)


class MaskerPort(Protocol):
    """Puerto para enmascarado reversible de PII (RF10)."""

    def mask(self, texto: str) -> MaskedText: ...

    def restore(self, texto: str, mapa: dict[str, str]) -> str: ...
