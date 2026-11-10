"""
Entities: mengambil detail spesifik dari pertanyaan, seperti hari, lab, dan mata kuliah.
"""
import re
from datetime import datetime, timedelta, timezone

from app.services.matcher import normalize, tokenize

WITA = timezone(timedelta(hours=8), "WITA")  # Asia/Makassar, tanpa DST

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
_HARI_ALIAS = {h.lower(): h for h in HARI} | {"ahad": "Minggu"}

# Nama panggilan lab (slug API -> alias yang mungkin diketik user)
LAB_ALIASES = {
    "iot": ["iot", "internet of things"],
    "computer-network": ["computer network", "jaringan komputer", "jarkom", "network"],
    "computer-vision": ["computer vision", "vision"],
    "data-science": ["data science"],
    "microcontroller": ["microcontroller", "mikrokontroler", "mikrokontroller"],
    "multimedia": ["multimedia"],
    "startup": ["start up", "startup"],
    "riset-1": ["research room 1", "ruang riset 1", "riset 1"],
    "riset-2": ["research room 2", "ruang riset 2", "riset 2"],
    "riset-3": ["research room 3", "ruang riset 3", "riset 3"],
}


def now_wita() -> datetime:
    return datetime.now(WITA)


def detect_day(user_input: str, now: datetime | None = None) -> str | None:
    """Kembalikan nama hari ("Senin", ...) yang dimaksud user, atau None"""
    text = normalize(user_input)
    now = now or now_wita()
    if re.search(r"\b(hari ini|sekarang)\b", text):
        return HARI[now.weekday()]
    if re.search(r"\bbesok\b", text):
        return HARI[(now.weekday() + 1) % 7]
    if re.search(r"\blusa\b", text):
        return HARI[(now.weekday() + 2) % 7]
    for token in tokenize(text):
        if token in _HARI_ALIAS:
            return _HARI_ALIAS[token]
    return None


def _contains_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", text) is not None


def lab_names(lab: dict) -> set[str]:
    """Semua sebutan untuk sebuah lab: nama resmi, slug, dan alias"""
    names = {normalize(lab.get("nama") or ""), (lab.get("slug") or "").replace("-", " ")}
    names.update(LAB_ALIASES.get(lab.get("slug"), []))
    return {n for n in names if n}


def detect_lab(user_input: str, labs: list[dict]) -> dict | None:
    """Cari lab yang disebut user dari daftar lab di knowledge base"""
    text = normalize(user_input)
    for lab in labs:
        if any(_contains_phrase(text, n) for n in lab_names(lab)):
            return lab
    return None


def resolve_lab_or_course(user_input: str, lab: dict | None, course: str | None):
    """
    "Jaringan Komputer" bisa berarti lab (Computer Network) atau mata kuliah.
    Jika keduanya terdeteksi dari frasa yang sama: "lab jaringan komputer" -> lab,
    selain itu -> mata kuliah.
    """
    if not (lab and course):
        return lab, course
    course_norm = normalize(course)
    if not any(_contains_phrase(course_norm, n) for n in lab_names(lab)):
        return lab, course  # disebut terpisah, mis. "sistem operasi di lab multimedia"
    if re.search(rf"\blab(oratorium)?\s+{re.escape(course_norm)}\b", normalize(user_input)):
        return lab, None
    return None, course


def detect_course(user_input: str, course_names) -> str | None:
    """Cari nama mata kuliah yang disebut user (nama terpanjang menang)"""
    text = normalize(user_input)
    for name in sorted({c for c in course_names if c}, key=len, reverse=True):
        if _contains_phrase(text, normalize(name)):
            return name
    return None
