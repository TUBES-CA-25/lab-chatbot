# 05. Pengujian Fallback Retrieval (Fase 1 Hybrid, tanpa LLM)

**Tanggal:** 12 November 2026
**Versi aplikasi:** 2.5.0
**Indeks pengujian:** [README](README.md)
**Terkait:** Fase 1 di [plan-hybrid-rag.md](../plan-hybrid-rag.md)

## Tujuan

Memastikan pertanyaan yang **tidak dikenali rule-based** kini bisa dijawab atau diberi saran dari
pencarian data (BM25 + kamus sinonim), **tanpa** membuat bot menjawab pertanyaan di luar topik
dan tanpa mengubah perilaku pertanyaan yang sudah dijawab rule-based.

## Yang diuji

```
pertanyaan → matcher rule-based
   ├── dikenali ─────────────────────────────► responder template        source: rule
   └── tidak dikenali → BM25 + sinonim
         ├── yakin & jelas unggul ───────────► jawaban rule-based chunk   source: retrieval
         ├── cukup mirip ────────────────────► tombol "Maksud Anda…?"     source: suggest
         └── lainnya ────────────────────────► "Maaf, saya tidak paham"   source: fallback
```

| Komponen | File |
|---|---|
| Router | [app/services/answer.py](../../app/services/answer.py) |
| Keputusan jawab / saran / fallback, pemetaan chunk ke pertanyaan rule-based | [app/rag/fallback.py](../../app/rag/fallback.py) |
| Skor keyakinan & kata informatif | [app/rag/bm25.py](../../app/rag/bm25.py) |
| Field API `source`, `references`, `suggestions` | [app/schemas/chat.py](../../app/schemas/chat.py) |
| Log pertanyaan: `sumber`, `referensi` | [app/storage/question_log.py](../../app/storage/question_log.py) |
| Tombol saran | [web/src/components/MessageBubble.tsx](../../web/src/components/MessageBubble.tsx) |

## Kalibrasi ambang

Skor BM25 mentah tidak punya batas atas, jadi dinormalisasi menjadi **keyakinan 0–1**: skor chunk
teratas dibagi skor tertinggi yang mungkin untuk query itu. Kata yang tidak ada di data dihitung
sebagai kata paling langka, sehingga pertanyaan di luar topik mendapat keyakinan rendah.

Ambang dipilih dari 42 pertanyaan relevan dan 18 pertanyaan di luar topik (data asli, 98 chunk):

| Pengaturan | Nilai | Alasan |
|---|---|---|
| `RETRIEVAL_ANSWER_MIN` | 0,35 | Dengan syarat selisih di bawah, **tidak ada** pertanyaan di luar topik yang lolos |
| `RETRIEVAL_ANSWER_MARGIN` | 0,30 | Chunk teratas harus unggul ≥ 30% dari chunk kedua. Jika beberapa chunk sama kuat (mis. semua lab punya Adobe Premiere), bot memberi saran alih-alih menebak satu |
| `RETRIEVAL_SUGGEST_MIN` | 0,12 | Menangkap "edit video" dan "tugas akhir" (keyakinan 0,14–0,43) |
| `MIN_INFORMATIVE_IDF` (kode) | 1,0 | Minimal satu kata yang cocok harus khas. Kata seperti "lab", "jadwal", "asisten" (IDF < 0,3, ada di ~80% chunk) tidak cukup |

## Hasil: router lengkap, data asli

### 42 pertanyaan relevan (set uji di [04](04-eksperimen-retrieval.md))

| Jalur | Jumlah | Benar |
|---|---|---|
| Rule-based (tidak berubah) | 33 | (di luar lingkup pengujian ini) |
| **Retrieval: dijawab** | 4 | **4/4** chunk benar |
| **Saran "Maksud Anda…?"** | 5 | **5/5** memuat chunk benar |
| Fallback | 0 | |

Sebelum Fase 1, **ke-9 pertanyaan itu dijawab "Maaf, saya tidak paham"**. Contoh:

| Pertanyaan | Sekarang |
|---|---|
| boleh ngemil di dalam ruangan praktikum? | Dijawab: Peraturan Larangan Umum & Etika |
| praktikum berlangsung berapa lama? | Dijawab: Peraturan Durasi & Toleransi Waktu |
| berapa kali harus datang supaya bisa ikut ujian akhir? | Dijawab: Peraturan Kehadiran & Akademik |
| lab mana yang cocok buat edit video? | Saran: 3 lab yang punya Adobe Premiere |
| lab untuk tugas akhir mahasiswa | Saran: Research Room 1, 2, 3 |
| lab buat belajar arduino | Saran: Lab Microcontroller (pertama), IoT, Multimedia |

### 18 pertanyaan di luar topik

| Jalur | Jumlah | Catatan |
|---|---|---|
| **Retrieval: dijawab** | **0** | Tidak ada jawaban "yakin" untuk pertanyaan di luar topik |
| Saran | 2 | "apa itu machine learning" → asisten berkeahlian machine learning; "berapa biaya kuliah di umi" → dokumen/kontak. Tidak berbahaya, user bisa mengabaikan |
| Fallback | 12 | "presiden", "masak nasi goreng", "lab", "praktikum", "bukan itu maksud saya", dll. |
| Rule-based | 4 | **Temuan lama**, lihat di bawah |

## Pengujian otomatis

**File:** [tests/test_fallback.py](../../tests/test_fallback.py) (41 test), ditambah
`test_api.py` (2), `test_question_log.py` (1), `test_rag.py` (1). Total suite: **253 lulus**.

| Skenario | Status |
|---|---|
| **Setiap chunk** dipetakan ke pertanyaan yang dikenali rule-based dan terjawab (25 chunk fixture; dicek manual juga untuk 98 chunk data asli) | ✅ |
| Pertanyaan yang dikenali tetap `source=rule`, tanpa referensi atau saran | ✅ |
| 3 pertanyaan yang dulu gagal kini `source=retrieval` dengan chunk yang benar | ✅ |
| Saran: maksimal 3, tidak ada duplikat, tercantum di teks, dan **klik saran dijawab rule-based** | ✅ |
| 5 pertanyaan di luar topik tetap fallback | ✅ |
| `RETRIEVAL_FALLBACK_ENABLED=False` → perilaku sama persis seperti sebelum Fase 1 | ✅ |
| Retrieval error → chat tetap menjawab (fallback), tanpa error 500 | ✅ |
| Ambang diperketat → jawaban berubah menjadi saran | ✅ |
| Keyakinan selalu 0–1 dan lebih rendah untuk kata yang tidak ada di data | ✅ |
| API mengembalikan `source`, `references`, `suggestions`; log mencatat `sumber` dan `referensi` | ✅ |

### Tampilan (Chrome headless, 1280×860)

| Skenario | Status |
|---|---|
| Saran tampil sebagai tombol di bawah gelembung; daftar "• …" di teks tidak diulang | ✅ siang & malam |
| Jawaban retrieval diawali "Mungkin ini yang Anda cari:" | ✅ |
| Tombol saran hanya aktif di pesan terakhir dan nonaktif saat bot sedang mengetik | ✅ (dari kode) |
| Tampilan lama (`view/`) tetap membaca saran dari teks | ✅ (teks memuat daftar saran) |
| Error console | Tidak ada |

## Bug yang ditemukan selama pengujian

| Bug | Penyebab | Perbaikan | Test pencegah regresi |
|---|---|---|---|
| "bukan itu maksud saya" disarankan aturan pakaian | Kata "bukan" ada di data ("bukan pasmina", "bukan jeans") | "bukan", "maksud", "belum", "kenapa", dll. jadi stopword | `test_off_topic_falls_back` |
| "lab" saja disarankan 3 asisten acak | Satu kata umum cocok penuh → keyakinan tinggi | Syarat kata informatif (IDF ≥ 1,0) | `test_off_topic_falls_back`, `test_common_words_are_not_informative` |
| Pertanyaan berisi alamat email (a@b.com) memicu saran | Huruf tunggal "a", "b" cocok dengan data | URL & email diabaikan; huruf tunggal dibuang | `test_analyze_ignores_urls_emails_and_single_letters` |
| Perbaikan di atas sempat menurunkan "research room 2" ke peringkat 3 | Angka tunggal "2" ikut dibuang | Hanya **huruf** tunggal yang dibuang | Kasus "room 2" di test yang sama; eksperimen kembali 95% Hit@1 |

## Temuan lama (bukan dari Fase 1)

Matcher rule-based menangkap beberapa pertanyaan di luar topik sebagai **jadwal** karena kata
"kapan", "hari ini", atau "jadwal": *"kapan wisuda"*, *"bagaimana cuaca hari ini"*, *"nilai saya
kapan keluar"*, *"jadwal ujian skripsi"*. Bot menjawab dengan ringkasan jadwal praktikum. Tidak
berbahaya, tetapi tidak tepat. Perbaikannya sebaiknya menunggu log pertanyaan nyata, untuk
melihat seberapa sering ini terjadi.

## Batasan

- Set uji masih disusun pengembang (lihat peringatan di [04](04-eksperimen-retrieval.md)).
  Ambang perlu ditinjau ulang dengan pertanyaan nyata: hitung dari log berapa jawaban
  `sumber=retrieval` yang ternyata salah, dan berapa `sumber=fallback` yang sebenarnya ada
  jawabannya di data.
- Saran berlabel judul chunk ("Asisten Nama Lengkap", "Laboratorium IoT"), belum diringkas.

## Tindak lanjut

- Setelah deploy: pantau persentase `sumber` di log pertanyaan, lalu sesuaikan ambang di `.env`
  tanpa mengubah kode.
- Tambah sinonim dari pertanyaan `sumber=fallback` yang sebenarnya relevan.
