# Matriz de cobertura

Fuente: documento de diseño `AgenteCV_documento_APA.docx` (36 RF base y 4
posibles, 20 RN, 14 RNF).

- **Estado:** completo, parcial, ausente, bloqueado u opcional.
- **Prueba:** `A` automática con dobles y SQLite; `M` solo registro manual previo
  (Edge, rama de Albano, no repetido); `N` sin probar.
- Con proveedores reales solo se probaron RNF09 y, por API con Gemini, el
  recorrido adaptación, exportación, carta y entrevista. La interfaz se recorrió
  en Chromium con LLM simulado. PostgreSQL no se probó.
- La columna "Pendiente" remite a [REPARTO_FINAL.md](./REPARTO_FINAL.md).

## Requisitos funcionales

| ID | Estado | Prueba | Evidencia | Brecha | Pendiente |
| --- | --- | --- | --- | --- | --- |
| RF01 | completo | A, M | `api/auth.py`, `test_auth_t05.py` | — | — |
| RF02 | completo | A | `core/auth.py`, `api/invitations.py` | Sin pantalla de administración (RF40) | Z3 |
| RF03 | completo | A | `pages/MisDatos.jsx`, `test_historial_mis_datos.py`; confirmación y cierre de sesión probados en Edge con API simulada | — | — |
| RF04 | opcional | N | — | No autorizado | — |
| RF05 | completo | A | Listado de CV y selección al adaptar; `test_opciones_y_aclaraciones.py` | — | — |
| RF06 | completo | A, M | `api/adaptations.py` | — | — |
| RF07 | ausente | N | Columna `ofertas.enlace` | Descarga segura; render de JavaScript (D8) | C1 |
| RF08 | ausente | N | — | Lote | C2, C4 |
| RF09 | opcional | N | — | No autorizado | — |
| RF10 | parcial | A | `adapters/masker.py`, `test_masker_t09.py`, variantes en `test_limites_trazas.py` | Por patrones: no detecta nombres sin etiqueta, direcciones sin etiqueta ni otros identificadores | — |
| RF11 | completo | A, M | `services/analyzers.py` | Calidad con LLM real sin medir aquí | — |
| RF12 | completo | A, M | `services/analyzers.py` | Igual que RF11 | — |
| RF13 | bloqueado | A | `services/comparator.py`, `test_comparator_t11.py` | Puntaje oculto hasta aplicar D2 y probarlo | C5 |
| RF14 | completo | A, M | `services/rewriter.py` | — | — |
| RF15 | completo | A | `services/verifier.py`; preguntas por afirmaciones bloqueadas | El control por código solo cubre habilidades que el CV lista | — |
| RF16 | parcial | A | `services/versions.py` y panel antes/después en `pages/Aprobar.jsx` | Puntaje numérico oculto por RN09 | C5 |
| RF17 | completo | A, M | `PATCH .../cambios/{id}` | — | — |
| RF18 | completo | A | `services/explicacion.py`; evidencia y estados por requisito en `DetalleRequisitos.jsx`, verificados en Edge con API simulada | — | — |
| RF19 | completo | A | `POST .../respuestas`, `PreguntasAdaptacion.jsx`, `test_opciones_y_aclaraciones.py` y recorrido SSE simulado en Edge | — | — |
| RF20 | ausente | N | — | Ranking | C3 |
| RF21 | parcial | A | Opciones en `OpcionesAdaptacion.jsx` y pruebas de formulario y API | Catálogo de carreras probado con API simulada hasta integrar N1 | N1 |
| RF22 | completo | A | Selector de rigor, verificador y validación de aprobación en la interfaz; `test_opciones_y_aclaraciones.py` | — | — |
| RF23 | completo | A, M | `export_service.py` | — | — |
| RF24 | completo | A | `api/historial.py`, `pages/Historial.jsx`; reapertura y uso con teclado probados en Edge con API simulada | — | — |
| RF25 | parcial | A | Plantillas `clasica`/`compacta`; columnas nivel y orden | Sin administración ni listado; reordenado sin prueba propia | N2 |
| RF26 | completo | A | Comparación de versiones en `pages/Historial.jsx`, `test_historial_carta_entrevista.py`; vista a 320 y 390 px con API simulada | — | — |
| RF27 | ausente | N | Tabla `ejemplos_biblioteca` | Flujo completo | N3 |
| RF28 | ausente | N | Tabla `previas_biblioteca` | Anonimizador y aprobación | N3 |
| RF29 | ausente | N | Tabla `carreras` | API y administración | N1 |
| RF30 | parcial | N | `services/guia_carrera.py`, `carrera_id` | Sin catálogo cargable ni pruebas | N4 |
| RF31 | completo | A | `api/entrevista.py`, `pages/Preparacion.jsx` | Calidad con LLM real vista en un solo caso | — |
| RF32 | completo | A | `api/carta.py`, `pages/Preparacion.jsx` | La edición manual no se verifica y se avisa; sin exportación | — |
| RF33 | ausente | N | — | Revisión ATS y ortografía (D7) | N5 |
| RF34 | opcional | N | — | No autorizado | — |
| RF35 | opcional | N | — | No autorizado | — |
| RF36 | parcial | A | `services/ejecuciones.py`, `services/traza.py` | Sin consulta de administración | Z1 |
| RF37 | completo | A | `ejecuciones.reservar` | La interfaz muestra el mensaje, sin vista propia | B5 |
| RF38 | completo | A | `adapters/llm_adapter.py`, límite de 14 s por proveedor | Cuelgue real sin probar (D6) | Z4 |
| RF39 | completo | A, M | SSE y pantalla de progreso | No muestra reintentos ni cambio de proveedor | Z4 |
| RF40 | ausente | N | Datos en `ejecuciones` | Panel | Z2, Z3 |

## Reglas de negocio

| ID | Estado | Prueba | Evidencia o brecha |
| --- | --- | --- | --- |
| RN01 | completo | A, M | Registro con invitación vigente y con cupo |
| RN02 | completo | A | Repositorio por propietario; `404` en rutas existentes. Las rutas nuevas deben probarlo |
| RN03 | completo | A | `adapters/parser.py` |
| RN04 | parcial | A | CV, oferta y respuestas enmascarados; límite de los patrones (RF10) |
| RN05 | completo | A | El original no cambia; versiones nuevas |
| RN06 | completo | A | Fragmento literal único y fuente |
| RN07 | completo | A | Niveles, 2 reintentos, bloqueo y pregunta |
| RN08 | completo | A, M | Exportación `409` sin decisiones |
| RN09 | bloqueado | A | Fórmula implementada, puntaje oculto en todas las rutas hasta aplicar D2 y D3 |
| RN10 | completo | A | 30 s y 180 s, reintento por tiempo; D9 |
| RN11 | completo | A | 10 por día, persistido, aislado, con renovación; D4 |
| RN12 | completo | A | Respaldo y error claro sin resultado parcial |
| RN13 | ausente | N | N3 |
| RN14 | parcial | A | DOCX sin tablas ni imágenes; faltan plantillas administradas |
| RN15 | ausente | N | C2 |
| RN16 | completo | A | `trace_id` por ejecución, también fallida; solo metadatos |
| RN17 | completo | A | Cascada al borrar la cuenta; biblioteca permanece. Previas sin prueba propia |
| RN18 | completo | A | Moderado 0 y 1; estricto 0 |
| RN19 | completo | A | Carta, preguntas y comentarios exigen respaldo y pasan el verificador |
| RN20 | ausente | N | C1 |

## Requisitos no funcionales

| ID | Estado | Prueba | Evidencia o brecha |
| --- | --- | --- | --- |
| RNF01 | parcial | A | Tope de 3 min probado con plazos reducidos; p95 < 60 s sin medir |
| RNF02 | parcial | A | Respaldo probado; cambio < 3 s sin medir y no se cumple ante cuelgue (D6) |
| RNF03 | completo | M | Aviso de espera |
| RNF04 | parcial | A | Hash, JWT con vencimiento, claves en entorno; PII limitada por patrones |
| RNF05 | completo | A | Sin accesos cruzados en rutas existentes |
| RNF06 | parcial | A | Borrado por API; sin interfaz; biblioteca ausente |
| RNF07 | parcial | N | El orquestador recibe funciones; falta prueba específica (Z5) |
| RNF08 | parcial | A | Traza persistida; falta consulta y medir los 2 min |
| RNF09 | parcial | A | 20 de 20 con Gemini y con Groq en 30 casos sintéticos, 1 repetición; falta repetir 3 veces y cubrir atribución entre secciones |
| RNF10 | parcial | A | Comparador determinista; análisis LLM no (D3) |
| RNF11 | parcial | M | Flujo en celular emulado; pantallas nuevas pendientes |
| RNF12 | bloqueado | N | Docker diferido por instrucción |
| RNF13 | parcial | A | LLM sustituible; cobertura sin medir |
| RNF14 | completo | A | Límite por usuario |
