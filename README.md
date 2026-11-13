# Chatbot ICLabs FIKOM UMI

Chatbot informasi Laboratorium ICLabs FIKOM UMI. Chatbot ini menjawab pertanyaan
mahasiswa tentang jadwal praktikum, laboratorium dan spesifikasi PC, peraturan dan
sanksi, aturan pakaian, modul/SOP, asisten lab, pimpinan, dan kontak lab.

Datanya diambil otomatis dari **API pusat ICLabs** (`https://iclabs.fikom.umi.ac.id/api/v1/sumber-daya`),
jadi jawaban chatbot selalu mengikuti data terbaru di sistem ICLabs.

- **Backend:** FastAPI (Python 3.12)
- **Pemahaman pertanyaan:** rule-based (keyword, imbuhan bahasa Indonesia, toleransi typo dengan RapidFuzz)
- **Tampilan:** Web Component `<iclabs-chatbot>` (Preact + TypeScript + Vite + Tailwind v4) di `web/`,
  bisa sebagai halaman penuh atau widget melayang di website ICLabs
- **Produksi:** `https://iclabs.fikom.umi.ac.id/chatbot/`, panduan di [docs/deploy.md](docs/deploy.md)
- **Pengumpulan pertanyaan:** pertanyaan disimpan tanpa identitas sebagai data evaluasi, lihat
  [docs/plan-pengumpulan-pertanyaan.md](docs/plan-pengumpulan-pertanyaan.md)
- **Rencana pengembangan:** mode hybrid dengan LLM, lihat [docs/plan-hybrid-rag.md](docs/plan-hybrid-rag.md)

---

## Daftar isi

- [Menjalankan proyek](#menjalankan-proyek)
- [Struktur folder](#struktur-folder)
- [Cara kerja](#cara-kerja)
- [Sumber data](#sumber-data)
- [API](#api)
- [Konfigurasi](#konfigurasi)
- [Testing](#testing)
- [Menambah atau mengubah pengetahuan bot](#menambah-atau-mengubah-pengetahuan-bot)
- [Keterbatasan](#keterbatasan)

---

## Menjalankan proyek

### Setup pertama kali

```powershell
git clone https://github.com/<pemilik>/lab-chatbot.git
cd lab-chatbot
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
```

### Menjalankan server

```powershell
.venv\Scripts\activate
uvicorn app.main:app --reload
```

| Alamat | Isi |
|---|---|
| http://127.0.0.1:8000 | Tampilan chatbot |
| http://127.0.0.1:8000/docs | Dokumentasi API interaktif (Swagger) |
| http://127.0.0.1:8000/api/health | Status server dan waktu sync data terakhir |

Saat server menyala, data langsung disinkron dari API ICLabs di background, lalu
diulang setiap 60 menit. Server bisa langsung melayani request memakai data sync terakhir.

### Frontend (`web/`)

Tampilan dibuat dengan **Preact + TypeScript + Vite + Tailwind CSS v4** sebagai satu
Web Component `<iclabs-chatbot>`. Warna, font, dan mode siang/malam mengikuti website
ICLabs (Sumber Daya). Lihat [bagian Frontend](#frontend) untuk detailnya.

```powershell
cd web
npm install          # sekali saja
npm run dev          # http://localhost:5173, request /api diteruskan ke backend :8000
npm run build        # hasil di web/dist, otomatis disajikan backend di "/"
```

Jalankan backend (`uvicorn app.main:app --reload`) di terminal lain saat `npm run dev`.
Jika `web/dist` belum ada, backend menyajikan tampilan lama di `view/`.

### Sync data manual

```powershell
python -m app.services.sync
```

Contoh output:

```
jadwal        64
laboratorium  10
pimpinan      6
asisten       41
koordinator_asisten 1
peraturan     3
sanksi        3
kontak        3
dokumen       15
```

---

## Struktur folder

```
lab-chatbot/
├── app/
│   ├── main.py                  # merakit aplikasi: middleware, router, error handler, sync background
│   ├── core/
│   │   ├── config.py            # Settings dari .env (pydantic-settings)
│   │   └── logger.py
│   ├── api/
│   │   ├── deps.py              # dependency: rate limiter, session id
│   │   └── routes/
│   │       ├── chat.py          # /api/chat, /api/history
│   │       └── health.py        # /api/health
│   ├── schemas/                 # bentuk data request/response (Pydantic)
│   ├── integrations/
│   │   └── iclabs.py            # client API pusat ICLabs + normalisasi data
│   ├── services/
│   │   ├── sync.py              # sinkronisasi API ke data/knowledge_base.json
│   │   ├── knowledge_base.py    # memuat data ke memori
│   │   ├── matcher.py           # menentukan kategori pertanyaan
│   │   ├── entities.py          # mengenali hari, nama lab, mata kuliah
│   │   ├── responder.py         # menyusun teks jawaban
│   │   └── privacy.py           # penyamaran NIM/HP/email, hash session id
│   ├── rag/                     # mode hybrid (rencana): chunking + retriever BM25
│   │   ├── text.py              # normalisasi & stemming ringan bahasa Indonesia
│   │   ├── chunks.py            # knowledge base -> 98-an potongan teks
│   │   └── bm25.py              # retriever BM25, indeks dibangun ulang setiap sync
│   └── storage/
│       ├── conversation.py      # riwayat percakapan (in-memory)
│       └── question_log.py      # log pertanyaan tersamarkan (JSONL bulanan)
├── data/
│   ├── knowledge_base.json      # hasil sync, dibuat otomatis dan tidak di-commit
│   ├── manual.json              # data yang tidak ada di API (aturan pakaian)
│   └── questions/               # log pertanyaan, dibuat otomatis dan tidak di-commit
├── web/                         # frontend Preact + TS + Vite + Tailwind v4 (lihat bagian Frontend)
├── view/                        # tampilan lama, cadangan jika web/ belum di-build
├── tests/                       # pytest; memakai data fixture dan API palsu
├── deploy/                      # systemd service + konfigurasi Apache
├── .github/workflows/deploy.yml # deploy otomatis saat push ke branch production
├── docs/                        # panduan deploy, dokumen perencanaan, pengujian/ (hasil uji)
├── experiments/                 # eksperimen (mis. BM25 vs embedding), tidak dipakai aplikasi
├── .env.example
├── requirements.txt
└── requirements-dev.txt
```

**Prinsip pembagian:** `api/` hanya mengurus HTTP, `services/` berisi logika bot dan
tidak tahu apa-apa soal HTTP, sedangkan `integrations/` satu-satunya tempat yang tahu
bentuk mentah respons API ICLabs. Kalau API ICLabs berubah, cukup `integrations/iclabs.py`
yang disesuaikan.

---

## Cara kerja

```
                 ┌───────────── sync tiap 60 menit ─────────────┐
                 │                                               ▼
API pusat ICLabs ┘                        data/knowledge_base.json + data/manual.json
                                                                 │ dimuat ke memori
                                                                 ▼
pertanyaan ─► matcher ─► kategori ─► entities ─► responder ─► jawaban
             (keyword)              (hari/lab/   (template +
                                     matkul)      filter data)
```

1. **Matcher** ([app/services/matcher.py](app/services/matcher.py)) memberi skor ke tiap kategori
   berdasarkan jumlah keyword yang cocok. Kategorinya `jadwal`, `laboratorium`, `aturan`,
   `kontak`, `pimpinan`, `dokumen` dan `asisten`, ditambah `greeting` sebagai cadangan.
   Pertanyaan yang hanya menyebut nama asisten (*"kak Budi ngajar apa?"*) masuk kategori `asisten`.
   - Imbuhan dikenali: *dibuka*, *sanksinya* dan *keterlambatan* tetap cocok, tetapi *bukan*
     tidak dianggap *buka*.
   - Typo ditoleransi untuk kata minimal 5 huruf (*jadwl* dibaca *jadwal*).
   - Nama hari dan nama lab adalah petunjuk lemah (bobot 0,5), jadi *"jadwal lab multimedia"*
     tetap masuk kategori `jadwal`.
   - Kalau dua kategori seri, bot tidak menebak dan meminta pertanyaan yang lebih jelas.
2. **Entities** ([app/services/entities.py](app/services/entities.py)) mengambil detail dari
   pertanyaan: hari (termasuk *hari ini*, *besok* dan *lusa* dalam zona WITA), nama lab beserta
   aliasnya (*jarkom*, *startup*, *research room 1*), dan nama mata kuliah.
3. **Responder** ([app/services/responder.py](app/services/responder.py)) memfilter data dan
   menyusun jawaban. Misalnya untuk peraturan, hanya bagian yang relevan dengan pertanyaan
   yang ditampilkan.
4. **Retrieval hybrid** ([app/services/answer.py](app/services/answer.py),
   [app/rag/](app/rag/)) hanya dipakai jika matcher **tidak** mengenali pertanyaan. Data dipecah
   menjadi ~100 potongan (chunk), lalu dicari dengan dua cara sekaligus:
   - **BM25 + kamus sinonim**: pencocokan kata (*"telat"* ≈ *"toleransi keterlambatan"*).
   - **Embedding Gemma** (`google/embeddinggemma-300m`, CPU): pencocokan makna, termasuk kata
     yang tidak ada di kamus.

   Jika keduanya sepakat dan yakin, bot menjawab dengan template rule-based untuk chunk itu
   (*"Mungkin ini yang Anda cari: …"*). Jika ragu, bot menawarkan tombol *"Maksud Anda…?"*.
   Jika tidak relevan, bot menjawab "tidak paham" seperti biasa. **Jawaban tidak pernah
   dikarang**: tidak ada LLM. Jika model Gemma dimatikan, belum siap, atau gagal dimuat,
   pencarian memakai BM25 saja. Status terlihat di `/api/health` → `retrieval`.

### Contoh pertanyaan

| Pertanyaan | Jawaban |
|---|---|
| jadwal hari ini | Daftar sesi praktikum hari ini |
| jadwal lab multimedia hari sabtu | Sesi di lab Multimedia hari Sabtu |
| jadwal sistem operasi | Semua sesi mata kuliah Sistem Operasi |
| jam berapa lab buka? | Rentang jam pemakaian lab per hari |
| spesifikasi lab data science | Kapasitas, jumlah PC, dan hardware |
| software di lab multimedia | Daftar software lab tersebut |
| boleh terlambat berapa menit? | Bagian "Durasi & Toleransi Waktu" |
| aturan pakaian wanita | Aturan pakaian praktikan wanita |
| modul jaringan komputer | Modul beserta link unduhannya |
| siapa kepala lab? | Daftar pimpinan dan jabatannya |
| siapa asisten sistem operasi kelas A2? | Asisten kelas tersebut beserta perannya |
| jadwal kak budi | Profil singkat dan jadwal tugas asisten (nama ambigu: diminta nama lengkap) |
| asisten yang ahli python | Asisten dengan keahlian terkait |

---

## Sumber data

Semua endpoint berikut adalah endpoint publik read-only di API pusat ICLabs
(repo `Back-end-integration`, `routes/api.php`, grup `sumber-daya`):

| Bagian | Endpoint | Keterangan |
|---|---|---|
| `jadwal` | `GET /api/v1/sumber-daya/jadwal-praktikum` | Jadwal praktikum periode aktif |
| `laboratorium` | `GET /api/v1/sumber-daya/laboratorium` | Lab praktikum dan ruang riset beserta spesifikasinya |
| `pimpinan` | `GET /api/v1/sumber-daya/pimpinan` | Hanya nama dan jabatan yang disimpan |
| `asisten` | `GET /api/v1/sumber-daya/asisten` | Asisten aktif: nama, prodi, angkatan, jenjang, keahlian, lab yang dikoordinasi |
| `koordinator_asisten` | `GET /api/v1/sumber-daya/koordinator-asisten` | Nama dan jabatan |
| `peraturan` | `GET /api/v1/sumber-daya/aturan-laboratorium?jenis=PERATURAN` | |
| `sanksi` | `GET /api/v1/sumber-daya/aturan-laboratorium?jenis=SANKSI` | |
| `kontak` | `GET /api/v1/sumber-daya/kontak` | |
| `dokumen` | `GET /api/v1/sumber-daya/dokumen-portal` | Modul, SOP, pedoman format, file unduhan |
| `pakaian` | `data/manual.json` | Tidak tersedia di API; disalin dari halaman `/tatatertib` |

**Ketahanan:** setiap sumber diambil terpisah. Kalau satu sumber gagal, data lama untuk
bagian itu tetap dipakai, dan sumber yang gagal dicatat di `meta.gagal` serta ditampilkan di
`/api/health`. File ditulis secara atomik, jadi tidak pernah tersimpan setengah jadi.

**Privasi:** email, NIDN dan foto pimpinan tidak disimpan. Untuk asisten (mahasiswa), yang
disimpan hanya data yang juga tampil publik di website ICLabs (nama, prodi, angkatan, jenjang,
keahlian, jadwal tugas). **Email, bio, foto, dan tautan profil asisten tidak disimpan**, dan
chatbot sengaja **tidak** punya fitur "asisten X sedang di mana sekarang". Nama dosen pada
jadwal ikut disimpan karena ditampilkan publik di halaman jadwal ICLabs.

---

## API

Semua endpoint berada di bawah prefix `/api`. Semua error berbentuk `{"error": "pesan"}`.
Dokumentasi lengkap tersedia di `/docs`.

### `POST /api/chat`

```http
POST /api/chat
Content-Type: application/json
X-Session-ID: 6f1c...            (opsional; tidak perlu pada request pertama)

{"message": "jadwal hari senin"}
```

```json
{
  "response": "Jadwal hari Senin (11 sesi):\n• 07:00–10:20 Pengenalan Pemrograman – TI_PP-9 (B3) @ Computer Vision\n...",
  "category": "jadwal",
  "session_id": "6f1c...",
  "source": "rule",
  "references": [],
  "suggestions": []
}
```

| Field | Isi |
|---|---|
| `source` | `rule` = dijawab rule-based; `retrieval` = pertanyaan tidak dikenali, dijawab dari pencarian data; `suggest` = bot belum yakin dan menawarkan saran; `fallback` = tidak paham |
| `references` | ID potongan data yang dipakai (mis. `peraturan:durasi-toleransi-waktu`) |
| `suggestions` | Saran `{"label", "message"}` saat `source=suggest`. Kirim `message` sebagai pertanyaan berikutnya saat tombol diklik |

Simpan `session_id` dari response, lalu kirim ulang lewat header `X-Session-ID`
agar riwayat percakapan tersambung.

| Status | Arti |
|---|---|
| 200 | Berhasil |
| 422 | Pesan kosong, bukan teks, lebih dari 500 karakter, atau JSON tidak valid |
| 429 | Lebih dari 30 request per menit dari IP yang sama |

### Endpoint lain

| Endpoint | Fungsi |
|---|---|
| `GET /api/history` | Riwayat percakapan sesi (butuh header `X-Session-ID`) |
| `DELETE /api/history` | Hapus riwayat percakapan sesi |
| `GET /api/health` | Status server, waktu sync terakhir, sumber yang gagal, jumlah data per bagian |

### CORS

Frontend di origin lain (misalnya React di `localhost:5173`) harus didaftarkan di
`CORS_ORIGINS` pada `.env`.

---

## Konfigurasi

Semua setting opsional. Nilai default ada di [app/core/config.py](app/core/config.py),
dan contohnya di [.env.example](.env.example).

| Variabel | Default | Keterangan |
|---|---|---|
| `DEBUG` | `False` | Mode debug / auto-reload |
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Dipakai saat `python -m app.main` |
| `CORS_ORIGINS` | localhost:5173, :3000, :5500 | Origin frontend yang diizinkan, dipisah koma |
| `ICLABS_BASE_URL` | `https://iclabs.fikom.umi.ac.id` | Alamat API pusat |
| `ICLABS_SYNC_ENABLED` | `True` | Matikan untuk development offline |
| `ICLABS_SYNC_INTERVAL_MINUTES` | `60` | Interval sync |
| `ICLABS_TIMEOUT_SECONDS` | `15` | Timeout request ke API |
| `KB_FILE` | `data/knowledge_base.json` | Lokasi hasil sync |
| `MANUAL_FILE` | `data/manual.json` | Lokasi data manual |
| `FUZZY_THRESHOLD` | `85` | Ambang kemiripan typo (0–100) |
| `MAX_INPUT_LENGTH` | `500` | Panjang maksimal pesan |
| `MAX_HISTORY` | `100` | Jumlah riwayat per sesi |
| `RATE_LIMIT`, `MAX_REQUESTS` | `True`, `30` | Batas request per menit per IP |
| `LOG_LEVEL`, `LOG_DIR`, `LOG_FILE` | `INFO`, `logs`, `chatbot.log` | Logging (file dirotasi per 5 MB) |
| `QUESTION_LOG_ENABLED` | `True` | Simpan pertanyaan (tersamarkan) ke `data/questions/` |
| `QUESTION_LOG_RETENTION_DAYS` | `180` | Masa simpan log pertanyaan |
| `QUESTION_LOG_SALT` | (kosong) | **Wajib diisi di produksi**; dipakai untuk hash session id |
| `RETRIEVAL_FALLBACK_ENABLED` | `True` | Cari jawaban di data untuk pertanyaan yang tidak dikenali rule-based |
| `RETRIEVAL_EMBEDDING_ENABLED` | `True` | Mode hybrid BM25 + Gemma. **Butuh ~1,2 GB disk dan ~0,6–0,9 GB RAM**; `False` = BM25 saja |
| `EMBEDDING_MODEL`, `EMBEDDING_CACHE_DIR` | `google/embeddinggemma-300m`, `data/models` | Model (diunduh otomatis saat start pertama) dan lokasi cache |
| `RETRIEVAL_*` lainnya | lihat `.env.example` | Ambang keyakinan; hasil kalibrasi ada di [docs/pengujian/](docs/pengujian/README.md) |

> Untuk produksi, jangan jalankan dengan `--reload` atau `DEBUG=True`. Lihat [docs/deploy.md](docs/deploy.md).

---

## Frontend

```
web/
├── src/
│   ├── element.tsx            # mendaftarkan <iclabs-chatbot> (Shadow DOM + CSS)
│   ├── styles.css             # Tailwind v4 + design token ICLabs
│   ├── components/
│   │   ├── App.tsx            # state percakapan, mode halaman / widget
│   │   ├── ChatPanel.tsx      # header, daftar pesan, saran cepat, input
│   │   ├── MessageBubble.tsx  # gelembung pesan, indikator mengetik
│   │   └── icons.tsx          # ikon SVG inline
│   └── lib/
│       ├── api.ts             # klien /api/chat, /api/history, session id
│       ├── linkify.tsx        # URL di jawaban menjadi link aman
│       └── theme.ts           # ikut kelas night-mode website ICLabs
├── index.html                 # halaman khusus npm run dev
└── vite.config.ts             # build satu file iclabs-chatbot.js + index.html
```

| | |
|---|---|
| Ukuran | sekitar 16 KB gzip (JS + CSS) |
| Isolasi gaya | Shadow DOM: tidak bentrok dengan Tailwind/CSS website ICLabs |
| Warna | navy `#1e3a8a`, biru `#2563eb`, gradien `#2563eb → #1d4ed8`, font Inter |
| Mode malam | mengikuti kelas `night-mode` di `<html>` website ICLabs |
| Keamanan | teks dirender sebagai teks; hanya URL `http(s)` yang dijadikan link |

### Memasang di website ICLabs

Tambahkan di template footer website (misalnya `app/views/templates/footer.php` repo Sumber Daya):

```html
<iclabs-chatbot></iclabs-chatbot>
<script src="https://iclabs.fikom.umi.ac.id/chatbot/static/iclabs-chatbot.js" defer></script>
```

Hasilnya adalah tombol chat melayang di pojok kanan bawah (layar penuh di HP). Alamat API
ditebak otomatis dari lokasi script (`/chatbot/static/…` menjadi `/chatbot/api/`).

| Atribut | Fungsi |
|---|---|
| `mode="widget"` (default) / `mode="page"` | Tombol melayang, atau tampilan penuh |
| `open` | Widget langsung terbuka saat halaman dimuat |
| `api-base="…"` | Alamat API lain (jarang diperlukan) |

---

## Privasi dan log pertanyaan

Setiap pertanyaan disimpan ke `data/questions/YYYY-MM.jsonl` untuk menemukan pertanyaan yang
belum bisa dijawab dan menyusun data evaluasi. Data ini tidak di-commit ke git.

- NIM, nomor HP, dan email di dalam pertanyaan **disamarkan** sebelum disimpan
  (`[NIM]`, `[HP]`, `[EMAIL]`), lihat [app/services/privacy.py](app/services/privacy.py).
- Session id disimpan sebagai **hash**, sedangkan IP dan jawaban bot tidak disimpan.
- **Log aplikasi** (`logs/chatbot.log`) tidak memuat teks pertanyaan maupun session id asli.
- File yang lebih lama dari masa simpan dihapus otomatis.
- Tampilan menampilkan pemberitahuan bahwa pertanyaan disimpan tanpa identitas.

---

## Testing

```powershell
python -m pytest
```

Test tidak butuh internet dan hasilnya selalu sama:

- `tests/conftest.py` mematikan sync dan mengarahkan knowledge base ke
  `tests/fixtures/knowledge_base.json`, yang berisi data tetap dengan nama samaran.
- `tests/test_sync.py` menguji integrasi API memakai API palsu (`httpx.MockTransport`),
  termasuk kasus satu sumber gagal, semua sumber gagal, dan redirect.

| File | Yang diuji |
|---|---|
| `test_matcher.py` | Penentuan kategori untuk berbagai variasi pertanyaan |
| `test_entities.py` | Deteksi hari, lab, mata kuliah |
| `test_responder.py` | Isi jawaban per kategori |
| `test_knowledge_base.py` | Pemuatan data, file hilang atau rusak |
| `test_sync.py` | Normalisasi data API, ketahanan saat gagal, field pribadi tidak tersimpan |
| `test_asisten.py` | Kategori asisten: kelas, profil, nama ambigu, keahlian, koordinator |
| `test_rag.py` | Stemming, chunking, peringkat BM25, kamus sinonim, indeks ulang setelah sync |
| `test_fallback.py` | Router rule-based → retrieval: jawaban, saran "Maksud Anda…?", fallback |
| `test_api.py` | Endpoint HTTP, validasi, session, rate limit |
| `test_privacy.py` | Penyamaran email, nomor HP, NIM; hash session |
| `test_question_log.py` | Log pertanyaan anonim, retensi, kegagalan tulis tidak menggagalkan chat |
| `test_web_build.py` | Hasil build frontend (dilewati jika belum di-build) |

Dokumentasi lengkap setiap pengujian (unit, integrasi API, tampilan, eksperimen retrieval),
termasuk hasil dan bug yang ditemukan, ada di [docs/pengujian/](docs/pengujian/README.md).

---

## Menambah atau mengubah pengetahuan bot

| Ingin… | Ubah di… |
|---|---|
| Bot mengenali kata baru untuk kategori yang ada | `KEYWORDS` di `app/services/matcher.py` |
| Menambah alias nama lab | `LAB_ALIASES` di `app/services/entities.py` |
| Mengubah format jawaban | fungsi `_jadwal`, `_laboratorium`, dan seterusnya di `app/services/responder.py` |
| Menambah data yang tidak ada di API | `data/manual.json` |
| Mengambil endpoint ICLabs baru | method baru di `app/integrations/iclabs.py` dan entri baru di `SOURCES` (`app/services/sync.py`) |

**Menambah kategori baru:**

1. Tambahkan keyword-nya di `KEYWORDS` (`matcher.py`).
2. Tambahkan fungsi handler dan daftarkan di `HANDLERS` (`responder.py`).
3. Tambahkan nama kategori di `Category` (`app/schemas/chat.py`).
4. Tambahkan contoh pertanyaan di `tests/test_matcher.py` dan `tests/test_responder.py`.

Data jadwal, lab, peraturan dan lainnya **tidak perlu diedit di proyek ini**. Ubah datanya di
sistem ICLabs, dan chatbot akan mengikutinya pada sync berikutnya.

---

## Keterbatasan

- Chatbot hanya memahami pola pertanyaan yang sudah diprogram. Pertanyaan bebas atau rumit
  (misalnya *"lab mana yang cocok untuk edit video?"*) belum bisa dijawab dengan baik.
  Rencana solusinya ada di [docs/plan-hybrid-rag.md](docs/plan-hybrid-rag.md).
- Riwayat percakapan disimpan di memori, jadi hilang saat server restart.
- Ruang riset belum punya data spesifikasi di API, jadi bot hanya menampilkan deskripsinya.
- Jadwal peminjaman lab (reservasi) belum diambil.
