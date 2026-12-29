# Dockerfile — SignRead Proxy (miembro E, tarea #7)
FROM python:3.13-slim

WORKDIR /app

# Dependencias
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código del proxy (sin .env: se inyecta por env_file en compose o variables de entorno)
COPY app app/
COPY cache cache/
COPY rate_limit rate_limit/
COPY demo.html .
COPY signread-judges.zip.b64 .
COPY avatar.mp4.b64 .
COPY avatar-poster.png.b64 .
COPY readme-hero.jpg.b64 .
COPY readme-how-it-works.jpg.b64 .
COPY readme-settings.png.b64 .

# Puerto del servicio: el host lo inyecta en PORT (Render: 10000);
# en local, sin PORT, se usa 8003.
EXPOSE 8003

# Variables por defecto (sobrescribibles con .env o docker-compose)
ENV SIGNREAD_APP_NAME="SignRead Proxy"
ENV SIGNREAD_APP_VERSION="0.1.0"
ENV DEBUG=false
ENV LOG_LEVEL=INFO
ENV SIGN_SPEAK_BASE_URL=https://api.sign-speak.com/v1
ENV SIGN_SPEAK_API_KEY=""
ENV SIGNREAD_ALLOWED_ORIGINS=""
ENV SIGNREAD_CACHE_DB=proxy.db
ENV RATE_LIMIT_PER_HOUR=30

# Punto de arranque: logging estructurado primero, luego uvicorn.
# No tocamos main.py (propiedad de C #5); setup_logging() vive en app/job_logging.py (A #4).
CMD ["python", "-c", "import os; from app.job_logging import setup_logging; setup_logging(); import uvicorn; uvicorn.run('app.main:app', host='0.0.0.0', port=int(os.getenv('PORT', '8003')))"]
