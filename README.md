# AgenteCV

AgenteCV adapta un currículum a una oferta laboral con varios agentes de IA. Analiza
la oferta y el CV, propone cambios con trazabilidad al texto original, verifica la
fidelidad de cada propuesta y deja que la persona decida antes de exportar. El
objetivo es no añadir experiencia, habilidades, métricas ni datos que la persona no
haya proporcionado.

> **Estado al 04/12/2026:** la aplicación funciona en local con SQLite. El sistema
> **no está desplegado**. El puntaje ATS permanece oculto porque la regla RN09 no está
> validada. El enmascarado de datos personales es parcial. Toda sugerencia requiere
> revisión humana.

## Contenido

1. [Qué puede hacer](#qué-puede-hacer)
2. [Cómo funciona](#cómo-funciona)
3. [Estructura del repositorio](#estructura-del-repositorio)
4. [Instalación y ejecución local](#instalación-y-ejecución-local)
5. [Variables de entorno](#variables-de-entorno)
6. [Guía de uso](#guía-de-uso)
7. [API](#api)
8. [Límites](#límites)
9. [Privacidad y seguridad](#privacidad-y-seguridad)
10. [Pruebas y mediciones](#pruebas-y-mediciones)
11. [Despliegue](#despliegue)
12. [Problemas frecuentes](#problemas-frecuentes)
13. [Pendientes y limitaciones](#pendientes-y-limitaciones)
14. [Documentos del proyecto](#documentos-del-proyecto)

## Qué puede hacer

| Área | Funciones |
| --- | --- |
| Cuenta | Registro con código de invitación, inicio de sesión con JWT, borrado de la cuenta y sus datos |
| CV | Carga en PDF o DOCX, lista de CV guardados para reutilizarlos |
| Oferta | Texto pegado o enlace, ofertas guardadas, carga por lote y orden de varias ofertas sin mostrar cifras |
| Adaptación | Progreso en vivo, rigor, idioma (español o inglés), longitud, tono, énfasis, nivel del puesto y carrera |
| Revisión | Aprobar o rechazar cada cambio, requisitos antes y después con su evidencia |
| Aclaraciones | La persona responde con sus palabras y la IA redacta líneas verificadas para su CV |
| Exportación | PDF o Word en tres plantillas (clásica, moderna y compacta) o en las del catálogo |
| Preparación | Carta de presentación editable y práctica de entrevista con comentarios |
| Historial | Reapertura de adaptaciones, versiones y comparación entre ellas |
| Biblioteca | Ejemplos anonimizados, con vista previa y consentimiento |
| Revisión del CV | Comprobaciones por reglas, sin diccionario ortográfico |
| Administración | Métricas, registros, invitaciones, carreras y plantillas |

## Cómo funciona

### Agentes

`AdaptationPipelineService` coordina estos módulos:

1. `OfferAnalyzer`: extrae puesto, empresa, idioma, requisitos obligatorios y
   deseables, palabras clave ATS y responsabilidades.
2. `CVAnalyzer`: analiza el texto ya enmascarado y devuelve perfil, secciones,
   habilidades y evidencias.
3. `RuleComparator`: compara requisitos y evidencia sin usar el modelo.
4. `SectionRewriter`: propone cambios con el fragmento original exacto y su fuente.
   Descarta fragmentos inexistentes, ambiguos, solapados o que eliminen marcadores
   de privacidad.
5. `ChangeVerifier`: asigna niveles de fidelidad de 0 a 3. En modo `moderado` se
   proponen los niveles 0 y 1; en `estricto`, solo el 0. Lo que no cumple se
   reintenta hasta dos veces y, si sigue igual, queda bloqueado.

El agente principal que coordina es determinista; los modelos se usan en los
subagentes. Gemini es el proveedor principal y Groq el respaldo. Cada subagente
tiene un límite de 30 segundos y la ejecución completa, de 3 minutos. Los
contratos de entrada y salida se validan con Pydantic y los prompts están en
`backend/agente_cv/services/prompts/`.

### Respuestas declaradas

Cuando el CV no demuestra un requisito, la aplicación pregunta. Con el botón
**Adaptar con mis respuestas**:

- La IA redacta solo con los hechos escritos en la respuesta. Una respuesta que
  mezcla cosas distintas puede dar hasta tres líneas.
- Cada línea se verifica. Se bloquea si añade una tecnología que la persona no
  escribió, pierde un dato protegido o pierde un tiempo indicado.
- Cada línea propone dónde va (un cargo, un proyecto, «Habilidades» o «Información
  adicional»). La persona lo cambia con la lista **Se añadirá en**.
- Los requisitos respondidos aparecen como «Declarado por ti». Una declaración no
  cuenta como evidencia del CV original.
- Nada entra en el CV sin aprobación.

La IA puede cambiar matices al redactar, por lo que cada línea debe leerse antes de
aprobarla.

### Comparación de requisitos (RN09)

Pondera requisitos obligatorios (60 %), deseables (25 %), nivel o experiencia
(7.5 %) y formación (7.5 %). Solo participan las categorías que la oferta incluye y
los pesos activos se normalizan a 100 %. Los requisitos se comparan por
coincidencia literal con límites de palabra; si solo se mencionan algunos términos,
se indica «Mencionado en parte». Estudiar una carrera no cuenta como haberla
terminado.

Para nivel y experiencia, cumplir o superar vale 100, un nivel (o un año) por
debajo vale 50 y una diferencia mayor vale 0. Sin evidencia explícita, el requisito
queda indeterminado, se formula una pregunta y el puntaje final queda nulo. El
cálculo es preliminar y **ninguna pantalla ni ruta muestra el puntaje**.

## Estructura del repositorio

```text
backend/
  agente_cv/
    adapters/       LLM, lectura y exportación de documentos, enmascarado, base de datos
    api/            Rutas FastAPI y eventos SSE
    core/           Autenticación y seguridad
    db/             Modelos y sesiones SQLAlchemy
    ports/          Contratos de LLM, documentos, repositorio y enmascarado
    schemas/        Contratos Pydantic
    services/       Agentes, orquestador, versiones, cupos, trazas
      prompts/      Instrucciones de los modelos
  migrations/       Migraciones Alembic
  tests/            Pruebas del backend
  main.py           Aplicación FastAPI
src/
  components/       Componentes React
  pages/            Pantallas
  services/         Clientes de la API
tests/              Pruebas del frontend
Cronograma/         Hoja de ruta, reparto y matriz de cobertura
compose.yaml        PostgreSQL y API con Docker
```

Tecnologías: FastAPI, SQLAlchemy, Alembic, Pydantic, ReportLab y python-docx en el
backend; React 19 y Vite en el frontend.

## Instalación y ejecución local

### Requisitos

- Python 3.12 (el que usa la integración continua) o 3.14 (probado en local).
- Node.js 22.12 o superior (probado con 24) y npm.
- Una clave de Gemini o de Groq para usar la IA. Las pruebas usan dobles y no
  consumen cuota.

### 1. Backend

En PowerShell, desde la raíz del repositorio:

```powershell
cd backend
py -3.12 -m venv .venv          # o: py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Genera dos claves y escríbelas en `backend/.env`:

```powershell
# CV_MASK_KEY: cifra los CV. Consérvala; sin ella no se recuperan.
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# JWT_SECRET_KEY: firma las sesiones.
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Añade también `GEMINI_API_KEY` o `GROQ_API_KEY`. No subas `.env` ni claves reales al
repositorio.

Crea las tablas e inicia la API:

```powershell
python -m alembic upgrade head
python main.py
```

La API queda en `http://127.0.0.1:8000` y su documentación en
`http://127.0.0.1:8000/docs`.

### 2. Frontend

En otra terminal, desde la raíz:

```powershell
npm install
npm run dev
```

La aplicación queda en `http://localhost:5173` y en desarrollo se conecta a
`http://127.0.0.1:8000`. Para otra dirección, define `VITE_API_URL`.

### 3. Primer usuario y administrador

El registro requiere invitación. En una instalación nueva, desde `backend`:

```powershell
python bootstrap_admin.py --invitacion        # código de un uso, válido 7 días
# Regístrate en la aplicación con ese código.
python bootstrap_admin.py persona@example.com # convierte esa cuenta en administradora
```

El segundo comando pide escribir el correo exacto. Ambos se rechazan cuando ya
existe un administrador; las siguientes invitaciones se crean en `/admin`.

### Compilación del frontend

```powershell
$env:VITE_API_URL = 'http://127.0.0.1:8000'
npm run build
npm run preview -- --host 127.0.0.1
```

Añade `http://127.0.0.1:4173` a `ALLOWED_ORIGINS` y reinicia la API.

### PostgreSQL con Docker Compose

Crea `.env` en la raíz a partir de `compose.env.example`, cambia los valores de
ejemplo y, con Docker Desktop activo:

```powershell
docker compose config --quiet
docker compose up --build
docker compose exec api python bootstrap_admin.py --invitacion
```

La integración continua valida este archivo, construye la imagen y aplica las
migraciones en PostgreSQL 16. Levantar Compose completo en un equipo no se ha
probado.

## Variables de entorno

### Backend (`backend/.env`)

| Variable | Obligatoria | Uso | Valor por defecto |
| --- | --- | --- | --- |
| `CV_MASK_KEY` | Sí | Clave Fernet que cifra CV, mapas y cartas | — |
| `JWT_SECRET_KEY` | Sí | Firma de las sesiones | — |
| `GEMINI_API_KEY` | Una de las dos | Proveedor principal | — |
| `GROQ_API_KEY` | Una de las dos | Proveedor de respaldo | — |
| `DATABASE_URL` | No | SQLite o PostgreSQL | `sqlite:///./agentecv.db` |
| `GEMINI_MODEL` | No | Modelo de Gemini | `gemini-3.5-flash-lite` |
| `GROQ_MODEL` | No | Modelo de Groq | `openai/gpt-oss-120b` |
| `ALLOWED_ORIGINS` | En despliegue | Direcciones del frontend, separadas por comas | las locales de Vite |
| `JWT_ACCESS_TOKEN_MINUTES` | No | Duración de la sesión | `30` |
| `API_ACCESS_TOKEN` | No | Secreto adicional de la ruta antigua `/api/adaptar`; déjalo vacío para usar la interfaz | vacío |
| `PORT` | No | Puerto de la API | `8000` |
| `LIMITE_DIARIO_UTC_OFFSET` | No | Zona horaria con la que se cuenta el día | `-5` |
| `LLM_TIMEOUT_PROVEEDOR_SEGUNDOS` | No | Espera antes de pasar al respaldo | `14` |
| `FORWARDED_ALLOW_IPS` | Detrás de un proxy | Proxy de confianza para ver la dirección de cada cliente | — |

### Frontend

| Variable | Uso |
| --- | --- |
| `VITE_API_URL` | Dirección base de la API. Obligatoria al compilar. |

## Guía de uso

1. **Regístrate** con un código de invitación.
2. En **Subir CV**, carga un PDF o DOCX (hasta 5 MB), pega la oferta o su enlace y
   ajusta las opciones.
3. Sigue el **progreso**. Si un proveedor tarda, se avisa del reintento o del
   cambio al respaldo.
4. En **Aprobar**, decide cada cambio. Los bloqueados no se pueden aprobar.
5. Responde las **preguntas de aclaración** con lo que sea cierto, pulsa
   **Adaptar con mis respuestas**, revisa el lugar de cada línea y apruébala.
6. Con todos los cambios decididos, elige plantilla y formato y **descarga**.
7. Opcional: **carta y entrevista**, **historial**, **revisión del CV** y
   **biblioteca**.

| Ruta | Pantalla |
| --- | --- |
| `/login`, `/registro` | Acceso |
| `/subir-cv`, `/progreso`, `/aprobar` | Flujo principal |
| `/preparacion` | Carta y entrevista |
| `/historial`, `/mis-datos` | Versiones y datos de la cuenta |
| `/ofertas` | Ofertas guardadas y orden |
| `/biblioteca` | Ejemplos anonimizados |
| `/adaptaciones/:id/revision` | Revisión del CV |
| `/admin` | Administración |

## API

El detalle de peticiones, eventos y errores está en el
[contrato de la API](backend/CONTRATO_API_V1.md).

| Grupo | Rutas |
| --- | --- |
| Salud y cupo | `GET /api/health`, `GET /api/v1/uso-diario` |
| Autenticación | `/api/v1/auth/registro`, `/login`, `/me`, `/cuenta` |
| CV | `/api/v1/cvs` |
| Adaptaciones | `/api/v1/adaptaciones` y, por adaptación, `/cambios`, `/respuestas`, `/redactar`, `/exportar` |
| Historial | `GET /api/v1/adaptaciones`, `/comparar`, `/{id}/versiones` |
| Carta, entrevista y revisión | `/api/v1/adaptaciones/{id}/carta`, `/entrevista`, `/revision` |
| Ofertas | `/api/v1/ofertas`, `/api/v1/ofertas/lote`, `/api/v1/ranking` |
| Catálogo y biblioteca | `/api/v1/carreras`, `/api/v1/plantillas`, `/api/v1/biblioteca` |
| Administración | `/admin/invitaciones`, `/admin/carreras`, `/admin/plantillas`, `/admin/registros`, `/admin/metricas` |
| Compatibilidad | `POST /api/adaptar`: texto en JSON, sin persistencia; la interfaz no la usa |

Salvo salud, registro y login, las rutas requieren `Authorization: Bearer`. Cada
persona solo accede a sus recursos; las rutas `/admin` exigen rol administrador.

## Límites

| Límite | Valor |
| --- | --- |
| Adaptaciones, cartas y entrevistas | 10 al día de cada tipo, por cuenta |
| Redacciones de respuestas | 3 por adaptación, hasta 20 respuestas cada una; no gastan cupo diario |
| Líneas por respuesta | 3 |
| Solicitudes que usan la IA o cargan archivos | 10 por minuto |
| Lecturas | 120 por minuto |
| Inicio de sesión | 10 intentos por cuenta cada 5 minutos |
| Ofertas en un lote | 5 |
| Tamaño del CV | 5 MB |
| Tiempo | 30 s por subagente y 3 min por ejecución |

Los límites por minuto viven en memoria: se reinician con la API y no se comparten
entre varias instancias. Las cuotas gratuitas de Gemini y Groq son aparte.

## Privacidad y seguridad

- El archivo original, el mapa de enmascarado y las cartas se cifran con
  `CV_MASK_KEY`.
- Antes de llamar al modelo se ocultan nombre y correo de la cuenta, correos,
  celulares peruanos, teléfonos y documentos etiquetados, DNI de 8 dígitos,
  direcciones etiquetadas, fechas de nacimiento, enlaces personales y nombres
  precedidos por `Nombre:`.
- **No es anonimización completa.** Otro nombre, una dirección sin etiqueta u otros
  identificadores pueden llegar al proveedor. En la capa gratuita de Google, los
  textos enviados pueden usarse para mejorar sus productos.
- Los ejemplos de la biblioteca se anonimizan sin mapa reversible y, una vez
  aprobados, no se pueden retirar. La anonimización es por reglas y puede ser
  incompleta.
- La lectura de ofertas por enlace solo admite direcciones web públicas y valida
  cada redirección, con límites de tiempo y tamaño. No ejecuta JavaScript.
- Los registros guardan metadatos: no contienen CV, prompts, respuestas,
  contraseñas ni tokens.
- Borrar la cuenta borra sus datos, salvo los ejemplos ya publicados en la
  biblioteca.

### Cambiar la clave de cifrado

Desde `backend`, con la API detenida y una copia de la base:

1. Define `CV_MASK_KEY_ANTERIOR` con la clave actual y `CV_MASK_KEY` con la nueva.
2. `python rotar_clave.py` comprueba que todo se descifra y no guarda nada.
3. `python rotar_clave.py --aplicar` guarda los cambios.
4. Arranca la API con la clave nueva y elimina `CV_MASK_KEY_ANTERIOR`.

Si algo no se descifra, no se cambia nada. Conserva la clave anterior mientras
existan copias de seguridad cifradas con ella. La migración `0002` cifra los
archivos existentes y no permite volver atrás mientras queden CV.

## Pruebas y mediciones

```powershell
cd backend
python -m pytest tests -q
cd ..
npm test
npm run lint
npm run build
```

| Comprobación | Resultado el 04/12/2026 |
| --- | --- |
| Pruebas del backend | La suite local pasa 315 pruebas en Python 3.14; la integración continua las ejecuta en 3.12 |
| Pruebas del frontend | 5 |
| Lint y build | Correctos |
| PostgreSQL | La integración continua aplica las migraciones en PostgreSQL 16 y construye la imagen Docker; las pruebas no recorren la aplicación sobre PostgreSQL |
| Navegador | Recorridos en Chromium con SQLite temporal e IA simulada, a 320 y 1280 px |
| Cobertura del backend | 89 % de líneas y ramas, medida con 261 pruebas |

La integración continua ([backend.yml](.github/workflows/backend.yml)) solo cubre el
backend; el frontend se comprueba en local.

Cobertura:

```powershell
cd backend
python -m coverage run --branch --source=agente_cv -m pytest -q
python -m coverage report
```

### Detección de invenciones (RNF09)

`backend/evaluacion_verificador.py` evalúa el verificador con 30 casos sintéticos
(20 invenciones y 10 textos fieles). No llama a ningún proveedor sin `--ejecutar`:

```powershell
cd backend
python evaluacion_verificador.py --ejecutar --proveedor gemini --max-llamadas 35
```

Medición del 03/12/2026, una repetición por caso:

| Proveedor y modelo | Invenciones detectadas | Textos fieles rechazados | Llamadas |
| --- | --- | --- | --- |
| Gemini `gemini-3.5-flash-lite` | 20 de 20 | 0 de 10 | 37 |
| Groq `openai/gpt-oss-120b` | 20 de 20 | 0 de 10 | 36 |

El conjunto es pequeño y con invenciones bastante claras, así que no es una garantía.
En un recorrido real posterior, el verificador aceptó que se añadiera a una
experiencia una herramienta que el CV solo listaba en habilidades. Después se agregó
una regla por código para ese caso, comprobada con dos casos sintéticos en Gemini;
no se repitió la medición completa. Hubo errores temporales (`503`, `429` y tiempos
agotados).

### Evaluación del pipeline (T26)

`backend/evaluacion_llm.py` usa dos casos sintéticos y solo llama a los proveedores
con `--confirmar-llamadas-externas`; `--repeticiones 1` gasta menos cuota. La
evaluación de tres repeticiones por caso
(`backend/evaluacion_llm_resultados_2026-12-01_completa_v2.json`) completó seis
ejecuciones con 40 llamadas; en 13, Gemini respondió `429` y Groq completó el
respaldo. Es anterior al comparador actual.

## Despliegue

> **Guía todavía no ejecutada.** No hay ningún entorno en la nube. Tras desplegar,
> hay que recorrer el flujo completo antes de darlo por válido.

Plan previsto (T20): **Neon** para PostgreSQL, **Render** para la API y
**Cloudflare Pages** para la web. Las claves se escriben en cada panel, nunca en el
repositorio.

### 1. Base de datos en Neon

Crea un proyecto y copia la cadena `postgresql://...`. La aplicación la adapta al
controlador `psycopg` y exige TLS.

### 2. Claves de producción

Genera una `CV_MASK_KEY` y una `JWT_SECRET_KEY` nuevas con los comandos de la
instalación. Guarda la primera en un lugar seguro.

### 3. API en Render

Crea un **Web Service** desde el repositorio:

| Campo | Valor |
| --- | --- |
| Rama | `main` |
| Root Directory | `backend` |
| Runtime | Docker |
| Docker Command | `sh -c "python -m alembic upgrade head && python main.py"` |

Variables: `DATABASE_URL`, `CV_MASK_KEY`, `JWT_SECRET_KEY`, `GEMINI_API_KEY`,
`GROQ_API_KEY`, `GEMINI_MODEL`, `GROQ_MODEL`. Render asigna `PORT`.

### 4. Web en Cloudflare Pages

| Campo | Valor |
| --- | --- |
| Build command | `npm run build` |
| Output directory | `dist` |
| `VITE_API_URL` | dirección `https://....onrender.com` de la API |
| `NODE_VERSION` | `22` |

Si no se puede conectar el repositorio, compila en local con `VITE_API_URL` definida
y sube `dist` con **Direct Upload**.

Alternativa: servir la web como **Static Site** de Render, con los mismos comando y
carpeta, y una regla *Rewrite* de `/*` a `/index.html`.

### 5. Conectar y crear el administrador

1. En Render, añade `ALLOWED_ORIGINS` con la dirección de la web.
2. Desde tu equipo, apuntando a Neon:

```powershell
cd backend
$env:DATABASE_URL = '<cadena de Neon>'
.\.venv\Scripts\python bootstrap_admin.py --invitacion
# Regístrate en la web con el código y después:
.\.venv\Scripts\python bootstrap_admin.py persona@example.com
Remove-Item Env:DATABASE_URL
```

3. Configura `FORWARDED_ALLOW_IPS` según el proxy del proveedor, para que el límite
   de intentos sin sesión no sea común a todos los visitantes.

### Antes de abrirlo a otras personas

- Un servicio gratuito de Render [se apaga tras 15 minutos sin
  tráfico](https://render.com/docs/free) y tarda alrededor de un minuto en volver.
- El plan gratuito de Neon tiene [límites de almacenamiento y
  cómputo](https://neon.com/docs/introduction/plans).
- La base de producción empieza vacía; los datos locales no se copian.
- Usa CV inventados o informa antes de que alguien cargue el suyo: el enmascarado es
  parcial.

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| No puedo registrarme | Falta un código de invitación vigente. En una instalación nueva, `python bootstrap_admin.py --invitacion`. |
| La web no conecta con la API | Revisa que la API esté encendida, `VITE_API_URL` y `ALLOWED_ORIGINS`. |
| Error al cargar un CV | Falta `CV_MASK_KEY`, el archivo supera 5 MB o no es un PDF o DOCX con texto. |
| «Alcanzaste el límite» | Se usaron las 10 ejecuciones del día; se renuevan a medianoche (UTC-5). |
| La IA no responde | Sin clave configurada o cuota del proveedor agotada. |
| Un enlace de oferta no se lee | Hay páginas que cargan con JavaScript; pega el texto. |
| El PDF falla por caracteres | El PDF solo admite el alfabeto occidental; descarga en Word. |
| Errores de columnas o tablas | Ejecuta `python -m alembic upgrade head` desde `backend`. |

## Pendientes y limitaciones

- **Despliegue:** sin ejecutar ni probar en la nube. Tampoco se ha medido el
  rendimiento.
- **PostgreSQL:** solo se comprobaron las migraciones. La protección frente a dos
  decisiones simultáneas no se probó allí.
  `backend/validar_postgresql.py` está desactualizado: espera la migración `0002`.
- **Puntaje ATS:** oculto hasta que el equipo valide RN09.
- **Enmascarado:** por patrones e incompleto.
- **Recuperación de contraseña:** no implementada.
- **Ofertas por enlace:** sin JavaScript y sin pruebas contra sitios reales.
- **Revisión del CV:** reglas básicas, sin diccionario.
- **IA real:** la calidad de la carta, la entrevista, la carrera y las respuestas
  declaradas se ha visto en pocos casos sintéticos.
- **Dispositivos:** sin pruebas en teléfono físico ni con lector de pantalla.
- **Mantenimiento:** reorganizaciones pendientes descritas en la
  [auditoría](AUDITORIA_COMPLETA_2026-12-04.md) (puntos 16 a 20, 22, 23 y parte
  del 24).
- **Alcance opcional no autorizado:** inicio de sesión con Google (RF04), extensión
  de navegador (RF09), resumen para LinkedIn (RF34) y seguimiento de postulaciones
  (RF35).

## Documentos del proyecto

| Documento | Contenido |
| --- | --- |
| [Contrato de la API](backend/CONTRATO_API_V1.md) | Rutas, eventos y errores |
| [Hoja de ruta](Cronograma/HOJA_DE_RUTA.md) | Tareas y evidencia |
| [Matriz de cobertura](Cronograma/MATRIZ_COBERTURA.md) | Estado de cada requisito |
| [Reparto final](Cronograma/REPARTO_FINAL.md) | Responsables |
| [Auditoría completa](AUDITORIA_COMPLETA_2026-12-04.md) | Hallazgos y correcciones |
| [Auditoría de interfaz](anti-slop/audit-003-2026-12-04.md) | Hallazgos visuales |
| [Dirección visual](DESIGN.md) | Estilo de la interfaz |
| [Registro de uso de IA](REGISTRO_USO_IA.md) | Contribuciones documentadas; no está completo hasta que cada integrante añada su parte |

## Ramas

El trabajo de integración se hace en `Valencia` y se publica en `main`. Cada
integrante actualiza su rama desde `Valencia` antes de escribir código.
