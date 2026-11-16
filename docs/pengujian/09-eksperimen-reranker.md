# 09. Eksperimen Reranker (Cross-Encoder)

**Tanggal:** 16 November 2026
**Versi aplikasi:** 2.6.0 (aplikasi tidak diubah)
**Skrip:** [experiments/rerank_compare.py](../../experiments/rerank_compare.py)
**Indeks pengujian:** [README](README.md) · lanjutan dari [06](06-hybrid-gemma.md) dan [08](08-eksperimen-tfidf-sastrawi.md)

## Ringkasan

| Pertanyaan | Jawaban |
|---|---|
| Apakah reranker meningkatkan ketepatan? | **Tidak.** BM25 + sinonim → rerank: 95% (sama). Hybrid → rerank: **93%, lebih buruk** dari hybrid saja (98%) |
| Berapa biayanya? | **7–15 detik per pertanyaan** di CPU laptop. Jalur sekarang < 1 ms (BM25) atau ~30 ms (hybrid) |
| Apakah skor reranker bisa menjadi penjaga relevansi yang lebih baik? | **Tidak.** Skor pertanyaan relevan dan di luar topik masih tumpang tindih |
| Keputusan | **Tidak dipakai** di aplikasi |

## Tujuan

Menguji arsitektur dua tahap. Tahap pertama, metode cepat (BM25 + sinonim, atau hybrid) mengambil
10–20 kandidat. Tahap kedua, **cross-encoder** membaca pertanyaan dan setiap kandidat bersamaan,
lalu mengurutkan ulang. Cross-encoder biasanya lebih teliti daripada embedding, yang membandingkan
vektor pertanyaan dan dokumen secara terpisah.

## Setup

| | |
|---|---|
| Model | **BAAI/bge-reranker-v2-m3-int8** (multibahasa, 0,57 GB, Apache 2.0) via fastembed/ONNX, CPU |
| Data & pertanyaan | Sama dengan 04, 06, 08: 98 chunk, 42 pertanyaan (12 sinonim, 15 baru, 15 persis) + 18 pertanyaan di luar topik |
| Teks kandidat | Judul + isi chunk, sama dengan yang di-embed Gemma |
| Mesin | Laptop pengembang, Windows 11, CPU saja |

## Hasil

| Metode | Hit@1 | Hit@3 | MRR | Sinonim / Baru / Persis Hit@1 | Latensi per pertanyaan |
|---|---|---|---|---|---|
| BM25 + sinonim (aplikasi, mode BM25) | 95% | 98% | 0,97 | 92% / 100% / 93% | < 1 ms |
| **Hybrid BM25 + sinonim + Gemma** (aplikasi, mode hybrid) | **98%** | **100%** | **0,99** | 100% / 100% / 93% | 268 ms* |
| BM25 + sinonim → rerank 10 teratas | 95% | 95% | 0,96 | 92% / 93% / **100%** | 7,4 detik |
| BM25 + sinonim → rerank 20 teratas | 95% | 95% | 0,96 | 92% / 93% / **100%** | 14,9 detik |
| Hybrid → rerank 10 teratas | 93% | 95% | 0,95 | 83% / 93% / **100%** | 9,3 detik |

\* Laptop sedang sibuk saat pengukuran. Di pengujian 06 dan 07, hybrid ~30–80 ms.

### Perbedaan per pertanyaan (peringkat chunk benar)

| Pertanyaan | BM25 + sin. | Hybrid | BM25 → rerank 10 | BM25 → rerank 20 | Hybrid → rerank 10 |
|---|---|---|---|---|---|
| jadwal sistem operasi | 5 | 2 | **1** | **1** | **1** |
| asisten yang jago jaringan siapa? | 2 | 1 | 1 | 1 | 2 |
| lab mana yang cocok buat edit video? | 1 | 1 | 5 ❌ | 7 ❌ | 5 ❌ |
| lab untuk tugas akhir mahasiswa | 1 | 1 | 7 ❌ | 10 ❌ | 8 ❌ |

## Temuan

1. **Reranker unggul untuk pertanyaan "persis"** (100% vs 93%). Ia satu-satunya metode yang
   menempatkan *"jadwal sistem operasi"* di peringkat 1, karena membaca hubungan "jadwal" +
   nama mata kuliah di dalam teks chunk jadwal.
2. **Reranker kalah untuk bahasa sehari-hari.** *"edit video"* dan *"tugas akhir"* turun dari
   peringkat 1 ke 5–10. Kamus sinonim membantu BM25 (dan Gemma memahami maknanya), tetapi
   reranker membaca **pertanyaan asli** dan tidak menghubungkan "edit video" dengan "Adobe Premiere"
   atau "tugas akhir" dengan "ruang riset". Keunggulan satu kelompok tertutup oleh kekalahan
   kelompok lain.
3. **Sangat lambat di CPU.** Satu pasangan pertanyaan–chunk diproses penuh oleh model ~568 juta
   parameter. Dengan 10 kandidat yang panjang (chunk lab dan jadwal), satu pertanyaan butuh
   7–15 detik. Bahkan jika server 5× lebih cepat dari laptop, 1,5–3 detik per pertanyaan tetap
   terlalu lambat untuk chatbot, dan membebani CPU yang dipakai bersama website ICLabs.
4. **Skor reranker bukan penjaga relevansi yang bersih.**

   | | Skor kandidat teratas |
   |---|---|
   | 42 pertanyaan relevan | min −4,37 · persentil-10 −2,09 · median 2,30 |
   | 18 pertanyaan di luar topik | maks **2,66** ("praktikum") · persentil-90 −1,20 · median −6,76 |

   Kata umum "praktikum" (2,66) dan "lab" (0,60) mendapat skor di atas banyak pertanyaan relevan,
   misalnya *"siapa yang bisa saya hubungi?"* (−4,37). Penjaga relevansi saat ini (kesepakatan
   BM25 & Gemma + syarat kata khas, [06](06-hybrid-gemma.md)) sudah menolak kedua kata itu.
5. **Unduhan model sempat macet** di 0 byte selama ~13 menit pada percobaan pertama, lalu butuh
   23 menit pada percobaan kedua. Ini relevan untuk server: model besar sebaiknya diunduh manual
   sekali, bukan saat aplikasi start.

## Kemungkinan perbaikan (tidak dikerjakan)

- Memberi reranker **pertanyaan yang sudah diperluas sinonim**, bukan pertanyaan asli.
  Kemungkinan memperbaiki temuan 2, tetapi tidak menyelesaikan latensi.
- Reranker yang lebih kecil. Model kecil yang didukung fastembed (`ms-marco-MiniLM`) hanya dilatih
  untuk bahasa Inggris. Reranker multibahasa kecil lainnya perlu sentence-transformers (torch).
- Memotong teks kandidat (mis. 256 token) untuk mempercepat. Risikonya, isi chunk panjang
  (daftar software, jadwal) terpotong.

## Batasan

- Set uji kecil dan disusun pengembang. Keunggulan reranker di kelompok "persis" hanya
  1 pertanyaan.
- Latensi diukur di laptop yang bebannya berubah-ubah.
- Hanya satu model reranker yang diuji.

## Rekomendasi

1. **Jangan tambahkan reranker** ke aplikasi. Ketepatan tidak naik, latensi naik ratusan hingga
   ribuan kali lipat.
2. Tetap pada konfigurasi sekarang: **BM25 + sinonim**, dengan opsi hybrid Gemma jika RAM server
   cukup.
3. Kelemahan *"jadwal sistem operasi"* (satu-satunya kemenangan reranker) lebih murah diatasi di
   rule-based. Pertanyaan itu sudah dikenali matcher sebagai `jadwal` dan dijawab benar oleh
   responder, jadi di aplikasi tidak pernah sampai ke retrieval.
