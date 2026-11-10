"""
Matcher: menentukan kategori pertanyaan user berdasarkan keyword.
"""
import re

from rapidfuzz import fuzz

from app.core.config import settings
from app.core.logger import logger

# Keyword per kategori topik. Hindari kata umum seperti "berapa", "apa", "bisa"
# karena muncul di pertanyaan kategori mana pun.
KEYWORDS = {
    "jadwal": [
        "jadwal", "buka", "tutup", "istirahat", "hari kerja", "jam", "waktu",
        "kapan", "operasional", "libur",
    ],
    "aturan": [
        "aturan", "peraturan", "tata tertib", "sanksi", "hukuman", "syarat",
        "dilarang", "larangan", "boleh", "makan", "minum", "rambut", "pakaian",
    ],
    "spesifikasi": [
        "spesifikasi", "spek", "spec", "pc", "komputer", "software", "aplikasi",
        "hardware", "processor", "prosesor", "cpu", "ram", "memori", "os",
        "windows", "jumlah", "python", "java", "mysql", "vscode",
    ],
}

GREETING_WORDS = {
    "halo", "hai", "hallo", "hello", "hi", "hey", "selamat", "pagi", "siang",
    "sore", "malam", "assalamualaikum", "makasih", "thanks", "oke", "ok",
}
GREETING_PHRASES = ("terima kasih",)

# Kata pendek tidak dicocokkan secara fuzzy agar "bukan" tidak dianggap typo "buka", dsb.
MIN_FUZZY_LEN = 5

# Imbuhan umum bahasa Indonesia, agar "dibuka", "sanksinya", "makanan" tetap cocok
# tetapi "bukan" (buka + n) tidak.
PREFIXES = ("", "di", "ter", "me", "mem", "men", "ber", "per", "ke", "se")
SUFFIXES = ("", "nya", "kah", "lah", "an", "kan", "i")


def tokenize(text: str) -> list[str]:
    """Pecah teks menjadi token huruf kecil"""
    if not text or not isinstance(text, str):
        return []
    return re.findall(r"\w+", text.lower())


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
    if " " in keyword:  # frasa, mis. "hari kerja"
        return 1.0 if keyword in text else 0.0

    best = 0.0
    for token in tokens:
        if token == keyword:
            return 1.0
        if len(keyword) >= 3 and _is_affixed(token, keyword):
            return 1.0
        if (len(keyword) >= MIN_FUZZY_LEN and len(token) >= MIN_FUZZY_LEN
                and fuzz.ratio(token, keyword) >= settings.fuzzy_threshold):
            best = 0.8
    return best


def score_categories(user_input: str) -> dict[str, float]:
    """Hitung skor tiap kategori topik berdasarkan jumlah keyword yang cocok"""
    text = user_input.lower().strip()
    tokens = tokenize(text)
    return {
        cat: sum(_keyword_score(kw, tokens, text) for kw in words)
        for cat, words in KEYWORDS.items()
    }


def is_greeting(user_input: str) -> bool:
    text = user_input.lower()
    if any(p in text for p in GREETING_PHRASES):
        return True
    return any(t in GREETING_WORDS for t in tokenize(text))


def match_category(user_input: str) -> str | None:
    """
    Mencocokkan input user dengan kategori.
    - Kategori topik dipilih berdasarkan jumlah keyword yang cocok (bukan skor maksimum).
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
        logger.debug(f"Match scores - Input: '{user_input}', Scores: {scores}")

        if best_score > 0:
            winners = [cat for cat, s in scores.items() if s == best_score]
            if len(winners) == 1:
                return winners[0]
            logger.debug(f"Ambiguous input, tie between {winners}")
            return None

        return "greeting" if is_greeting(user_input) else None
    except Exception as e:
        logger.error(f"Error dalam match_category: {e}")
        return None
