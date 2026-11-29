from dotenv import load_dotenv
load_dotenv()  # <--- ¡ESTA ES LA LÍNEA MÁGICA! Carga el .env antes de todo

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from agente_cv.api.routes import router

app = FastAPI(title="AgenteCV API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)