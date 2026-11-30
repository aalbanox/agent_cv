# AgenteCV

AgenteCV adapta un currículum a una oferta laboral. El flujo de backend analiza la
oferta y el CV, propone cambios con trazabilidad hacia el texto original y verifica
la fidelidad de cada propuesta. El objetivo es no añadir experiencia, habilidades,
métricas ni datos que la persona no haya proporcionado.

> **Estado del repositorio:** esta documentación describe el checkout local de la
> rama `Valencia` y el trabajo revisado el 29 de noviembre de 2026. Hay
> módulos implementados, pero la integración completa entre frontend y backend,
> autenticación de servidor y despliegue todavía están pendientes. Las sugerencias
> generadas por modelos requieren revisión humana.

## Estructura

```text
backend/
  agente_cv/
    adapters/       Adaptadores de LLM, parser, exportador y persistencia
    api/            Rutas FastAPI y eventos SSE
    db/             Modelos y sesiones SQLAlchemy
    ports/          Contratos LLM, parser, exportador, repositorio y masker
    schemas/        Contratos Pydantic de análisis, comparación y cambios
    services/       Analizadores, reescritor, verificador y pipeline
      prompts/      Prompts de sistema en archivos separados
  migrations/       Migraciones Alembic
  tests/            Pruebas unitarias e integración local
  main.py           Aplicación FastAPI
src/
  pages/            Pantallas React
  services/         Servicios de autenticación y adaptación del frontend
```

La carpeta `Cronograma/` está excluida de Git por el `.gitignore` raíz. La hoja de
ruta se usa localmente para el seguimiento del equipo.

## Backend

### Flujo de adaptación

`AdaptationPipelineService` coordina estos módulos:

1. `OfferAnalyzer`: extrae puesto, empresa, idioma, requisitos obligatorios y
   deseables, palabras clave ATS y responsabilidades.
2. `CVAnalyzer`: analiza el texto que el pipeline ya pasó por `RegexMasker` y
   devuelve perfil, secciones, habilidades y evidencias.
3. `SectionRewriter`: propone cambios con fragmento original exacto y fuente.
   Descarta fragmentos inexistentes, ambiguos, solapados o que eliminen marcadores
   de privacidad.
4. `ChangeVerifier`: asigna niveles 0 a 3. En modo `moderado` se proponen niveles
   0 y 1; en modo `estricto`, solo nivel 0. Los niveles no aceptables pueden
   reintentarse hasta dos veces; si siguen sin cumplir, quedan bloqueados.

Los contratos de entrada y salida se validan con Pydantic. Las llamadas usan
`LLMPort` por inyección; Gemini es el proveedor principal y Groq el respaldo. Las
claves no se almacenan en el código. Los prompts de análisis, reescritura,
verificación y corrección están en `backend/agente_cv/services/prompts/`.

`RegexMasker` está integrado en el pipeline antes de las llamadas al LLM. Detecta
correos, algunos teléfonos peruanos, DNI de ocho dígitos y nombres precedidos por
etiquetas como `Nombre:`. Es una protección parcial basada en patrones, no una
garantía de anonimización; puede dejar datos personales sin detectar. La API actual
recibe texto JSON, no archivos PDF/DOCX.

### API disponible

- `GET /api/health`: comprobación básica de disponibilidad.
- `POST /api/adaptar`: recibe `cv_texto`, `oferta_texto` y, opcionalmente,
  `rigor` (`moderado` o `estricto`) e `idioma` (`es` o `en`). Devuelve eventos SSE
  con estados del análisis, reescritura, verificación y resultado.

El endpoint aplica un límite en memoria de 10 solicitudes por minuto y dirección
IP. `API_ACCESS_TOKEN` permite exigir un token Bearer compartido si se configura;
si está vacío, el endpoint no exige autenticación. Esto no sustituye la
autenticación de usuarios, que todavía no está integrada en el backend. El límite
en memoria tampoco coordina varias instancias del servicio.

El endpoint no persiste el resultado, CV ni decisiones, y todavía no está conectado
al flujo de carga del frontend. El contrato de `backend/CONTRATO_API_V1.md` describe
funcionalidades acordadas, no rutas ya implementadas.

### Datos y documentos

Hay modelos SQLAlchemy, repositorio, parser PDF/DOCX, exportador PDF/DOCX y una
migración Alembic inicial. El parser y exportador tienen pruebas locales, pero no
están conectados a las rutas actuales de adaptación. La API no ofrece todavía carga
de CV, autenticación de usuarios, decisiones persistidas ni exportación aprobada.
La base de datos no está integrada en el flujo actual de `/api/adaptar`.

No se ha verificado PostgreSQL en vivo, Neon, Render ni Cloudflare Pages. El
contrato v1 exige cifrar el archivo original y el mapa reversible; ese ciclo de
almacenamiento y restauración aún no está implementado en la API activa.

## Requisitos

- Python 3.12 es la versión objetivo del proyecto.
- Node.js y npm para el frontend.
- Claves de Gemini o Groq para usar proveedores reales. Las pruebas usan dobles
  simulados y no consumen cuota de LLM.

Las dependencias Python se declaran en `backend/requirements.txt` y las
dependencias de pruebas en `backend/requirements-dev.txt`. Los archivos
`requirements-nunez*.txt` se conservan para la entrega original del módulo de
documentos y persistencia.

## Configuración y ejecución local

### Backend

Desde PowerShell, en la raíz del repositorio:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edita `backend/.env` y añade las claves necesarias:

```dotenv
DATABASE_URL=sqlite:///./agentecv.db
GEMINI_API_KEY=
GROQ_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_MODEL=openai/gpt-oss-120b
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
API_ACCESS_TOKEN=
```

No uses valores reales de claves en `.env.example` ni los subas al repositorio.
Si ya existe `backend/.env`, actualiza también allí `GEMINI_MODEL` a
`gemini-3.5-flash-lite`; copiar el ejemplo no reemplaza un `.env` existente. Con
las dependencias instaladas, inicia la API desde `backend/`:

```powershell
python -m alembic upgrade head
python main.py
```

La API escucha por defecto en `http://127.0.0.1:8000`. Si no hay proveedor LLM
configurado, las llamadas a `/api/adaptar` no podrán generar resultados.

### Frontend

Desde la raíz del repositorio:

```powershell
npm install
npm run dev
```

La aplicación de desarrollo de Vite queda disponible normalmente en
`http://localhost:5173`.

### Evaluación manual del LLM

`backend/evaluacion_llm.py` ejecuta seis pipelines sobre casos sintéticos y puede
consumir muchas llamadas y cuota de los proveedores. Solo ejecútalo con
`--confirmar-llamadas-externas`; no es parte de las pruebas automáticas. No produce
puntaje ATS porque T11 aún no está implementado. El modelo `gemini-2.5-flash`
respondió `404 NOT_FOUND` en la prueba local del 29 de noviembre de 2026; el
ejemplo de configuración usa ahora `gemini-3.5-flash-lite`, pero ese modelo aún
no se ha validado con una llamada real desde este repositorio.

## Pruebas y verificaciones

Ejecuta la suite del backend desde su directorio para que los imports del módulo
`agente_cv` se resuelvan:

```powershell
cd backend
python -m pytest tests -q
```

Desde la raíz se pueden verificar sintaxis y frontend:

```powershell
python -m compileall -q backend
npm run build
npm run lint
```

En la revisión local del 29 de noviembre de 2026, `pytest` ejecutó 48 pruebas;
la compilación Vite y ESLint terminaron correctamente. Las pruebas se ejecutaron
con Python 3.14; todavía falta validar la versión objetivo Python 3.12. Las
pruebas usan dobles simulados para el LLM y no validan credenciales, cuotas,
respuestas de proveedores reales ni despliegue.

## Estado de integración y pendientes

- **Backend disponible:** análisis, reescritura y verificación sobre texto por
  `/api/adaptar`, eventos SSE, validación Pydantic, adaptador Gemini/Groq y
  enmascaramiento regex. El token Bearer es opcional y compartido; si no se
  configura, el endpoint no autentica al usuario.
- **Frontend en modo de demostración:** el registro e inicio de sesión generan
  sesiones locales cuando no está activada una API de autenticación. La pantalla
  de carga no extrae ni envía el archivo; el progreso y las propuestas son
  sintéticos. Los puntajes y métricas de ejemplo (por ejemplo, 92/100) no son
  mediciones reales. La aprobación se guarda en `sessionStorage` y la descarga
  actual es texto, no un CV PDF/DOCX exportado por el backend.
- **Rutas de interfaz pendientes:** los enlaces de recuperación, privacidad y
  términos no están registrados en `App.jsx`.
- **Privacidad pendiente:** el enmascaramiento regex no detecta toda PII. No hay
  autenticación/autorización real, aislamiento por usuario, carga segura de
  documentos ni persistencia del mapa reversible cifrado en la API activa.
- **T08 pendiente de integración:** el último avance de perfil maestro en la rama
  de Nuñez no se incluye en este corte. Sus dependencias de autenticación y
  enmascaramiento aún son stubs, y el servicio guarda el archivo original sin
  cifrar; debe corregirse antes de integrarlo según el contrato v1.
- **Integración pendiente:** conectar extracción/carga de CV, SSE, resultados,
  decisiones y exportación real entre interfaz y backend. El contrato v1 no implica
  que esos endpoints existan.
- **Evaluación pendiente:** T11 debe aportar un comparador ATS antes de publicar
  puntajes. Faltan pruebas de extremo a extremo y validación con PostgreSQL real,
  proveedores LLM, CI, Docker y despliegue.

No hay un `docker-compose` ni una configuración CI versionada en el repositorio
revisado. No se ha desplegado el sistema en producción. No usar la experiencia
actual como un servicio de producción ni cargar CV reales hasta completar los
controles de autenticación, privacidad y almacenamiento.

## Ramas

El trabajo de integración se realiza en `Valencia`. El repositorio remoto tiene
una rama `main`; no existe una rama remota llamada `master`. La integración o
publicación de cambios en `main` debe hacerse tras revisar el alcance y validar
los cambios que se quieran incluir.
