## 🚀 Módulo de Integración LLM y Orquestación (Centeno)

*Responsable:* Centeno Alanocca Gonzalo Mario

### 🛠️ Tareas Completadas (Etapa 1 y 2)

- *[T01] Configuración Base:* Estructura del repositorio bajo arquitectura hexagonal, configuración de entorno (.env), y archivo main.py para FastAPI.
- *[T02] Contratos y Puertos:* Definición de la interfaz LLMPort y esquemas de validación con Pydantic.
- *[T06] Adaptador de LLM:* Implementación de LLMAdapter con integración a Gemini (modelo principal) y Groq (fallback automático). 
- *[T10] Orquestador:* Creación de OrchestratorService para manejar paralelismo con asyncio.gather, timeouts y sistema de reintentos.
- *[T17] Agente y SSE:* Implementación del endpoint POST /api/adaptar con StreamingResponse para enviar eventos SSE (Server-Sent Events) en tiempo real al frontend (estados: iniciando, parsing, procesando, completado).

### 🧩 Endpoints Disponibles para el Equipo
- POST /api/adaptar: Recibe { cv_texto: str, oferta_texto: str } y devuelve un stream SSE con los resultados de la IA.

### ⚙️ Cómo levantar el servidor localmente
1. Asegurarse de tener el archivo .env con las variables GEMINI_API_KEY y GROQ_API_KEY.
2. Ejecutar: python main.py
3. La API estará disponible en: http://127.0.0.1:8000

### 📦 Dependencias Clave Añadidas
- fastapi
- uvicorn
- google-genai
- groq
- python-dotenv