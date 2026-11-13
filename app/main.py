"""
Titik masuk aplikasi: membuat objek FastAPI dan merakit semua bagiannya.

Jalankan:
    uvicorn app.main:app --reload
Dokumentasi API otomatis:
    http://127.0.0.1:8000/docs
"""
import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import APP_VERSION, settings
from app.rag.embedding import embedding_store
from app.core.logger import logger
from app.api.routes import chat, health
from app.schemas.common import ErrorResponse
from app.services.sync import periodic_sync


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Dijalankan sekali saat server start (sebelum yield) dan saat berhenti (setelah yield).
    Sync API ICLabs berjalan di background agar server langsung bisa melayani
    request memakai cache data terakhir.
    """
    task = None
    if settings.retrieval_fallback_enabled and settings.retrieval_embedding_enabled:
        # model embedding (~1,2 GB) dimuat di thread latar belakang; sampai siap pakai BM25 saja
        embedding_store.start()
        logger.info(f"Retrieval hybrid aktif, memuat model {settings.embedding_model} di latar belakang")
    if settings.iclabs_sync_enabled:
        task = asyncio.create_task(periodic_sync())
        logger.info(f"Sync API ICLabs aktif (tiap {settings.iclabs_sync_interval_minutes} menit)")
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="Chatbot ICLABS API",
    description="Backend chatbot informasi Lab ICLABS FIKOM UMI. Data bersumber dari API ICLabs.",
    version=APP_VERSION,
    lifespan=lifespan,
    responses={
        422: {"model": ErrorResponse, "description": "Input tidak valid"},
        429: {"model": ErrorResponse, "description": "Terlalu banyak permintaan"},
    },
)

# --- Middleware ---------------------------------------------------------------
# CORS: izinkan frontend di origin lain (mis. React di localhost:5173) memanggil API
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-Session-ID"],
)

# --- Routers ------------------------------------------------------------------
app.include_router(chat.router, prefix="/api")
app.include_router(health.router, prefix="/api")


# --- Error handlers: semua error berbentuk {"error": "..."} ---------------------
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    messages = {404: "Endpoint tidak ditemukan", 405: "Metode tidak diizinkan"}
    detail = exc.detail if isinstance(exc.detail, str) and exc.status_code not in messages else None
    logger.warning(f"{exc.status_code}: {request.method} {request.url.path}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": detail or messages.get(exc.status_code, "Terjadi kesalahan")},
        headers=getattr(exc, "headers", None),
    )


VALIDATION_MESSAGES = {
    "string_too_short": "Pesan tidak boleh kosong",
    "string_too_long": f"Pesan terlalu panjang (maksimal {settings.max_input_length} karakter)",
    "string_type": "Pesan harus berupa teks",
    "missing": "Field 'message' wajib diisi",
    "json_invalid": "Request harus berupa JSON yang valid",
}


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    message = VALIDATION_MESSAGES.get(first.get("type"), "Request tidak valid")
    logger.warning(f"Validation error on {request.url.path}: {first.get('type')}")
    return JSONResponse(status_code=422, content={"error": message})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"error": "Maaf, terjadi kesalahan server."})


# --- Tampilan --------------------------------------------------------------------------
# "/" dan "/static" menyajikan web/dist (hasil build frontend Preact) jika ada,
# selain itu view/ (tampilan lama). Lihat settings.view_path dan README bagian Frontend.
VIEW_DIR = settings.view_path
if VIEW_DIR.is_dir():
    logger.info(f"Menyajikan tampilan dari {VIEW_DIR}")
    app.mount("/static", StaticFiles(directory=VIEW_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(VIEW_DIR / "index.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
