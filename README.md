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
2. `CVAnalyzer`: analiza texto del CV que **ya debe venir enmascarado** y devuelve
   perfil, secciones, habilidades y evidencias.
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

El puerto `MaskerPort` está definido, pero la implementación del enmascarador
corresponde a su módulo y aún debe integrarse. El endpoint de adaptación espera
texto previamente enmascarado; no debe enviarse un CV con datos personales sin
pasar antes por ese módulo.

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

El pipeline no persiste todavía el resultado de la adaptación ni está conectado al
flujo de carga actual del frontend.

### Datos y documentos

Hay modelos SQLAlchemy y una migración Alembic para SQLite local o PostgreSQL.
El parser admite documentos PDF y DOCX con límites de tamaño y complejidad. El
exportador genera PDF y DOCX. La lógica de exportación aplica cambios aprobados y
conserva la versión enmascarada en la persistencia.

Estos componentes cuentan con pruebas locales, pero no se ha verificado una
integración en vivo con PostgreSQL, Neon, Render ni Cloudflare Pages.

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
GEMINI_MODEL=gemini-2.5-flash
GROQ_MODEL=openai/gpt-oss-120b
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
API_ACCESS_TOKEN=
```

No uses valores reales de claves en `.env.example` ni los subas al repositorio.
Con las dependencias instaladas, inicia la API desde `backend/`:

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

En la revisión local del 29 de noviembre de 2026, `pytest` ejecutó 38 pruebas,
`compileall`, la compilación Vite y ESLint terminaron correctamente. Esa ejecución
usó Python 3.14; todavía falta repetirla con la versión objetivo Python 3.12. Las
pruebas no validan respuestas de proveedores reales ni el despliegue.

## Estado de integración y pendientes

- **Implementado localmente:** contratos Pydantic, analizadores, reescritor,
  verificador, pipeline, adaptador Gemini/Groq, orquestador, ruta SSE, parser,
  exportador, modelos y migración.
- **Pendiente:** implementar e integrar el enmascarador antes del envío de CV al
  LLM; integrar autenticación y autorización de servidor; conectar la carga y la
  pantalla de progreso del frontend con la API.
- **Pendiente:** alinear la revisión de cambios de la interfaz con los estados y
  campos del backend, y conectar la exportación aprobada a PDF/DOCX.
- **Pendiente:** pruebas de integración extremo a extremo, PostgreSQL real,
  seguridad, usabilidad móvil, Docker, CI y despliegue.
- **No verificado:** el registro y login actuales del frontend todavía pueden
  operar en modo de demostración. La página de recuperación, privacidad y términos
  existe en el código local, pero no está conectada a rutas.

No hay un `docker-compose` ni una configuración CI versionada en el repositorio
revisado. No se ha desplegado el sistema en producción.

## Ramas
## Comparador ATS (T11)

El módulo `RuleComparator` realiza una comparación determinista entre el CV analizado y los requisitos de una oferta laboral.

Actualmente contempla:
- Requisitos obligatorios: ponderación del 60 %.
- Requisitos deseables: ponderación del 25 %.
- Nivel y formación: ponderación del 15 %, pendiente de definir y validar con el equipo.

El comparador está integrado inicialmente en `AdaptationPipelineService` y cuenta con pruebas unitarias.

**Pendiente:** definir la metodología del 15 % correspondiente a nivel y formación para completar la regla RN09. Hasta validar este criterio, el resultado no debe presentarse como un puntaje ATS definitivo sobre 100.

El trabajo de integración se realiza en `Valencia`. El repositorio remoto tiene
una rama `main`; no existe una rama remota llamada `master`. La integración o
publicación de cambios en `main` debe hacerse tras revisar el alcance y validar
los cambios que se quieran incluir.
