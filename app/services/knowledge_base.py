"""
Knowledge base di memori, gabungan dari:
- data/knowledge_base.json : hasil sync API ICLabs (lihat app/services/sync.py)
- data/manual.json         : data yang tidak ada di API (mis. aturan pakaian)
"""
import json
from pathlib import Path
from threading import Lock

from app.core.config import settings
from app.core.logger import logger

KB: dict = {}
VERSION = 0  # naik setiap KB dimuat ulang
_lock = Lock()


def _read_json(path: Path, label: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        logger.warning(f"File {label} tidak ditemukan: {path}")
        return {}
    except json.JSONDecodeError as e:
        logger.error(f"JSON {label} tidak valid ({path}): {e}")
        return {}
    except OSError as e:
        logger.error(f"Gagal membaca {label} ({path}): {e}")
        return {}
    if not isinstance(data, dict):
        logger.error(f"{label} harus berupa object JSON: {path}")
        return {}
    return data


def load_knowledge_base(path: Path | None = None, manual_path: Path | None = None) -> bool:
    """Muat ulang KB. Mengembalikan True jika ada data hasil sync."""
    synced = _read_json(Path(path or settings.kb_path), "knowledge base")
    manual = _read_json(Path(manual_path or settings.manual_path), "data manual")
    manual = {k: v for k, v in manual.items() if not k.startswith("_")}

    # Ubah isi dict yang sama (bukan menimpa variabel) agar modul lain
    # yang sudah meng-import KB ikut melihat data terbaru
    global VERSION
    with _lock:
        KB.clear()
        KB.update(synced)
        KB.update(manual)
        VERSION += 1  # penanda untuk cache turunan (mis. indeks retriever RAG)

    sections = [k for k in KB if k != "meta"]
    logger.info(f"Knowledge base dimuat: {', '.join(sections) or '(kosong)'}")
    return bool(synced)


def get(*keys, default=None):
    """Ambil nilai bertingkat dengan aman, mis. get("pakaian", "pria")"""
    current = KB
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def section(name: str) -> list:
    """Ambil bagian berbentuk list (jadwal, laboratorium, ...), [] jika tidak ada"""
    value = KB.get(name)
    return value if isinstance(value, list) else []


load_knowledge_base()
