# Reparto final: cerrar AgenteCV en un solo frente

Todo el trabajo pendiente se hace **en paralelo**, sin fases. El estado de cada
requisito está en [MATRIZ_COBERTURA.md](./MATRIZ_COBERTURA.md).

## Antes de empezar

1. La base está publicada en `Valencia` y `main`.
2. Cada integrante actualiza su rama (`Cruz`, `Centeno`, `Nuñez`, `albano`) desde
   `Valencia` antes de escribir código.
3. En el backend: `python -m alembic upgrade head` (nueva migración `0006`).

## Reglas para todos

- **No crear migraciones nuevas.** Las tablas necesarias ya existen. Si falta una
  columna, se coordina con Nuñez para evitar dos migraciones `0007`.
- No consumir cuota de Gemini ni Groq sin autorización: usar dobles de `LLMPort`.
- Solo CV, ofertas y cuentas sintéticas.
- Todo recurso ajeno responde `404`. Toda ruta de administración usa
  `require_role("administrador")` y se prueba con acceso permitido y denegado.
- No publicar puntajes: RN09 sigue sin validar.
- Cada funcionalidad nueva va en archivos propios (`api/<tema>.py`,
  `services/<tema>.py`, `src/services/<tema>Service.js`, `src/pages/<Tema>.jsx`).
  En `main.py` y `src/App.jsx` solo se añaden líneas de registro. La navegación
  (`AppTopbar`) la edita Albano; los demás le indican su ruta.
- Mantener la dirección visual actual. Cada vista con datos muestra carga, vacío y
  error; controles de al menos 44 px; foco visible; sin desbordes a 320 px.
- Terminado = pruebas nuevas, `python -m pytest tests -q`, `npm run lint` y
  `npm run build` en verde, y el contrato API actualizado.
- Integración: PR hacia `Valencia`.

## Qué ya está hecho y se puede reutilizar

| Necesidad | Dónde |
| --- | --- |
| Límites de 30 s y 3 min, paralelo y reintento | `services/orchestrator.py` |
| Cupo diario y traza por `trace_id` | `services/ejecuciones.py`, `services/traza.py` |
| Error con código estable | `api/errors.py` (`ErrorApi`) |
| Límite por minuto para lecturas | `verify_read_rate_limit` |
| Versiones por decisión y recálculo de requisitos | `services/versions.py`, `VersionCV.requisitos_json` |
| Explicación por requisito | `services/explicacion.py` |
| Verificar texto generado (carta, preguntas) | `ChangeVerifier.evaluar_texto` |
| Enmascarar texto que escribe la persona | `services/aportes.py` |
| Reordenar secciones según plantilla | `export_text.reordenar_secciones`, `plantilla_id` al exportar |
| Guía de carrera para el reescritor | `services/guia_carrera.py`, campo `carrera_id` al adaptar |
| Opciones de adaptación | `POST /api/v1/adaptaciones`: `rigor`, `idioma`, `longitud`, `tono`, `enfasis`, `nivel_puesto`; admite `cv_id` y `oferta_id` |
| Responder preguntas | `POST /api/v1/adaptaciones/{id}/respuestas` con `{"respuestas":[{"pregunta_id","texto"}]}` (SSE) |
| Tablas vacías ya creadas | `carreras`, `previas_biblioteca`, `ejemplos_biblioteca`, `plantillas`, `cartas_presentacion`, `entrevistas` |

## Valencia (coordinación, `Valencia`)

| ID | Entrega | Criterio de aceptación |
| --- | --- | --- |
| V1 (hecho) | RF24, RF26: `GET /api/v1/adaptaciones?oferta_id=`, `GET /api/v1/adaptaciones/{id}/versiones`, `GET /api/v1/adaptaciones/comparar?a=&b=` (ids de versión). Declarar `/comparar` antes de `/{adaptacion_id}`. | Diferencias legibles y estado por requisito de cada versión; versiones ajenas dan `404`; sin puntaje. |
| V2 (hecho) | RF32, RN19: carta (`POST`, `GET`, `PUT /adaptaciones/{id}/carta`) con su componente. | Solo con la adaptación decidida; cada párrafo cita texto literal del CV y pasa `evaluar_texto`; lo no respaldado se descarta y se pregunta; queda como borrador editable. |
| V3 (hecho) | RF31, RN19: simulador (`POST /adaptaciones/{id}/entrevista`) con su componente. | Preguntas ligadas a brechas o citas del CV y verificadas; respuestas pasan por `preparar_aporte`. |
| V4 | Revisar e integrar PR, cerrar T19, README, contrato, hoja de ruta, registro de IA. | Recorrido completo repetido en navegador tras la última integración. |
| V5 | Llevar al equipo las decisiones pendientes (abajo). | Decisiones registradas por escrito. |

V1 a V3 están integrados en `Valencia` y `main`. También se
midió RNF09 y se añadió `backend/rotar_clave.py`. V4 y V5 siguen abiertos: no
había PR que revisar.

Hallazgo para asignar: en un recorrido real, la adaptación atribuyó a una
experiencia una herramienta que el CV solo listaba en habilidades y el
verificador la aceptó. Conviene añadir casos de ese tipo a
`backend/evaluacion/casos_invenciones.json` y ajustar `prompts/verifier.txt`.

## Cruz (`Cruz`): ofertas, ranking y puntaje

| ID | Entrega | Criterio de aceptación |
| --- | --- | --- |
| C1 | RF07, RN20: `POST /api/v1/ofertas` con `{"tipo":"texto"\|"enlace","contenido"}`; `GET` y `DELETE`. | Anti-SSRF: solo `http`/`https` en puertos 80/443, sin credenciales en la URL; resolver DNS y exigir IP pública (bloquear loopback, privadas, link-local, multicast, IPv4 mapeada); conectar a la IP validada; revalidar cada redirección (máx. 3); límite de tiempo y 1 MB; solo `text/html` o `text/plain`, sin ejecutar nada. Si falla o no hay texto, pedir que lo peguen. Pruebas con resolutor y transporte simulados, sin red. |
| C2 | RF08, RN15: `POST /api/v1/ofertas/lote`. | Más de 5 se rechaza entero; estado por oferta y estado global `completo`, `parcial` o `fallido`. |
| C3 | RF20: `POST /api/v1/ranking` con `{"cv_id","oferta_ids"}`. | Sin llamadas LLM: usa los análisis ya guardados y un mismo análisis del CV; ofertas sin analizar se listan aparte; desempates estables; devuelve evidencia por requisito, marcado preliminar, sin cifras; indica cuando el orden es incierto por requisitos indeterminados. |
| C4 | Pantalla de ofertas: texto, enlace, lote, adaptar cada una con su estado, y ranking. | Un éxito parcial nunca se muestra como completo. |
| C5 | RF13, RF16, RN09, RNF10: casos deterministas de pesos, categorías ausentes, evidencia faltante, límites 0 y 100 y repetibilidad; propuesta escrita de la regla. | No cambiar la fórmula sin la decisión D1 y D2. |

## Centeno (`Centeno`): administración y operación

| ID | Entrega | Criterio de aceptación |
| --- | --- | --- |
| Z1 | RF36, RNF08: `GET /admin/registros?trace_id=` sobre `ejecuciones` y `registros_ejecucion`. | Reconstruye agentes, intentos, proveedor, estado y duración; sin texto de CV ni datos personales; `403` a postulantes. |
| Z2 | RF40, CU13: `GET /admin/metricas`. | Ejecuciones por estado, duración media y p95, llamadas y respaldos por proveedor, tokens cuando existan; costo `"desconocido"`. |
| Z3 | Pantalla de administración: invitaciones (API ya existe), métricas y registros; aloja los componentes de catálogo y plantillas de Nuñez. | Solo visible y utilizable con rol administrador. |
| Z4 | RF38, RF39, RNF02: eventos de reintento y cambio de proveedor en el SSE. | Actualizar `cvService.js`, que hoy rechaza estados desconocidos; prueba de proveedor colgado con dobles y medición del cambio (ver D6). |
| Z5 | RNF07, RNF13: prueba de que un subagente nuevo no modifica el orquestador; medir cobertura del núcleo. | Cobertura reportada; meta 70 %. |

## Nuñez (`Nuñez`): plantillas, biblioteca y revisión

| ID | Entrega | Criterio de aceptación |
| --- | --- | --- |
| N1 | RF29: `GET /api/v1/carreras`, `PUT /admin/carreras/{id}`, baja lógica, componente de administración. | Validación de nombre único y listas; acceso permitido y denegado probado. |
| N2 | RF25, RN14: `GET /api/v1/plantillas?carrera=` y CRUD en `/admin/plantillas` (carrera, nivel, `clave_exportador`, `orden_secciones`). | Reordenar no pierde líneas; DOCX sin tablas ni imágenes. |
| N3 | RF27, RF28, RN13: `POST /api/v1/biblioteca/previa` y `POST /api/v1/biblioteca/ejemplos` con `{"previa_id","acepto":true}`, y su pantalla. | Anonimización irreversible desde el original, sin usar el mapa reversible; quitar cabecera, contacto, correos, teléfonos, documentos, enlaces, direcciones, nombre de la cuenta y términos que indique la persona; si no se reconocen secciones, no generar previa; aviso de que no se puede retirar y de que la anonimización puede ser incompleta; nada se guarda sin aprobación; la previa es del usuario y vence. |
| N4 | RF30: probar la guía de carrera con ejemplos aprobados y sin ellos. | El texto de los ejemplos no aparece en ningún prompt (ver D5). |
| N5 | RF33: `GET /api/v1/adaptaciones/{id}/revision` y su panel. | Separa errores detectados de recomendaciones; no modifica el CV; declara qué ortografía no revisa (ver D7). |

## Albano (`albano`): experiencia del postulante

| ID | Entrega | Criterio de aceptación |
| --- | --- | --- |
| B1 | RF21, RF22: opciones al adaptar, reutilizar CV guardado y elegir carrera. | Distinguir opciones que se cumplen (rigor, longitud) de las que orientan; exportar sin enviar `idioma` fijo `es`. |
| B2 | RF18, RF19, CU05: en la revisión, explicación por requisito (antes y después) y respuesta a preguntas. | "Sin evidencia" no se muestra como incumplimiento; sin puntaje. |
| B3 | RF24, RF26: pantalla de historial y comparación (API de V1). | Usable en celular y con teclado. |
| B4 | RF03, RF05, CU14: "Mis datos": ver y borrar CV, borrar cuenta con confirmación. | Tras borrar la cuenta se cierra la sesión; avisar que los ejemplos de biblioteca permanecen. |
| B5 | Errores y accesibilidad: sesión vencida (`401`) lleva a iniciar sesión; `422` y `429` con mensaje legible; navegación entre pantallas. | Recorrido en navegador: teclado, foco, contraste, táctil, 320 y 390 px (T28). Revisar [audit-001](../anti-slop/audit-001-2026-12-01.md). |

## Decisiones del propietario

| ID | Pregunta | Opciones e impacto |
| --- | --- | --- |
| D1 | ¿Se acepta 7.5 % nivel/experiencia + 7.5 % formación como partición del 15 % de RN09, con redistribución de categorías ausentes y rúbrica 100/50/0? | Aceptar permite publicar el puntaje; un 15 % conjunto exige definir cómo combinar ambos. |
| D2 | Un requisito sin mención literal hoy puntúa 0. ¿Debe contar 0 o quedar indeterminado? | 0 castiga sinónimos; indeterminado dejará casi todos los puntajes nulos. |
| D3 | RNF10: los analizadores LLM pueden variar entre ejecuciones. ¿Se reutiliza el análisis para el mismo CV y oferta? | Reutilizar garantiza el mismo puntaje; no hacerlo solo garantiza determinismo del comparador. |
| D4 | RN11 cuenta el día en hora de Lima; un fallo consume cupo solo si llamó a un proveedor. ¿Correcto? | Contar todo fallo protege más la cuota y penaliza caídas ajenas. |
| D5 | RF30: ¿basta con catálogo y nombres de sección, o el reescritor debe ver fragmentos anonimizados? | Fragmentos mejoran la guía y arriesgan filtrar datos o inyectar instrucciones. |
| D6 | RNF02 pide cambiar de proveedor en menos de 3 s; si Gemini se cuelga hoy se esperan 14 s (su API no admite menos de 10 s). | Aceptar el límite para cuelgues, o lanzar el respaldo en paralelo y gastar más cuota. |
| D7 | RF33: ¿se admite una librería de diccionario para ortografía? | Sin ella solo hay reglas básicas y RF33 queda parcial. |
| D8 | RF07 pide renderizar la página. ¿Se admite un navegador sin cabeza? | Sin él, las páginas hechas con JavaScript piden pegar el texto. |
| D10 | Carta y entrevista tienen cada una su cupo de 10 al día, aparte del de adaptaciones. ¿Se mantiene? | Un cupo común protege más la cuota y deja menos adaptaciones. |
| D9 | RN10 aplica 30 s a cada invocación (una sección reescrita, un cambio verificado). ¿Correcto? | Aplicarlo a la etapa entera haría fallar CV largos. |

## Fuera de alcance

RF04, RF09, RF34 y RF35 son posibles: no se implementan sin autorización.
Docker, PostgreSQL, Neon, Render y Cloudflare Pages se abordan cuando el flujo
local esté aprobado (T20, T27).
