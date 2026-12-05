from abc import ABC, abstractmethod
from typing import Type, TypeVar, Dict, Any, Optional
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class InvalidLLMResponse(RuntimeError):
    """Un proveedor respondió, pero su contenido no cumple el esquema solicitado."""


class ProveedoresNoDisponibles(RuntimeError):
    """Todos los proveedores configurados fallaron (RN12)."""


class IntentoAbandonado(RuntimeError):
    """Nadie espera ya el resultado: no se inician más llamadas."""


class ProveedorNoConfigurado(ValueError):
    """No hay ningún proveedor LLM configurado."""


class LLMPort(ABC):
    """
    Puerto abstracto para interacción con Modelos de Lenguaje (LLM).
    Permite generación estructurada mediante esquemas Pydantic.
    """

    @abstractmethod
    def generar(
        self, 
        prompt: str, 
        esquema: Type[T], 
        system_instruction: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Recibe un prompt y una clase Pydantic, y devuelve un diccionario 
        que cumple estrictamente con el esquema especificado.
        """
        pass