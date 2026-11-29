import asyncio
import json
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import AsyncGenerator

# Importamos tus clases reales
from agente_cv.adapters.llm_adapter import LLMAdapter
from agente_cv.services.orchestrator import OrchestratorService

router = APIRouter()

# Dependencia para inyectar el adaptador y el orquestador
def get_orquestador() -> OrchestratorService:
    return OrchestratorService(LLMAdapter())

# Esquema de ejemplo para la petición del frontend
class PeticionAdaptacion(BaseModel):
    cv_texto: str
    oferta_texto: str

@router.post("/api/adaptar")
async def adaptar_cv(
    peticion: PeticionAdaptacion, 
    orquestador: OrchestratorService = Depends(get_orquestador)
):
    """
    Endpoint principal (T17) que usa SSE para enviar progreso en tiempo real.
    """
    async def generador_eventos() -> AsyncGenerator[str, None]:
        try:
            # 1. Enviar estado inicial
            yield f"data: {json.dumps({'status': 'iniciando', 'message': 'Recibiendo datos...'})}\n\n"
            await asyncio.sleep(0.5) # Simulamos un pequeño retraso de procesamiento local

            # 2. Aquí llamarías a los parsers de tus compañeros (Nuñez/Valencia)
            yield f"data: {json.dumps({'status': 'parsing', 'message': 'Extrayendo texto de CV y oferta...'})}\n\n"
            
            # 3. Definir las tareas para el LLM (Reescritura)
            # (Esto es un ejemplo simplificado, aquí usarías tus esquemas Pydantic reales)
            class SeccionReescrita(BaseModel):
                seccion: str
                contenido_nuevo: str

            tareas_llm = [
                {
                    "prompt": f"Reescribe la sección de experiencia para esta oferta: {peticion.oferta_texto}",
                    "esquema": SeccionReescrita,
                    "system_instruction": "Eres un experto en RRHH."
                },
                {
                    "prompt": f"Reescribe la sección de educación para esta oferta: {peticion.oferta_texto}",
                    "esquema": SeccionReescrita,
                    "system_instruction": "Eres un experto en RRHH."
                }
            ]

            # 4. Ejecutar el orquestador en paralelo
            yield f"data: {json.dumps({'status': 'procesando', 'message': 'La IA está reescribiendo las secciones en paralelo...'})}\n\n"
            
            resultados = await orquestador.procesar_en_paralelo(tareas_llm)

            # 5. Enviar los resultados finales
            yield f"data: {json.dumps({'status': 'completado', 'resultados': resultados})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'status': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(generador_eventos(), media_type="text/event-stream")