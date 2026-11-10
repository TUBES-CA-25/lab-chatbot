"""
Responder: menyusun teks jawaban bot berdasarkan kategori + knowledge base.
"""
from collections import defaultdict

from app.core.logger import logger
from app.services import knowledge_base as kb
from app.services.entities import HARI, detect_course, detect_day, detect_lab, resolve_lab_or_course
from app.services.matcher import mentions, tokenize, validate_input

NO_INFO = "Maaf, saya tidak memiliki informasi tentang pertanyaan Anda."
NOT_SYNCED = ("Maaf, data {bagian} belum tersedia. Sinkronisasi dengan API ICLabs "
              "belum berhasil, silakan coba lagi nanti.")
SUGGESTION = ("Coba tanyakan tentang: jadwal praktikum, laboratorium & spesifikasi PC, "
              "peraturan & sanksi, aturan pakaian, modul/SOP, pimpinan, atau kontak lab.")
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


def _jadwal(user_input: str) -> str:
    jadwal = kb.section("jadwal")
    if not jadwal:
        return NOT_SYNCED.format(bagian="jadwal")

    hari = detect_day(user_input)
    lab = detect_lab(user_input, kb.section("laboratorium"))
    course = detect_course(user_input, (j.get("mata_kuliah") for j in jadwal))
    lab, course = resolve_lab_or_course(user_input, lab, course)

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

    if filters:
        label = " ".join(filters)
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


# Kategori baru cukup ditambahkan di sini (dan keyword-nya di matcher.KEYWORDS)
HANDLERS = {
    "jadwal": _jadwal,
    "laboratorium": _laboratorium,
    "aturan": _aturan,
    "kontak": _kontak,
    "pimpinan": _pimpinan,
    "dokumen": _dokumen,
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
