"""
Knowledge base: memuat data lab dari data/knowledge_base.json
"""
import json
from pathlib import Path

from app.core.config import settings
from app.core.logger import logger

KB: dict = {}


def load_knowledge_base(path: Path | None = None) -> bool:
    """Muat knowledge base ke variabel KB. Mengembalikan True jika berhasil."""
    path = Path(path or settings.kb_path)
    data: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            data = loaded
            logger.info(f"Knowledge base berhasil dimuat dengan {len(data)} kategori")
        else:
            logger.error("Knowledge base harus berupa dictionary")
    except FileNotFoundError:
        logger.error(f"Knowledge base file tidak ditemukan: {path}")
    except json.JSONDecodeError as e:
        logger.error(f"JSON decode error saat membaca KB: {e}")
    except OSError as e:
        logger.error(f"Error membaca knowledge base: {e}")

    # Ubah isi dict yang sama (bukan menimpa variabel) agar modul lain
    # yang sudah meng-import KB ikut melihat data terbaru
    KB.clear()
    KB.update(data)
    return bool(data)


def get(*keys, default=None):
    """Ambil nilai bertingkat dengan aman, mis. get("spesifikasi", "pc")"""
    current = KB
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


load_knowledge_base()
