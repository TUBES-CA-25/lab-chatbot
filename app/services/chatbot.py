import json
import os
import re

from rapidfuzz import fuzz

from app.config import settings
from app.logger import logger

# Knowledge base dimuat saat startup
KB = {}


def load_knowledge_base(path=None):
    """Load knowledge base dari file JSON dengan validasi"""
    global KB
    path = path or settings.kb_path
    try:
        if not os.path.exists(path):
            logger.error(f"Knowledge base file tidak ditemukan: {path}")
            KB = {}
            return False

        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if not isinstance(data, dict):
            logger.error("Knowledge base harus berupa dictionary")
            KB = {}
            return False

        KB = data
        logger.info(f"Knowledge base berhasil dimuat dengan {len(KB)} kategori")
        return True

    except json.JSONDecodeError as e:
        logger.error(f"JSON decode error saat membaca KB: {e}")
    except Exception as e:
        logger.error(f"Error membaca knowledge base: {e}")
    KB = {}
    return False


load_knowledge_base()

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


def _is_affixed(token, keyword):
    """True jika token = imbuhan_depan + keyword + imbuhan_belakang"""
    idx = token.find(keyword)
    if idx < 0:
        return False
    return token[:idx] in PREFIXES and token[idx + len(keyword):] in SUFFIXES


def extract_keywords(text):
    """Pecah teks menjadi token huruf kecil"""
    if not text or not isinstance(text, str):
        return []
    return re.findall(r'\w+', text.lower())


def validate_input(user_input):
    """Validasi input user. Mengembalikan (valid, pesan_error)."""
    if not isinstance(user_input, str) or not user_input:
        return False, "Input kosong"

    if len(user_input) > settings.max_input_length:
        return False, f"Input terlalu panjang (maks {settings.max_input_length} karakter)"

    if not user_input.strip():
        return False, "Input hanya whitespace"

    return True, None


def _keyword_score(keyword, tokens, text):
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
        if len(keyword) >= 3 and _is_affixed(token, keyword):  # sanksinya, dibuka, komputernya
            return 1.0
        if (len(keyword) >= MIN_FUZZY_LEN and len(token) >= MIN_FUZZY_LEN
                and fuzz.ratio(token, keyword) >= settings.fuzzy_threshold):
            best = 0.8  # kemungkinan typo, mis. "jadwl"
    return best


def score_categories(user_input):
    """Hitung skor tiap kategori topik berdasarkan jumlah keyword yang cocok"""
    text = user_input.lower().strip()
    tokens = extract_keywords(text)
    return {
        cat: sum(_keyword_score(kw, tokens, text) for kw in words)
        for cat, words in KEYWORDS.items()
    }


def is_greeting(user_input):
    text = user_input.lower()
    if any(p in text for p in GREETING_PHRASES):
        return True
    return any(t in GREETING_WORDS for t in extract_keywords(text))


def match_category(user_input):
    """
    Mencocokkan input user dengan kategori.
    - Kategori topik dipilih berdasarkan jumlah keyword yang cocok (bukan skor maksimum),
      sehingga kalimat dengan beberapa petunjuk lebih akurat.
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

        if is_greeting(user_input):
            return "greeting"

        return None
    except Exception as e:
        logger.error(f"Error dalam match_category: {e}")
        return None


def get_suggestion():
    """Memberikan saran pertanyaan yang bisa diajukan"""
    return "Coba tanyakan tentang: jadwal lab, aturan lab, atau spesifikasi PC."


def safe_get(d, *keys, default=None):
    """Safely get nested dictionary values"""
    current = d
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


NO_INFO = "Maaf, saya tidak memiliki informasi tentang pertanyaan Anda."


def _bullets(items):
    return "\n".join(f"• {x}" for x in items if x)


def generate_response(category, user_input):
    """Generate response berdasarkan kategori"""
    try:
        is_valid, error_msg = validate_input(user_input)
        if not is_valid:
            return f"Error: {error_msg}"

        if not category:
            return f"Maaf, saya tidak paham pertanyaan Anda. {get_suggestion()}"

        if category == "greeting":
            return ("Halo! Saya asisten Lab ICLABS. Anda bisa menanyakan: "
                    "'jam buka', 'aturan lab', atau 'spesifikasi PC'. Ada yang ingin ditanyakan?")

        if not KB:
            logger.warning("Knowledge base kosong")
            return NO_INFO

        if category == "jadwal":
            jadwal = safe_get(KB, "jadwal")
            if not isinstance(jadwal, dict):
                logger.warning("Data jadwal tidak ditemukan")
                return NO_INFO
            return (f"Lab buka {jadwal.get('hari_kerja', 'tidak tersedia')} "
                    f"pukul {jadwal.get('jam_buka', '?')} - {jadwal.get('jam_tutup', '?')} "
                    f"(istirahat {jadwal.get('istirahat', 'tidak tersedia')}).")

        if category == "aturan":
            aturan = safe_get(KB, "aturan")
            if not isinstance(aturan, dict):
                logger.warning("Data aturan tidak ditemukan")
                return NO_INFO

            tokens = extract_keywords(user_input)
            if any(t.startswith(("sanksi", "hukuman")) for t in tokens):
                sanksi = aturan.get("sanksi")
                s = _bullets(sanksi) if isinstance(sanksi, list) else ""
                return f"Sanksi:\n{s}" if s else "Maaf, data sanksi tidak tersedia."

            syarat = aturan.get("syarat")
            s = _bullets(syarat) if isinstance(syarat, list) else ""
            return f"Aturan lab:\n{s}" if s else "Maaf, data aturan tidak tersedia."

        if category == "spesifikasi":
            pc = safe_get(KB, "spesifikasi", "pc")
            software = safe_get(KB, "spesifikasi", "software")
            if not isinstance(pc, dict) or not isinstance(software, list) or not pc or not software:
                return "Maaf, data spesifikasi tidak lengkap."

            os_name = pc.get("os", "tidak tersedia")
            return (f"Spesifikasi: {pc.get('jumlah', '?')} PC, "
                    f"{pc.get('processor', 'tidak tersedia')}, RAM {pc.get('ram', 'tidak tersedia')}, "
                    f"{os_name}. Software: {', '.join(map(str, software))}")

        logger.warning(f"Kategori tidak dikenali: {category}")
        return NO_INFO

    except Exception as e:
        logger.error(f"Unexpected error dalam generate_response: {e}")
        return "Maaf, terjadi kesalahan. Silakan coba lagi."
