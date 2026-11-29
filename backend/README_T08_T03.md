Ya actualicé mi rama con los cambios de main y completé la implementación del perfil maestro del CV (T08). Ahora se puede cargar un CV en PDF o DOCX, extraer su contenido, guardarlo en la base de datos, consultarlo y eliminarlo. También dejé preparado el tema de la autenticación y el enmascaramiento para integrarlo con la parte de Cruz.

Probé las migraciones en local, ejecuté las 48 pruebas y todas pasaron correctamente. También levanté el servidor FastAPI y comprobé que las nuevas rutas aparecen en /docs.

Para probarlo, hay que entrar a la carpeta backend, instalar las dependencias del requirements-dev.txt, ejecutar alembic upgrade head y después pytest -q.

Lo que me falta es validar las migraciones con PostgreSQL real (T03). Dejé un script llamado validar_postgresql.py para hacer esa comprobación, pero necesitaría saber si ya tenemos una base de datos en Neon o tengo que crear una de pruebas. También queda coordinar el despliegue con Centeno (T20).
