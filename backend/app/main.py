"""Single origin for the browser, versioned API, and operational probes."""

import asyncio
import logging
import re
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.routes import (
    agents,
    approvals,
    audit,
    auth,
    evolution,
    files,
    governance,
    graph,
    health,
    memory,
    policies,
    tasks,
    tools,
)
from backend.app.core.config import settings
from backend.app.core.errors import LARAError
from backend.app.core.logging import setup_logging
from backend.app.schemas.api import ErrorResponse
from backend.app.services.audit import request_context, trace_context

setup_logging()
logger = logging.getLogger("lara.runtime")


@asynccontextmanager
async def lifespan(app):
    tasks.orchestrator.start_workers()
    try:
        await asyncio.to_thread(tasks.orchestrator.recover)
        maintenance = asyncio.create_task(tasks.orchestrator.maintain_queue())
        try:
            yield
        finally:
            maintenance.cancel()
            with suppress(asyncio.CancelledError):
                await maintenance
    finally:
        tasks.orchestrator.stop_workers()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    summary="Role-scoped investigations, evidence routes and supervised simulations",
    description="Use the session cookie after signing in. The browser never receives a model credential. All maintenance submissions are simulated.",
    lifespan=lifespan,
    docs_url=None if settings.production else "/docs",
    redoc_url=None if settings.production else "/redoc",
    openapi_url=None if settings.production else "/openapi.json",
)

if settings.CORS_ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "Idempotency-Key",
            "X-Request-ID",
            "X-Lara-Principal",
        ],
    )


def problem(status, code, message):
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_context.get(),
                "trace_id": trace_context.get(),
            }
        },
    )


async def serve(request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if (
            origin
            and origin != str(request.base_url).rstrip("/")
            and origin not in settings.CORS_ALLOWED_ORIGINS
        ):
            return problem(403, "ORIGIN_DENIED", "Use the configured workbench origin.")
        maximum = (
            settings.MAX_UPLOAD_SIZE_BYTES + 65536
            if request.url.path == "/api/v1/files/upload"
            else settings.MAX_REQUEST_BODY_BYTES
        )
        length = request.headers.get("content-length")
        if not length or not length.isdecimal():
            return problem(411, "LENGTH_REQUIRED", "A request length is required.")
        if int(length) > maximum:
            return problem(413, "REQUEST_TOO_LARGE", "The request exceeds the server limit.")
    return await call_next(request)


@app.middleware("http")
async def request_boundary(request: Request, call_next):
    supplied = request.headers.get("X-Request-ID", "")
    request.state.request_id = (
        supplied if re.fullmatch(r"[A-Za-z0-9_.-]{8,80}", supplied) else f"req_{uuid4().hex[:16]}"
    )
    request.state.trace_id = f"trc_{uuid4().hex[:16]}"
    rtoken = request_context.set(request.state.request_id)
    ttoken = trace_context.set(request.state.trace_id)
    start = monotonic()
    try:
        try:
            response = await serve(request, call_next)
        except Exception as exc:
            logger.error(
                "Unhandled request failure (%s)",
                type(exc).__name__,
                extra={"request_id": request.state.request_id},
            )
            response = problem(
                500,
                "INTERNAL_SERVER_ERROR",
                "The request failed. Use the request ID to find the server log.",
            )
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Trace-ID"] = request.state.trace_id
        response.headers["X-Response-Time"] = f"{monotonic() - start:.3f}s"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable"
            if request.url.path.startswith("/assets/") and response.status_code == 200
            else "no-store"
        )
        return response
    finally:
        request_context.reset(rtoken)
        trace_context.reset(ttoken)


@app.exception_handler(LARAError)
async def lara_exception_handler(request: Request, exc: LARAError):
    return problem(exc.status_code, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    error = exc.errors()[0]
    field = ".".join(str(v) for v in error["loc"][1:]) or "Request"
    return problem(422, "VALIDATION_FAILED", f"{field} — {error['msg']}")


for module in (
    memory,
    health,
    auth,
    tasks,
    graph,
    policies,
    governance,
    approvals,
    evolution,
    audit,
    agents,
    files,
    tools,
):
    app.include_router(
        module.router,
        prefix="/api/v1",
        responses={
            422: {
                "model": ErrorResponse,
                "description": "Request outside the accepted schema or limits",
            },
            "default": {
                "model": ErrorResponse,
                "description": "Runtime error, including the request and trace IDs",
            },
        },
    )
app.include_router(health.router, include_in_schema=False)

static_dir = Path(__file__).resolve().parent / "static"


@app.get("/", include_in_schema=False)
@app.get("/login", include_in_schema=False)
@app.get("/app", include_in_schema=False)
@app.get("/app/{path:path}", include_in_schema=False)
def workbench(path: str = ""):
    entry = static_dir / "index.html"
    if entry.exists():
        return FileResponse(entry)
    return JSONResponse(
        status_code=503, content={"message": "Build the workbench with npm run build in frontend/."}
    )


if static_dir.exists():
    app.mount("/", StaticFiles(directory=static_dir), name="static")
