"""
Log pertanyaan pengguna (JSON Lines, satu file per bulan).
Lihat docs/plan-pengumpulan-pertanyaan.md.

Menulis log TIDAK BOLEH menggagalkan chat: semua error ditangkap dan hanya dicatat.
"""
import json
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

from app.core.config import APP_VERSION, settings
from app.core.logger import logger
from app.services.privacy import hash_session, redact

WITA = timezone(timedelta(hours=8), "WITA")


class QuestionLog:
    def __init__(self, directory: Path, retention_days: int, enabled: bool = True):
        self.directory = Path(directory)
        self.retention_days = retention_days
        self.enabled = enabled
        self._lock = Lock()
        self._last_purge: date | None = None

    def _file_for(self, when: datetime) -> Path:
        return self.directory / f"{when:%Y-%m}.jsonl"

    def record(self, *, question: str, category: str | None, answered: bool,
               session_id: str | None, source: str = "rule", references: list[str] | None = None,
               now: datetime | None = None) -> None:
        if not self.enabled:
            return
        now = now or datetime.now(WITA)
        entry = {
            "waktu": now.isoformat(timespec="seconds"),
            "pertanyaan": redact(question),
            "kategori": category,
            "terjawab": answered,
            "sumber": source,
            "referensi": references or [],
            "sesi": hash_session(session_id),
            "versi_bot": APP_VERSION,
        }
        try:
            with self._lock:
                self.directory.mkdir(parents=True, exist_ok=True)
                with open(self._file_for(now), "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                if self._last_purge != now.date():  # bersihkan file lama maksimal sekali sehari
                    self._last_purge = now.date()
                    self._purge(now)
        except OSError as e:
            logger.error(f"Gagal menulis log pertanyaan: {e}")

    def purge_expired(self, now: datetime | None = None) -> list[str]:
        with self._lock:
            return self._purge(now or datetime.now(WITA))

    def _purge(self, now: datetime) -> list[str]:
        """Hapus file bulan yang hari terakhirnya sudah lewat masa simpan"""
        removed = []
        if not self.directory.is_dir():
            return removed
        cutoff = now.date() - timedelta(days=self.retention_days)
        for path in self.directory.glob("*.jsonl"):
            try:
                year, month = map(int, path.stem.split("-"))
                last_day = date(year, month, monthrange(year, month)[1])
            except ValueError:
                continue  # bukan file log bulanan
            if last_day < cutoff:
                try:
                    path.unlink()
                    removed.append(path.name)
                except OSError as e:
                    logger.error(f"Gagal menghapus log pertanyaan kedaluwarsa {path.name}: {e}")
        if removed:
            logger.info(f"Log pertanyaan kedaluwarsa dihapus: {removed}")
        return removed


question_log = QuestionLog(
    settings.question_log_path,
    settings.question_log_retention_days,
    enabled=settings.question_log_enabled,
)
