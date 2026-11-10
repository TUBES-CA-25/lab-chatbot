"""
Responder: menyusun teks jawaban bot berdasarkan kategori + knowledge base.
"""
from app.core.logger import logger
from app.services import knowledge_base as kb
from app.services.matcher import tokenize, validate_input

NO_INFO = "Maaf, saya tidak memiliki informasi tentang pertanyaan Anda."
SUGGESTION = "Coba tanyakan tentang: jadwal lab, aturan lab, atau spesifikasi PC."
GREETING = ("Halo! Saya asisten Lab ICLABS. Anda bisa menanyakan: "
            "'jam buka', 'aturan lab', atau 'spesifikasi PC'. Ada yang ingin ditanyakan?")


def _bullets(items) -> str:
    if not isinstance(items, list):
        return ""
    return "\n".join(f"• {x}" for x in items if x)


def _jadwal(user_input: str) -> str:
    jadwal = kb.get("jadwal")
    if not isinstance(jadwal, dict):
        logger.warning("Data jadwal tidak ditemukan")
        return NO_INFO
    return (f"Lab buka {jadwal.get('hari_kerja', 'tidak tersedia')} "
            f"pukul {jadwal.get('jam_buka', '?')} - {jadwal.get('jam_tutup', '?')} "
            f"(istirahat {jadwal.get('istirahat', 'tidak tersedia')}).")


def _aturan(user_input: str) -> str:
    aturan = kb.get("aturan")
    if not isinstance(aturan, dict):
        logger.warning("Data aturan tidak ditemukan")
        return NO_INFO

    if any(t.startswith(("sanksi", "hukuman")) for t in tokenize(user_input)):
        s = _bullets(aturan.get("sanksi"))
        return f"Sanksi:\n{s}" if s else "Maaf, data sanksi tidak tersedia."

    s = _bullets(aturan.get("syarat"))
    return f"Aturan lab:\n{s}" if s else "Maaf, data aturan tidak tersedia."


def _spesifikasi(user_input: str) -> str:
    pc = kb.get("spesifikasi", "pc")
    software = kb.get("spesifikasi", "software")
    if not isinstance(pc, dict) or not isinstance(software, list) or not pc or not software:
        return "Maaf, data spesifikasi tidak lengkap."
    return (f"Spesifikasi: {pc.get('jumlah', '?')} PC, "
            f"{pc.get('processor', 'tidak tersedia')}, RAM {pc.get('ram', 'tidak tersedia')}, "
            f"{pc.get('os', 'tidak tersedia')}. Software: {', '.join(map(str, software))}")


# Kategori baru cukup ditambahkan di sini
HANDLERS = {
    "jadwal": _jadwal,
    "aturan": _aturan,
    "spesifikasi": _spesifikasi,
}


def generate_response(category: str | None, user_input: str) -> str:
    """Susun jawaban untuk kategori yang sudah ditentukan matcher"""
    try:
        is_valid, error_msg = validate_input(user_input)
        if not is_valid:
            return f"Error: {error_msg}"

        if not category:
            return f"Maaf, saya tidak paham pertanyaan Anda. {SUGGESTION}"
        if category == "greeting":
            return GREETING

        handler = HANDLERS.get(category)
        if handler is None:
            logger.warning(f"Kategori tidak dikenali: {category}")
            return NO_INFO
        if not kb.KB:
            logger.warning("Knowledge base kosong")
            return NO_INFO
        return handler(user_input)

    except Exception as e:
        logger.error(f"Unexpected error dalam generate_response: {e}")
        return "Maaf, terjadi kesalahan. Silakan coba lagi."
