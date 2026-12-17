"""Proxy mínimo de SignRead: endpoints /api/sign y /api/sign/{job_id}.

Fusión: diseño local (store.py, limiter.py) + estructura app/ del proxy.
"""

import time
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings, get_allowed_origins
from app.models import SignRequest, JobResponse, JobStatus
from app import jobs as jobs_module
from app.clients.sign_speak import SignSpeakClient, SignSpeakError
from cache.store import clave, get as cache_get, put as cache_put
from rate_limit.limiter import limiter
from app.job_logging import log_job

app = FastAPI(title="SignRead Proxy", version="0.1.0")

# CORS acotado a los orígenes permitidos (nunca "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _client_ip(request: Request) -> str:
    """Extrae la IP del cliente, considerando proxies."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.post("/api/sign", response_model=JobResponse)
async def post_sign(request: Request, payload: SignRequest):
    """Crea un job de generación de avatar. Si está en caché, responde directo."""
    start = time.time()
    ip = _client_ip(request)
    text_normalized = payload.text.strip()
    key_hash = clave(text_normalized, payload.plain)

    # 1. Consultar caché (hit evita llamada a Sign-Speak y rate limit)
    hit = cache_get(key_hash)
    if hit:
        job_id = jobs_module.create(
            status="ready",
            hash_value=key_hash,
            ip=ip,
            cached=True,
            video_url=hit,
        )
        latency_ms = (time.time() - start) * 1000
        log_job(
            job_id=job_id,
            key_hash=key_hash,
            cache="hit",
            latency_ms=latency_ms,
            status="ready",
            ip=ip,
        )
        return JobResponse(job_id=job_id, cached=True, video_url=hit)

    # 2. Rate limit solo para generaciones nuevas (usa RateLimiter fusionado)
    if not limiter.check(ip):
        raise HTTPException(
            status_code=429,
            detail="Rate limit excedido. Intenta de nuevo más tarde.",
            headers={"Retry-After": str(limiter.retry_after(ip))},
        )
    limiter.hit(ip)

    # 3. Llamar a Sign-Speak
    client = SignSpeakClient()
    try:
        resultado = await client.create_generation(
            text=payload.text,
            model="iris-5",
            avatar="default",
            plain=payload.plain,
        )
    except SignSpeakError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    finally:
        await client.close()

    generation_id = resultado.get("id") or resultado.get("generation_id")
    job_id = jobs_module.create(
        status="pending",
        hash_value=key_hash,
        ip=ip,
        cached=False,
        upstream_id=generation_id,
    )
    latency_ms = (time.time() - start) * 1000
    log_job(
        job_id=job_id,
        key_hash=key_hash,
        cache="miss",
        latency_ms=latency_ms,
        status="pending",
        ip=ip,
        extra={"upstream_id": generation_id},
    )
    return JobResponse(job_id=job_id, cached=False, video_url=None)


@app.get("/api/sign/{job_id}", response_model=JobStatus)
async def get_sign(job_id: str, request: Request):
    """Polling de estado del job."""
    start = time.time()
    ip = _client_ip(request)
    job = jobs_module.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job no encontrado")

    if job["status"] == "ready":
        latency_ms = (time.time() - start) * 1000
        log_job(
            job_id=job_id,
            key_hash=job.get("key_hash"),
            cache="hit",
            latency_ms=latency_ms,
            status="ready",
            ip=ip,
        )
        return JobStatus(status="ready", video_url=job.get("video_url"))

    if job["status"] == "error":
        latency_ms = (time.time() - start) * 1000
        log_job(
            job_id=job_id,
            key_hash=job.get("key_hash"),
            cache="miss",
            latency_ms=latency_ms,
            status="error",
            ip=ip,
        )
        return JobStatus(status="error")

    # pending: consultar a Sign-Speak
    client = SignSpeakClient()
    try:
        state = await client.check_job(job["upstream_id"])
    except SignSpeakError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    finally:
        await client.close()

    ext_status = state.get("status")
    if ext_status == "completed":
        output = state.get("output", {}) or {}
        video_url = output.get("video_url") or state.get("video_url")
        jobs_module.update(
            job_id,
            status="ready",
            video_url=video_url,
        )
        cache_put(job["key_hash"], video_url or "")
        latency_ms = (time.time() - start) * 1000
        log_job(
            job_id=job_id,
            key_hash=job.get("key_hash"),
            cache="miss->store",
            latency_ms=latency_ms,
            status="ready",
            ip=ip,
        )
        return JobStatus(status="ready", video_url=video_url)

    if ext_status in ("error", "failed"):
        jobs_module.update(job_id, status="error")
        latency_ms = (time.time() - start) * 1000
        log_job(
            job_id=job_id,
            key_hash=job.get("key_hash"),
            cache="miss",
            latency_ms=latency_ms,
            status="error",
            ip=ip,
        )
        return JobStatus(status="error")

    latency_ms = (time.time() - start) * 1000
    log_job(
        job_id=job_id,
        key_hash=job.get("key_hash"),
        cache="miss",
        latency_ms=latency_ms,
        status="pending",
        ip=ip,
    )
    return JobStatus(status="pending")


@app.get("/")
async def root():
    return {
        "name": "SignRead Proxy",
        "version": "0.1.0",
        "endpoints": {
            "POST /api/sign": "Crear job de generación de avatar",
            "GET /api/sign/{job_id}": "Consultar estado del job",
        },
    }