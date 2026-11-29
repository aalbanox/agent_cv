# AgenteCV — módulos de Núñez (primera implementación)

Base: informe Entrega 1, secciones 10–13, tabla 9 y diagrama de despliegue; presentación y reparto de módulos. Este paquete agrega `backend/` sin cambiar el frontend ni el historial Git. Los contratos Python son una propuesta de integración, ya que no estaban en el ZIP. No es la aplicación completa ni un servidor FastAPI independiente.

## Instalar y ejecutar (Windows / PowerShell)

Extrae el ZIP en la raíz de tu clon de `agent_cv` (donde está `package.json`). Si ya existe `backend/` de otro integrante, no sobrescribas: combina los archivos y acuerda las rutas con Centeno. Recomendado Python 3.12 o 3.13.

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-nunez-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe demo_nunez.py
```

Si usas Python 3.13, cambia `py -3.12` por `py -3.13`. No es necesario activar el entorno. El comando de Alembic crea `agentecv.db` con 15 tablas de dominio y una tabla técnica de control. La demo usa SQLite en memoria y produce dos archivos reales en `salida_demo/` con datos ficticios. No requiere claves de Gemini ni Groq. El archivo `.env.example` es solo referencia: el código lee variables del proceso, no carga `.env` por sí mismo.

## Archivos y trazabilidad

| Ruta | Responsabilidad | Requisitos y reglas |
|---|---|---|
| `agente_cv/ports/documents.py` | Contratos ParserPort y ExporterPort | RF05, RF23 |
| `agente_cv/adapters/parser.py` | Lee PDF/DOCX, limita a 5 MiB, rechaza archivos sin texto, detecta encabezados comunes | RN03, CU02 |
| `agente_cv/adapters/exporter.py` | Genera DOCX/PDF lineales con 2 estilos, sin tablas ni imágenes | RF23, RN14 |
| `agente_cv/export_service.py` | Aplica únicamente cambios aprobados de fidelidad válida, restaura mediante callback y crea una versión | RN05, RN08, RN18, CU07 |
| `agente_cv/ports/repository.py` y `adapters/repository.py` | CRUD de recursos por propietario, consulta de plantillas y ejemplos | RN02, RN17 |
| `agente_cv/db/models.py` | 15 entidades SQLAlchemy, restricciones, claves y cascadas | Tabla 9 |
| `agente_cv/db/session.py` | SQLite local / PostgreSQL remoto con TLS requerido por defecto | RNF05, RNF12 |
| `migrations/versions/0001_15_entidades_iniciales.py` | Migración inicial reversible con Alembic | Modelo de datos |
| `tests/test_nunez.py` | Pruebas unitarias y de integración local | RNF05, RN03, RN08, RN14 |

Entidades: Usuario, CodigoInvitacion, CV, Oferta, Adaptacion, Requisito, Brecha, Cambio, Pregunta, VersionCV, Plantilla, EjemploBiblioteca, CartaPresentacion, Entrevista y RegistroEjecucion. EjemploBiblioteca no tiene vínculo al usuario. Las claves foráneas compuestas impiden que una adaptación vincule recursos de diferentes propietarios. Los registros admiten únicamente métricas numéricas en sus campos JSON; no enviar datos personales en agente/proveedor/estado.

## Contratos con Cruz / Centeno

- `DocumentParser().parse(bytes, nombre_archivo)` devuelve `ParsedCV(nombre_archivo, texto, secciones_detectadas)`. El texto es privado: pasarlo al MaskerPort antes del LLM o de guardar `texto_enmascarado`. No incluir texto ni archivo en logs. El análisis semántico del perfil lo realiza Valencia, no el parser.
- `SQLRepository(session, usuario_id)` exige identidad autenticada del lado servidor. Nunca usar un id enviado por el cliente como propietario. `add/get/list/delete` operan en recursos de postulante; `get` devuelve None para un recurso ajeno o inexistente. El API debe convertir eso a 404. No exponer objetos ORM completos (incluyen archivo, hash u otros datos privados). La sesión debe ser exclusiva de cada petición o tarea; usar commit solo en éxito y rollback en error. El repositorio hace flush, no commit. Evitar mutaciones directas de `usuario_id`, `cv_id`, `oferta_id` o `adaptacion_id` tras crear una entidad.
- Los flujos de registro, login, invitaciones, administración y publicación anonimizada de biblioteca tienen sus modelos, pero su lógica/servicios y autorizaciones corresponden a la integración con Cruz/Valencia. La consulta de plantillas y ejemplos es de lectura; la administración de plantillas y ejemplos se hará en la capa autorizada. No hay endpoint público de administración aquí.
- `ExportService(repo, DocumentExporter()).export(adaptacion_id, formato, restaurar=..., plantilla_id=..., idioma='es', longitud='original')`. `restaurar` debe cerrar sobre el mapa de enmascarado correspondiente al CV de ese propietario; el mapa y su almacenamiento seguro se acuerdan con Cruz. El resultado contiene bytes, MIME y nombre de descarga. `LookupError` -> 404, `ValueError` -> error de validación/conflicto según contrato de la API. Se bloquea exportación si hay cambios pendientes, cambios fuera de rigor o fragmentos originales ambiguos/superpuestos. No llamar a `DocumentExporter` directamente desde un endpoint: es un adaptador de formato, no autoriza cambios.
- Contratos provisionales: estados exportables `lista`, `aprobada`, `completada`; estados de cambio según el informe. Las propuestas deben contener fragmentos exactos del texto enmascarado. Si el reescritor utiliza JSON por secciones, acuerden una conversión a texto o identificadores de fragmentos. El idioma/longitud deben coincidir con opciones ya verificadas. No hay traducción ni truncamiento automático, revisión ortográfica ni puntuación de la versión recalculada; integrar con los módulos responsables. Para concurrencia de exportaciones, serializar por adaptación o reintentar la transacción en conflicto del número de versión; la restricción única protege la numeración. La política de plantillas por carrera se administra vía `Plantilla`; no se cargan plantillas iniciales por defecto.
- La API REST documentada usa `/api/v1` y Bearer token: `POST /cvs`, `GET /cvs`, `DELETE /cvs/{id}`, `POST /adaptaciones/{id}/exportar`, `GET /plantillas?carrera=`. Cruz define las rutas, autorización y esquemas HTTP; Centeno inyecta los adaptadores. Para FastAPI asíncrono, ejecutar lectura/exportación y sesiones SQLAlchemy síncronas en hilos o rutas síncronas, no bloquear el event loop. Limitar tamaño del cuerpo en HTTP y aplicar timeout/aislamiento al procesar documentos no confiables.

## Neon y Render (despliegue compartido)

1. Crear o usar el proyecto de Neon del equipo, obtener URL PostgreSQL de una base de desarrollo y guardarla como secreto. No publicar la URL ni ponerla en Git o en el frontend.
2. Desde PowerShell, configurar la variable `DATABASE_URL` para esa sesión (sustituye por la URL real solo localmente):

```powershell
$env:DATABASE_URL = 'postgresql://USUARIO:CLAVE@HOST/BASE?sslmode=require'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
Remove-Item Env:DATABASE_URL
```

3. Centeno integra dependencias en la imagen Docker de FastAPI, establece `DATABASE_URL` en Render y coordina la ejecución de `alembic upgrade head` una vez antes de servir tráfico (según el mecanismo de despliegue disponible). No usar `create_all()` en producción. Antes de migrar una base existente, confirmar que esta revisión inicial no duplica otra migración de compañeros; si hay otra, reconciliar el historial. `downgrade base` elimina tablas y datos: solo en una base de prueba desechable.
4. Comprobar en Neon las 15 tablas y la revisión `0001`. Probar con datos ficticios: crear una cuenta, subir un CV, adaptar, aprobar, descargar y borrar cuenta. Cloudflare Pages sirve el frontend y no debe conectarse directamente a Neon. El Dockerfile y la configuración compartida no se modifican porque Centeno aún no los incluyó.

## Evidencia y límites

19 pruebas automatizadas pasaron con Python 3.13 en SQLite, incluyendo creación y reversión de migración, comprobación de deriva del esquema, PDF/DOCX reales, propiedad, cascadas, exportación y rechazo de contenido sin texto. También se generó SQL para dialecto PostgreSQL sin conectarse al servidor (`alembic upgrade head --sql`). No se probó PostgreSQL en vivo, Render, Neon ni integración con API/LLM reales. Las dependencias no se instalaron desde cero en Windows. La detección de secciones es heurística; no usa OCR y puede perder orden en PDF multicolumna o texto de cajas de Word. PDF usa Helvetica y admite español/inglés en el repertorio cp1252; para otros caracteres, DOCX. Los controles ATS son de estructura, no una certificación contra todos los sistemas ATS. Los límites de 100 páginas, 40 MiB descomprimidos y 300 000 caracteres son decisiones defensivas adicionales, sujetas a acuerdo con el equipo.

## Git / entrega

Revisa primero `git status` y `git branch --show-current` en tu clon original. El ZIP recibido incluye un historial con ramas de frontend más avanzadas que el árbol de trabajo actual. No se ha cambiado ese historial ni se recomienda resetearlo. Desde la raíz del repositorio, cuando estés en tu rama y después de verificar que no hay colisiones:

```powershell
git add backend
git diff --cached --stat
git commit -m "Implementar adaptadores de documentos y persistencia de AgenteCV"
git push -u origin HEAD
```

Abre el PR hacia `main` cuando hayas acordado el contrato Python y probado la integración. Si Git muestra archivos que no te pertenecen, no uses `git add .`.

## Registro de uso de IA (borrador para el equipo)

28/11/2026 | Núñez | ChatGPT (GPT-6.2) | Adaptadores de documentos, modelos, repositorio, migración y pruebas | Código inicial y pruebas locales generados con ayuda de IA | Revisión humana e integración con los módulos del equipo pendientes. No declarar revisión humana ya realizada.
