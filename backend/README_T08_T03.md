# Integracion T08 y validacion T03

T08 incorpora el perfil maestro de CV:

- `POST /api/v1/cvs`: carga PDF o DOCX, extrae el texto, enmascara datos
  reconocidos y cifra el archivo original y el mapa reversible con Fernet.
- `GET /api/v1/cvs`: lista los CV del propietario autenticado.
- `GET /api/v1/cvs/{cv_id}`: consulta un CV del propietario.
- `DELETE /api/v1/cvs/{cv_id}`: elimina el CV y sus dependencias relacionadas.

Las rutas permanecen cerradas con HTTP 401 mientras `current_user_id()` no esté
conectado a T05. La autenticación es responsabilidad de Diego Alejandro Cruz
Arce (Cruz). No se debe reemplazar este cierre por un identificador enviado por
el cliente ni habilitar la carga de CV reales antes de integrar autenticación.

## Clave de cifrado

Configura `CV_MASK_KEY` como secreto del backend, no en Git ni en el frontend.
Genera una clave local con:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

La clave debe mantenerse estable mientras existan CV cifrados. Antes de ejecutar
la migración `0002` en una base con CV anteriores, configura esa clave: la
migración cifra los archivos existentes y falla explícitamente si falta o no es
válida. La reversión de `0002` se rechaza mientras queden filas de CV para evitar
volver a guardar archivos en texto plano.

## Validacion

Desde `backend/`, instala dependencias y ejecuta:

```powershell
python -m pip install -r requirements-dev.txt
python -m alembic upgrade head
python -m pytest tests -q
```

Las pruebas locales no sustituyen la validación con PostgreSQL real. T03 sigue
pendiente hasta ejecutar `validar_postgresql.py` contra una base de pruebas
autorizada; no se deben compartir credenciales de conexión en el repositorio.
