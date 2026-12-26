import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from config import settings, get_allowed_origins, HARDWARE_PROFILE
from database import init_db
from pipeline.process_guard import terminate_all_children
from routes.api import router as api_router

app = FastAPI(
    title="AutoShorts Local Video Studio",
    description="Local-first video pipeline with universal GPU/CPU auto-detection, Projects, Manual Cut, Merge & AI scene detection",
    version="2.0.0",
    docs_url="/api/docs" if os.environ.get("ENABLE_API_DOCS") == "1" else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if os.environ.get("ENABLE_API_DOCS") == "1" else None,
)

# Block DNS rebinding attacks: only accept local Host headers
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"],
)

# Restrict CORS to localhost origins only (never wildcard '*' with credentials!)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Range"],
)

MAX_JSON_BODY_BYTES = 2 * 1024 * 1024  # 2 MB cap prevents memory DoS


# Global safe exception handler (no stack traces leaked to clients)
@app.exception_handler(Exception)
async def safe_global_exception_handler(request: Request, exc: Exception):
    print(f"[Unhandled Error] {request.method} {request.url.path}: {type(exc).__name__}: {exc}")
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


# Security response headers & request size limit middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_JSON_BODY_BYTES:
        return JSONResponse(status_code=413, content={"detail": "Request payload too large."})

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "media-src 'self' blob:; "
        "connect-src 'self'; "
        "font-src 'self' data:; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self';"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# Include API routes
app.include_router(api_router)

# Mount default outputs directory as static folder for backward compatibility
outputs_dir = Path(settings.OUTPUT_DIR).resolve()
os.makedirs(outputs_dir, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(outputs_dir)), name="outputs")

# Mount frontend production build if present
frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")


@app.on_event("startup")
def on_startup():
    init_db()
    hw = HARDWARE_PROFILE
    print("==================================================")
    print("AutoShorts Local Video Studio Started")
    print(f"URL: http://{settings.HOST}:{settings.PORT}")
    print(f"CPU: {hw['cpu']['name']} ({hw['cpu']['cores']}C/{hw['cpu']['threads']}T)")
    print(f"RAM: {hw['ram']['total_gb']} GB total")
    print(f"Encoder: {hw['encoder_label']} [mode={hw['accel_mode']}, parallel={hw['max_parallel_renders']}]")
    print(f"Default Outputs: {settings.OUTPUT_DIR}")
    print("==================================================")


@app.on_event("shutdown")
def on_shutdown():
    killed = terminate_all_children()
    if killed:
        print(f"[Shutdown] Terminated {killed} active child media worker(s).")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=settings.HOST, port=settings.PORT, reload=False)
