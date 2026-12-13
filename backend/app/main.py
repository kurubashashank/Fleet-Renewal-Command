"""FastAPI application entrypoint for Renewal Intelligence."""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Ensure Renewal root (containing engine/) is importable regardless of cwd.
RENEWAL_ROOT = Path(__file__).resolve().parents[2]
if str(RENEWAL_ROOT) not in sys.path:
    sys.path.insert(0, str(RENEWAL_ROOT))

from .api.routes import ai, challenge, health, results
from .config import settings
from .core.exceptions import AppError
from .core.logging_config import configure_logging
from .services.challenge_service import challenge_service

logger = configure_logging()


@asynccontextmanager
async def lifespan(_: FastAPI):
    loaded = challenge_service.prewarm_all()
    logger.info("Pre-warmed dataset indexes: %s", ", ".join(loaded) or "none")
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_origin,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


app.include_router(health.router)
app.include_router(challenge.router)
app.include_router(ai.router)
app.include_router(results.router)
