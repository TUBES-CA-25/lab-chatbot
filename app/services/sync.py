"""
Sinkronisasi data dari API ICLabs ke data/knowledge_base.json (cache lokal).

- Tiap sumber diambil terpisah. Jika satu sumber gagal, data lama bagian itu
  dipertahankan sehingga chatbot tetap bisa menjawab saat API sedang gangguan.
- File ditulis atomik (tulis ke .tmp lalu rename) agar tidak pernah setengah jadi.

Jalankan manual:
    python -m app.services.sync
"""
from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.config import settings
from app.core.logger import logger
from app.integrations.iclabs import IclabsApiError, IclabsClient
from app.services import knowledge_base

WITA = timezone(timedelta(hours=8), "WITA")

# nama bagian di knowledge base -> cara mengambilnya
SOURCES = {
    "jadwal": lambda c: c.jadwal_praktikum(),
    "laboratorium": lambda c: c.laboratorium(),
    "pimpinan": lambda c: c.pimpinan(),
    "asisten": lambda c: c.asisten(),
    "koordinator_asisten": lambda c: c.koordinator_asisten(),
    "peraturan": lambda c: c.aturan("PERATURAN"),
    "sanksi": lambda c: c.aturan("SANKSI"),
    "kontak": lambda c: c.kontak(),
    "dokumen": lambda c: c.dokumen(),
}


def _read_existing(path: Path) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def sync_knowledge_base(client: IclabsClient | None = None, path: Path | None = None) -> dict:
    """
    Ambil semua sumber, tulis ke file KB, lalu muat ulang KB di memori.
    Mengembalikan ringkasan {bagian: jumlah_data atau pesan error}.
    """
    path = Path(path or settings.kb_path)
    # Data lama hanya dipakai sebagai cadangan untuk bagian yang ada di SOURCES
    existing = {k: v for k, v in _read_existing(path).items() if k in SOURCES and isinstance(v, list)}
    result = dict(existing)
    summary: dict[str, int | str] = {}

    owns_client = client is None
    client = client or IclabsClient()
    try:
        for name, fetch in SOURCES.items():
            try:
                result[name] = fetch(client)
                summary[name] = len(result[name])
            except IclabsApiError as e:
                summary[name] = f"gagal: {e}"
                logger.warning(f"Sync '{name}' gagal, memakai data sebelumnya: {e}")
    finally:
        if owns_client:
            client.close()

    errors = {k: v for k, v in summary.items() if isinstance(v, str)}
    if len(errors) == len(SOURCES) and not existing:
        logger.error("Sync gagal total dan belum ada data lama; file KB tidak ditulis")
        return summary

    result["meta"] = {
        "sumber": settings.iclabs_base_url,
        "disinkron_pada": datetime.now(WITA).isoformat(timespec="seconds"),
        "gagal": errors,
    }
    _write_atomic(path, result)
    knowledge_base.load_knowledge_base()
    logger.info(f"Sync knowledge base selesai: {summary}")
    return summary


async def periodic_sync(interval_minutes: float | None = None) -> None:
    """Loop background: sync sekarang, lalu setiap N menit (dipakai di lifespan app)"""
    interval = (interval_minutes or settings.iclabs_sync_interval_minutes) * 60
    while True:
        try:
            await asyncio.to_thread(sync_knowledge_base)
        except Exception as e:  # jangan sampai loop mati karena error tak terduga
            logger.error(f"Sync background error: {e}", exc_info=True)
        await asyncio.sleep(interval)


if __name__ == "__main__":
    for name, info in sync_knowledge_base().items():
        print(f"{name:13} {info}")
