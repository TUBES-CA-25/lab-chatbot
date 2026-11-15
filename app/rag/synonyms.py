"""
Kamus sinonim untuk perluasan query (query expansion) retriever BM25.

BM25 hanya mencocokkan kata yang SAMA. Mahasiswa sering memakai kata sehari-hari
("telat", "hp", "cewek", "edit video") yang tidak muncul di data ICLabs ("toleransi
keterlambatan", "handphone", "wanita", "Adobe Premiere Pro"). Kamus ini menambahkan kata
dari data ke query, dengan bobot lebih rendah daripada kata asli user.

Aturan menulis entri:
- Kunci: kata/frasa yang mungkin diketik user (huruf kecil). Akhiran -nya/-lah/-kah ikut cocok.
- Nilai: kata yang BENAR-BENAR ada di data (cek isi chunk), bukan sinonim bebas.
- Tambah entri dari log pertanyaan nyata, bukan dari tebakan.
"""
import re
from functools import lru_cache
from typing import Callable

from app.rag.text import analyze

# Bobot kata hasil perluasan relatif terhadap kata asli user (1.0)
EXPANSION_WEIGHT = 0.7

SYNONYMS: dict[str, str] = {
    # --- Peraturan: waktu & kehadiran ---
    "telat": "terlambat toleransi keterlambatan",
    "ngaret": "terlambat toleransi keterlambatan",
    "berapa lama": "durasi menit sesi",
    "lama praktikum": "durasi menit sesi",
    "absen": "kehadiran pertemuan",
    "absensi": "kehadiran pertemuan",
    "presensi": "kehadiran pertemuan",
    "datang": "kehadiran pertemuan",
    "ujian akhir": "uas",
    "ujian": "uas",
    "final": "uas",
    # --- Peraturan: larangan ---
    "makan": "makanan larangan",
    "ngemil": "makanan larangan",
    "jajan": "makanan larangan",
    "snack": "makanan larangan",
    "minum": "minuman larangan",
    "hp": "handphone",
    "ponsel": "handphone",
    "gawai": "handphone",
    "gadget": "handphone",
    "rokok": "merokok",
    "vape": "merokok",
    "usb": "flashdisk penyimpanan eksternal",
    "fd": "flashdisk penyimpanan eksternal",
    "berisik": "tenang tertib sopan",
    "ribut": "tenang tertib sopan",
    # --- Sanksi ---
    "rusak": "merusak kerusakan sanksi mengganti",
    "hukuman": "sanksi",
    "denda": "sanksi mengganti",
    "konsekuensi": "sanksi",
    "melanggar": "sanksi pelanggaran",
    # --- Kontak & lokasi ---
    "hubungi": "kontak whatsapp email",
    "dihubungi": "kontak whatsapp email",
    "cp": "kontak whatsapp",
    "contact": "kontak whatsapp email",
    "wa": "whatsapp kontak",
    "nomor": "whatsapp kontak",
    "telepon": "whatsapp kontak",
    "telpon": "whatsapp kontak",
    "alamat": "lokasi kontak",
    "letak": "lokasi",
    "gedung": "lokasi",
    "surel": "email",
    # --- Pakaian ---
    "cewek": "wanita perempuan",
    "cewe": "wanita perempuan",
    "mahasiswi": "wanita perempuan",
    "akhwat": "wanita perempuan",
    "cowok": "pria laki-laki",
    "cowo": "pria laki-laki",
    "ikhwan": "pria laki-laki",
    "baju": "pakaian kemeja",
    "seragam": "pakaian kemeja",
    "outfit": "pakaian",
    "dress code": "pakaian",
    "dresscode": "pakaian",
    "hijab": "jilbab",
    "kerudung": "jilbab",
    "gondrong": "rambut panjang",
    "makeup": "make up",
    # --- Laboratorium: software & kebutuhan ---
    "edit video": "adobe premiere after effects",
    "ngedit video": "adobe premiere after effects",
    "video editing": "adobe premiere after effects",
    "desain grafis": "adobe photoshop illustrator",
    "edit foto": "adobe photoshop",
    "ngoding": "visual studio code netbeans",
    "coding": "visual studio code netbeans",
    "jaringan": "network cisco packet tracer",
    "arduino": "microcontroller arduino",
    "mikrokontroler": "microcontroller",
    "mikrokontroller": "microcontroller",
    "robot": "microcontroller arduino",
    "android": "android studio emulator",
    "database": "mysql workbench",
    "basis data": "mysql workbench",
    "vm": "virtualbox",
    "virtual machine": "virtualbox",
    # --- Laboratorium: hardware & kapasitas ---
    "spek": "spesifikasi hardware",
    "prosesor": "processor",
    "kartu grafis": "gpu vga",
    "muat": "kapasitas orang",
    "daya tampung": "kapasitas",
    "penelitian": "riset research",
    "skripsi": "riset research penelitian",
    "tugas akhir": "riset research penelitian",
    # --- Dokumen ---
    "template": "format pedoman penulisan laporan",
    "format laporan": "format pedoman penulisan laporan",
    "panduan": "pedoman buku panduan",
    "materi": "modul",
    "prosedur": "sop",
    "logo": "unduhan logo",
    # --- Pimpinan & asisten ---
    "kalab": "kepala lab",
    "ketua": "kepala",
    "admin lab": "laboran",
    "jago": "keahlian",
    "ahli": "keahlian",
    "skill": "keahlian",
    "menguasai": "keahlian",
}


@lru_cache(maxsize=4)
def _patterns(analyzer: Callable[[str], list[str]] = analyze) -> list[tuple[re.Pattern, list[str]]]:
    # frasa terpanjang dicek dulu ("edit video" sebelum "video")
    out = []
    for key in sorted(SYNONYMS, key=len, reverse=True):
        pat = re.compile(rf"(?<![a-z0-9]){re.escape(key)}(?:nya|lah|kah)?(?![a-z0-9])")
        out.append((pat, analyzer(SYNONYMS[key])))
    return out


def expand(query: str, analyzer: Callable[[str], list[str]] = analyze) -> dict[str, float]:
    """
    Query -> {term: bobot}. Kata asli user berbobot 1.0 (dijumlah jika berulang);
    kata dari kamus sinonim berbobot EXPANSION_WEIGHT dan tidak menimpa kata asli.
    """
    weights: dict[str, float] = {}
    for term in analyzer(query):
        weights[term] = weights.get(term, 0.0) + 1.0
    text = query.lower()
    for pat, terms in _patterns(analyzer):
        if pat.search(text):
            for term in terms:
                weights.setdefault(term, EXPANSION_WEIGHT)
    return weights
