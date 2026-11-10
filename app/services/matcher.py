"""
Matcher: menentukan kategori pertanyaan user berdasarkan keyword.
"""
import re

from rapidfuzz import fuzz

from app.core.config import settings
from app.core.logger import logger

# Keyword per kategori. Hindari kata umum seperti "berapa", "apa", "lab", "siapa"
# karena muncul di pertanyaan kategori mana pun.
KEYWORDS = {
    "jadwal": [
        "jadwal", "jam", "buka", "tutup", "kapan", "waktu", "sesi", "operasional",
        "libur", "istirahat", "hari ini", "besok", "lusa", "sekarang",
    ],
    "laboratorium": [
        "spesifikasi", "spek", "spec", "pc", "komputer", "software", "aplikasi",
        "hardware", "processor", "prosesor", "cpu", "ram", "gpu", "vga", "monitor",
        "storage", "ssd", "kapasitas", "fasilitas", "ruangan", "daftar lab",
        "ruang riset", "research room",
    ],
    "aturan": [
        "aturan", "peraturan", "tata tertib", "tatib", "sanksi", "hukuman", "syarat",
        "dilarang", "larangan", "boleh", "makan", "minum", "pakaian", "baju", "seragam",
        "kemeja", "celana", "rok", "jilbab", "hijab", "rambut", "kehadiran", "hadir",
        "absen", "terlambat", "telat", "toleransi", "durasi", "etika", "sopan", "merusak",
        "melanggar", "pelanggaran",
    ],
    "kontak": [
        "kontak", "hubungi", "email", "whatsapp", "wa", "telepon", "telp", "nomor",
        "alamat", "lokasi", "dimana", "di mana", "letak", "gedung",
    ],
    "pimpinan": [
        "pimpinan", "kepala", "ketua", "koordinator", "laboran", "teknisi",
        "struktur", "manajemen", "pengelola", "penanggung jawab",
    ],
    "dokumen": [
        "modul", "sop", "prosedur", "dokumen", "format", "pedoman", "panduan",
        "template", "unduh", "download", "penulisan", "logo", "watermark", "sampul",
        "margin",
    ],
    "asisten": [
        "asisten", "aslab", "koordinator asisten", "pendamping", "pengajar",
        "keahlian", "ahli", "jago",
    ],
}

# Jika kategori-kategori ini seri, pakai pemenang yang ditentukan.
# "jadwal kak budi" -> handler asisten juga bisa menampilkan jadwal orang tersebut.
TIE_BREAKS = {
    frozenset({"jadwal", "asisten"}): "asisten",
}

# Petunjuk lemah: menambah skor kategori, tetapi kalah dari keyword utama.
# Contoh: "jadwal lab multimedia" -> jadwal (1.0) mengalahkan laboratorium (0.5)
WEAK_KEYWORDS = {
    "jadwal": ["senin", "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu", "ahad"],
    "laboratorium": [
        "iot", "internet of things", "multimedia", "data science", "start up", "startup",
        "computer vision", "computer network", "jaringan komputer", "microcontroller",
        "mikrokontroler",
    ],
}
WEAK_WEIGHT = 0.5

GREETING_WORDS = {
    "halo", "hai", "hallo", "hello", "hi", "hey", "selamat", "pagi", "siang",
    "sore", "malam", "assalamualaikum", "makasih", "thanks", "oke", "ok",
}
GREETING_PHRASES = ("terima kasih",)

# Kata pendek tidak dicocokkan secara fuzzy agar "bukan" tidak dianggap typo "buka", dsb.
MIN_FUZZY_LEN = 5
# Kata pendek tidak dicocokkan lewat imbuhan agar "sopan" tidak dianggap "sop" + "an"
MIN_AFFIX_LEN = 4

# Imbuhan umum bahasa Indonesia, agar "dibuka", "sanksinya", "makanan" tetap cocok
# tetapi "bukan" (buka + n) tidak.
PREFIXES = ("", "di", "ter", "me", "mem", "men", "ber", "per", "ke", "se")
SUFFIXES = ("", "nya", "kah", "lah", "an", "kan", "i")


def normalize(text: str) -> str:
    """Huruf kecil, buang apostrof ("jum'at" -> "jumat")"""
    return text.lower().replace("'", "").replace("’", "")


def tokenize(text: str) -> list[str]:
    """Pecah teks menjadi token huruf kecil"""
    if not text or not isinstance(text, str):
        return []
    return re.findall(r"\w+", normalize(text))


def validate_input(user_input) -> tuple[bool, str | None]:
    """Validasi input user. Mengembalikan (valid, pesan_error)."""
    if not isinstance(user_input, str) or not user_input:
        return False, "Input kosong"
    if len(user_input) > settings.max_input_length:
        return False, f"Input terlalu panjang (maks {settings.max_input_length} karakter)"
    if not user_input.strip():
        return False, "Input hanya whitespace"
    return True, None


def _is_affixed(token: str, keyword: str) -> bool:
    """True jika token = imbuhan_depan + keyword + imbuhan_belakang"""
    idx = token.find(keyword)
    if idx < 0:
        return False
    return token[:idx] in PREFIXES and token[idx + len(keyword):] in SUFFIXES


def _keyword_score(keyword: str, tokens: list[str], text: str) -> float:
    """
    Skor kecocokan satu keyword terhadap input:
    1.0 = cocok persis / kata turunan (mis. "sanksinya", "dibuka")
    0.8 = mirip (typo, mis. "jadwl")
    0   = tidak cocok
    """
    if " " in keyword:  # frasa, mis. "hari ini"
        return 1.0 if re.search(rf"\b{re.escape(keyword)}\b", text) else 0.0

    best = 0.0
    for token in tokens:
        if token == keyword:
            return 1.0
        if len(keyword) >= MIN_AFFIX_LEN and _is_affixed(token, keyword):
            return 1.0
        if (len(keyword) >= MIN_FUZZY_LEN and len(token) >= MIN_FUZZY_LEN
                and fuzz.ratio(token, keyword) >= settings.fuzzy_threshold):
            best = 0.8
    return best


def mentions(user_input: str, words) -> bool:
    """True jika input menyebut salah satu kata (termasuk imbuhan/typo)"""
    text = normalize(user_input)
    tokens = tokenize(text)
    return any(_keyword_score(w, tokens, text) > 0 for w in words)


def score_categories(user_input: str) -> dict[str, float]:
    """Hitung skor tiap kategori berdasarkan jumlah keyword yang cocok"""
    text = normalize(user_input).strip()
    scores = {cat: 0.0 for cat in KEYWORDS}

    # 1) Petunjuk lemah (nama hari/lab) dihitung dulu, lalu dibuang dari teks agar
    #    kata di dalamnya tidak dihitung dua kali ("jaringan komputer" != keyword "komputer")
    for cat, words in WEAK_KEYWORDS.items():
        for kw in words:
            pattern = rf"\b{re.escape(kw)}\b"
            if re.search(pattern, text):
                scores[cat] += WEAK_WEIGHT
                text = re.sub(pattern, " ", text)

    # 2) Keyword utama
    tokens = tokenize(text)
    for cat, words in KEYWORDS.items():
        scores[cat] += sum(_keyword_score(kw, tokens, text) for kw in words)
    return scores


def is_greeting(user_input: str) -> bool:
    text = normalize(user_input)
    if any(p in text for p in GREETING_PHRASES):
        return True
    return any(t in GREETING_WORDS for t in tokenize(text))


def _mentions_assistant(user_input: str) -> bool:
    # import lokal: entities & knowledge_base meng-import modul ini
    from app.services import knowledge_base as kb
    from app.services.entities import detect_people
    return bool(detect_people(user_input, kb.section("asisten")))


def match_category(user_input: str) -> str | None:
    """
    Mencocokkan input user dengan kategori.
    - Kategori dipilih berdasarkan jumlah keyword yang cocok (bukan skor maksimum).
    - Jika dua kategori seri, dianggap ambigu (None) daripada menebak.
    - Sapaan hanya dipakai bila tidak ada topik yang cocok, jadi
      "Selamat pagi, jam berapa lab buka?" tetap dijawab jadwalnya.
    """
    try:
        is_valid, error_msg = validate_input(user_input)
        if not is_valid:
            logger.warning(f"Invalid input: {error_msg}")
            return None

        scores = score_categories(user_input)
        best_score = max(scores.values(), default=0)
        logger.debug(f"Match scores: {scores}")  # teks pertanyaan sengaja tidak dicatat (privasi)

        if best_score > 0:
            winners = [cat for cat, s in scores.items() if s == best_score]
            if len(winners) == 1:
                return winners[0]
            if frozenset(winners) in TIE_BREAKS:
                return TIE_BREAKS[frozenset(winners)]
            logger.debug(f"Ambiguous input, tie between {winners}")
            return None

        # Tidak ada keyword, tapi menyebut nama asisten: "kak budi ngajar apa?"
        if _mentions_assistant(user_input):
            return "asisten"

        return "greeting" if is_greeting(user_input) else None
    except Exception as e:
        logger.error(f"Error dalam match_category: {e}")
        return None
