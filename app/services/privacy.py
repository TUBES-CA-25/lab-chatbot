"""
Privasi: menyamarkan data pribadi di teks dan meng-hash session id.
Lihat docs/plan-pengumpulan-pertanyaan.md §4.

Penyamaran sengaja dibuat "hati-hati berlebih": lebih baik angka biasa ikut
tersamarkan daripada data pribadi yang lolos.
"""
import hashlib
import re
import secrets

from app.core.config import settings
from app.core.logger import logger

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 08xx / +628xx / 628xx, boleh dipisah spasi, titik, atau strip
_PHONE = re.compile(r"(?<!\w)(?:\+?62|0)\s?8(?:[\s.-]?\d){7,12}(?!\w)")
# NIM dan angka panjang lain (>= 8 digit berturut-turut)
_LONG_NUMBER = re.compile(r"(?<!\w)\d{8,}(?!\w)")

if settings.question_log_salt:
    _SALT = settings.question_log_salt
else:
    _SALT = secrets.token_hex(16)
    logger.warning("QUESTION_LOG_SALT belum diisi; memakai salt acak (hash sesi berubah tiap restart)")


def redact(text: str) -> str:
    """Ganti email, nomor HP, dan NIM/angka panjang dengan penanda"""
    if not text:
        return text
    text = _EMAIL.sub("[EMAIL]", text)
    text = _PHONE.sub("[HP]", text)
    text = _LONG_NUMBER.sub("[NIM]", text)
    return text


def hash_session(session_id: str | None, salt: str | None = None) -> str | None:
    """Hash satu arah; id asli tidak bisa didapat kembali tanpa salt"""
    if not session_id:
        return None
    digest = hashlib.sha256(f"{salt or _SALT}:{session_id}".encode()).hexdigest()
    return digest[:12]
