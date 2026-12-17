# SignRead Proxy

Backend mínimo para la extensión de Chrome SignRead. Turns text into a signing-avatar video via the Sign-Speak API.

## Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| POST | `/api/sign` | Recibe `{text, plain?}`, crea job en Sign-Speak, devuelve `{job_id, cached, video_url?}` |
| GET | `/api/sign/{job_id}` | Polling de estado. Devuelve `{status: pending\|ready\|error, video_url?}` |
| GET | `/` | Página demo estática (ejemplos precargados + pegar texto) |

## Variables de entorno

Copia `.env.example` a `.env` y rellena:

| Variable | Propósito | Obligatorio |
|----------|-----------|-------------|
| `SIGN_SPEAK_API_KEY` | Clave de la API de Sign-Speak | Sí |
| `LLM_API_KEY` | Reservada para futuro (`/api/simplify`, `/api/ask`) | No |
| `PORT` | Puerto del servidor | No (default 8000) |
| `ALLOWED_ORIGINS` | Orígenes permitidos para CORS (extensión + demo) | No |
| `RATE_LIMIT_PER_HOUR` | Generaciones por hora por IP | No (default 30) |

## Caché y rate limit

- Caché por hash SHA-256 del texto normalizado + `plain`. Persistencia en SQLite (`proxy.db`).
- Rate limit: 30 generaciones/hora por IP (configurable). Los hits de caché no consumen cupo y no llaman a Sign-Speak.
- CORS scoped a los orígenes de `ALLOWED_ORIGINS`. Nada de `allow_origins=["*"]`.

## Ejecutar localmente

```bash
cd proxy
cp .env.example .env
# Edita .env con tu SIGN_SPEAK_API_KEY
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Estructura

```
proxy/
  app/
    main.py       # FastAPI, CORS, rate limit, 2 rutas
    config.py     # pydantic-settings (env vars)
    models.py     # Pydantic schemas
    cache.py      # SQLite caché (hash → video_url)
    jobs.py       # SQLite registro de jobs
    clients/
      sign_speak.py  # httpx client a Sign-Speak API
    logging.py    # una línea JSON por job
  tests/
    test_cache.py
    test_sign_endpoints.py
  .env.example
  .gitignore
  requirements.txt
```
