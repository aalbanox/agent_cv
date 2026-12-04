# Hoja de ruta — AgenteCV (Grupo 1)

> **Coordinador y responsable del seguimiento:** Victor Manuel Valencia Gomez (yo).
> **Objetivo:** recibir, revisar e integrar entregas progresivamente, sin fechas ni plazos fijos.

## Cómo usar esta hoja

- En tareas compartidas, registra el aporte de cada responsable antes de cerrar la actividad.
- Conserva los ID para relacionar entregas, dependencias, PR, issues y correcciones.
- Las dependencias explícitas proceden del cronograma original; el resto puede avanzar en paralelo si los contratos lo permiten.
- Marca las casillas secundarias cuando exista una entrega o artefacto identificable.
- Marca la casilla principal solo después de comprobar el criterio de validación indicado. Una entrega parcial no cierra una tarea.

> **Actualización del 02/12/2026:** se integraron T05/T09, T11 y el flujo persistido de T14. La suite backend tiene 120 pruebas con SQLite y pipeline simulado; `compileall` y `docker compose config --quiet` pasan. T08 incluye perfil maestro cifrado; T05, gestión de invitaciones y borrado de cuenta. T11 aplica pesos 60/25/7.5/7.5, redistribución y rúbrica 100/50/0; RN09 sigue pendiente y la API v1 oculta sus puntajes preliminares. No se hicieron llamadas LLM nuevas. **Prioridad inmediata: completar y probar el flujo funcional en local con SQLite. Docker, ejecución de contenedores y validación PostgreSQL se posponen para la etapa final.**

## Orden de trabajo actual

1. **Primero: funcionamiento local.** Usar el backend FastAPI con SQLite, migraciones Alembic y pruebas con dobles; conectar carga, SSE, decisiones y exportación para comprobar el recorrido de punta a punta. No requiere Docker ni PostgreSQL.
2. **Después: proveedores reales.** Probar LLM cuando haya claves y cuota disponibles; registrar errores sin usar CV reales.
3. **Al final: portabilidad y despliegue.** Arrancar Compose, validar migraciones en PostgreSQL y realizar despliegue solo después de aprobar el recorrido local.

El backend ya tiene cobertura local de T14; el bloqueo para el recorrido visible de extremo a extremo es que las pantallas T15/T18 todavía trabajan con datos simulados y no consumen esas rutas. Las tareas de PostgreSQL y Docker no bloquean este hito local.

## Responsables y cola de revisión

| Integrante | Actividades asignadas (sin contar las de todos) |
| --- | --- |
| Albano Arévalo Gatty | T04, T15, T18, T22, T28 |
| Gonzalo Mario Centeno Alanocca | T01, T02, T06, T10, T17, T20, T27 |
| Diego Alejandro Cruz Arce | T05, T09, T11, T14, T24, T25 |
| Rodrigo Adrián Nuñez Inga | T03, T08, T16, T20, T24 |
| **Victor Manuel Valencia Gomez (yo)** | **T02, T07, T12, T13, T21, T26** |
| Todos (incluido Valencia) | T19, T23, T29 |

**Mis prioridades:** coordinar la integración del núcleo con el frontend (T19), completar el registro documental (T23) y preparar pruebas repetibles con proveedores LLM (T26). T02, T07, T12 y T13 ya están implementadas y validadas localmente con dobles. T21 es deseable, depende de T19 y no bloquea el núcleo. También participo en T29.

**Distinción de roles:** yo coordino y valido lo que llega de todo el equipo; Centeno implementa el orquestador técnico del sistema (T10) y el agente principal (T17).

## Actividades

### Etapa 1. Base y contratos

- [ ] **T01 — Crear el repositorio, proteger main, esqueleto, Docker, integración continua y .env.example**
  - Responsable: Centeno.
  - Validar: Repositorio inicial en main, protección de rama, estructura base, Docker, CI y .env.example disponibles.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): Repositorio, estructura y `backend/.env.example` presentes; se añadieron `backend/Dockerfile`, `compose.yaml` y workflow backend CI. `docker compose config --quiet` pasa; no se pudieron iniciar contenedores ni validar PostgreSQL porque el daemon local no está activo. La protección de `main` tampoco se verificó.

- [x] **T02 — Definir los puertos y los esquemas Pydantic de cada subagente**
  - Responsable: Centeno / **Valencia (YO)**. Depende de: `T01`.
  - Validar: Contratos de entrada/salida y modelos Pydantic acordados para cada subagente.
  - [x] Entrega recibida / aportes completados.
  - [x] Criterio validado por el equipo.
  - Evidencia (PR, commit, issue o prueba): Puertos y esquemas Pydantic presentes en `backend/agente_cv/ports/` y `backend/agente_cv/schemas/`; la suite pasó y `test_valencia.py` verifica contratos. El equipo aprobó `backend/CONTRATO_API_V1.md`, que define archivo + SSE, persistencia, autenticación, decisiones y exportación.

- [ ] **T03 — Modelo de datos y migraciones en PostgreSQL local**
  - Responsable: Nuñez.
  - Validar: Modelo de datos y migraciones ejecutables en PostgreSQL local.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): Modelos y migraciones Alembic presentes, incluida `0005` para resultados y requisitos indeterminados. Las pruebas de migración pasan en SQLite; PostgreSQL no se ejecutó localmente. El workflow añadido contiene un job PostgreSQL pendiente de CI.

- [ ] **T04 — Frontend base: React y Vite, rutas, login y diseño general**
  - Responsable: Arévalo.
  - Validar: Aplicación React/Vite con navegación, pantalla de login y diseño base.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): React/Vite y pantallas de login, registro, carga, progreso y aprobación presentes. El build y ESLint pasan. La autenticación es demo y algunos enlaces a recuperar contraseña, privacidad y términos no tienen rutas declaradas en `src/App.jsx`. La vista previa de login incluye nombre, puntuación ATS y mejora cuantificada de ejemplo sin etiqueta de datos ficticios.

- [ ] **T05 — Autenticación, roles y códigos de invitación (CU01)**
  - Responsable: Cruz. Depende de: `T01`.
  - Validar: Flujo de autenticación, roles y códigos de invitación funcional (CU01).
  - [x] Entrega recibida e integrada en Valencia (`b204740`).
  - Evidencia (PR, commit, issue o prueba): Registro, login, JWT, `/me`, invitación obligatoria y protección de rutas; administración permite crear, listar y revocar invitaciones. `DELETE /api/v1/auth/cuenta` elimina la cuenta autenticada. Rutas probadas localmente; integración frontend corresponde a T19 y PostgreSQL a T03.

- [ ] **T06 — Adaptador de LLM con Gemini y respaldo en Groq**
  - Responsable: Centeno. Depende de: `T01`.
  - Validar: Adaptador operativo con Gemini y respaldo en Groq.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): `LLMAdapter` implementa Gemini principal y respaldo Groq; ambas dependencias están en `backend/requirements.txt`. Pruebas con clientes falsos pasan. Falta probar claves y respuestas de proveedores reales.

### Etapa 2. Núcleo del sistema

- [ ] **T07 — Analizadores de oferta y de CV**
  - Responsable: **Valencia (YO)**.
  - Validar: Analizadores de oferta y CV que producen resultados compatibles con los contratos.
  - [x] Implementación propia completada.
  - [x] Criterio validado localmente.
  - Evidencia (PR, commit, issue o prueba): `OfferAnalyzer` y `CVAnalyzer` implementados y cubiertos con dobles de `LLMPort`; las pruebas del módulo y la suite completa pasan. La prueba con proveedores reales corresponde a T26 y sigue pendiente.

- [ ] **T08 — Parser de CV (PDF y DOCX) y perfil maestro (CU02)**
  - Responsable: Nuñez. Depende de: `T03`.
  - Validar: Parser PDF/DOCX funcional y perfil maestro disponible (CU02).
  - [x] Entrega recibida.
  - [x] Criterio validado localmente.
  - Evidencia (PR, commit, issue o prueba): Parser PDF/DOCX, detección heurística de secciones y perfil maestro con original/mapa cifrados, aislamiento por propietario y borrado implementados; pruebas locales pasan. No se realiza OCR ni se ha validado PostgreSQL.

- [ ] **T09 — Enmascarador de datos personales (RF10)**
  - Responsable: Cruz.
  - Validar: Datos personales enmascarados antes de su procesamiento según RF10.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): `RegexMasker` cubre correo, DNI, teléfonos etiquetados con formato internacional y nombres con etiquetas en español/inglés; pruebas cubren enmascarado y restauración. Sigue siendo detección por patrón y no cubre toda PII posible; acordar el alcance de RF10 antes de usar CV reales con LLM.

- [ ] **T10 — Orquestador: paralelismo, reintentos y tiempos máximos**
  - Responsable: Centeno. Depende de: `T06`.
  - Validar: Orquestador técnico con ejecución paralela, reintentos y tiempos máximos.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): `OrchestratorService` implementa paralelismo, timeout y reintentos, con pruebas usando `LLMPort` simulado. El pipeline principal no lo invoca: coordina directamente los analizadores en paralelo y luego reescritor/verificador en secuencia. Falta acordar e integrar el orquestador técnico o documentar que el pipeline lo reemplaza.

- [ ] **T11 — Comparador con reglas fijas (RN09)**
  - Responsable: Cruz. Depende de: `T07`.
  - Validar: Comparador funcionando con las reglas fijas de RN09.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): `RuleComparator` compara requisitos, registra brechas y aplica 60 % obligatorios, 25 % deseables, 7.5 % nivel/experiencia y 7.5 % formación; redistribuye los pesos de categorías no solicitadas. Aplica la rúbrica 100/50/0 a niveles explícitos. Si falta evidencia verificable para nivel/formación, devuelve `cumple: null`, puntaje final `null` y una pregunta aclaratoria. Las pruebas específicas cubren normalización, límites de palabra, ponderación, redistribución, niveles, años de experiencia y ausencia de evidencia. RN09 aún requiere validación del equipo; el puntaje sigue siendo preliminar.

- [ ] **T12 — Reescritor por sección con fuente de cada cambio**
  - Responsable: **Valencia (YO)**. Depende de: `T07`.
  - Validar: Reescritura por sección con trazabilidad de la fuente de cada cambio.
  - [x] Implementación propia completada.
  - [x] Criterio validado localmente.
  - Evidencia (PR, commit, issue o prueba): `SectionRewriter` conserva fuente, valida fragmentos únicos/no solapados y no permite eliminar marcadores PII. Pruebas unitarias y suite completa pasan con LLM simulado.

- [ ] **T13 — Verificador con niveles 0 a 3 y reintentos**
  - Responsable: **Valencia (YO)**. Depende de: `T12`.
  - Validar: Verificador con niveles 0–3 y flujo de reintentos.
  - [x] Implementación propia completada.
  - [x] Criterio validado localmente.
  - Evidencia (PR, commit, issue o prueba): `ChangeVerifier` aplica niveles 0–3, rigor moderado/estricto, hasta 2 reintentos y bloqueo. Pruebas unitarias y suite completa pasan con LLM simulado.

- [ ] **T14 — API de adaptaciones, decisiones y errores, con límite de uso (CU03, CU04, CU06)**
  - Responsable: Cruz. Depende de: `T09`.
  - Validar: API de adaptaciones, decisiones y errores con límite de uso (CU03, CU04, CU06).
  - [x] Implementación local integrada.
  - [x] Criterios de API validados localmente con dobles.
  - Evidencia (PR, commit, issue o prueba): `POST /api/v1/adaptaciones` recibe PDF/DOCX y emite progreso SSE; GET consulta con propiedad, PATCH persiste decisiones y POST exporta PDF/DOCX tras decisión final. Migración `0005` persiste resultados y requisitos indeterminados. TestClient cubre flujo, privacidad, rate limit, propiedad, exportación y errores sobre SQLite. Falta integración frontend, PostgreSQL y validación con proveedores reales (T19/T03/T06).

- [ ] **T15 — Pantalla de adaptación con progreso en vivo**
  - Responsable: Arévalo.
  - Validar: Pantalla de adaptación con actualización de progreso en vivo.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): `Progreso.jsx` avanza por temporizador y presenta resultado simulado. `cvService.js` sabe consumir SSE, pero la página no lo llama y la carga no extrae el contenido del archivo para enviarlo como `cvTexto`; el backend tampoco recibe archivos para pasarlos al parser. El ejemplo simulado incluye puntaje y métricas inventadas, y una etapa promete métricas de impacto, lo que debe corregirse antes de una demostración con usuarios.

- [ ] **T16 — Exportador a DOCX y PDF (CU07)**
  - Responsable: Nuñez.
  - Validar: Exportación de documentos a DOCX y PDF (CU07).
  - [x] Entrega recibida.
  - [x] Criterio validado localmente.
  - Evidencia (PR, commit, issue o prueba): Exportador PDF/DOCX y servicio de aplicación implementados; pruebas de ida y vuelta, aplicación de cambios aprobados y migraciones pasan en la suite local. El frontend todavía no invoca este servicio.

- [ ] **T17 — Agente principal y eventos SSE**
  - Responsable: Centeno. Depende de: `T10`.
  - Validar: Agente principal integrado con emisión de eventos SSE.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): `/api/adaptar` expone el pipeline mediante SSE y la prueba de ruta verifica progreso y resultado; el flujo T14 también usa el pipeline detrás de SSE. La suite completa pasa 120 pruebas. No se ha probado el recorrido extremo a extremo con proveedor real ni desde la interfaz.

### Etapa 3. Integración

- [ ] **T18 — Aprobación o rechazo de cada cambio y exportación en la interfaz**
  - Responsable: Arévalo. Depende de: `T13`.
  - Validar: Interfaz que permite aprobar/rechazar individualmente los cambios y exportar.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): `Aprobar.jsx` permite aceptar/descartar cambios y descargar TXT, pero usa resultado simulado. No consume cambios del backend ni exporta DOCX/PDF vía API. El resultado de demostración contiene afirmaciones y métricas que no proceden del CV, por lo que no debe presentarse como una adaptación real.

- [ ] **T19 — Integración extremo a extremo y corrección de fallas**
  - Responsable: Todos (incluido **Valencia / YO**). Depende de: `T17`.
  - Validar: Flujo completo probado de extremo a extremo y fallas de integración corregidas.
  - [ ] Entrega recibida / aportes completados.
  - Evidencia (PR, commit, issue o prueba): Pruebas TestClient recorren `/api/adaptar` con pipeline real y LLM simulado, validando CORS, token, rate limit y entrada. T14 añade pruebas de flujo persistido con pipeline simulado. La suite backend actual tiene 120 pruebas. T19 sigue abierta: la interfaz aún opera en modo demo y no se conecta al backend; falta integración conjunta del recorrido frontend. La auditoría de UI está en `../anti-slop/audit-001-2026-12-01.md`; las correcciones esperan aprobación.

- [ ] **T20 — Despliegue: Cloudflare Pages, Render con Docker y Neon**
  - Responsable: Centeno / Nuñez. Depende de: `T19`.
  - Validar: Frontend en Cloudflare Pages, backend Docker en Render y base de datos en Neon.
  - [ ] Entrega recibida / aportes completados.
  - Evidencia (PR, commit, issue o prueba): No hay configuración Docker, despliegue ni evidencia de servicios Cloudflare Pages, Render o Neon activos.

- [ ] **T21 — Carta de presentación y simulador (deseable)**
  - Responsable: **Valencia (YO)**. Depende de: `T19`.
  - Validar: Carta de presentación y simulador funcionales, si se priorizan después del núcleo.
  - [ ] Implementación propia completada.
  - Evidencia (PR, commit, issue o prueba): No hay implementación funcional. Se mantiene pospuesta hasta completar T19 y acordar alcance; continúa siendo deseable y no bloquea el núcleo.

- [ ] **T22 — Pulido de la interfaz, versión para celular y aviso de arranque en frío**
  - Responsable: Arévalo.
  - Validar: Interfaz pulida, adaptable a celular y con aviso de arranque en frío.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): El aviso de arranque en frío existe y hay media queries en las hojas CSS. No se hizo recorrido visual en tamaños móviles ni prueba de usabilidad.

- [ ] **T23 — Congelar funcionalidades, actualizar README y registro de IA**
  - Responsable: Todos (incluido **Valencia / YO**). Depende de: `T19`.
  - Validar: Alcance congelado, README actualizado y registro de uso de IA actualizado.
  - [ ] Entrega recibida / aportes completados.
  - Evidencia (PR, commit, issue o prueba): README, contrato y cronograma reflejan el estado local; `REGISTRO_USO_IA.md` documenta los aportes de Valencia y marca como incompleto el registro del equipo. No se congelan funciones mientras T19 siga pendiente.

### Etapa 4. Pruebas y entrega

- [ ] **T24 — Pruebas unitarias y de integración**
  - Responsable: Nuñez / Cruz. Depende de: `T23`.
  - Validar: Pruebas unitarias y de integración ejecutadas, con resultados registrados.
  - [x] Entrega recibida / aportes completados.
  - [x] Criterio validado localmente.
  - Evidencia (PR, commit, issue o prueba): `python -m pytest -q` pasó 120 pruebas y `compileall` completó. Incluye parser/exportador, SQLite, aislamiento de propietario, pipeline y LLM simulados, migraciones y rutas SSE; Compose valida su configuración. No equivale a una prueba en vivo con PostgreSQL, proveedores LLM ni interfaz completa.

- [ ] **T25 — Pruebas de errores y seguridad: 403, 404, 429, 502 y 504, enmascarado y aislamiento**
  - Responsable: Cruz. Depende de: `T23`.
  - Validar: Pruebas de 403, 404, 429, 502 y 504; enmascarado y aislamiento verificados.
  - [x] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): Hay pruebas de 401/403 en autenticación, 404 por aislamiento, 429 por límite, PII y fallos SSE sin persistencia. El flujo SSE conserva HTTP 200 después de iniciar el stream y reporta errores mediante eventos; los códigos 502/504 no corresponden a esos fallos posteriores al inicio y requieren acordar cómo probar fallos pre-stream.

- [ ] **T26 — Pruebas con el LLM: 3 repeticiones por caso, medición de puntaje y del verificador**
  - Responsable: **Valencia (YO)**. Depende de: `T23`.
  - Validar: Tres repeticiones por caso con el LLM; puntajes y resultados del verificador registrados.
  - [ ] Implementación propia completada.
  - Evidencia (PR, commit, issue o prueba): `backend/evaluacion_llm.py` admite de 1 a 3 repeticiones por caso y genera informes versión 3 que registran puntaje preliminar, requisitos cumplidos, indeterminados y brechas por repetición, con promedio/mínimo/máximo por caso. El informe completo histórico está en `backend/evaluacion_llm_resultados_2026-12-01_completa_v2.json`: seis ejecuciones completadas, 40 llamadas al adaptador, 13 respaldos de Groq tras HTTP 429 de Gemini, ocho cambios propuestos, cero bloqueados y cuatro reintentos. El histórico incluye proveedor por intento y no guarda prompts ni respuestas crudas; se generó antes de integrar T11, por lo que permanece con `puntaje_ats: null`. En la validación anterior la suite pasó 106 pruebas; no se repitieron llamadas LLM. La suite actual pasa 120 pruebas.

- [ ] **T27 — Pruebas de rendimiento y de despliegue en la nube**
  - Responsable: Centeno. Depende de: `T23`.
  - Validar: Pruebas de rendimiento y funcionamiento del despliegue en la nube registradas.
  - [ ] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): No hay mediciones de rendimiento ni evidencia de despliegue en nube.

- [ ] **T28 — Pruebas de usabilidad y en celular**
  - Responsable: Arévalo. Depende de: `T23`.
  - Validar: Pruebas de usabilidad y comportamiento en celular registradas.
  - [ ] Entrega recibida.
  - Evidencia (PR, commit, issue o prueba): No hay registro de pruebas de usabilidad/celular; solo existen estilos responsivos sin verificación manual.

- [ ] **T29 — Corrección de errores críticos, ensayo de la demostración y entrega**
  - Responsable: Todos (incluido **Valencia / YO**). Depende de: `T24`.
  - Validar: Errores críticos corregidos, demostración ensayada y entrega preparada.
  - [ ] Entrega recibida / aportes completados.
  - Evidencia (PR, commit, issue o prueba): La suite local y el frontend pasan build/lint, pero aún no se ensayó la demostración integral. T19 y ocho hallazgos UI pendientes impiden cerrar la entrega.

## Hitos de control

Marca cada hito una vez verificado el criterio completo; no se cierra por tiempo transcurrido.

- [ ] **H1** — Esqueleto del repositorio y contratos fijados en main.
- [ ] **H2** — Inicio de sesión y adaptador de LLM con respaldo funcionando.
- [ ] **H3** — Enmascarar, analizar y comparar funcionando por la API.
- [ ] **H4** — Flujo completo (reescribir, verificar, aprobar y exportar) en local.
- [ ] **H5** — Sistema desplegado en la nube y funcionalidades congeladas.
- [ ] **H6** — Pruebas cerradas, errores críticos corregidos y entrega.

## Seguimiento del coordinador (Valencia)

Aplicar a cada entrega, sin necesidad de crear una actividad nueva:

1. Identificar el ID de la tarea y su responsable; pedir el PR, commit o evidencia correspondiente.
2. Revisar que respete los contratos acordados y las dependencias necesarias.
3. Ejecutar las pruebas pertinentes y registrar cualquier observación como issue.
4. Si falla, dejar la casilla principal pendiente hasta recibir la corrección.
5. Si cumple, aprobar la entrega y marcar la tarea como validada.

### Bloqueos y observaciones

| ID | Responsable | Bloqueo / observación | Acción pendiente |
| --- | --- | --- | --- |
| T05 | Cruz / Valencia | Backend implementa registro, JWT, roles, gestión de invitaciones y borrado de cuenta; la UI sigue en demo. | Integrar autenticación real en el frontend dentro de T19. |
| T09 | Cruz | El enmascarador detecta patrones conocidos, pero no garantiza cobertura de toda PII. | Acordar alcance de RF10 y validar antes de usar CV reales con LLM. |
| T11 | Cruz / Valencia | Ponderación y rúbrica implementadas; el resultado sigue siendo preliminar hasta validar la interpretación completa de RN09. | Revisar con el equipo las equivalencias explícitas de nivel/formación y validar RN09 antes de exponer puntaje ATS definitivo. |
| T14/T15/T18 | Cruz / Arévalo / Valencia | Backend T14 funciona localmente con SQLite y pipeline simulado; frontend aún no lo consume. | Completar primero la conexión local de carga, SSE, decisiones y exportación; dejar PostgreSQL y Docker para la etapa final. |
| T04/T15/T18 | Arévalo / equipo | La interfaz muestra datos y resultados de ejemplo sin rotularlos como ficticios. La auditoría 001 registra este y otros hallazgos. | Revisar los números aprobados de `../anti-slop/audit-001-2026-12-01.md` antes de cambiar la UI. |
| T10 | Centeno / Valencia | `OrchestratorService` existe, pero el pipeline usa su propia coordinación. | Acordar si se integra el servicio técnico o se ajusta el alcance de T10. |
| T01/T03/T20 | Nuñez / Centeno | El scaffolding y `docker compose config --quiet` están listos; no se ha iniciado Docker ni validado PostgreSQL. Es una verificación de etapa final, no un bloqueo del flujo local con SQLite. | Posponer arranque de contenedores, migración PostgreSQL y despliegue hasta aprobar el recorrido local. |
| T23 | Valencia / equipo | README, contrato y cronograma actualizados para el avance local; el registro del equipo sigue incompleto. | Cada responsable debe registrar su uso de IA; acordar congelamiento después de validar T19. |

### Cierre de entrega

Antes de cerrar T29, confirmar que los hitos H1–H5 están cumplidos y que todas las pruebas obligatorias (T24–T28) están revisadas. Cerrar H6 al completar la entrega final. T21 se mantiene como deseable y puede quedar fuera del alcance final si así se acuerda.

---

*Fuente: cronograma de desarrollo de AgenteCV (Grupo 1), hojas Cronograma, Hitos y Carga por persona. Evidencias locales actualizadas tras revisar la rama Valencia el 01/12/2026; validaciones externas siguen pendientes.*
