# Matriz de cobertura

Fuente: documento de diseño `AgenteCV_documento_APA.docx` (36 RF base y 4
posibles, 20 RN, 14 RNF).

- **Estado:** completo, parcial, ausente, bloqueado u opcional.
- **Prueba:** `A` automática con dobles y SQLite; `M` solo registro manual previo
  (Edge, rama de Albano, no repetido); `N` sin probar.
- Actualizada el 04/12/2026: 257 pruebas y recorrido en Chromium con LLM simulado.
- Con proveedores reales solo se probaron RNF09 y, por API con Gemini, el
  recorrido adaptación, exportación, carta y entrevista. La interfaz se recorrió
  en Chromium con LLM simulado. PostgreSQL no se probó.
- La columna "Pendiente" remite a [REPARTO_FINAL.md](./REPARTO_FINAL.md).

## Requisitos funcionales

| ID | Estado | Prueba | Evidencia | Brecha | Pendiente |
| --- | --- | --- | --- | --- | --- |
| RF01 | completo | A, M | `api/auth.py`, `test_auth_t05.py` | — | — |
| RF02 | completo | A | `core/auth.py`, `api/invitations.py`, `pages/Administracion.jsx` | — | — |
| RF03 | completo | A | `pages/MisDatos.jsx`, `test_historial_mis_datos.py`; confirmación y cierre de sesión probados en Edge con API simulada | — | — |
| RF04 | opcional | N | — | No autorizado | — |
| RF05 | completo | A | Listado de CV y selección al adaptar; `test_opciones_y_aclaraciones.py` | — | — |
| RF06 | completo | A, M | `api/adaptations.py` | — | — |
| RF07 | parcial | A | `api/ofertas.py`, `services/url_segura.py`, `test_ofertas_ranking.py` | Sin render de JavaScript (D8); no probado contra sitios reales | — |
| RF08 | completo | A | `POST /ofertas/lote`, `pages/Ofertas.jsx` | — | — |
| RF09 | opcional | N | — | No autorizado | — |
| RF10 | parcial | A | `adapters/masker.py`, `test_masker_t09.py`, variantes en `test_limites_trazas.py` | Por patrones: no detecta nombres sin etiqueta, direcciones sin etiqueta ni otros identificadores | — |
| RF11 | completo | A, M | `services/analyzers.py` | Calidad con LLM real sin medir aquí | — |
| RF12 | completo | A, M | `services/analyzers.py` | Igual que RF11 | — |
| RF13 | parcial | A | `services/comparator.py`; D2 y D3 aplicadas y probadas | El puntaje sigue sin mostrarse | Decidir publicación |
| RF14 | completo | A, M | `services/rewriter.py` | — | — |
| RF15 | completo | A | `services/verifier.py`; preguntas por afirmaciones bloqueadas | El control por código solo cubre habilidades que el CV lista | — |
| RF16 | parcial | A | `services/versions.py` y panel antes/después en `pages/Aprobar.jsx` | Puntaje numérico oculto por RN09 | Decidir publicación |
| RF17 | completo | A, M | `PATCH .../cambios/{id}` | — | — |
| RF18 | completo | A | `services/explicacion.py`; evidencia y estados por requisito en `DetalleRequisitos.jsx`, verificados en Edge con API simulada | — | — |
| RF19 | completo | A | `POST .../respuestas`, `PreguntasAdaptacion.jsx`, `test_opciones_y_aclaraciones.py` y recorrido SSE simulado en Edge | — | — |
| RF20 | completo | A | `services/ranking.py`, `pages/Ofertas.jsx` | Orden preliminar sin cifras | — |
| RF21 | completo | A | Opciones en `OpcionesAdaptacion.jsx` y catálogo de carreras | — | — |
| RF22 | completo | A | Selector de rigor, verificador y validación de aprobación en la interfaz; `test_opciones_y_aclaraciones.py` | — | — |
| RF23 | completo | A, M | `export_service.py` | — | — |
| RF24 | completo | A | `api/historial.py`, `pages/Historial.jsx`; reapertura y uso con teclado probados en Edge con API simulada | — | — |
| RF25 | completo | A | `api/plantillas.py`, selector al exportar | Dos estilos: clásica y compacta | — |
| RF26 | completo | A | Comparación de versiones en `pages/Historial.jsx`, `test_historial_carta_entrevista.py`; vista a 320 y 390 px con API simulada | — | — |
| RF27 | completo | A | `api/biblioteca.py`, `pages/Biblioteca.jsx` | — | — |
| RF28 | parcial | A | `services/biblioteca.py`, previa con aprobación | Anonimización por reglas: puede ser incompleta | — |
| RF29 | completo | A | `api/carreras.py`, pantalla de administración | — | — |
| RF30 | completo | A | `services/guia_carrera.py`, `test_nunez_catalogo.py` | Calidad con LLM real sin medir | — |
| RF31 | completo | A | `api/entrevista.py`, `pages/Preparacion.jsx` | Calidad con LLM real vista en un solo caso | — |
| RF32 | completo | A | `api/carta.py`, `pages/Preparacion.jsx` | La edición manual no se verifica y se avisa; sin exportación | — |
| RF33 | parcial | A | `services/revision.py`, `pages/Revision.jsx` | Solo reglas básicas, sin diccionario (D7) | — |
| RF34 | opcional | N | — | No autorizado | — |
| RF35 | opcional | N | — | No autorizado | — |
| RF36 | completo | A | `GET /admin/registros`, `test_administracion.py` | — | — |
| RF37 | completo | A | `ejecuciones.reservar` | La interfaz muestra el mensaje, sin vista propia | B5 |
| RF38 | completo | A | Límite de 14 s por proveedor; evento `reintento` | Cuelgue real sin probar (D6) | — |
| RF39 | completo | A | SSE y pantalla de progreso muestran reintento y cambio de proveedor | — | — |
| RF40 | completo | A | `GET /admin/metricas`, `pages/Administracion.jsx` | Costo desconocido | — |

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
| RN09 | parcial | A | D2 y D3 aplicadas; puntaje oculto en todas las rutas hasta decidir publicarlo |
| RN10 | completo | A | 30 s y 180 s, reintento por tiempo; D9 |
| RN11 | completo | A | 10 por día, persistido, aislado, con renovación; D4 |
| RN12 | completo | A | Respaldo y error claro sin resultado parcial |
| RN13 | completo | A | Previa, consentimiento y aviso de que no se retira |
| RN14 | completo | A | DOCX sin tablas ni imágenes; plantillas administradas |
| RN15 | completo | A | Máximo 5 y estado por oferta |
| RN16 | completo | A | `trace_id` por ejecución, también fallida; solo metadatos |
| RN17 | completo | A | Cascada al borrar la cuenta; biblioteca permanece. Previas sin prueba propia |
| RN18 | completo | A | Moderado 0 y 1; estricto 0 |
| RN19 | completo | A | Carta, preguntas y comentarios exigen respaldo y pasan el verificador |
| RN20 | completo | A | Anti-SSRF probado con resolutor y transporte simulados |

## Requisitos no funcionales

| ID | Estado | Prueba | Evidencia o brecha |
| --- | --- | --- | --- |
| RNF01 | parcial | A | Tope de 3 min probado con plazos reducidos; p95 < 60 s sin medir |
| RNF02 | parcial | A | Respaldo probado; ante cuelgue tarda el plazo del proveedor, 14 s (D6), medido a escala 1:100 |
| RNF03 | completo | M | Aviso de espera |
| RNF04 | parcial | A | Hash, JWT con vencimiento, claves en entorno; PII limitada por patrones |
| RNF05 | completo | A | Sin accesos cruzados en rutas existentes |
| RNF06 | completo | A | Borrado desde Mis datos; los ejemplos de biblioteca permanecen |
| RNF07 | completo | A | Un subagente nuevo se coordina sin cambiar el orquestador (`test_administracion.py`) |
| RNF08 | parcial | A | Consulta por `trace_id` disponible; no se cronometraron los 2 min |
| RNF09 | parcial | A | 20 de 20 con Gemini y con Groq en 30 casos sintéticos, 1 repetición; falta repetir 3 veces y cubrir atribución entre secciones |
| RNF10 | completo | A | Comparador determinista y análisis reutilizado (D3) |
| RNF11 | completo | A | Pantallas recorridas a 320 y 390 px en Chromium emulado, sin equipo físico |
| RNF12 | bloqueado | N | Docker diferido por instrucción |
| RNF13 | completo | A | LLM sustituible; cobertura del backend 89 % con ramas |
| RNF14 | completo | A | Límite por usuario |
