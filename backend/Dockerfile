FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

COPY agente_cv ./agente_cv
COPY migrations ./migrations
COPY alembic.ini main.py bootstrap_admin.py rotar_clave.py ./

RUN useradd --system --uid 10001 --create-home appuser
USER appuser

EXPOSE 8000
CMD ["sh", "-c", "python -m alembic upgrade head && exec python main.py"]
