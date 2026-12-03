# Contrato de integración AgenteCV v1

Estado: propuesta acordada por Valencia para revisión técnica de los responsables.
Alcance: autenticación, adaptación persistida, decisiones y exportación. Este documento define el contrato; no implica que las rutas ya estén implementadas.

## Reglas comunes

- La API escucha detrás del backend FastAPI. El frontend nunca recibe claves de LLM ni credenciales de base de datos.
- Las rutas de recursos requieren `Authorization: Bearer <token>`. El servidor obtiene el `usuario_id` del token; el cliente nunca envía ni elige el propietario de un recurso.
- La API responde `404` tanto para recursos inexistentes como para recursos de otro usuario.
- Los datos del CV solo se envían a los subagentes después de enmascararlos.
- El archivo original y el mapa reversible se conservan asociados al propietario para permitir decisiones y exportación posterior. Deben cifrarse en reposo, no incluirse en logs y eliminarse al borrar la cuenta o el CV. Todo acceso remoto a la API debe usar TLS. La clave de cifrado se configura como secreto del backend, nunca en el frontend ni en Git.
- El endpoint de compatibilidad `/api/adaptar` devuelve ahora un puntaje T11
  preliminar basado en coincidencias literales (60 % requisitos obligatorios,
  25 % deseables). El 15 % de nivel/formación sigue pendiente; no debe
  presentarse como ATS definitivo. La API persistida v1 no expondrá puntaje
  hasta validar RN09 completa.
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
como administrador.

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
genéricos y no revelan si una cuenta existe.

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
| `cv_archivo` | archivo | Sí | PDF o DOCX, máximo 5 MiB |
| `oferta_texto` | texto | Sí | No vacío, máximo 100 000 caracteres |
| `rigor` | texto | No | `moderado` por defecto o `estricto` |
| `idioma` | texto | No | `es` por defecto o `en` |

El backend valida y parsea el documento con `DocumentParser`, enmascara el texto con `MaskerPort` y solo después inicia llamadas a los LLM. No se acepta un `usuario_id` en el formulario.

Al completar el pipeline, el backend guarda la oferta, el CV, la adaptación y sus cambios bajo el usuario autenticado. Si el procesamiento falla, no se marca la adaptación como lista ni se permite exportarla.

### Eventos SSE

Se conserva el formato actual de una línea `data:` con JSON por evento:

```text
data: {"status":"analizando","message":"Analizando oferta y CV..."}

```

Estados de progreso: `iniciando`, `analizando`, `reescribiendo`, `verificando`.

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

`estado` admite `aprobado` o `rechazado`. No se pueden aprobar cambios bloqueados ni niveles no permitidos por el rigor de la adaptación. La decisión se persiste y se devuelve el cambio actualizado. La exportación requiere una decisión final para cada cambio.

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
- Aún falta guardar `motivo` y `razon_verificacion` por cambio para reconstruir
  resultados persistidos.
- La clave se configura fuera de Git y nunca se devuelve a clientes. Definir su
  ciclo de rotación sigue pendiente.

## Compatibilidad y alcance pendiente

- `POST /api/adaptar` permanece temporalmente como contrato JSON sin persistencia para pruebas o compatibilidad. La interfaz nueva consume `/api/v1/adaptaciones`.
- T05 implementa registro/login JWT, validación de roles, invitaciones obligatorias y autenticación de las rutas activas. `POST /admin/invitaciones` permite a administradores crear códigos; consultar/revocar invitaciones y borrar cuenta siguen pendientes.
- T11 está integrado de forma preliminar en `/api/adaptar`; la regla de nivel/formación y su validación según RN09 siguen pendientes. Los endpoints de decisiones/exportación y el flujo de adaptación persistido también siguen pendientes.
- Los responsables revisan este contrato antes de modificar sus módulos: Diego Alejandro Cruz Arce (auth/API/decisiones), Rodrigo Adrián Nuñez Inga (parser/exportación/persistencia), Gonzalo Mario Centeno Alanocca (SSE/orquestación) y Albano Arévalo Gatty (consumo frontend). Victor Manuel Valencia Gomez mantiene el contrato y coordina las pruebas de integración.
