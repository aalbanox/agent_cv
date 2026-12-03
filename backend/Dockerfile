FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

COPY agente_cv ./agente_cv
COPY migrations ./migrations
COPY alembic.ini main.py ./

RUN useradd --system --uid 10001 --create-home appuser
USER appuser

EXPOSE 8000
CMD ["python", "main.py"]
