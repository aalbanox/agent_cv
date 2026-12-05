# AgenteCV

AgenteCV adapta un currículum a una oferta laboral. El flujo de backend analiza la
oferta y el CV, propone cambios con trazabilidad hacia el texto original y verifica
la fidelidad de cada propuesta. El objetivo es no añadir experiencia, habilidades,
métricas ni datos que la persona no haya proporcionado.

> **Estado del repositorio:** el flujo de autenticación, carga, progreso en vivo,
> decisiones y exportación se probó en Edge con FastAPI, SQLite y un CV sintético
> procesado por la IA. La puntuación de T11 sigue siendo preliminar hasta validar
> RN09. PostgreSQL y el despliegue siguen pendientes de validación. Las
> sugerencias requieren revisión humana.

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
- T14 añade `POST /api/v1/adaptaciones` (archivo PDF/DOCX y progreso SSE),
  `GET /api/v1/adaptaciones/{adaptacion_id}`, `PATCH` para aprobar o rechazar
  cada cambio y `POST /api/v1/adaptaciones/{adaptacion_id}/exportar` (PDF/DOCX).
  Los recursos se aíslan por propietario; la API oculta los puntajes mientras
  RN09 no esté validada.
- T05 añade `POST /api/v1/auth/registro`, `POST /api/v1/auth/login` y
  `GET /api/v1/auth/me`. El registro requiere código de invitación vigente.
  Los administradores pueden crear, consultar y revocar códigos; la cuenta
  autenticada puede eliminarse con `DELETE /api/v1/auth/cuenta`.

`/api/adaptar` aplica un límite en memoria de 10 solicitudes por minuto y
dirección IP. Requiere autenticación JWT. Si `API_ACCESS_TOKEN` está configurado,
también exige el encabezado `X-API-Access-Token`; este secreto compartido no
sustituye la identidad del usuario. El límite en memoria tampoco coordina varias
instancias del servicio.

`/api/adaptar` permanece como compatibilidad sin persistencia. El flujo v1
persistido está cubierto con pruebas de API sobre SQLite y un pipeline simulado.
El recorrido del frontend también se probó contra FastAPI y un proveedor real
con SQLite. El contrato está en `backend/CONTRATO_API_V1.md`.

### Datos y documentos

Hay modelos SQLAlchemy, repositorio, parser PDF/DOCX, exportador PDF/DOCX y
migraciones Alembic. T08 añade rutas para cargar, listar, consultar y borrar
CV PDF/DOCX, con extracción de texto, enmascaramiento y almacenamiento del archivo
original y del mapa reversible cifrados con Fernet. La ruta de análisis puede usar
el texto enmascarado; la restauración del mapa se reserva para exportación.

T05 conecta autenticación con JWT y protege `/api/adaptar`, las rutas T08 y el
flujo T14. Al cargar un CV se ocultan el nombre y el correo de la cuenta, y
`RegexMasker` reconoce correos, teléfonos, documentos, direcciones etiquetadas,
fechas de nacimiento y enlaces personales. Es una protección parcial, no una
garantía de anonimización, y los CV cargados antes conservan su enmascarado. El
frontend envía el archivo y la oferta al flujo persistido y presenta el
progreso, la revisión y la exportación.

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

No uses el valor de ejemplo ni subas estas claves al repositorio. En desarrollo,
el frontend conecta por defecto con `http://127.0.0.1:8000`. Si la API escucha en
otra dirección, configura `VITE_API_URL` en el entorno de Vite. El login y el
registro usan la API, sin sesiones de demostración.

Después inicia la API desde `backend/`:

```powershell
python -m alembic upgrade head
python main.py
```

La API escucha por defecto en `http://127.0.0.1:8000`. Si no hay proveedor LLM
configurado, las llamadas a `/api/adaptar` no podrán generar resultados.

El registro requiere una invitación. En una instalación nueva:

```powershell
python bootstrap_admin.py --invitacion        # código de un uso, válido 7 días
# registra tu cuenta en la aplicación con ese código
python bootstrap_admin.py persona@example.com # la convierte en administradora
```

Confirma escribiendo el correo exacto cuando se solicite. Sirve con SQLite y con
PostgreSQL, y ambos pasos se rechazan cuando ya existe un administrador. Con
Compose se ejecuta dentro del contenedor:
`docker compose exec api python bootstrap_admin.py --invitacion`. Las siguientes
invitaciones se gestionan en la pantalla `/admin`.

Si la API queda detrás de un proxy, define `FORWARDED_ALLOW_IPS` con la dirección
de ese proxy para que los límites por dirección vean la de cada cliente.

### PostgreSQL local con Docker Compose

Desde la raíz, crea `.env` a partir de `compose.env.example`, reemplaza los
valores de ejemplo y configura claves privadas para `CV_MASK_KEY` y
`JWT_SECRET_KEY`. La clave Fernet puede generarse desde el entorno virtual del
backend con el comando anterior. Con Docker Desktop activo:

```powershell
docker compose config --quiet
docker compose up --build
```

Compose inicia PostgreSQL y la API; la API ejecuta las migraciones al arrancar.
La configuración se validó con `docker compose config --quiet`, pero la
ejecución de contenedores y la conexión a PostgreSQL siguen pendientes de
verificación en un entorno con Docker disponible.

### Frontend

Desde la raíz del repositorio:

```powershell
npm install
npm run dev
```

La aplicación de desarrollo de Vite queda disponible normalmente en
`http://localhost:5173`.

Para servir una compilación del frontend, define `VITE_API_URL` con la URL base
de FastAPI antes de ejecutar `npm run build`. Incluye el origen del frontend
en `ALLOWED_ORIGINS` del backend si se sirven desde direcciones distintas.
Por ejemplo, en PowerShell para una vista previa local:

```powershell
$env:VITE_API_URL = 'http://127.0.0.1:8000'
npm run build
npm run preview -- --host 127.0.0.1
```

Para ese ejemplo, incluye `http://127.0.0.1:4173` en `ALLOWED_ORIGINS`
y reinicia FastAPI.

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
El evaluador ahora genera informes versión 3: registra por repetición el puntaje
preliminar, requisitos cumplidos e indeterminados y brechas, y agrega promedio,
mínimo y máximo por caso. Mantiene `puntaje_ats: null` hasta validar RN09; no se
regeneró el informe histórico ni se hicieron nuevas llamadas externas.

## Carta, entrevista e historial

Con la propuesta abierta, el enlace «Preparar carta y entrevista» lleva a
`/preparacion`: carta de presentación editable (requiere decidir todos los
cambios) y práctica de entrevista con comentarios. El historial y la comparación
de versiones se usan desde la pantalla de historial. Detalle en el
[contrato](backend/CONTRATO_API_V1.md).

## Cambiar la clave de cifrado

`CV_MASK_KEY` cifra los CV, sus mapas y las cartas. Desde `backend`, con la API
detenida y una copia de seguridad de la base:

1. En el entorno, define `CV_MASK_KEY_ANTERIOR` con la clave actual y
   `CV_MASK_KEY` con la nueva.
2. `python rotar_clave.py` comprueba que todo se descifra y no guarda nada.
3. `python rotar_clave.py --aplicar` guarda los cambios.
4. Arranca la API con la clave nueva y elimina `CV_MASK_KEY_ANTERIOR`.

Si algún dato no se descifra, no se cambia nada. Conserva la clave anterior
mientras existan copias de seguridad cifradas con ella.

## Detección de invenciones (RNF09)

`backend/evaluacion_verificador.py` evalúa el verificador con 30 casos
sintéticos (20 invenciones y 10 textos fieles). No llama a nadie sin
`--ejecutar`:

```powershell
cd backend
python evaluacion_verificador.py --ejecutar --proveedor gemini --max-llamadas 35
```

Medición del 03/12/2026, una repetición por caso:

| Proveedor y modelo | Invenciones detectadas | Textos fieles rechazados | Llamadas |
| --- | --- | --- | --- |
| Gemini `gemini-3.5-flash-lite` | 20 de 20 | 0 de 10 | 37 |
| Groq `openai/gpt-oss-120b` | 20 de 20 | 0 de 10 | 36 |

Supera la meta del 90 % en este conjunto, que es pequeño y con invenciones
bastante claras. No es una garantía general: en un recorrido real posterior, la
adaptación añadió a una experiencia una herramienta que el CV solo listaba en
habilidades, y el verificador la aceptó. Ese tipo de caso no está en el conjunto.
Hubo errores temporales (`503`, `429` y tiempos agotados) que se repitieron.

La medición anterior se hizo antes de añadir al verificador la regla sobre
habilidades atribuidas a otra sección. Esa regla se aplica además por código; con
Gemini se comprobó en dos casos sintéticos y no se repitió la medición completa.

## Estado tras la actualización del 03/12/2026

Se añadieron límites de tiempo (RN10), cupo diario (RN11), trazas por `trace_id`
(RN16), enmascarado de la oferta y de más variantes, versiones por decisión,
explicación por requisito, opciones de adaptación y respuesta a preguntas, todo en
el backend. Requiere `python -m alembic upgrade head` (migración `0006`).

Verificado: 171 pruebas, lint, build y un recorrido en navegador (Chromium) desde
el registro hasta la carta y la entrevista, con SQLite temporal y LLM simulado,
sin desbordes a 390 y 320 px. Con proveedor real y CV sintético se probó por API
el recorrido adaptación, exportación, carta y entrevista (solo Gemini).

El enmascarado reconoce correos, celulares peruanos, teléfonos y documentos
etiquetados, DNI de 8 dígitos, direcciones etiquetadas, perfiles de LinkedIn y
GitHub y nombres precedidos por `Nombre:`. No reconoce nombres sin etiqueta ni
otros identificadores: no es anonimización completa.

Pendientes y responsables: [reparto final](Cronograma/REPARTO_FINAL.md) y
[matriz de cobertura](Cronograma/MATRIZ_COBERTURA.md).

## Estado al 04/12/2026

Se integraron las ramas de Albano (historial, mis datos, opciones y preguntas) y
Nuñez (carreras, plantillas, biblioteca y revisión). Las tareas de Cruz (ofertas,
enlaces y ranking) y de Centeno (administración, métricas, registros y avisos de
reintento) se completaron en `Valencia`. No hay migraciones nuevas.

Verificado ese día antes de la auditoría: 261 pruebas backend, 5 pruebas de frontend, lint, build y un recorrido
en Chromium con SQLite temporal y LLM simulado por ofertas, historial, mis datos,
administración, catálogo, biblioteca, revisión y descarga con plantilla, sin
desbordes a 320, 390 y 1280 px. La lectura de enlaces no se probó contra sitios
reales y el cambio de proveedor ante un cuelgue se midió con un doble a escala 1:100.

Cobertura de líneas y ramas del backend: 89 % (coverage 7.18.0):

```powershell
cd backend
python -m coverage run --branch --source=agente_cv -m pytest -q
python -m coverage report
```

El puntaje ATS sigue oculto. La biblioteca elimina datos por reglas y puede dejar
identificadores; la revisión de CV no usa diccionario.

## Auditoría y correcciones del 04/12/2026

La [auditoría completa](AUDITORIA_COMPLETA_2026-12-04.md) y la
[auditoría de interfaz](anti-slop/audit-003-2026-12-04.md) indican qué se
corrigió y qué queda pendiente. La dirección visual está en [DESIGN.md](DESIGN.md).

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

La suite local pasa 309 pruebas en Python 3.14;
`docker compose config --quiet` validó la configuración Compose en una
actualización anterior.
El lint y el build frontend pasan. La rama de Albano registra un recorrido en
Edge contra FastAPI y SQLite con un proveedor real. Las pruebas automatizadas
usan dobles para el LLM. El CI del backend, que incluye migraciones sobre
PostgreSQL, volvió a pasar tras desactivar SSL en la conexión de prueba.
Quedaron dos advertencias de deprecación en
dependencias. La evaluación histórica registró respuestas HTTP 429 en Gemini,
con respaldo exitoso de Groq; no valida
estabilidad general, PostgreSQL ni despliegue. Python 3.12 sigue pendiente.

## Estado de integración y pendientes

- **Backend disponible:** análisis, reescritura y verificación por `/api/adaptar`
  y por T14 con archivo, eventos SSE, persistencia, decisiones y exportación;
  adaptador Gemini/Groq y enmascaramiento regex.
  T05 implementa registro/login JWT, validación de invitaciones, `/me` y control
  de identidad/roles. El registro requiere código de invitación; un administrador
  puede crear, listar y revocar códigos desde `/admin/invitaciones`.
- **Frontend integrado:** autenticación, carga multipart, progreso SSE, consulta
  de la propuesta, decisiones y exportación PDF/DOCX usan los endpoints v1. La
  rama de Albano registra la prueba local con FastAPI, SQLite y un proveedor
  real. La recuperación de contraseña aún no está implementada.
- **Administración local:** las rutas de invitaciones requieren rol administrador.
  `backend/bootstrap_admin.py` crea la primera invitación y promueve al primer
  administrador. La pantalla `/admin` reúne métricas, registros,
  invitaciones, carreras y plantillas.
- **T08 integrado desde Nuñez:** incluye carga, listado, consulta y borrado de CV,
  parser PDF/DOCX, `RegexMasker` y cifrado de originales y mapa reversible. Las
  rutas usan la identidad JWT de T05. La migración cifra archivos existentes y
  falla si falta la clave.
- **Privacidad pendiente:** el enmascaramiento regex no detecta toda PII. Aunque
  las rutas autentican y aíslan por propietario, no se debe cargar CV reales en
  producción hasta validar PostgreSQL, gestión de claves, TLS y despliegue.
- **T05 backend integrado:** registro, login, JWT, autenticación de rutas,
  creación/listado/revocación de invitaciones y eliminación de cuenta están
  implementados y cubiertos localmente. La primera cuenta administradora se
  habilita con el comando local documentado arriba.
- **T14 backend integrado localmente:** archivo, SSE, persistencia, decisiones y
  exportación están probados con SQLite. El frontend recorrió esas rutas en Edge
  con el backend local y un proveedor real, según la evidencia registrada en la
  rama de Albano. Queda validar el entorno PostgreSQL y el despliegue.
- **T11 integrado, pendiente de validación:** `RuleComparator` compara requisitos,
  evidencia y brechas en el pipeline. Pondera 60 % requisitos obligatorios,
  25 % deseables, 7.5 % nivel/experiencia y 7.5 % formación; redistribuye los
  pesos de categorías que la oferta no solicita. Usa una rúbrica 100/50/0 para
  niveles explícitos. Si falta evidencia verificable del CV para un criterio de
  nivel/formación, deja `cumple` y el puntaje final en `null` y pide aclaración.
  La puntuación continúa siendo preliminar hasta revisar RN09.
- **Evaluación pendiente:** se completaron las tres repeticiones de cada caso de
  T26 y se registró la procedencia de las llamadas. Gemini devolvió HTTP 429 en
  13 intentos y Groq completó esos respaldos. El informe T26 mantiene el puntaje
  ATS como `null` porque es anterior a T11; no se repitieron llamadas LLM.
  Falta validar RN09 completa y que el equipo revise/cierre la prueba integrada
  local reportada en la rama de Albano, además de PostgreSQL real, CI, Docker y
  despliegue.
- **Auditoría de interfaz:** la revisión visual detectó ocho hallazgos sin corregir.
  Los cambios de UI esperan aprobación por número. Consulta
  [la auditoría](anti-slop/audit-001-2026-12-01.md).

`backend/Dockerfile`, `compose.yaml` y `.github/workflows/backend.yml` están
versionados, pero no se pudieron validar localmente porque Docker Desktop no
estaba disponible. No se ha desplegado el sistema en producción. No usar la
experiencia actual como un servicio de producción ni cargar CV reales hasta
validar los controles de autenticación, privacidad, almacenamiento y despliegue.

## Comparador ATS (T11)

El módulo `RuleComparator` realiza una comparación determinista entre el CV
analizado y los requisitos de una oferta laboral, y se ejecuta en el pipeline.

Pondera requisitos obligatorios (60 %), deseables (25 %), nivel/experiencia
(7.5 %) y formación (7.5 %). Solo participan las categorías que la oferta
incluye; los pesos activos se normalizan para sumar 100 %. Los requisitos
genéricos se comparan por coincidencia literal con límites de palabra.

Para nivel/experiencia y formación, la rúbrica asigna 100 si el CV cumple o
supera el nivel, 50 si está un nivel por debajo y 0 si está dos o más niveles
por debajo. Para años de experiencia, un año menos recibe 50; una diferencia
mayor recibe 0. La clasificación usa únicamente niveles reconocidos de forma
explícita. Si la oferta no permite identificar un nivel o el CV no aporta
evidencia explícita suficiente, el requisito queda indeterminado (`cumple` y
`puntaje` nulos), se formula una pregunta aclaratoria y el puntaje final queda
nulo hasta resolverla.

El comparador está integrado en `AdaptationPipelineService` y tiene pruebas
unitarias de puntuación, redistribución, niveles y evidencia ausente. El
resultado sigue siendo preliminar hasta que el equipo valide la interpretación
completa de RN09; no debe presentarse todavía como un puntaje ATS definitivo.

## Ramas

El trabajo de integración se realiza en `Valencia`. El repositorio remoto tiene
una rama `main`; no existe una rama remota llamada `master`. La integración o
publicación de cambios en `main` debe hacerse tras revisar el alcance y validar
los cambios que se quieran incluir.
