import os
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agente_cv.api.errors import ErrorApi, manejar_error_api
from agente_cv.api.routes import router
from agente_cv.api.adaptations import router as adaptations_router
from agente_cv.api.carta import router as carta_router
from agente_cv.api.entrevista import router as entrevista_router
from agente_cv.api.historial import router as historial_router
from agente_cv.api.master_cv_routes import router as master_cv_router
from agente_cv.api.auth import router as auth_router
from agente_cv.api.invitations import router as invitations_router
from agente_cv.api.carreras import router as carreras_router
from agente_cv.api.plantillas import router as plantillas_router
from agente_cv.api.biblioteca import router as biblioteca_router
from agente_cv.api.revision import router as revision_router
from agente_cv.api.administracion import router as administracion_router
from agente_cv.api.ofertas import router as ofertas_router


def _parse_allowed_origins() -> list[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:5173"]


allowed_origins = _parse_allowed_origins()

app = FastAPI(title="AgenteCV API")
app.add_exception_handler(ErrorApi, manejar_error_api)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials="*" not in allowed_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Access-Token"],
    expose_headers=["Content-Disposition"],
)

app.include_router(router)
app.include_router(historial_router)
app.include_router(adaptations_router)
app.include_router(carta_router)
app.include_router(entrevista_router)
app.include_router(master_cv_router)
app.include_router(auth_router)
app.include_router(invitations_router)
app.include_router(carreras_router)
app.include_router(plantillas_router)
app.include_router(biblioteca_router)
app.include_router(revision_router)
app.include_router(ofertas_router)
app.include_router(administracion_router)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
