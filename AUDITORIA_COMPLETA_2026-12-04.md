# Auditoría completa de AgenteCV

Fecha: 2026-12-04. Versión revisada: rama `Valencia`, commit `d02cd67`.

La auditoría fue de solo lectura sobre esa versión; las correcciones posteriores están al final. La interfaz tiene su propio informe en [anti-slop/audit-003-2026-12-04.md](anti-slop/audit-003-2026-12-04.md).

## Veredicto

El recorrido principal funciona en local con un modelo simulado, pero **el programa todavía no está listo para presentarse sin correcciones**: hay un fallo de fidelidad (1), tres fallos que afectan el cupo o la disponibilidad (2 a 4) y uno que impide arrancar una instalación nueva (5). No se encontraron accesos a recursos de otro usuario ni fallos de validación de destino en la protección contra SSRF.

## Cómo se verificó

- Tres frentes: seguridad y errores, calidad y mantenibilidad, e interfaz.
- Pruebas del backend: 261 pasan en una corrida; en otra, 260 y una intermitente (hallazgo 15).
- Frontend: lint, `npm test` (5 pruebas) y build correctos.
- Reproducciones en bases SQLite temporales y con proveedores simulados. No se llamó a Gemini ni a Groq.
- No se probó PostgreSQL, Docker, despliegue ni un teléfono físico.

En la columna "Comprobación": **repetida** significa reproducida dos veces por revisores distintos; **una vez**, reproducida por un solo revisor; **lectura**, deducida del código.

## Gravedad alta

| N.º | Hallazgo | Dónde | Comprobación | Arreglo propuesto | Esfuerzo |
|---|---|---|---|---|---|
| 1 | Un cambio bloqueado por la longitud pedida se puede "Rechazar" y después "Aprobar". El bloqueo se anula con dos clics. | `api/adaptations.py:594-604`, `src/pages/Aprobar.jsx:18-22, 283-291` | lectura (dos revisores) | Responder 409 a cualquier decisión sobre un cambio bloqueado y deshabilitar "Rechazar". | bajo |
| 2 | El cupo diario se evita cortando la conexión: 14 adaptaciones cortadas hicieron 28 llamadas al proveedor y contaron 0 de 10. Recargar la pantalla de progreso produce lo mismo sin mala intención. | `services/ejecuciones.py:61, 100`, `api/adaptations.py:382-383` | repetida | Contar la llamada al iniciarla, no al recibir respuesta. | bajo o medio |
| 3 | Un DOCX de 35 KB con celdas combinadas ocupa el servidor 21 s y detiene las demás peticiones. | `adapters/parser.py:66-67`, `api/adaptations.py:476, 504` | repetida (tiempo); una vez (bloqueo) | Recorrer solo las celdas reales, cortar al pasar el límite de texto, procesar fuera del bucle de eventos y limitar `/api/v1/cvs`. | medio |
| 4 | Con 15 adaptaciones simultáneas se agotan las conexiones a la base y los demás usuarios reciben error 500 a los 30 s. | `core/auth.py:39`, `db/dependencies.py:21`, `db/session.py:15` | una vez, en SQLite | Cerrar la sesión de autenticación antes de abrir el flujo en vivo. | medio |
| 5 | Una instalación nueva no permite registrar a nadie: registrarse exige invitación, solo un administrador la crea y el script de administrador exige una cuenta existente. La imagen Docker además no incluye ese script ni `rotar_clave.py`. | `backend/bootstrap_admin.py:15, 24`, `backend/Dockerfile:11-13` | repetida (local); lectura (Docker) | Comando que cree la primera invitación o administrador solo si no existe ninguno, e incluirlo en la imagen. | bajo |

## Gravedad media

| N.º | Hallazgo | Dónde | Comprobación | Arreglo propuesto | Esfuerzo |
|---|---|---|---|---|---|
| 6 | Inicio de sesión y registro sin límite de intentos; el registro revela qué correos existen. | `api/auth.py:41-59, 133` | repetida | Limitar por IP y correo; validar la invitación antes de mirar el correo. | bajo |
| 7 | En SQLite, una invitación de un solo uso creó 8 cuentas con registros simultáneos. | `api/auth.py:67, 95, 110` | repetida | Consumir el uso con una sola actualización condicionada. | bajo |
| 8 | El nombre sin etiqueta, direcciones a mitad de línea, varios formatos de teléfono y documento, la fecha de nacimiento y dominios personales llegan sin enmascarar al proveedor de IA. | `adapters/masker.py:13-53` | repetida | Enmascarar nombre y correo de la cuenta, ampliar patrones y decir en pantalla qué no se detecta. | medio |
| 9 | Un requisito con `github.com/usuario` rompe el re-enmascarado de la oferta: la carta y la entrevista dejan de generarse. | `services/fuentes.py:52-61` | repetida | Enmascarar cada campo, no el JSON completo. | bajo o medio |
| 10 | Un enlace de oferta que responde a goteo supera el tope de 10 s (20 s con tope de prueba de 3 s) y retiene un hilo y una conexión. | `services/url_segura.py:99-109, 207-211` | una vez | Guardar el socket antes de leer la respuesta y cerrarlo desde el vigía. | bajo |
| 11 | Un intento abandonado por tiempo sigue llamando a Gemini (5 llamadas fuera de la traza). La corrección anterior solo cubrió el paso a Groq. | `adapters/llm_adapter.py:140`, `services/verifier.py:124` | repetida | Comprobar el abandono al inicio de cada llamada y cortar el ciclo. | bajo |

## Gravedad baja

| N.º | Hallazgo | Dónde | Comprobación | Arreglo propuesto |
|---|---|---|---|---|
| 12 | Ejecuciones que quedan "en curso" para siempre: en la ruta antigua `/api/adaptar` al cortar la conexión, y con un CV antiguo sin mapa (esta además gasta cupo). | `api/routes.py:240-260`, `api/adaptations.py:315, 483` | repetida | Cerrar ante la cancelación y validar el mapa antes de reservar. |
| 13 | El límite por minuto es por IP: detrás de un proxy lo compartirían todos. | `api/routes.py:76-83` | lectura | Limitar por usuario y configurar el proxy de confianza. |
| 14 | Un código de invitación con `/` se crea pero no se puede revocar. | `schemas/invitations.py:9`, `api/invitations.py:78` | repetida | Restringir los caracteres del código. |
| 15 | La prueba `test_el_sse_informa_reintento_y_cambio_de_proveedor` es intermitente: falló en una corrida completa y pasó 5 veces sola. Causa probable: margen de 50 ms. Puede poner en rojo la integración continua. | `backend/tests/test_administracion.py:212-238` | una vez | Ampliar los márgenes o sincronizar con eventos. |

Riesgo no reproducido: en PostgreSQL, dos decisiones simultáneas sobre los dos últimos cambios podrían dejar la adaptación como pendiente. Conviene bloquear la fila.

## Mantenibilidad

La revisión de calidad no aprueba el código con su criterio estricto, porque hay caminos duplicados que ya se comportan distinto. Ningún archivo supera las 1000 líneas (el mayor tiene 674). Estos puntos salen de la lectura del código y pueden esperar, salvo lo indicado.

| N.º | Hallazgo | Cuándo |
|---|---|---|
| 16 | `/api/adaptar` es un segundo flujo completo que la interfaz no usa, con su propia cuota y su propio canal en vivo. | Corregir la cancelación ya (12); borrar después. |
| 17 | `run_sync`, `rewrite`, `verify_all` y otras funciones solo las usan pruebas. | Después |
| 18 | El ciclo "reservar, ejecutar, cerrar" está escrito tres veces. | Después |
| 19 | `api/adaptations.py` mezcla rutas, persistencia, canal en vivo, cifrado y presentación; otras rutas importan sus funciones privadas. | Después |
| 20 | Hay dos formas de abrir sesión de base de datos (relacionado con 4). | Revisar al corregir 4 |
| 21 | `LLMAdapter.generar` repite el mismo bloque para cada proveedor. | Después |
| 22 | El frontend tiene varias variantes del mismo cliente de la API, compatibilidades que ya no se usan y varias formas de cargar datos. | Después |
| 23 | Las pruebas importan preparativos entre sí y llevan nombres de autor o tarea. | Después |
| 24 | Restos de entregas parciales en `backend/`, afirmaciones que se contradicen en `README.md`, modelo Gemini por defecto distinto entre el adaptador y `compose.yaml`, y estados de exportación que nada asigna. | Texto y modelo antes de presentar |

## Orden sugerido

1. Antes de presentar: 1, 2, 3, 4, 5, 9, 11 y 15, más los puntos altos del informe de interfaz.
2. Antes de abrir el sistema a otras personas: 6, 7, 8, 10, 13.
3. Después: el resto.

## Estado de las correcciones (04/12/2026)

| N.º | Estado | Nota |
|---|---|---|
| 1 a 4 | Corregidos | 4 se comprobó en SQLite: el flujo en vivo no retiene conexiones. |
| 5 | Corregido | `bootstrap_admin.py --invitacion`; la imagen Docker incluye los dos scripts. No se probó con Docker. |
| 6, 7 | Corregidos | |
| 8 | Mitigado | Se ocultan nombre y correo de la cuenta y más formatos. Otro nombre o una dirección sin etiqueta pueden pasar, y así se dice en pantalla. Los CV ya cargados no cambian. |
| 9 a 12 | Corregidos | |
| 13 | Corregido en la aplicación | Falta configurar `FORWARDED_ALLOW_IPS` al desplegar. |
| 14, 15 | Corregidos | |
| Riesgo de decisiones simultáneas | Mitigado | Se bloquea la fila; no se probó en PostgreSQL. |
| 21 | Corregido | Un solo ciclo para ambos proveedores. |
| 24 | Corregido en parte | Modelo por defecto, estados de exportación y README. Los archivos de `backend/` no se movieron. |
| 16 a 20, 22, 23 | Pendientes | Reorganizaciones sin cambio de comportamiento. Se dejan para después de la entrega por el riesgo de romper algo. |

Verificado después: 289 pruebas del backend (28 nuevas en `tests/test_auditoria.py`), lint, 5 pruebas del frontend, build y recorrido en navegador con modelo simulado. No se llamó a Gemini ni a Groq.
