# 08. Laporan Pengujian 15 November 2026: TF-IDF dan BM25 + Sastrawi

**Tanggal:** 15 November 2026
**Versi aplikasi:** 2.6.0 (+ stemmer yang bisa ditukar untuk eksperimen; perilaku aplikasi tidak berubah)
**Skrip:** [experiments/retrieval_compare.py](../../experiments/retrieval_compare.py)
**Indeks pengujian:** [README](README.md) · lanjutan dari [04](04-eksperimen-retrieval.md) dan [06](06-hybrid-gemma.md)

## Ringkasan

| Pertanyaan | Jawaban |
|---|---|
| Apakah TF-IDF lebih baik dari BM25? | **Tidak.** TF-IDF selalu sedikit di bawah BM25: 74% vs 79% Hit@1 tanpa sinonim, 93% vs 95% dengan sinonim |
| Apakah stemmer Sastrawi membuat BM25 lebih baik? | **Hampir tidak.** Tanpa sinonim +2 poin (81% vs 79%, selisih 1 pertanyaan). Dengan sinonim **sama persis** (95%) |
| Apakah Sastrawi layak dipakai di aplikasi? | **Tidak untuk sekarang.** Hasil pencarian sama, tetapi stemming ~10.000× lebih lambat (~0,3 detik per kata baru) |
| Konfigurasi aplikasi saat ini (BM25 + sinonim, stemmer ringan) | **Tetap.** Tidak ada metode leksikal yang mengunggulinya |
| Status sistem hari ini | ✅ 269 test lulus, ✅ end-to-end 72/72 |

## Tujuan

1. Membandingkan **TF-IDF** (metode klasik) dengan BM25 yang dipakai aplikasi.
2. Menguji apakah stemmer bahasa Indonesia yang lengkap, **Sastrawi**, memperbaiki BM25
   dibanding stemmer ringan buatan sendiri ([app/rag/text.py](../../app/rag/text.py)).

## Setup

Sama dengan pengujian 04 dan 06 agar bisa dibandingkan langsung.

| | |
|---|---|
| Data | `data/knowledge_base.json` hasil sync + `data/manual.json` → **98 chunk** |
| Pertanyaan uji | **42** (12 *sinonim*, 15 *baru*, 15 *persis*); daftar lengkap di skrip |
| Mesin | Laptop pengembang, Windows 11, CPU saja |
| Metrik | Hit@1, Hit@3, MRR, latensi per query, waktu membangun indeks |

### Metode yang dibandingkan

| Metode | Keterangan |
|---|---|
| **TF-IDF** | TF sublinear (1 + log tf), IDF halus, cosine similarity (setara pengaturan umum scikit-learn). **Tokenisasi, stopword, dan stemmer sama dengan BM25**, jadi yang dibandingkan hanya rumus skornya |
| **TF-IDF + sinonim** | Sama, query diperluas dengan kamus sinonim aplikasi |
| **TF-IDF n-gram karakter** | Potongan 3–5 huruf, tanpa stemmer dan stopword. Diharapkan tahan typo dan imbuhan |
| **BM25**, **BM25 + sinonim** | Yang dipakai aplikasi (stemmer ringan) |
| **BM25 + Sastrawi**, **BM25 + Sastrawi + sinonim** | Tokenisasi dan stopword sama, stemmer diganti **Sastrawi 1.0.1** (berbasis kamus) |
| Gemma, Hybrid BM25 + sinonim + Gemma | Pembanding dari pengujian 06 (model dari cache `data/models`) |

## Hasil

| Metode | Sinonim Hit@1 | Baru Hit@1 | Persis Hit@1 | **Semua Hit@1** | Semua Hit@3 | MRR | Latensi/query | Bangun indeks |
|---|---|---|---|---|---|---|---|---|
| TF-IDF | 50% | 80% | 87% | 74% | 76% | 0,78 | 0,2 ms | 0 s |
| TF-IDF + sinonim | 92% | 100% | 87% | 93% | 93% | 0,95 | 0,4 ms | 0 s |
| TF-IDF n-gram karakter | 58% | 73% | 80% | 71% | 79% | 0,76 | 1,3 ms | 0,1 s |
| BM25 | 58% | 80% | 93% | 79% | 83% | 0,81 | 0,2 ms | 0 s |
| **BM25 + sinonim** (aplikasi) | 92% | 100% | 93% | **95%** | 98% | 0,97 | **0,4 ms** | **0 s** |
| BM25 + Sastrawi | 67% | 80% | 93% | 81% | 83% | 0,83 | 0,3 ms | **36 s** |
| BM25 + Sastrawi + sinonim | 92% | 100% | 93% | **95%** | 98% | 0,97 | 0,2 ms | (dari cache) |
| Gemma | 83% | 87% | 93% | 88% | 98% | 0,93 | 43 ms | 50 s |
| Hybrid BM25 + sinonim + Gemma | 100% | 100% | 93% | 98% | 100% | 0,99 | 30 ms | 50 s |

### Perbedaan per pertanyaan (peringkat chunk benar; – = tidak masuk 10 besar)

Hanya pertanyaan yang hasilnya berbeda antar metode leksikal:

| Pertanyaan | TF-IDF | TF-IDF + sin. | TF-IDF char | BM25 | BM25 + sin. | BM25 Sastrawi | BM25 Sastrawi + sin. |
|---|---|---|---|---|---|---|---|
| software lab microcontroller | 5 | 5 | 6 | **1** | **1** | **1** | **1** |
| pakaian untuk mahasiswi | 2 | 1 | 2 | 2 | 1 | **1** | 1 |
| boleh pakai hijab warna lain? | 4 | 1 | 2 | 3 | 1 | 2 | 1 |
| asisten yang jago jaringan siapa? | 1 | 4 | 1 | 1 | 2 | 1 | 2 |
| boleh ngemil di dalam ruangan praktikum? | 4 | 1 | 1 | 1 | 1 | 1 | 1 |
| siapa laboran lab? | 1 | 1 | – | 1 | 1 | 1 | 1 |
| research room 2 | 1 | 1 | 3 | 1 | 1 | 1 | 1 |
| lab mana yang cocok buat edit video? | – | 1 | 7 | – | 1 | – | 1 |
| siapa yang bisa saya hubungi? / di mana alamat lab? / nomor WA lab berapa? | – | 1 | – | – | 1 | – | 1 |
| jadwal sistem operasi | 4 | 4 | 5 | 5 | 5 | 5 | 5 |

## Temuan

### 1. TF-IDF kalah tipis dari BM25 di semua kondisi

Selisihnya konsisten tetapi kecil (2–5 poin, 1–2 pertanyaan). Penyebab utama terlihat pada
*"software lab microcontroller"*: TF-IDF menempatkannya di peringkat 5 karena normalisasi
cosine "menghukum" chunk lab yang panjang (daftar software dan spesifikasi). BM25 mengatur
pengaruh panjang dokumen lewat parameter `b`, sehingga chunk panjang yang relevan tetap menang.

### 2. TF-IDF n-gram karakter paling lemah (71%)

N-gram karakter memang tahan typo, tetapi pada data ini **semua chunk lab dan jadwal punya banyak
potongan huruf yang sama** ("lab", "pra", "kum"), sehingga sulit dibedakan. Typo juga sudah
ditangani oleh matcher rule-based (RapidFuzz) sebelum retrieval.

### 3. Kamus sinonim jauh lebih berpengaruh daripada pilihan rumus atau stemmer

| Perubahan | Kenaikan Hit@1 |
|---|---|
| TF-IDF → BM25 | +5 poin |
| Stemmer ringan → Sastrawi | +2 poin |
| **Tanpa → dengan kamus sinonim** | **+16 hingga +19 poin** |

Kegagalan terbesar metode leksikal adalah kata yang berbeda sama sekali ("telat", "hubungi",
"alamat", "edit video"). Stemmer apa pun tidak bisa mengubah "telat" menjadi "terlambat".

### 4. Sastrawi lebih benar secara bahasa, tetapi tidak berpengaruh pada pencarian

Dari 575 kata unik di data, **110 kata (19%)** di-stem berbeda. Sastrawi umumnya lebih benar:

| Kata | Stemmer ringan (aplikasi) | Sastrawi |
|---|---|---|
| perempuan | empu ❌ | perempuan |
| pemrograman | rogram ❌ | pemrograman |
| penulisan | ulis ❌ | tulis |
| pengembalian | embali ❌ | kembali |
| pendek | ndek ❌ | pendek |
| personal | sonal ❌ | personal |
| nama orang (mis. "rahman") | rahm ❌ | rahman |

Kesalahan stemmer ringan hampir tidak merugikan pencarian, karena **query dan dokumen di-stem
dengan cara yang sama**: "perempuan" di pertanyaan dan di data sama-sama menjadi "empu", sehingga
tetap bertemu. Masalah baru muncul jika dua kata berbeda menjadi bentuk yang sama, dan pada data
sekecil ini hal itu jarang terjadi.

### 5. Sastrawi sangat lambat

| | Stemmer ringan | Sastrawi |
|---|---|---|
| Stem 575 kata unik | **26 ms** | 36–170 detik (≈ 60–300 ms per kata, tergantung beban mesin) |
| Kata baru di pertanyaan | < 0,1 ms | hingga ~0,3 detik |

Jika dipakai di aplikasi, Sastrawi butuh cache hasil stem dan akan memperlambat pembangunan ulang
indeks setiap sync. Biaya ini tidak sebanding dengan hasilnya (0 poin dengan sinonim).

## Status sistem hari ini

| Pengujian | Hasil |
|---|---|
| `python -m pytest` | ✅ **269 lulus** (+1 test: analyzer/stemmer bisa ditukar tanpa mengubah default) |
| `python scripts/e2e_check.py` (mode hybrid) | ✅ **72/72** |
| Latensi end-to-end, median | rule 7 ms, retrieval 82 ms, saran 59 ms, fallback 44 ms |

Latensi hari ini sekitar dua kali lipat hasil 13 November ([07](07-end-to-end.md)), dan pytest
juga lebih lambat (8 detik vs 1,3 detik). Laptop sedang lebih sibuk; ini bukan perubahan kode,
karena jalur yang tidak memakai Gemma (rule-based) ikut melambat dengan rasio yang sama.

## Perubahan kode

| File | Perubahan |
|---|---|
| [app/rag/text.py](../../app/rag/text.py) | `analyze()` menerima parameter `stemmer` (default: stemmer ringan) |
| [app/rag/bm25.py](../../app/rag/bm25.py) | `BM25Index` menerima parameter `analyzer` (default: `analyze`) |
| [app/rag/synonyms.py](../../app/rag/synonyms.py) | `expand()` memakai analyzer yang sama dengan indeks |
| [experiments/retrieval_compare.py](../../experiments/retrieval_compare.py) | Metode TF-IDF, TF-IDF + sinonim, TF-IDF n-gram karakter, BM25 + Sastrawi (± sinonim); waktu bangun indeks per metode; opsi `--no-sastrawi` |
| [requirements-experiment.txt](../../requirements-experiment.txt) | `Sastrawi==1.0.1` (hanya untuk eksperimen) |
| [tests/test_rag.py](../../tests/test_rag.py) | Test analyzer kustom dipakai untuk dokumen, query, dan sinonim; default tidak berubah |

Default aplikasi tidak berubah, jadi perilaku chatbot sama persis dengan v2.6.0.

## Batasan

- **42 pertanyaan buatan pengembang.** Selisih 1–2 pertanyaan (2–5 poin) belum bermakna secara
  statistik. Yang bisa disimpulkan dengan cukup yakin hanyalah: kamus sinonim berpengaruh besar,
  dan TF-IDF n-gram karakter paling lemah.
- Sastrawi hanya diuji sebagai pengganti stemmer. Kamus stopword dan tokenisasi tetap milik aplikasi.
- Waktu diukur di laptop dengan beban yang berubah-ubah sepanjang hari.

## Rekomendasi

1. **Pertahankan BM25 + sinonim dengan stemmer ringan** di aplikasi.
2. **Jangan pakai TF-IDF maupun Sastrawi** di aplikasi untuk saat ini.
3. Upaya peningkatan kualitas sebaiknya diarahkan ke **kamus sinonim**, yang diisi dari
   pertanyaan nyata di log setelah deploy, bukan ke penggantian algoritma leksikal.
4. Eksperimen ini bisa diulang dengan set evaluasi dari log:
   `python -m experiments.retrieval_compare --models gemma --cache-dir data/models --detail`.

## Cara mengulang

```powershell
pip install -r requirements-experiment.txt
$env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
python -m experiments.retrieval_compare --models --detail                         # leksikal saja
python -m experiments.retrieval_compare --models gemma --cache-dir data/models --detail
```
