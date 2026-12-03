# AgenteCV

AgenteCV adapta un currículum a una oferta laboral. El flujo de backend analiza la
oferta y el CV, propone cambios con trazabilidad hacia el texto original y verifica
la fidelidad de cada propuesta. El objetivo es no añadir experiencia, habilidades,
métricas ni datos que la persona no haya proporcionado.

> **Estado del repositorio:** `Valencia` integra T08, autenticación T05 y el
> comparador inicial T11.
> La conexión completa entre frontend y backend y el despliegue siguen pendientes.
> Las sugerencias generadas por modelos requieren revisión humana.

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

La carpeta `Cronograma/` contiene la hoja de ruta del proyecto y se versiona para
mantener compartido el seguimiento del equipo.

El [registro de uso de IA](REGISTRO_USO_IA.md) conserva las contribuciones que se
han podido documentar; no representa un registro completo del equipo hasta que
cada integrante agregue su parte.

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
garantía de anonimización; puede dejar datos personales sin detectar. El endpoint
`/api/adaptar` recibe texto JSON. T08 añade rutas separadas para archivos PDF/DOCX.

### API disponible

- `GET /api/health`: comprobación básica de disponibilidad.
- `POST /api/adaptar`: recibe `cv_texto`, `oferta_texto` y, opcionalmente,
  `rigor` (`moderado` o `estricto`) e `idioma` (`es` o `en`). Devuelve eventos SSE
  con estados del análisis, reescritura, verificación y resultado. Requiere un
  Bearer JWT válido.
- T08 define `POST /api/v1/cvs`, `GET /api/v1/cvs`, `GET /api/v1/cvs/{cv_id}` y
  `DELETE /api/v1/cvs/{cv_id}` para gestionar CV. Requieren Bearer JWT y limitan
  el acceso al propietario.
- T05 añade `POST /api/v1/auth/registro`, `POST /api/v1/auth/login` y
  `GET /api/v1/auth/me`. El registro requiere código de invitación vigente.
  `POST /admin/invitaciones` permite a administradores crear códigos.

`/api/adaptar` aplica un límite en memoria de 10 solicitudes por minuto y
dirección IP. Requiere autenticación JWT. Si `API_ACCESS_TOKEN` está configurado,
también exige el encabezado `X-API-Access-Token`; este secreto compartido no
sustituye la identidad del usuario. El límite en memoria tampoco coordina varias
instancias del servicio.

`/api/adaptar` no persiste el resultado ni decisiones, y todavía no está conectado
al flujo de carga del frontend. El contrato de `backend/CONTRATO_API_V1.md` describe
funcionalidades acordadas; no todas las rutas del contrato están implementadas.

### Datos y documentos

Hay modelos SQLAlchemy, repositorio, parser PDF/DOCX, exportador PDF/DOCX y una
migración Alembic inicial. T08 añade rutas para cargar, listar, consultar y borrar
CV PDF/DOCX, con extracción de texto, enmascaramiento y almacenamiento del archivo
original y del mapa reversible cifrados con Fernet. La ruta de análisis puede usar
el texto enmascarado; la restauración del mapa se reserva para exportación.

T05 conecta autenticación con JWT y protege `/api/adaptar` y las rutas T08.
`RegexMasker` está conectado, pero sus patrones son una protección parcial, no
una garantía de anonimización. La base de datos no está integrada todavía con el
flujo de adaptación `/api/adaptar`, y la carga del frontend sigue siendo una
demostración.

No se ha verificado PostgreSQL en vivo, Neon, Render ni Cloudflare Pages. La
migración `0002` cifra archivos originales existentes y requiere `CV_MASK_KEY`
cuando ya hay CV en la base de datos. No permite bajar de versión mientras queden
CV, porque hacerlo volvería a almacenar originales en texto plano.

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
CV_MASK_KEY=
JWT_SECRET_KEY=
JWT_ACCESS_TOKEN_MINUTES=30
```

No uses valores reales de claves en `.env.example` ni los subas al repositorio.
Si ya existe `backend/.env`, actualiza también allí `GEMINI_MODEL` a
`gemini-3.5-flash-lite`; copiar el ejemplo no reemplaza un `.env` existente. Con
las dependencias instaladas, genera una clave Fernet para `CV_MASK_KEY` y
consérvala de forma estable. No la cambies mientras haya CV cifrados:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Configura la clave en `backend/.env` antes de cargar CV. Para bases de datos con
CV previos, configúrala antes de ejecutar la migración `0002`.

Genera también `JWT_SECRET_KEY` con un valor aleatorio y privado:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

No uses el valor de ejemplo ni subas estas claves al repositorio. Para conectar
la autenticación del frontend, configura `VITE_API_URL` y
`VITE_AUTH_ENDPOINT_READY=true` en el entorno de Vite.

Después inicia la API desde `backend/`:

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

`backend/evaluacion_llm.py` usa dos casos sintéticos. Por defecto ejecuta tres
repeticiones por caso y puede consumir varias llamadas y cuota. Solo ejecútalo con
`--confirmar-llamadas-externas`. Para una prueba de bajo consumo, `--repeticiones 1`
ejecuta cada caso una vez; esta opción no completa el criterio de tres repeticiones
de T26. El primer informe, `backend/evaluacion_llm_resultados_2026-12-01.json`,
registra el rechazo de Gemini al enum numérico `nivel_fidelidad`. El esquema se
cambió a entero con límites 0..3 y el SDK local lo acepta. En una nueva prueba
real de una repetición por caso, ambos casos completaron y no se observó el error
de enum. El informe actualizado está en
`backend/evaluacion_llm_resultados_2026-12-01_esquema_corregido.json`; no registra
qué proveedor respondió cada llamada porque se generó antes de añadir la
trazabilidad. La evaluación completa posterior está en
`backend/evaluacion_llm_resultados_2026-12-01_completa_v2.json`: tres repeticiones
por caso y seis ejecuciones completadas. Registra 40 llamadas lógicas al adaptador;
en 13 Gemini respondió HTTP 429 y Groq completó los respaldos. Se propusieron ocho
cambios, ninguno bloqueado, con cuatro reintentos del verificador. Los informes
nuevos registran proveedor, modelo, esquema y resultado por intento, sin guardar
prompts ni respuestas crudas. Una prueba directa separada pidió diez palabras a
Gemini `gemini-3.5-flash-lite` y recibió nueve; esa prueba no cuenta como repetición
del pipeline. El informe se generó antes de integrar T11 y conserva el puntaje
ATS como `null`; el comparador actual ofrece únicamente un resultado preliminar.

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

La suite local pasó 94 pruebas en Python 3.14; `compileall`, `npm run build` y
`npm run lint` también terminaron correctamente. Quedaron tres advertencias de
deprecación en dependencias. Las pruebas automáticas usan dobles simulados para
el LLM; dos pruebas de integración recorren `/api/adaptar`, el pipeline real y
los eventos SSE en escenarios de éxito y error, sin llamadas externas. La
evaluación real usó casos sintéticos y encontró respuestas HTTP 429 en Gemini,
con respaldo exitoso de Groq; no valida estabilidad general, PostgreSQL ni
despliegue. Python 3.12 sigue siendo la versión objetivo pendiente de validar.

## Estado de integración y pendientes

- **Backend disponible:** análisis, reescritura y verificación sobre texto por
  `/api/adaptar`, eventos SSE, adaptador Gemini/Groq y enmascaramiento regex.
  T05 implementa registro/login JWT, validación de invitaciones, `/me` y control
  de identidad/roles. El registro requiere código de invitación; un administrador
  puede crear códigos con `POST /admin/invitaciones`.
- **Frontend en modo de demostración:** el registro e inicio de sesión generan
  sesiones locales cuando no está activada una API de autenticación. La pantalla
  de carga no extrae ni envía el archivo; el progreso y las propuestas son
  sintéticos. Los puntajes y métricas de ejemplo (por ejemplo, 92/100) no son
  mediciones reales. La aprobación se guarda en `sessionStorage` y la descarga
  actual es texto, no un CV PDF/DOCX exportado por el backend.
- **Rutas de interfaz pendientes:** los enlaces de recuperación, privacidad y
  términos no están registrados en `App.jsx`.
- **T08 integrado desde Nuñez:** incluye carga, listado, consulta y borrado de CV,
  parser PDF/DOCX, `RegexMasker` y cifrado de originales y mapa reversible. Las
  rutas usan la identidad JWT de T05. La migración cifra archivos existentes y
  falla si falta la clave.
- **Privacidad pendiente:** el enmascaramiento regex no detecta toda PII. Aunque
  las rutas autentican y aíslan por propietario, no se debe cargar CV reales en
  producción hasta validar PostgreSQL, gestión de claves, TLS y despliegue.
- **T05 parcialmente integrado:** registro, login, JWT, autenticación de rutas y
  creación de códigos de invitación por administradores están implementados.
  Faltan consultar/revocar códigos y el endpoint acordado de eliminación de
  cuenta.
- **Integración pendiente:** conectar extracción/carga de CV, SSE, resultados,
  decisiones y exportación real entre interfaz y backend. La ruta SSE del backend
  se prueba junto con el pipeline usando un LLM simulado; también se verifican
  CORS desde `127.0.0.1:5173`, token, rate limit y validación de entrada. La
  interfaz todavía no consume ese endpoint. El contrato v1 no implica que esos
  endpoints existan.
- **T11 parcialmente integrado:** `RuleComparator` compara requisitos, evidencia
  y brechas en el pipeline. Su puntaje reparte 60 % a requisitos obligatorios y
  25 % a deseables; el 15 % de nivel/formación sigue sin definirse. No presentar
  este puntaje parcial como ATS definitivo.
- **Evaluación pendiente:** se completaron las tres repeticiones de cada caso de
  T26 y se registró la procedencia de las llamadas. Gemini devolvió HTTP 429 en
  13 intentos y Groq completó esos respaldos. El informe T26 mantiene el puntaje
  ATS como `null` porque es anterior a T11; no se repitieron llamadas LLM.
  Falta validar RN09 completa y la prueba de extremo a extremo frontend/backend,
  además de PostgreSQL real, CI, Docker y despliegue.
- **Auditoría de interfaz:** la revisión visual detectó ocho hallazgos sin corregir.
  Los cambios de UI esperan aprobación por número. Consulta
  [la auditoría](anti-slop/audit-001-2026-12-01.md).

No hay un `docker-compose` ni una configuración CI versionada en el repositorio
revisado. No se ha desplegado el sistema en producción. No usar la experiencia
actual como un servicio de producción ni cargar CV reales hasta validar los
controles de autenticación, privacidad, almacenamiento y despliegue.

## Comparador ATS (T11)

El módulo `RuleComparator` realiza una comparación determinista entre el CV
analizado y los requisitos de una oferta laboral, y se ejecuta en el pipeline.

Actualmente contempla:
- Requisitos obligatorios: ponderación del 60 %.
- Requisitos deseables: ponderación del 25 %.
- Nivel y formación: ponderación del 15 %, pendiente de definir y validar con el equipo.

El comparador está integrado inicialmente en `AdaptationPipelineService` y cuenta con pruebas unitarias.

**Pendiente:** definir la metodología del 15 % correspondiente a nivel y formación para completar la regla RN09. Hasta validar este criterio, el resultado no debe presentarse como un puntaje ATS definitivo sobre 100.

## Ramas

El trabajo de integración se realiza en `Valencia`. El repositorio remoto tiene
una rama `main`; no existe una rama remota llamada `master`. La integración o
publicación de cambios en `main` debe hacerse tras revisar el alcance y validar
los cambios que se quieran incluir.
