"""
Data untuk eksperimen klasifikasi intent (docs/pengujian/10-klasifikasi-intent.md).

Tiga sumber:
  1. synthetic(): pertanyaan sintetis dari templat + slot (nama lab, hari, mata kuliah, nama
     asisten dari data/knowledge_base.json), ditambah variasi gaya chat (singkatan, typo,
     partikel "kak", "min", "dong").
  2. log_labeled(): pertanyaan unik dari log production/pengembangan (data/questions/*.jsonl)
     yang diberi label manual di data/questions/intent_labels.jsonl. File ini ikut di-gitignore
     karena berisi pertanyaan pengguna.
  3. test_cases(): set uji buatan yang terpisah dari templat sintetis, yaitu 42 pertanyaan uji
     retrieval (docs/pengujian/04) yang dipetakan ke kategori, 18 pertanyaan di luar topik
     (docs/pengujian/09), dan pertanyaan "jebakan": di luar topik tetapi mengandung keyword lab.

Label: 7 kategori matcher + "greeting" + "lainnya" (di luar topik / terlalu samar).
"jadwal kak X" diberi label asisten, sesuai TIE_BREAKS di app/services/matcher.py.
"""
import json
import random
import re
from pathlib import Path

LABELS = ["jadwal", "laboratorium", "aturan", "kontak", "pimpinan", "dokumen", "asisten",
          "greeting", "lainnya"]

LABEL_FILE = Path("data/questions/intent_labels.jsonl")

DAYS = ["senin", "selasa", "rabu", "kamis", "jumat", "sabtu"]

# --- Templat sintetis ------------------------------------------------------------------------
# {lab} {hari} {mk} {nama} diisi dari data. Templat sengaja ditulis TANPA melihat ulang set uji.

TEMPLATES = {
    "jadwal": [
        "jadwal {hari}", "jadwal praktikum hari {hari}", "jadwal lab {lab}",
        "jadwal lab {lab} hari {hari}", "hari {hari} lab {lab} ada kelas apa",
        "praktikum {mk} jam berapa", "kapan praktikum {mk}", "{mk} praktikumnya hari apa",
        "jam berapa lab buka", "lab tutup jam berapa", "jam operasional lab",
        "lab buka hari sabtu gak", "besok ada praktikum apa aja", "hari ini lab {lab} dipakai kelas apa",
        "sesi praktikum ada berapa", "jam istirahat lab kapan", "lab libur hari apa",
        "sekarang lab {lab} kosong gak", "jadwal kelas {mk}", "mau liat jadwal praktikum",
        "jadwal minggu ini", "praktikum {mk} di lab mana", "lusa ada praktikum apa",
        "jam berapa sesi pertama mulai", "kelas {mk} mulai jam berapa sampai jam berapa",
        "jadwal pemakaian lab {lab}", "lab {lab} dipakai hari apa saja",
        "ada jadwal praktikum hari {hari}?", "cek jadwal {mk}", "{hari} ini ada praktikum ga",
        "jam masuk praktikum", "waktu praktikum {mk}", "jdwl lab {lab}", "jadwal {mk} kelas a",
    ],
    "laboratorium": [
        "spesifikasi pc lab {lab}", "lab {lab} pakai prosesor apa", "ram komputer di lab {lab} berapa",
        "software apa saja di lab {lab}", "lab {lab} ada aplikasi apa", "daftar lab",
        "lab apa saja yang ada", "ada berapa lab", "kapasitas lab {lab}", "lab {lab} muat berapa orang",
        "jumlah pc di lab {lab}", "fasilitas lab {lab}", "gpu di lab {lab} apa",
        "lab yang ada gpu nya", "lab {lab}", "info lab {lab}", "lab {lab} itu untuk apa",
        "lab mana yang komputernya paling bagus", "lab untuk belajar desain grafis",
        "lab yang ada software pemrograman", "lab {lab} ada proyektor gak", "monitor lab {lab} ukuran berapa",
        "storage pc lab {lab}", "ruangan lab {lab} kayak gimana", "lab untuk penelitian",
        "lab mana yang cocok buat machine learning", "lab yang cocok untuk jaringan",
        "spek komputer lab", "hardware lab {lab}", "lab {lab} masih aktif?", "ruang riset ada berapa",
        "deskripsi lab {lab}", "lab yang ada mikrokontroler", "lab buat bikin startup",
    ],
    "aturan": [
        "aturan lab", "peraturan praktikum apa saja", "tata tertib praktikum", "boleh makan di lab gak",
        "boleh minum di dalam lab?", "boleh bawa makanan ke lab", "pakaian praktikum apa",
        "aturan pakaian laki laki", "aturan pakaian perempuan", "harus pakai kemeja?",
        "boleh pakai kaos?", "boleh pakai sandal ke lab", "rambut gondrong boleh?",
        "jilbab harus warna apa", "seragam praktikum", "kalau terlambat gimana",
        "toleransi terlambat berapa menit", "telat 10 menit masih bisa masuk?",
        "berapa kali boleh tidak hadir", "syarat ikut ujian praktikum", "minimal kehadiran praktikum",
        "kalau absen lebih dari 3 kali", "sanksi kalau melanggar", "hukuman merusak pc lab",
        "apa yang dilarang di lab", "larangan di lab", "etika di lab", "boleh main game di lab?",
        "kalau ketahuan nyontek gimana", "praktikum berapa jam", "durasi praktikum",
        "boleh izin tidak hadir?", "kalau sakit tidak ikut praktikum", "aturan pakai rok",
        "harus sopan sama asisten", "boleh pindah tempat duduk?", "boleh colok flashdisk ke pc lab",
    ],
    "kontak": [
        "kontak lab", "nomor wa lab", "nomor whatsapp iclabs", "email lab apa", "alamat lab di mana",
        "lokasi lab", "lab ada di gedung apa", "lantai berapa lab nya", "cara menghubungi lab",
        "mau tanya ke admin lab lewat mana", "instagram lab apa", "contact person lab",
        "telepon lab", "nomor admin", "lab di mana ya", "dimana letak iclabs", "hubungi siapa kalau ada masalah",
        "kirim email ke lab", "link kontak lab", "kantor lab di mana", "minta nomor lab dong",
        "akun sosmed lab", "cara ke lab dari gerbang", "lab fikom di gedung mana",
    ],
    "pimpinan": [
        "siapa kepala lab", "kepala laboratorium siapa", "pimpinan lab", "struktur organisasi lab",
        "siapa koordinator lab", "laboran lab siapa", "teknisi lab siapa", "siapa penanggung jawab lab",
        "manajemen lab", "pengelola lab siapa saja", "ketua lab siapa", "kepala lab {lab} siapa",
        "siapa yang mengelola lab", "pejabat lab", "kepala lab komputasi", "siapa dosen pengelola lab",
        "struktur pimpinan iclabs", "siapa atasan asisten lab", "kalau mau ketemu kepala lab",
        "siapa kepala laboratorium komputer",
    ],
    "dokumen": [
        "modul {mk}", "download modul praktikum", "unduh modul {mk}", "modul praktikum ada di mana",
        "format laporan praktikum", "template laporan", "cara menulis laporan praktikum",
        "sop lab", "prosedur peminjaman ruangan", "pedoman praktikum", "panduan praktikum",
        "dokumen lab", "logo umi untuk sampul", "watermark laporan", "margin laporan berapa",
        "sampul laporan praktikum", "font laporan apa", "file panduan penulisan", "link modul {mk}",
        "minta modul {mk} dong", "contoh laporan praktikum", "format penulisan laporan akhir",
        "sop kalau komputer rusak", "prosedur lapor kerusakan", "file template word laporan",
        "modul {mk} versi terbaru", "lembar kerja praktikum",
    ],
    "asisten": [
        "siapa asisten {mk}", "asisten praktikum {mk}", "daftar asisten lab", "ada berapa asisten",
        "kak {nama}", "{nama}", "kak {nama} asisten apa", "jadwal kak {nama}", "kak {nama} ngajar apa",
        "{nama} keahliannya apa", "asisten yang jago {skill}", "asisten yang bisa {skill}",
        "siapa asisten yang ahli {skill}", "koordinator asisten siapa", "kak {nama} angkatan berapa",
        "kak {nama} prodi apa", "asisten kelas {mk}", "aslab {mk} siapa", "siapa aslab lab {lab}",
        "info asisten {nama}", "asisten yang ngajar {mk}", "kak {nama} sudah berapa lama jadi asisten",
        "kak {nama} pegang lab apa", "asisten lab {lab}", "{nama} jadwalnya kapan",
    ],
    "greeting": [
        "halo", "hai", "hai kak", "halo min", "selamat pagi", "selamat siang", "selamat sore",
        "selamat malam", "assalamualaikum", "pagi kak", "permisi", "terima kasih", "makasih ya",
        "makasih kak", "thanks", "ok terima kasih", "oke siap", "hello", "hi bot", "hai bot apa kabar",
        "malam min", "terimakasih infonya", "mantap makasih", "sip", "halo selamat pagi",
    ],
    "lainnya": [
        "siapa presiden pertama indonesia", "cara membuat kopi", "rekomendasi lagu", "berapa harga iphone",
        "ceritakan lelucon", "kamu siapa", "kamu bisa apa", "apa kabar dunia", "bantu kerjakan pr saya",
        "cara daftar kkn", "nilai ukt saya berapa", "kapan libur semester", "jadwal kereta ke jakarta",
        "jam buka kantin", "aturan main catur", "kontak dosen pembimbing saya", "modul ajar sd",
        "kepala desa siapa", "spesifikasi laptop gaming terbaik", "asisten virtual google",
        "jadwal bioskop hari ini", "berapa suhu hari ini", "dimana beli pulsa", "nomor rumah sakit terdekat",
        "lab", "praktikum", "info", "tanya", "kak", "asdf", "tes", "test 123", "hmm", "apa", "kenapa",
        "saya bingung", "aku capek", "bosan", "coba", "p", "jadi gimana", "mau nanya dong",
        "nilai praktikum saya", "cara bayar spp", "beasiswa kip", "jadwal sholat jumat",
        "harga laptop murah", "resep ayam goreng", "film terbaru", "skor bola semalam",
        "translate ke bahasa inggris", "buatkan puisi", "jelaskan teori relativitas", "cara install python",
        "error python saya kenapa", "wifi kampus passwordnya apa", "cara login siakad",
        "pengumuman wisuda", "jadwal krs", "ruang kuliah 301 di mana", "dosen wali saya siapa",
    ],
}

SKILLS = ["jaringan", "web", "mobile", "machine learning", "desain", "iot", "database", "python",
          "android", "ui ux", "data science", "networking", "pemrograman"]

# Gaya chat: dipakai acak pada sebagian contoh
ABBREV = {"tidak": "gak", "berapa": "brp", "gimana": "gmn", "bagaimana": "gmn", "dimana": "dmn",
          "di mana": "dmn", "yang": "yg", "untuk": "utk", "sudah": "udh", "praktikum": "prak",
          "jadwal": "jdwl", "komputer": "komp", "terima kasih": "makasih", "saja": "aja"}
PREFIX = ["", "", "", "kak ", "min ", "permisi ", "mau tanya ", "maaf kak "]
SUFFIX = ["", "", "", "?", " ya", " dong", " kak", " min", "??", " nih"]


def _slots(kb_data: dict) -> dict[str, list[str]]:
    labs = [l["nama"] for l in kb_data.get("laboratorium", []) if l.get("nama")]
    mks = sorted({j["mata_kuliah"] for j in kb_data.get("jadwal", []) if j.get("mata_kuliah")})
    mks += [d["mata_kuliah"] for d in kb_data.get("dokumen", []) if d.get("mata_kuliah")]
    names = []
    for a in kb_data.get("asisten", []):
        parts = [p for p in re.findall(r"[A-Za-z]+", a.get("nama", "")) if len(p) >= 3]
        if parts:
            names.append(parts[0] if parts[0].lower() not in {"muh", "muhammad", "andi", "nur"} else
                         " ".join(parts[:2]))
    return {"lab": labs or ["multimedia"], "mk": sorted(set(mks)) or ["basis data"],
            "nama": names or ["budi"], "hari": DAYS, "skill": SKILLS}


def _typo(word: str, rng: random.Random) -> str:
    if len(word) < 5:
        return word
    i = rng.randrange(1, len(word) - 1)
    op = rng.choice(["hapus", "tukar", "ganda"])
    if op == "hapus":
        return word[:i] + word[i + 1:]
    if op == "tukar":
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    return word[:i] + word[i] + word[i:]


def _stylize(text: str, rng: random.Random) -> str:
    if rng.random() < 0.3:
        for full, short in ABBREV.items():
            if full in text and rng.random() < 0.6:
                text = text.replace(full, short)
    if rng.random() < 0.15:
        words = text.split()
        j = rng.randrange(len(words))
        words[j] = _typo(words[j], rng)
        text = " ".join(words)
    text = rng.choice(PREFIX) + text + rng.choice(SUFFIX)
    if rng.random() < 0.2:
        text = text[:1].upper() + text[1:]
    return text.strip()


def synthetic(kb_data: dict, per_label: int = 120, seed: int = 13) -> list[tuple[str, str]]:
    """Contoh sintetis (teks, label), per_label contoh unik per kategori jika memungkinkan"""
    rng = random.Random(seed)
    slots = _slots(kb_data)
    out = []
    for label, templates in TEMPLATES.items():
        seen = set()
        # Setiap templat dipakai minimal sekali dalam bentuk aslinya
        for t in templates:
            text = re.sub(r"\{(\w+)\}", lambda m: rng.choice(slots[m.group(1)]).lower(), t)
            seen.add(text)
        attempts = 0
        while len(seen) < per_label and attempts < per_label * 20:
            attempts += 1
            t = rng.choice(templates)
            text = re.sub(r"\{(\w+)\}", lambda m: rng.choice(slots[m.group(1)]).lower(), t)
            seen.add(_stylize(text, rng))
        out += [(text, label) for text in sorted(seen)]
    rng.shuffle(out)
    return out


def log_labeled(path: Path = LABEL_FILE) -> list[tuple[str, str]]:
    """Pertanyaan log berlabel manual; kosong jika file label belum ada"""
    if not path.exists():
        return []
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [(r["pertanyaan"], r["label"]) for r in rows if r.get("label") in LABELS]


# --- Set uji buatan (tidak dipakai untuk latihan) --------------------------------------------

OFF_TOPIC = [  # sama dengan docs/pengujian/09
    "siapa presiden indonesia", "cara masak nasi goreng", "resep kue", "rekomendasi film bagus",
    "apa itu machine learning", "harga laptop gaming", "saya sedih", "berapa biaya kuliah di umi",
    "bukan itu maksud saya", "tolong buatkan tugas saya", "asdfgh", "lab", "praktikum", "info dong",
    "siapa pacar kamu", "cara daftar beasiswa", "parkir motor di mana", "jam buka perpustakaan",
]

# Di luar topik tetapi mengandung keyword matcher: titik lemah rule-based
TRAPS = [
    "kapan wisuda", "cuaca hari ini", "jadwal pertandingan timnas", "jam berapa sekarang di jepang",
    "aturan lalu lintas", "kontak pemadam kebakaran", "kepala sekolah sma saya", "modul kampus mengajar",
    "spesifikasi hp samsung terbaru", "boleh minta resep martabak", "ketua bem siapa",
    "nomor rekening pembayaran ukt", "format surat lamaran kerja", "asisten rumah tangga",
    "libur nasional bulan depan", "aplikasi edit foto yang bagus",
]

# Sapaan & penutup: tidak ada di set uji retrieval
GREETINGS_TEST = ["selamat pagi kak", "halo admin", "makasih banyak infonya", "assalamualaikum kak",
                  "oke makasih min", "hai, selamat siang"]


def test_cases(chunks) -> list[tuple[str, str, str]]:
    """(grup, teks, label) dari set uji retrieval + di luar topik + jebakan + sapaan"""
    from app.rag.fallback import SECTION_CATEGORY
    from experiments.retrieval_compare import build_cases

    out = []
    for case in build_cases(chunks):
        sections = [c.section for c in chunks if case.gold(c)]
        # "jadwal kak X": chunk benar bisa jadwal atau asisten; matcher memilih asisten.
        # Kode kelas ("TI_SO-2") juga muncul di chunk asisten, tetapi maksudnya jadwal.
        if case.question.startswith("jadwal kak"):
            label = "asisten"
        else:
            other = [s for s in sections if s != "asisten"]
            label = SECTION_CATEGORY[(other or sections)[0]]
        out.append((f"topik:{case.group}", case.question, label))
    out += [("luar topik", q, "lainnya") for q in OFF_TOPIC]
    out += [("jebakan", q, "lainnya") for q in TRAPS]
    out += [("sapaan", q, "greeting") for q in GREETINGS_TEST]
    return out
