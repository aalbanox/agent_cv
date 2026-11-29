import asyncio
from typing import Type, TypeVar, Dict, Any, Optional, List
from pydantic import BaseModel
from agente_cv.adapters.llm_adapter import LLMAdapter

T = TypeVar("T", bound=BaseModel)

class OrchestratorService:
    def __init__(self, llm_adapter: LLMAdapter):
        self.llm = llm_adapter
        self.max_reintentos = 2
        self.timeout_segundos = 60  # <--- AUMENTADO A 60 SEGUNDOS

    async def _ejecutar_con_timeout_y_reintentos(
        self, prompt: str, esquema: Type[T], system_instruction: Optional[str] = None
    ) -> Dict[str, Any]:
        for intento in range(self.max_reintentos):
            try:
                resultado = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.llm.generar, prompt, esquema, system_instruction
                    ),
                    timeout=self.timeout_segundos
                )
                return resultado
            except asyncio.TimeoutError:
                print(f"[Orquestador] Timeout en el intento {intento + 1}. Reintentando...")
            except Exception as e:
                print(f"[Orquestador] Error en intento {intento + 1}: {repr(e)}")
        
        raise RuntimeError(f"Fallo tras {self.max_reintentos} intentos para el prompt: {prompt[:50]}...")

    async def procesar_en_paralelo(
        self, tareas: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        tareas_async = []
        for tarea in tareas:
            tareas_async.append(
                self._ejecutar_con_timeout_y_reintentos(
                    prompt=tarea["prompt"],
                    esquema=tarea["esquema"],
                    system_instruction=tarea.get("system_instruction")
                )
            )
        
        resultados = await asyncio.gather(*tareas_async, return_exceptions=True)
        
        resultados_finales = []
        for i, res in enumerate(resultados):
            if isinstance(res, Exception):
                print(f"[Orquestador] Falló la tarea {i}: {res}")
                resultados_finales.append({"error": str(res)})
            else:
                resultados_finales.append(res)
                
        return resultados_finales