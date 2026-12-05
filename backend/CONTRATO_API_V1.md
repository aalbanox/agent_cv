# Contrato de integración AgenteCV v1

Estado: contrato acordado e implementado localmente. La rama de Albano registra
un recorrido en Edge contra FastAPI, SQLite y un proveedor real; no se repitió
durante esta actualización. PostgreSQL y el despliegue siguen sin validación.
Alcance: autenticación, adaptación persistida, decisiones y exportación.

## Reglas comunes

- La API escucha detrás del backend FastAPI. El frontend nunca recibe claves de LLM ni credenciales de base de datos.
- Las rutas de recursos requieren `Authorization: Bearer <token>`. El servidor obtiene el `usuario_id` del token; el cliente nunca envía ni elige el propietario de un recurso.
- La API responde `404` tanto para recursos inexistentes como para recursos de otro usuario.
- Los datos del CV solo se envían a los subagentes después de enmascararlos.
- El archivo original y el mapa reversible se conservan asociados al propietario para permitir decisiones y exportación posterior. Deben cifrarse en reposo, no incluirse en logs y eliminarse al borrar la cuenta o el CV. Todo acceso remoto a la API debe usar TLS. La clave de cifrado se configura como secreto del backend, nunca en el frontend ni en Git.
- Ninguna ruta publica puntajes. La comparación T11 es interna y preliminar:
  60 % requisitos obligatorios, 25 % deseables, 7.5 % nivel/experiencia y 7.5 %
  formación, con redistribución de las categorías que la oferta no solicita y
  rúbrica 100/50/0 para niveles explícitos. No es definitiva hasta validar RN09.
- En `comparacion_inicial` de `/api/adaptar`, cada requisito incluye `dimension`
  y `cumple` (`true`, `false` o `null`), sin campos de puntaje. `null` significa
  que falta evidencia explícita o precisión en la oferta, no que el requisito se
  incumplió. `preguntas_aclaratorias` enumera lo que falta resolver.
- No se extrae una oferta desde una URL en esta versión. El cliente envía `oferta_texto`.

## Autenticación

### `POST /api/v1/auth/registro`

`Content-Type: application/json`

```json
{
  "nombre": "Nombre de la persona",
  "correo": "persona@example.test",
  "contrasena": "secreto",
  "codigo_invitacion": "CODIGO-VALIDO"
}
```

El código de invitación es obligatorio, debe estar vigente y tener usos
disponibles. El rol inicial lo asigna el servidor; el cliente no puede registrarse
como administrador. Una invitación inválida responde `400` sin revelar si el
correo existe; con invitación válida, un correo repetido responde `409`. El uso se
consume de forma atómica. Límite: 30 solicitudes por minuto y dirección (`429`).

Respuesta `201`:

```json
{
  "token": "<access-token>",
  "token_type": "bearer",
  "usuario": {
    "id": "<uuid>",
    "nombre": "Nombre de la persona",
    "email": "persona@example.test",
    "rol": "postulante"
  }
}
```

### `POST /api/v1/auth/login`

`Content-Type: application/json`

```json
{
  "correo": "persona@example.test",
  "contrasena": "secreto"
}
```

Respuesta `200`: mismo esquema que registro. Errores de credenciales son
genéricos y no revelan si una cuenta existe. Límites (`429`): 10 intentos cada 5
minutos por correo y dirección, y 60 por minuto y dirección.

### `GET /api/v1/auth/me`

Requiere Bearer token. Devuelve los datos públicos de la persona autenticada.

### `DELETE /api/v1/auth/cuenta`

Requiere Bearer token. Elimina la cuenta autenticada y sus CV originales, mapas reversibles, adaptaciones, decisiones y versiones. No acepta un identificador de usuario en el cuerpo.

### `DELETE /api/v1/cvs/{cv_id}`

Requiere Bearer token y propiedad del CV. Elimina el CV y sus adaptaciones, decisiones y versiones relacionadas. Responde `404` para un CV inexistente o ajeno al usuario.

## Crear adaptación y recibir progreso

### `POST /api/v1/adaptaciones`

Requiere Bearer token. `Content-Type: multipart/form-data`. La respuesta es `text/event-stream`.

| Campo | Tipo | Requerido | Regla |
| --- | --- | --- | --- |
| `cv_archivo` | archivo | Uno de los dos | PDF o DOCX, máximo 5 MiB |
| `cv_id` | texto | Uno de los dos | CV propio ya guardado |
| `oferta_texto` | texto | Uno de los dos | No vacío, máximo 100 000 caracteres |
| `oferta_id` | texto | Uno de los dos | Oferta propia ya guardada |
| `rigor` | texto | No | `moderado` por defecto o `estricto` |
| `idioma` | texto | No | `es` por defecto o `en` |

Las demás opciones se describen en [Límites, errores y trazas](#límites-errores-y-trazas).

El backend valida y parsea el documento con `DocumentParser`, enmascara el texto con `MaskerPort` y solo después inicia llamadas a los LLM. No se acepta un `usuario_id` en el formulario.

Al completar el pipeline, el backend guarda la oferta, el CV, la adaptación y sus cambios bajo el usuario autenticado. Si el procesamiento falla, no se marca la adaptación como lista ni se permite exportarla.

### Eventos SSE

Se conserva el formato actual de una línea `data:` con JSON por evento:

```text
data: {"status":"analizando","message":"Analizando oferta y CV..."}

```

Estados de progreso: `iniciando`, `analizando`, `reescribiendo`, `verificando`.

Dos eventos informan sin avanzar de etapa (RF38, RF39), con `message` y `trace_id`:

- `reintento`: un subagente agotó su plazo y se intenta de nuevo; añade `agente` e `intento`.
- `cambio_proveedor`: el proveedor principal falló o respondió mal y se usa el de respaldo; añade `agente` y `proveedor`.

Si ya hay un análisis guardado para el mismo CV y texto de oferta, se reutiliza y no se vuelve a llamar a los analizadores.

Evento final:

```json
{
  "status": "completado",
  "adaptacion_id": "<uuid>",
  "resultado": {
    "puesto_detectado": "Desarrollador backend",
    "empresa_detectada": "",
    "cambios": [
      {
        "id": "<uuid>",
        "seccion": "experiencia",
        "texto_original": "Texto literal del CV",
        "texto_propuesto": "Texto propuesto",
        "fuente": "Sección Experiencia",
        "motivo": "Motivo verificable",
        "nivel_fidelidad": 1,
        "reintentos": 0,
        "estado": "propuesto",
        "razon_verificacion": "Reformulación respaldada por el CV"
      }
    ],
    "advertencias": [],
    "total_propuestos": 1,
    "total_bloqueados": 0,
    "total_reintentos": 0
  }
}
```

`id` de adaptación y de cambio son identificadores persistidos y estables. El objeto `resultado` puede incluir `oferta` y `cv` estructurados según los esquemas Pydantic existentes. Los datos personales se restauran únicamente en los campos de salida que la interfaz necesita; nunca se envían de vuelta a un LLM.

Errores anteriores al inicio del stream usan HTTP: `401` sin token, `403` sin permisos, `404` para recursos ajenos, `413` por tamaño, `415` por formato no admitido, `422` por entrada inválida y `429` por límite de uso. Si ocurre un error después de iniciar SSE, se emite:

```json
{
  "status": "error",
  "code": "documento_invalido",
  "message": "No se pudo procesar el documento."
}
```

El evento no incluye CV, mapa reversible, credenciales, prompts ni detalles internos de proveedores.

## Consultar una adaptación

### `GET /api/v1/adaptaciones/{adaptacion_id}`

Requiere Bearer token y verifica propiedad. Devuelve el estado persistido, la oferta, el análisis del CV y los cambios. Responde `404` si la adaptación no existe o pertenece a otro usuario.

## Aprobar o rechazar un cambio

### `PATCH /api/v1/adaptaciones/{adaptacion_id}/cambios/{cambio_id}`

Requiere Bearer token y propiedad de la adaptación.

```json
{
  "estado": "aprobado"
}
```

`estado` admite `aprobado` o `rechazado`. Un cambio bloqueado responde `409` a cualquier decisión, y no se pueden aprobar niveles no permitidos por el rigor de la adaptación. La decisión se persiste y se devuelve el cambio actualizado. La exportación requiere una decisión final para cada cambio.

## Exportar una adaptación aprobada

### `POST /api/v1/adaptaciones/{adaptacion_id}/exportar`

Requiere Bearer token y propiedad de la adaptación.

```json
{
  "formato": "pdf",
  "plantilla": "clasica",
  "idioma": "es",
  "longitud": "original"
}
```

`formato` admite `pdf` o `docx`. Solo se aplican cambios aprobados que cumplen el rigor configurado. El backend restaura los marcadores usando el mapa protegido asociado al CV y devuelve el archivo como respuesta binaria con `Content-Disposition`. La versión que se guarda para historial permanece enmascarada.

## Códigos de error comunes

| HTTP | Uso |
| --- | --- |
| `400` | Documento ilegible o no se pudo extraer texto |
| `401` | Falta token o credenciales inválidas |
| `403` | Rol o permiso insuficiente |
| `404` | Recurso inexistente o ajeno al usuario |
| `413` | Archivo supera el límite |
| `415` | Formato no admitido |
| `422` | Campos o valores inválidos |
| `429` | Límite de solicitudes |
| `500` | Error interno fuera de un stream |

Después de comenzar SSE, el servidor conserva el HTTP `200` del stream y reporta errores mediante el evento `status: "error"`.

## Persistencia y privacidad

- Las filas de CV, oferta, adaptación, cambios, preguntas, versiones y registros quedan vinculadas al usuario autenticado según los modelos/repositorio.
- Se conserva el original y el mapa reversible cifrados en reposo, con acceso solo desde el backend y aislamiento por propietario.
- Nunca se registran archivo, texto de CV, mapa, prompts, respuestas libres del LLM, contraseñas ni tokens.
- El borrado de cuenta elimina CV, mapa, adaptaciones, decisiones y versiones del propietario conforme a las relaciones de base de datos.
- Los registros de ejecución contienen solo métricas estructuradas permitidas, sin texto del CV.

## Estado de persistencia

- T08 y las migraciones `0002` y `0003` guardan el original y el mapa reversible
  cifrados, y añaden el nombre requerido para el perfil de usuario.
- La migración `0005` persiste el resultado estructurado, los motivos y razones
  de verificación, además de conservar como `null` los requisitos indeterminados
  de T11. La API v1 oculta los puntajes preliminares mientras RN09 siga pendiente.
- La ruta de adaptación, las decisiones y la exportación están implementadas y
  cubiertas con pruebas de API sobre SQLite y un pipeline simulado. El consumo
  frontend contra FastAPI y SQLite está reportado en la rama de Albano. Esta
  actualización corrió verificaciones automatizadas con dobles, sin llamadas
  LLM. PostgreSQL y el despliegue siguen pendientes.
- La clave se configura fuera de Git y nunca se devuelve a clientes. Se cambia
  con `backend/rotar_clave.py` (pasos en el README); la frecuencia de rotación
  sigue sin decidirse.

## Límites, errores y trazas

- `POST /api/v1/adaptaciones` admite `cv_archivo` o `cv_id`, y `oferta_texto` u
  `oferta_id`. Opciones: `rigor` (`moderado`, `estricto`), `idioma` (`es`, `en`),
  `longitud` (`corta`, `original`, `detallada`), `tono` (`neutro`, `formal`,
  `directo`), `enfasis` (`equilibrado`, `experiencia`, `habilidades`,
  `proyectos`, `formacion`), `nivel_puesto` (`sin_especificar`, `practicante`,
  `junior`, `semi_senior`, `senior`) y `carrera_id`. El rigor y la longitud se
  hacen cumplir; el resto orienta al reescritor.
- `POST /api/v1/adaptaciones/{id}/respuestas` recibe
  `{"respuestas":[{"pregunta_id","texto"}]}`, rechaza datos personales con `422` y
  devuelve el SSE de una adaptación nueva.
- La consulta de una adaptación añade `trace_id`, `opciones`, `preguntas`,
  `explicacion.inicial`, `explicacion.final` (nula hasta decidir todo) y
  `puntaje.visible: false`.
- Exportar admite `plantilla_id`; `idioma` y `longitud` son opcionales y, si se
  envían, deben coincidir con los de la adaptación (`409`).
- Máximo 10 adaptaciones, 10 cartas y 10 ejecuciones de entrevista por usuario
  y día, cada tipo con su cupo (hora de Lima, configurable con
  `LIMITE_DIARIO_UTC_OFFSET`). Al excederlo: `429` con
  `{"detail":"...","error":{"codigo":"LIMITE_DIARIO","renueva":"..."}}`.
  `/api/adaptar` consume el mismo cupo.

- `GET /api/v1/uso-diario` requiere Bearer token y devuelve
  `{"usadas":3,"limite":10,"ahora":"2026-12-04T13:00:00Z","renueva":"2026-12-05T05:00:00Z"}`.
  Cuenta las adaptaciones del usuario autenticado con la misma regla del
  límite diario. La barra del postulante usa `ahora` y `renueva` para calcular
  la cuenta regresiva y vuelve a consultar cuando se renueva el cupo.
- Por IP y minuto: 10 solicitudes que crean adaptaciones; 120 de consulta,
  decisión y exportación.
- Cada invocación de un subagente tiene 30 s (un reintento si se agota) y la
  adaptación completa 3 min. Cada proveedor LLM tiene 14 s
  (`LLM_TIMEOUT_PROVEEDOR_SEGUNDOS`).
- Los eventos SSE incluyen `trace_id`. Códigos de error: `tiempo_agotado`,
  `proveedores_no_disponibles`, `proveedor_no_configurado`, `respuesta_invalida`,
  `adaptacion_fallida`. Nunca se guarda un resultado parcial.
- Una oferta con texto idéntico del mismo usuario se reutiliza. Cuando todos los
  cambios tienen decisión se guarda una versión nueva si el contenido o la
  plantilla difieren de las anteriores; el CV original no cambia.
- La migración `0006` es necesaria para estas funciones.

## Opciones y aclaraciones en el frontend

**Adaptar CV** permite adjuntar un archivo o reutilizar un `cv_id`, y pegar el
texto de la oferta o reutilizar un `oferta_id`. La UI consulta `GET /api/v1/cvs`
y usa `GET /api/v1/ofertas` cuando está disponible. Si esa ruta devuelve `404`,
muestra las ofertas que ya aparecen en el historial de adaptaciones.
El selector de carrera usa `GET /api/v1/carreras` y se muestra cuando hay
entradas en el catálogo. Rigor y longitud imponen reglas de la adaptación.
Idioma, tono, énfasis, nivel y carrera orientan la reescritura.

**Revisión** muestra `explicacion.inicial` y actualiza `explicacion.final`
al decidir todos los cambios. Preserva la diferencia entre ausencia de evidencia
e incumplimiento y mantiene oculto el puntaje. Las aclaraciones se envían a
`POST /api/v1/adaptaciones/{id}/respuestas` y el frontend sigue por SSE la
nueva adaptación. La descarga omite `idioma` y `longitud` para conservar los
valores de la adaptación.

Un `401` de una solicitud autenticada cierra la sesión y redirige a login.
Los `422` se presentan con los campos afectados cuando están disponibles y los
`429` muestran el mensaje de límite o cupo devuelto por la API.

## Historial y comparación

Requieren Bearer token. Todo recurso ajeno responde `404`. Ninguna publica puntaje.

- `GET /api/v1/adaptaciones?oferta_id=` (parámetro opcional):
  `{"adaptaciones":[{"adaptacion_id","fecha","estado","oferta":{"id","puesto","empresa"},"cv":{"id","nombre_archivo"},"total_versiones"}],"puntaje"}`,
  de la más reciente a la más antigua.
  Con `incluir_versiones=true`, cada adaptación incluye `versiones` con
  `id`, `numero`, `fecha`, `idioma` y `longitud`, en orden descendente por
  número. El listado no incluye el texto del CV.
- `GET /api/v1/adaptaciones/{id}/versiones`:
  `{"versiones":[{"id","adaptacion_id","numero","fecha","plantilla","plantilla_id","idioma","longitud","resumen_requisitos"}],"puntaje"}`.
- `GET /api/v1/adaptaciones/comparar?a=&b=` (ids de versión): `{"a","b","misma_oferta","diferencias":[{"tipo","antes","despues"}],"requisitos":[{"tipo","dimension","termino","estado_a","estado_b"}],"puntaje"}`.
  `a` y `b` incluyen `contenido` restaurado; `tipo` de una diferencia es
  `cambiado`, `quitado` o `agregado`. `requisitos` va vacío si las ofertas difieren.

El frontend muestra estas rutas en **Historial**, permite reabrir la revisión y
comparar dos versiones guardadas, incluso de adaptaciones distintas. Los estados
por requisito aparecen cuando las versiones pertenecen a la misma oferta.

- `GET /api/v1/adaptaciones/{id}/versiones/{version_id}` devuelve el contenido
  restaurado de la versión junto a sus metadatos.
- `GET /api/v1/adaptaciones/{id}/versiones/{version_id}/archivo?formato=pdf`
  descarga el contenido de esa versión guardada. Admite `pdf` y `docx`.
  La consulta y la descarga requieren propiedad, tienen `Cache-Control: private,
  no-store` y no crean versiones nuevas ni consumen cupo.

## Mis datos en el frontend

**Mis datos** usa `GET /api/v1/auth/me` y `GET /api/v1/cvs`. Muestra el perfil y
los metadatos del CV (nombre, fecha y secciones detectadas). Tras confirmación
envía `DELETE /api/v1/cvs/{cv_id}` o `DELETE /api/v1/auth/cuenta`. Al eliminar
la cuenta, el frontend cierra la sesión y regresa al inicio de sesión. Los
ejemplos anonimizados que se hayan aportado a la biblioteca permanecen.

## Carta de presentación

- `POST /api/v1/adaptaciones/{id}/carta`: exige todos los cambios decididos
  (`409`). Cada párrafo generado debe citar texto literal del CV y pasar el
  verificador según el rigor; lo demás se descarta. Responde
  `{"adaptacion_id","estado":"borrador","texto","idioma","editada","desactualizada","preguntas","parrafos_descartados","trace_id"}`.
  Si no queda ningún párrafo: `422` `SIN_CONTENIDO_RESPALDADO` con
  `error.preguntas`, y se conserva la carta anterior.
- `GET /api/v1/adaptaciones/{id}/carta`: la misma forma sin `trace_id`; `404`
  `SIN_CARTA` si no existe. `desactualizada` indica que la propuesta cambió.
- `PUT /api/v1/adaptaciones/{id}/carta` con `{"texto"}` (1 a 8000 caracteres):
  guarda la edición y marca `editada: true`. El texto editado no se verifica.

La carta se guarda cifrada con `CV_MASK_KEY`. No hay exportación de la carta.

## Simulador de entrevista

- `POST /api/v1/adaptaciones/{id}/entrevista` sin cuerpo crea hasta 5 preguntas,
  cada una ligada a una brecha o a una cita literal del CV y verificada. No exige
  decidir los cambios. Responde
  `{"entrevista_id","adaptacion_id","preguntas":[{"id","texto","brecha","cita"}],"respuestas":[],"retroalimentacion":[],"comentarios_descartados","preguntas_descartadas","trace_id"}`.
  Sin preguntas respaldadas: `422` `SIN_CONTENIDO_RESPALDADO`.
- Con `{"entrevista_id"?,"respuestas":[{"pregunta_id","texto"}]}` (máximo 5,
  2000 caracteres cada una) devuelve
  `retroalimentacion:[{"pregunta_id","fortaleza","mejora"}]`. Las respuestas
  enviadas reemplazan a las guardadas. Datos personales nuevos o una pregunta
  repetida: `422`; pregunta o entrevista desconocida: `404`.
- `GET /api/v1/adaptaciones/{id}/entrevista`: la última; `404` `SIN_ENTREVISTA`.

## Errores de carta y entrevista

Forma: `{"detail","error":{"codigo","mensaje","trace_id"}}`.

| HTTP | `codigo` |
| --- | --- |
| `429` | `LIMITE_DIARIO` (incluye `renueva`) |
| `502` | `proveedores_no_disponibles`, `respuesta_invalida` |
| `503` | `proveedor_no_configurado`, `SERVICIO_NO_DISPONIBLE` |
| `504` | `tiempo_agotado` |
| `500` | `generacion_fallida` |

`PUT` está permitido en CORS.

## Compatibilidad y alcance pendiente

- `POST /api/adaptar` permanece temporalmente como contrato JSON sin persistencia para pruebas o compatibilidad. La interfaz nueva consume `/api/v1/adaptaciones`.
- T05 implementa registro/login JWT, validación de roles, invitaciones obligatorias y autenticación de las rutas activas. Los administradores pueden crear, consultar y revocar invitaciones; la cuenta autenticada puede eliminarse con `DELETE /api/v1/auth/cuenta`.
- Para instalaciones locales en SQLite, `backend/bootstrap_admin.py` permite
  promover interactivamente la primera cuenta registrada. El comando no opera
  sobre PostgreSQL y no reemplaza la autenticación administrativa de la API.
- T11 está integrado de forma preliminar en `/api/adaptar`, con ponderación y
  tratamiento de evidencia ausente definidos y probados; falta validar la
  interpretación completa de RN09 antes de publicar un puntaje definitivo. La
  API persistida v1 no expone los puntajes preliminares.
- Falta repetir el recorrido integrado para el cierre del equipo y validar las
  migraciones y decisiones/exportación en PostgreSQL y en el entorno desplegado.
- Los responsables revisan este contrato antes de modificar sus módulos: Diego Alejandro Cruz Arce (auth/API/decisiones), Rodrigo Adrián Nuñez Inga (parser/exportación/persistencia), Gonzalo Mario Centeno Alanocca (SSE/orquestación) y Albano Arévalo Gatty (consumo frontend). Victor Manuel Valencia Gomez mantiene el contrato y coordina las pruebas de integración.

### Catálogo y plantillas (N1, N2, N4)

Todas estas rutas requieren JWT. Las rutas `/admin/` exigen rol `administrador`.
Los listados devuelven arrays JSON ordenados por nombre; sin resultados, `[]`.

| Método y ruta | Entrada | Salida |
| --- | --- | --- |
| GET `/api/v1/carreras` | — | Carreras activas, `200` |
| GET `/admin/carreras` | — | Todas, incluidas inactivas, `200` |
| POST `/admin/carreras` | CarreraEntrada | CarreraSalida, `201` |
| PUT `/admin/carreras/{id}` | CarreraEntrada | CarreraSalida, `200` |
| DELETE `/admin/carreras/{id}` | — | Baja lógica, `204` |
| GET `/api/v1/plantillas?carrera=` | Nombre de carrera opcional | Plantillas ATS, `200` |
| GET `/admin/plantillas` | — | Todas las plantillas, `200` |
| POST `/admin/plantillas` | PlantillaEntrada | PlantillaSalida, `201` |
| PUT `/admin/plantillas/{id}` | PlantillaEntrada | PlantillaSalida, `200` |
| DELETE `/admin/plantillas/{id}` | — | Eliminación, `204`; versiones conservan su contenido y estilo |

`CarreraEntrada`: `{"nombre":"Informática","palabras_clave":["Python"],"competencias":["Pruebas"],"activa":true}`. Listas de hasta 50 términos, sin términos vacíos, duplicados ni saltos de línea; cada término hasta 120 caracteres. Nombre único, hasta 255 caracteres. La salida añade `id`. Al renombrar se actualizan las referencias por nombre del catálogo (plantillas y biblioteca). Baja lógica conserva los datos relacionados.

`PlantillaEntrada`: `{"nombre":"ATS informática","carrera":"Informática","nivel":"practicante","clave_exportador":"clasica","orden_secciones":["educacion","experiencia","habilidades"]}`. La carrera debe estar activa. Estilo `clasica` o `compacta`; nivel `sin_especificar`, `practicante`, `junior`, `semi_senior`, `senior`. El orden admite los identificadores del parser: `perfil`, `experiencia`, `educacion`, `habilidades`, `proyectos`, `idiomas`, `certificaciones`, `logros`, `contacto`, sin repetición. La salida añade `id` y `compatible_ats` (verdadero). Para exportar se usa el `plantilla_id` ya admitido por la ruta de exportación.

Errores: `401` sin autenticación, `403` sin rol, `404` ID inexistente, `409` carrera duplicada, `422` datos inválidos y `429` por límite de lecturas. No se devuelven puntajes. N4 reutiliza la guía existente: palabras clave y competencias del catálogo, y nombres de secciones frecuentes de ejemplos aprobados de esa carrera; ningún fragmento de los ejemplos se envía al modelo.

### N3 — Biblioteca de ejemplos

Rutas con JWT, sin llamadas a modelos ni uso del mapa reversible.

- `POST /api/v1/biblioteca/previa`: `{cv_id, carrera, terminos: []}` (carrera activa por nombre; términos opcionales, máximo 50 de 200 caracteres). `200`: `{previa_id, texto_anonimizado, vence, aviso}`. Extrae el original cifrado del CV propio, retira cabecera y contacto y aplica reglas conservadoras de eliminación de líneas. Solo guarda texto anonimizado provisional, con caducidad de 15 minutos. No garantiza anonimato total; exige revisión humana. `404` si el recurso es ajeno o inexistente; `409` si el original protegido no se puede leer; `422` si no hay secciones con contenido apto o términos inválidos.
- `POST /api/v1/biblioteca/ejemplos`: `{previa_id, acepto: true}`. `201`: `{ejemplo_id, carrera}`. Consume la previa propia, vigente y de un solo uso en la misma transacción de publicación. `404` si es ajena, vencida o consumida; `422` sin consentimiento explícito; `409` si la carrera está inactiva. El ejemplo no tiene relación con la cuenta ni ruta de retirada. Nunca se almacena el mapa reversible en la biblioteca.

### N5 — Revisión del CV

- `GET /api/v1/adaptaciones/{id}/revision`: JWT, `404` para adaptaciones ajenas. `200`: `{origen: "original" | "decidido", errores: [{codigo,mensaje,linea}], recomendaciones: [{codigo,mensaje,linea}], limitaciones}`. `linea` puede ser `null`. Revisa el texto enmascarado original mientras haya decisiones pendientes y el texto con cambios aprobados cuando la adaptación esté lista. `409` si los cambios aprobados son inconsistentes. Solo lectura, sin LLM ni diccionario: detecta espacios y puntuación básica, y recomienda secciones y estructura; no garantiza corrección ortográfica integral ni formato ATS.

## Ofertas guardadas y ranking

Rutas bajo `/api/v1` con JWT. Los recursos ajenos responden `404`.

| Método y ruta | Entrada | Salida |
| --- | --- | --- |
| POST `/ofertas` | `{"tipo":"texto"\|"enlace","contenido"}` | Oferta, `201`. Un enlace que no se puede leer responde `422` `ENLACE_NO_LEGIBLE` y pide pegar el texto |
| POST `/ofertas/lote` | `{"ofertas":[...]}` | `{estado: "completo"\|"parcial"\|"fallido", guardadas, total, resultados:[{indice, estado:"guardada"\|"fallida", oferta\|error}]}`. Más de 5 responde `422` `LOTE_EXCEDIDO` sin guardar ninguna |
| GET `/ofertas`, GET `/ofertas/{id}` | | Ofertas propias |
| DELETE `/ofertas/{id}` | | `204`; borra también sus adaptaciones |
| POST `/ranking` | `{"cv_id","oferta_ids"}` (2 a 20) | `{preliminar: true, orden_incierto, ofertas:[{posicion, oferta_id, puesto, empresa, requisitos:[{termino, tipo, estado, evidencia}], incierta}], sin_analizar:[...]}`. `409` `CV_SIN_ANALISIS` si el CV no tiene análisis guardado |

El ranking no llama a ningún modelo, no devuelve puntajes y usa los análisis
guardados. `estado` de un requisito: `con_evidencia`, `sin_evidencia` o `por_debajo`.

La lectura de enlaces admite solo `http` y `https` en los puertos 80 y 443, sin
credenciales; exige que todas las direcciones resueltas sean públicas, conecta a la
dirección validada, revalida hasta 3 redirecciones, limita a 10 s y 1 MB y acepta
solo `text/html` o `text/plain`. No ejecuta JavaScript. Se probó con resolutor y
transporte simulados, sin acceder a sitios reales.

Un requisito sin mención en el CV queda indeterminado y no puntúa como cero; sigue
apareciendo entre las brechas. El puntaje continúa oculto.

## Requisitos mencionados en parte

Cuando la frase completa de un requisito no aparece en el CV, el comparador busca
sus palabras clave (`palabras_clave_ats` contenidas en el requisito). Cada
requisito incluye `terminos_hallados` y `terminos_sin_mencion`, y la explicación
añade el estado `con_menciones`. Esas menciones no dan el requisito por cumplido:
`cumple` y el puntaje siguen nulos. Lo que falta se pregunta en `preguntas`. Los
estudios sin concluir no acreditan título ni bachiller, salvo que la oferta admita
estudiantes.

## Respuestas declaradas

`POST /api/v1/adaptaciones/{id}/redactar` guarda las respuestas
(`{"respuestas": [{"pregunta_id", "texto"}]}`; un texto vacío retira la
respuesta) y las redacta con el modelo como cambios de la misma adaptación, con
`fuente` «Declaración del postulante». Cada línea pasa por el verificador: si
añade algo no escrito queda `bloqueado`. La adaptación vuelve a `pendiente` hasta
decidirlas; al aprobarlas, la exportación las añade en «Información adicional».
No consume cupo diario: sus llamadas se suman a la traza de la adaptación, con un
tope de 3 redacciones por adaptación (`429 LIMITE_REDACCIONES`,
`redacciones_disponibles` en la respuesta) y hasta 20 respuestas por vez. Una
respuesta ya redactada y sin cambios no se vuelve a enviar. Los datos conocidos
del CV se enmascaran y los datos personales nuevos reciben `422`. Un requisito
respondido y sin decidir figura como `declarado`, que no equivale a `cumple`. Una
adaptación rehecha hereda las respuestas anteriores.

## Ubicación de las líneas declaradas

Una respuesta que mezcla cosas distintas (por ejemplo, dónde se estudió algo y
qué se construyó con ello) puede dar hasta tres cambios con el mismo `motivo`,
cada uno con su `seccion`. Se conservan mientras la respuesta no cambie y alguno
siga propuesto o aprobado; si no, se redactan de nuevo juntos.

La adaptación incluye `ubicaciones`: «Información adicional», cada cargo o
proyecto del CV y «Habilidades». La `seccion` de un cambio declarado es una de
ellas. Se sugiere el cargo o proyecto que la respuesta nombra y, si no nombra
ninguno, el que proponga el modelo. `PUT
/api/v1/adaptaciones/{id}/cambios/{cambio_id}/ubicacion` con `{"ubicacion"}` la
cambia sin llamar al modelo (`409` si el cambio no es declarado, `422` si el lugar
no existe). Al exportar, la línea se añade como viñeta al final de ese lugar.

## Plantillas de exportación

`plantilla` admite `clasica` (serif, cabecera centrada), `moderna` (color en
títulos) y `compacta` (letra y márgenes menores). Todas son de una columna, sin
tablas ni imágenes. La exportación reconoce nombre, contacto, títulos, cargos y
viñetas, y une los renglones que el archivo original traía cortados; no cambia
palabras.

## Límites por minuto

Las rutas con sesión cuentan por cuenta; sin token válido, por dirección. Se
aplica también a `POST /api/v1/cvs`. Para el cupo diario cuenta toda llamada a un
proveedor desde que se inicia, aunque el cliente corte la conexión. Una oferta o
un CV que no se puede restaurar se rechaza sin reservar cupo.

## Administración: registros y métricas

JWT con rol `administrador`; sin rol, `403`. No devuelven usuarios ni contenido de
CV, ofertas, prompts o respuestas.

| Método y ruta | Salida |
| --- | --- |
| GET `/admin/registros?limite=20` | `{ejecuciones:[{trace_id, tipo, estado, codigo_error, fecha, duracion_ms, llamadas}]}` |
| GET `/admin/registros?trace_id=` | `{ejecucion, eventos:[{orden, intento, agente, estado, proveedor, modelo, tokens, duracion_ms}]}`; `404` si no existe |
| GET `/admin/metricas?dias=30` | `{dias, ejecuciones:{total, por_estado, por_tipo}, duracion_ms:{muestras, media, p95}, proveedores:[{proveedor, llamadas, fallidas, como_respaldo, tokens, llamadas_con_tokens}], costo:"desconocido"}` |

`media`, `p95` y `tokens` son `null` si no hay datos. Los registros anteriores a
esta versión no tienen `orden`.

Las fechas de `/admin/invitaciones` se devuelven con zona horaria.
