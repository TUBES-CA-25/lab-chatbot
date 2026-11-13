"""
Konfigurasi aplikasi.

Nilai dibaca otomatis dari environment variable / file .env oleh pydantic-settings.
Nama variabel tidak case-sensitive: field `max_history` diisi dari `MAX_HISTORY`.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]  # folder proyek (lab-chabot/)
WEB_DIST_DIR = BASE_DIR / "web" / "dist"        # hasil build frontend (npm run build di web/)
LEGACY_VIEW_DIR = BASE_DIR / "view"             # tampilan lama, cadangan jika web/ belum di-build
APP_VERSION = "2.6.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # abaikan variabel lain di .env
    )

    # Server
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000
    # Origin frontend yang boleh memanggil API (dipisah koma), mis. "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5500"

    # Chatbot
    fuzzy_threshold: int = 85  # 0-100, ambang typo: "jadwl" -> "jadwal"
    max_input_length: int = 500
    max_history: int = 100
    kb_file: str = "data/knowledge_base.json"  # hasil sync API (dibuat otomatis)
    manual_file: str = "data/manual.json"      # data yang tidak ada di API, diisi manual

    # Integrasi API ICLabs
    iclabs_base_url: str = "https://iclabs.fikom.umi.ac.id"
    iclabs_sync_enabled: bool = True
    iclabs_sync_interval_minutes: int = 60
    iclabs_timeout_seconds: float = 15

    # Logging
    log_level: str = "INFO"
    log_dir: str = "logs"
    log_file: str = "chatbot.log"

    # Rate limiting
    rate_limit: bool = True
    max_requests: int = 30  # per menit per IP

    # Pengumpulan pertanyaan (docs/plan-pengumpulan-pertanyaan.md)
    question_log_enabled: bool = True
    question_log_dir: str = "data/questions"
    question_log_retention_days: int = 180
    question_log_salt: str = ""  # wajib diisi di produksi; kosong = salt acak per proses

    # Fallback retrieval untuk pertanyaan yang tidak dikenali rule-based (app/rag/fallback.py).
    # Ambang dikalibrasi 12 Nov 2026 (docs/pengujian/05-fallback-retrieval.md).
    retrieval_fallback_enabled: bool = True
    retrieval_answer_min: float = 0.35     # keyakinan minimal untuk langsung menjawab
    retrieval_answer_margin: float = 0.30  # chunk teratas harus unggul >= 30% dari chunk kedua
    retrieval_suggest_min: float = 0.12    # keyakinan minimal untuk menawarkan saran
    retrieval_max_suggestions: int = 3

    # Mode hybrid: BM25 + embedding Gemma (app/rag/embedding.py). Butuh ~1,2 GB disk & RAM.
    # Jika dimatikan, model gagal dimuat, atau belum siap, retrieval memakai BM25 saja.
    retrieval_embedding_enabled: bool = True
    embedding_model: str = "google/embeddinggemma-300m"
    embedding_cache_dir: str = "data/models"   # model + cache embedding chunk
    retrieval_sim_answer: float = 0.45   # kemiripan minimal untuk menjawab (BM25 & Gemma harus sepakat)
    retrieval_sim_gap: float = 0.05      # chunk teratas Gemma harus unggul >= ini dari chunk kedua
    retrieval_sim_suggest: float = 0.40  # kemiripan minimal untuk menawarkan saran
    retrieval_sim_floor: float = 0.30    # di bawah ini, hasil Gemma tidak ikut digabung dengan BM25

    # Folder tampilan yang disajikan di "/" dan "/static". Kosong = otomatis:
    # web/dist jika sudah di-build, selain itu view/ (tampilan lama).
    view_dir: str = ""

    @property
    def view_path(self) -> Path:
        if self.view_dir:
            return BASE_DIR / self.view_dir
        if (WEB_DIST_DIR / "index.html").is_file():
            return WEB_DIST_DIR
        return LEGACY_VIEW_DIR

    @property
    def embedding_cache_path(self) -> Path:
        return BASE_DIR / self.embedding_cache_dir

    @property
    def question_log_path(self) -> Path:
        return BASE_DIR / self.question_log_dir

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def kb_path(self) -> Path:
        return BASE_DIR / self.kb_file

    @property
    def manual_path(self) -> Path:
        return BASE_DIR / self.manual_file

    @property
    def log_path(self) -> Path:
        return BASE_DIR / self.log_dir / self.log_file


@lru_cache
def get_settings() -> Settings:
    """Settings dibuat sekali lalu di-cache"""
    return Settings()


settings = get_settings()
