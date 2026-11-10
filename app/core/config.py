"""
Konfigurasi aplikasi.

Nilai dibaca otomatis dari environment variable / file .env oleh pydantic-settings.
Nama variabel tidak case-sensitive: field `max_history` diisi dari `MAX_HISTORY`.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]  # folder proyek (lab-chabot/)
VIEW_DIR = BASE_DIR / "view"                    # tampilan sederhana yang disajikan backend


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
    kb_file: str = "data/knowledge_base.json"  # relatif terhadap folder proyek

    # Logging
    log_level: str = "INFO"
    log_dir: str = "logs"
    log_file: str = "chatbot.log"

    # Rate limiting
    rate_limit: bool = True
    max_requests: int = 30  # per menit per IP

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def kb_path(self) -> Path:
        return BASE_DIR / self.kb_file

    @property
    def log_path(self) -> Path:
        return BASE_DIR / self.log_dir / self.log_file


@lru_cache
def get_settings() -> Settings:
    """Settings dibuat sekali lalu di-cache"""
    return Settings()


settings = get_settings()
