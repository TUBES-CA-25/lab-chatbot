"""
Normalisasi teks untuk retrieval: huruf kecil, buang stopword, stemming ringan
bahasa Indonesia (imbuhan umum), agar "keterlambatan" dan "terlambat" bertemu.

Stemming sengaja sederhana (bukan stemmer lengkap seperti Sastrawi): yang penting
query dan dokumen diproses dengan cara yang SAMA, sehingga bentuk kata bertemu.
"""
import re

STOPWORDS = {
    "yang", "di", "ke", "dari", "dan", "atau", "untuk", "dengan", "pada", "dalam", "oleh",
    "apa", "apakah", "berapa", "siapa", "mana", "dimana", "bagaimana", "gimana", "kapan",
    "kalau", "jika", "kalo", "saya", "aku", "kami", "kita", "kak", "kakak", "mas", "mbak",
    "ini", "itu", "ada", "saja", "aja", "dong", "ya", "yg", "nya", "juga", "bisa", "boleh",
    "harus", "tolong", "mohon", "minta", "mau", "ingin", "tidak", "tak", "gak", "nggak",
    "the", "of", "and",
}

_SUFFIXES = ("kah", "lah", "pun", "nya", "kan", "an", "i")
_PREFIXES = ("meng", "meny", "peng", "peny", "mem", "men", "pem", "pen", "ter", "ber", "per",
             "me", "pe", "di", "ke", "se")
_MIN_STEM = 4


def stem(word: str) -> str:
    """Buang satu akhiran lalu sampai dua awalan, selama sisa kata >= 4 huruf"""
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= _MIN_STEM:
            word = word[: -len(suf)]
            break
    for _ in range(2):  # "keterlambat" -> "terlambat" -> "lambat"
        for pre in _PREFIXES:
            if word.startswith(pre) and len(word) - len(pre) >= _MIN_STEM:
                word = word[len(pre):]
                break
        else:
            break
    return word


def analyze(text: str) -> list[str]:
    """Teks -> daftar token ter-stem (tanpa stopword). Dipakai untuk query DAN dokumen."""
    text = text.lower().replace("'", "").replace("’", "")
    tokens = re.findall(r"[a-z0-9]+(?:[_-][a-z0-9]+)*", text)
    out = []
    for tok in tokens:
        if tok in STOPWORDS:
            continue
        out.append(tok)
        # kode seperti "ti_so-2" juga dipecah agar "so-2" / "so" tetap bisa ditemukan
        if "_" in tok or "-" in tok:
            out.extend(p for p in re.split(r"[_-]", tok) if p and p not in STOPWORDS)
    return [stem(t) if t.isalpha() else t for t in out]
