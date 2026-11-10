"""
Responder: menyusun teks jawaban bot berdasarkan kategori + knowledge base.
"""
from collections import defaultdict

from app.core.logger import logger
from app.services import knowledge_base as kb
from app.services.entities import (
    HARI, class_matches, detect_class, detect_course, detect_day, detect_lab, detect_people,
    resolve_lab_or_course,
)
from app.services.matcher import mentions, tokenize, validate_input

NO_INFO = "Maaf, saya tidak memiliki informasi tentang pertanyaan Anda."
NOT_SYNCED = ("Maaf, data {bagian} belum tersedia. Sinkronisasi dengan API ICLabs "
              "belum berhasil, silakan coba lagi nanti.")
SUGGESTION = ("Coba tanyakan tentang: jadwal praktikum, laboratorium & spesifikasi PC, "
              "peraturan & sanksi, aturan pakaian, modul/SOP, asisten, pimpinan, atau kontak lab.")
GREETING = ("Halo! Saya asisten Lab ICLABS FIKOM UMI. Anda bisa menanyakan, misalnya: "
            "'jadwal hari ini', 'spesifikasi lab Data Science', 'aturan pakaian', "
            "atau 'modul praktikum'. Ada yang ingin ditanyakan?")


def _bullets(items) -> str:
    return "\n".join(f"• {x}" for x in items if x)


# --- Jadwal ---------------------------------------------------------------------

def _jadwal_line(j: dict, show_day: bool = False, show_lab: bool = True) -> str:
    waktu = f"{j.get('mulai')}–{j.get('selesai')}"
    if show_day:
        waktu = f"{j.get('hari')} {waktu}"
    if j.get("tipe") == "booking":
        nama = f"Peminjaman lab ({j.get('mata_kuliah') or 'reservasi'})"
    else:
        nama = j.get("mata_kuliah") or "Praktikum"
        if j.get("kelas"):
            nama += f" – {j['kelas']}"
    lab = f" @ {j.get('lab')}" if show_lab and j.get("lab") else ""
    return f"• {waktu} {nama}{lab}"


def _sort_key(j: dict):
    hari = HARI.index(j["hari"]) if j.get("hari") in HARI else 99
    return hari, j.get("mulai") or ""


def _filter_jadwal(user_input: str, jadwal: list[dict]):
    """
    Terapkan filter hari / lab / mata kuliah / kelas dari pertanyaan.
    Mengembalikan (rows, label_filter, hari, lab).
    """
    hari = detect_day(user_input)
    lab = detect_lab(user_input, kb.section("laboratorium"))
    course = detect_course(user_input, (j.get("mata_kuliah") for j in jadwal))
    lab, course = resolve_lab_or_course(user_input, lab, course)
    kelas = detect_class(user_input)

    rows = jadwal
    filters = []
    if hari:
        rows = [j for j in rows if j.get("hari") == hari]
        filters.append(f"hari {hari}")
    if lab:
        rows = [j for j in rows if j.get("lab") == lab.get("nama")]
        filters.append(f"di lab {lab.get('nama')}")
    if course:
        rows = [j for j in rows if j.get("mata_kuliah") == course]
        filters.append(f"mata kuliah {course}")
    if kelas:
        rows = [j for j in rows if class_matches(j.get("kelas"), kelas)]
        filters.append(f"kelas {kelas}")
    return rows, " ".join(filters), hari, lab


def _jadwal(user_input: str) -> str:
    jadwal = kb.section("jadwal")
    if not jadwal:
        return NOT_SYNCED.format(bagian="jadwal")

    # "jadwal kak budi" -> jadwal milik asisten tersebut
    if detect_people(user_input, kb.section("asisten")):
        return _asisten(user_input)

    rows, label, hari, lab = _filter_jadwal(user_input, jadwal)
    if label:
        if not rows:
            return f"Tidak ada jadwal praktikum {label}."
        lines = "\n".join(
            _jadwal_line(j, show_day=not hari, show_lab=not lab) for j in sorted(rows, key=_sort_key)
        )
        return f"Jadwal {label} ({len(rows)} sesi):\n{lines}"

    # Tanpa filter: ringkasan jam pemakaian lab per hari (menjawab "jam buka")
    per_hari = defaultdict(list)
    for j in jadwal:
        per_hari[j.get("hari")].append(j)
    lines = []
    for h in HARI:
        if per_hari.get(h):
            mulai = min(j["mulai"] for j in per_hari[h] if j.get("mulai"))
            selesai = max(j["selesai"] for j in per_hari[h] if j.get("selesai"))
            lines.append(f"• {h}: {mulai}–{selesai} ({len(per_hari[h])} sesi)")
    return ("Jadwal praktikum periode aktif:\n" + "\n".join(lines) +
            "\n\nTanyakan detailnya, misalnya 'jadwal hari Senin' atau 'jadwal lab Multimedia'.")


# --- Laboratorium -----------------------------------------------------------------

SOFTWARE_WORDS = ["software", "aplikasi"]
HARDWARE_WORDS = ["hardware", "spesifikasi", "spek", "spec", "processor", "prosesor",
                  "cpu", "ram", "gpu", "vga", "monitor", "storage", "ssd"]


def _lab_detail(lab: dict, user_input: str) -> str:
    nama = lab.get("nama")
    want_sw = mentions(user_input, SOFTWARE_WORDS)
    want_hw = mentions(user_input, HARDWARE_WORDS)
    show_all = not want_sw and not want_hw

    is_riset = lab.get("jenis") == "Riset"
    judul = nama if is_riset else f"Lab {nama}"
    info = [f"kapasitas {lab['kapasitas']} orang" if lab.get("kapasitas") else None,
            f"{lab['jumlah_pc']} PC" if lab.get("jumlah_pc") else None]
    parts = [f"{judul}: " + ", ".join(i for i in info if i) + "." if any(info) else f"{judul}."]

    if not lab.get("hardware") and not lab.get("software"):
        # Ruang riset belum punya data spesifikasi di API -> tampilkan deskripsinya
        if lab.get("deskripsi"):
            parts.append(lab["deskripsi"].strip())
        return "\n\n".join(parts)

    if (want_hw or show_all) and lab.get("hardware"):
        parts.append("Spesifikasi PC:\n" + _bullets(f"{k}: {v}" for k, v in lab["hardware"].items()))
    if (want_sw or show_all) and lab.get("software"):
        parts.append("Software: " + ", ".join(lab["software"]))
    if show_all and lab.get("fasilitas"):
        parts.append("Fasilitas pendukung: " + ", ".join(lab["fasilitas"]))
    return "\n\n".join(parts)


def _laboratorium(user_input: str) -> str:
    labs = kb.section("laboratorium")
    if not labs:
        return NOT_SYNCED.format(bagian="laboratorium")

    lab = detect_lab(user_input, labs)
    if lab:
        return _lab_detail(lab, user_input)

    praktikum = [x for x in labs if x.get("jenis") != "Riset"]
    riset = [x for x in labs if x.get("jenis") == "Riset"]

    parts = [f"ICLabs memiliki {len(praktikum)} laboratorium praktikum:\n" + _bullets(
        f"{x.get('nama')} – kapasitas {x.get('kapasitas') or '?'}, {x.get('jumlah_pc') or '?'} PC"
        for x in praktikum
    )]
    if riset:
        parts.append(f"Serta {len(riset)} ruang riset:\n" + _bullets(
            f"{x.get('nama')} – kapasitas {x.get('kapasitas') or '?'} orang" for x in riset
        ))
    parts.append("Spesifikasi PC dan software berbeda tiap lab. Tanyakan, misalnya "
                 "'spesifikasi lab Data Science' atau 'software di lab Multimedia'.")
    return "\n\n".join(parts)


# --- Aturan -------------------------------------------------------------------------

SANKSI_WORDS = ["sanksi", "hukuman", "merusak", "melanggar", "pelanggaran"]
PAKAIAN_WORDS = ["pakaian", "baju", "seragam", "kemeja", "celana", "rok", "jilbab", "hijab",
                 "rambut", "aksesori", "aksesoris", "kaos kaki", "make up", "dress code"]
PRIA_WORDS = ["pria", "laki", "laki laki", "cowok", "putra"]
WANITA_WORDS = ["wanita", "perempuan", "cewek", "putri", "akhwat"]

# Kata yang diabaikan saat mencari bagian peraturan yang relevan
STOPWORDS = {
    "apa", "apakah", "berapa", "bagaimana", "gimana", "boleh", "bisa", "harus", "ada", "yang",
    "di", "ke", "dan", "atau", "lab", "laboratorium", "saja", "saya", "kalau", "jika", "untuk",
    "dengan", "aturan", "peraturan", "praktikum", "praktikan", "mahasiswa", "tidak", "ini", "itu",
}


def _relevant_sections(user_input: str, sections: list[dict]) -> list[dict]:
    """Pilih bagian peraturan yang paling banyak memuat kata dari pertanyaan"""
    words = [t for t in tokenize(user_input) if t not in STOPWORDS and len(t) >= 4]
    if not words:
        return sections
    scored = []
    for s in sections:
        body = " ".join([s.get("judul") or ""] + (s.get("butir") or []))
        scored.append((sum(mentions(body, [w]) for w in words), s))
    best = max(score for score, _ in scored)
    return [s for score, s in scored if score == best] if best > 0 else sections


def _aturan(user_input: str) -> str:
    if mentions(user_input, SANKSI_WORDS):
        sanksi = kb.section("sanksi")
        if not sanksi:
            return NOT_SYNCED.format(bagian="sanksi")
        return "Sanksi pelanggaran di lab:\n" + _bullets(
            f"{s.get('judul')}: {' '.join(s.get('butir') or [])}" for s in sanksi
        )

    if mentions(user_input, PAKAIAN_WORDS):
        pakaian = kb.get("pakaian")
        if not isinstance(pakaian, dict):
            return NO_INFO
        want_pria, want_wanita = mentions(user_input, PRIA_WORDS), mentions(user_input, WANITA_WORDS)
        show_both = want_pria == want_wanita
        parts = []
        if pakaian.get("pria") and (want_pria or show_both):
            parts.append("Pakaian praktikan pria:\n" + _bullets(pakaian["pria"]))
        if pakaian.get("wanita") and (want_wanita or show_both):
            parts.append("Pakaian praktikan wanita:\n" + _bullets(pakaian["wanita"]))
        return "\n\n".join(parts) or NO_INFO

    peraturan = kb.section("peraturan")
    if not peraturan:
        return NOT_SYNCED.format(bagian="peraturan")
    sections = _relevant_sections(user_input, peraturan)
    parts = [f"{p.get('judul')}:\n{_bullets(p.get('butir') or [])}" for p in sections]
    if len(sections) < len(peraturan):
        return "\n\n".join(parts)
    return ("Peraturan praktikum:\n\n" + "\n\n".join(parts) +
            "\n\nTanyakan juga 'sanksi' atau 'aturan pakaian'.")


# --- Kontak, pimpinan, dokumen -------------------------------------------------------

def _kontak(user_input: str) -> str:
    kontak = kb.section("kontak")
    if not kontak:
        return NOT_SYNCED.format(bagian="kontak")
    return "Kontak ICLabs:\n" + _bullets(f"{k.get('label')}: {k.get('nilai')}" for k in kontak)


def _pimpinan(user_input: str) -> str:
    pimpinan = sorted(kb.section("pimpinan"), key=lambda p: p.get("urutan") or 0)
    if not pimpinan:
        return NOT_SYNCED.format(bagian="pimpinan")
    return "Pimpinan & staf ICLabs:\n" + _bullets(f"{p.get('jabatan')}: {p.get('nama')}" for p in pimpinan)


DOKUMEN_JENIS = {
    "MODUL": ("Modul praktikum", ["modul"]),
    "SOP": ("SOP laboratorium", ["sop", "prosedur"]),
    "FORMAT_PEDOMAN": ("Pedoman format penulisan", ["format", "pedoman", "penulisan", "margin", "sampul"]),
    "FORMAT_UNDUHAN": ("File unduhan", ["logo", "watermark", "template", "panduan", "unduh", "download"]),
}


def _dokumen_line(d: dict) -> str:
    judul = d.get("judul") or "-"
    if d.get("jenis") == "MODUL" and d.get("prodi"):
        judul += f" ({d['prodi']})"
    return f"• {judul}" + (f"\n  {d['url']}" if d.get("url") else "")


def _dokumen(user_input: str) -> str:
    dokumen = kb.section("dokumen")
    if not dokumen:
        return NOT_SYNCED.format(bagian="dokumen")

    wanted = [jenis for jenis, (_, words) in DOKUMEN_JENIS.items() if mentions(user_input, words)]
    jenis_list = wanted or list(DOKUMEN_JENIS)

    parts = []
    for jenis in jenis_list:
        rows = [d for d in dokumen if d.get("jenis") == jenis]
        course = detect_course(user_input, (d.get("mata_kuliah") for d in rows))
        if course:
            rows = [d for d in rows if d.get("mata_kuliah") == course]
        if rows:
            parts.append(f"{DOKUMEN_JENIS[jenis][0]}:\n" + "\n".join(_dokumen_line(d) for d in rows))
    if not parts:
        return "Maaf, dokumen yang Anda cari belum tersedia."
    return "\n\n".join(parts)


# --- Asisten ----------------------------------------------------------------------------
# Privasi: hanya data yang juga tampil publik di website ICLabs (nama, prodi, angkatan,
# jenjang, keahlian, jadwal tugas). Sengaja TIDAK ada fitur "sedang di mana sekarang".

SKILL_TRIGGERS = ["keahlian", "ahli", "jago", "menguasai", "spesialis", "bidang"]
SKILL_SYNONYMS = {
    "jaringan": ["network"], "keamanan": ["cyber", "security"], "desain": ["design"],
    "video": ["video"], "foto": ["photo"], "fotografi": ["photo"], "database": ["database"],
    "basis": ["database"], "android": ["mobile"], "server": ["server"], "ai": ["artificial intelligence"],
    "kecerdasan": ["artificial intelligence"], "mesin": ["machine learning"], "ml": ["machine learning"],
    "mikrokontroler": ["microcontroller"], "uiux": ["ui/ux"], "ui": ["ui/ux"], "ux": ["ui/ux"],
}
_SKILL_STOP = STOPWORDS | {"siapa", "asisten", "aslab", "kak", "punya", "yang", "orang", "mana",
                           "ada", "saja", "lab", "bisa"} | set(SKILL_TRIGGERS)


def _name_lookup() -> dict:
    return {p["id"]: p["nama"] for p in kb.section("asisten") if p.get("id") is not None and p.get("nama")}


def _pretty(name: str | None) -> str:
    """Sebagian nama di API ditulis huruf kapital semua -> "Nama Seperti Ini" """
    name = (name or "-").strip()
    return name.title() if name.isupper() else name


def _display_name(a: dict, names: dict) -> str:
    """Nama dari direktori asisten bila ada (lebih rapi daripada nama di jadwal)"""
    return _pretty(names.get(a.get("id")) or a.get("nama"))


def _assistants_of(j: dict, names: dict) -> str:
    people = [f"{_display_name(a, names)} ({a.get('peran')})" for a in j.get("asisten") or []]
    return "  Asisten: " + ", ".join(people) if people else "  Asisten: belum ditentukan"


def _is_assigned(j: dict, person: dict) -> bool:
    for a in j.get("asisten") or []:
        if person.get("id") is not None and a.get("id") == person.get("id"):
            return True
        if (a.get("nama") or "").strip().lower() == (person.get("nama") or "").strip().lower():
            return True
    return False


def _peran_of(j: dict, person: dict) -> str:
    for a in j.get("asisten") or []:
        if a.get("id") == person.get("id") or (a.get("nama") or "").lower() == (person.get("nama") or "").lower():
            return a.get("peran") or ""
    return ""


def _asisten_profile(person: dict, user_input: str) -> str:
    info = [person.get("jenjang"),
            f"{person['prodi']} angkatan {person['angkatan']}" if person.get("prodi") and person.get("angkatan") else None,
            f"asisten sejak {person['mulai_asisten']}" if person.get("mulai_asisten") else None]
    parts = [f"{_pretty(person.get('nama'))} – " + ", ".join(i for i in info if i) + "."]
    if person.get("keahlian"):
        parts.append("Keahlian: " + ", ".join(person["keahlian"]))
    if person.get("koordinator_lab"):
        parts.append("Koordinator lab: " + ", ".join(person["koordinator_lab"]))

    rows = [j for j in kb.section("jadwal") if _is_assigned(j, person)]
    hari = detect_day(user_input)
    if hari:
        rows = [j for j in rows if j.get("hari") == hari]
    label = f" hari {hari}" if hari else ""
    if rows:
        lines = "\n".join(f"{_jadwal_line(j, show_day=not hari)} ({_peran_of(j, person)})"
                          for j in sorted(rows, key=_sort_key))
        parts.append(f"Bertugas di {len(rows)} sesi praktikum{label}:\n{lines}")
    else:
        parts.append(f"Tidak ada jadwal tugas praktikum{label}.")
    return "\n\n".join(parts)


def _skill_terms(user_input: str) -> list[str]:
    terms = []
    for t in tokenize(user_input):
        if t in _SKILL_STOP or len(t) < 2:
            continue
        terms.extend(SKILL_SYNONYMS.get(t, [t]))
    return terms


def _asisten_by_skill(user_input: str, directory: list[dict]) -> str:
    terms = _skill_terms(user_input)
    if not terms:
        return "Sebutkan bidangnya, misalnya 'asisten yang ahli Python' atau 'asisten keahlian jaringan'."
    found = []
    for p in directory:
        cocok = [k for k in p.get("keahlian") or [] if any(term in k.lower() for term in terms)]
        if cocok:
            found.append(f"{_pretty(p.get('nama'))} ({', '.join(cocok)})")
    filled = sum(1 for p in directory if p.get("keahlian"))
    note = f"\n\nCatatan: baru {filled} dari {len(directory)} asisten yang mengisi data keahlian."
    if not found:
        return f"Maaf, belum ada asisten dengan keahlian '{' '.join(terms)}' yang tercatat.{note}"
    return f"Asisten dengan keahlian terkait ({len(found)} orang):\n" + _bullets(found) + note


def _asisten_summary(directory: list[dict]) -> str:
    per_jenjang = defaultdict(list)
    for p in directory:
        per_jenjang[p.get("jenjang") or "Lainnya"].append(_pretty(p.get("nama")))
    parts = [f"ICLabs memiliki {len(directory)} asisten aktif."]
    for jenjang in sorted(per_jenjang):
        names = sorted(n for n in per_jenjang[jenjang] if n)
        parts.append(f"{jenjang} ({len(names)}):\n" + _bullets(names))
    koordinator = kb.section("koordinator_asisten")
    if koordinator:
        parts.append(_bullets(f"{k.get('jabatan')}: {k.get('nama')}" for k in koordinator))
    parts.append("Tanyakan, misalnya 'siapa asisten Sistem Operasi kelas A2', "
                 "'jadwal kak <nama>', atau 'asisten yang ahli Python'.")
    return "\n\n".join(parts)


def _asisten(user_input: str) -> str:
    directory = kb.section("asisten")
    jadwal = kb.section("jadwal")
    if not directory and not jadwal:
        return NOT_SYNCED.format(bagian="asisten")

    if mentions(user_input, ["koordinator asisten"]):
        koordinator = kb.section("koordinator_asisten")
        lab_koord = [f"Koordinator lab {lab}: {_pretty(p.get('nama'))}"
                     for p in directory for lab in p.get("koordinator_lab") or []]
        rows = [f"{k.get('jabatan')}: {k.get('nama')}" for k in koordinator] + lab_koord
        return ("Koordinator asisten ICLabs:\n" + _bullets(rows)) if rows else NO_INFO

    people = detect_people(user_input, directory)
    if len(people) > 1:
        return ("Ada beberapa asisten dengan nama tersebut:\n" + _bullets(_pretty(p.get("nama")) for p in people) +
                "\n\nSebutkan nama lengkapnya.")
    if people:
        return _asisten_profile(people[0], user_input)

    if mentions(user_input, SKILL_TRIGGERS):
        return _asisten_by_skill(user_input, directory)

    rows, label, hari, lab = _filter_jadwal(user_input, jadwal)
    if label:
        if not rows:
            return f"Tidak ada jadwal praktikum {label}."
        names = _name_lookup()
        lines = "\n".join(f"{_jadwal_line(j, show_day=not hari, show_lab=not lab)}\n{_assistants_of(j, names)}"
                          for j in sorted(rows, key=_sort_key))
        return f"Asisten praktikum {label} ({len(rows)} sesi):\n{lines}"

    if not directory:
        return NOT_SYNCED.format(bagian="asisten")
    return _asisten_summary(directory)


# Kategori baru cukup ditambahkan di sini (dan keyword-nya di matcher.KEYWORDS)
HANDLERS = {
    "jadwal": _jadwal,
    "laboratorium": _laboratorium,
    "aturan": _aturan,
    "kontak": _kontak,
    "pimpinan": _pimpinan,
    "dokumen": _dokumen,
    "asisten": _asisten,
}


def is_answered(category: str | None, response: str) -> bool:
    """
    Untuk statistik log pertanyaan: False jika bot tidak paham, data belum tersinkron,
    atau terjadi error. Semua jawaban "gagal" diawali "Maaf".
    """
    return category is not None and not response.startswith(("Maaf", "Error:"))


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
        return handler(user_input)

    except Exception as e:
        logger.error(f"Unexpected error dalam generate_response: {e}", exc_info=True)
        return "Maaf, terjadi kesalahan. Silakan coba lagi."
