# Rögzített alap-image verzió (követelmény!)
FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Előbb csak a requirements: így a függőségek rétege cache-elődik
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Biztonság: nem root felhasználóként fut
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 5000

# Gunicorn: éles használatra alkalmas WSGI szerver, 2 worker
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "app:app"]