# Eksperimen: BM25 vs Embedding untuk Retrieval

**Tanggal:** 12 November 2026 (putaran 1 dan 2)
**Indeks pengujian:** [README](README.md)
**Skrip:** [experiments/retrieval_compare.py](../../experiments/retrieval_compare.py)
**Terkait:** §4.2 Retriever di [plan-hybrid-rag.md](../plan-hybrid-rag.md)

## Tujuan

Memilih retriever untuk mode hybrid RAG: metode mana yang paling sering mengambil potongan
data (chunk) yang benar untuk sebuah pertanyaan.

## Setup

| | |
|---|---|
| Data | `data/knowledge_base.json` hasil sync API ICLabs (11 Nov 2026) + `data/manual.json` → **98 chunk** (34 jadwal, 10 lab, 42 asisten, 3 peraturan, 1 sanksi, 2 pakaian, 1 kontak, 1 pimpinan, 4 dokumen) |
| Pertanyaan uji | **27** (12 *sinonim*: kata di pertanyaan berbeda dari kata di data; 15 *persis*: nama, kode kelas, hari, nama lab) |
| Mesin | Laptop pengembang, CPU saja (tanpa GPU) |
| Metrik | **Hit@1** / **Hit@3**: chunk benar ada di peringkat 1 / 3 teratas. **MRR**: rata-rata 1/peringkat (1.0 = selalu nomor 1) |

Metode:

| Metode | Keterangan |
|---|---|
| **BM25** | `app/rag/bm25.py`, dengan stemming ringan bahasa Indonesia (`app/rag/text.py`) |
| **Embedding MiniLM** | `paraphrase-multilingual-MiniLM-L12-v2` (0,22 GB, 384 dimensi) via fastembed/ONNX |
| **Embedding Gemma** | `google/embeddinggemma-300m` (1,24 GB, 768 dimensi) via fastembed/ONNX |
| **Hybrid** | BM25 + embedding, digabung dengan Reciprocal Rank Fusion (k=60, bobot sama) |

## Hasil

| Metode | Sinonim Hit@1 / Hit@3 | Persis Hit@1 / Hit@3 | **Semua Hit@1 / Hit@3** | MRR | Latensi/query | Waktu indeks |
|---|---|---|---|---|---|---|
| BM25 | 58% / 67% | 93% / 93% | 78% / 81% | 0.80 | **< 1 ms** | **0 s** |
| Embedding MiniLM | 83% / 92% | 13% / 53% | 44% / 70% | 0.58 | ~125 ms | ~16 s |
| Hybrid BM25 + MiniLM | 67% / 83% | 60% / 93% | 63% / 89% | 0.75 | ~143 ms | ~16 s |
| **Embedding Gemma** | **83% / 100%** | **93% / 100%** | **89% / 100%** | **0.94** | ~77 ms | ~60 s |
| Hybrid BM25 + Gemma | 67% / 75% | 93% / 100% | 81% / 89% | 0.86 | ~45 ms | ~60 s |

### Contoh per pertanyaan (peringkat chunk benar; – = tidak masuk 10 besar)

| Pertanyaan | BM25 | MiniLM | Gemma |
|---|---|---|---|
| lab mana yang cocok buat **edit video**? | – | – | **1** |
| kalau **telat** masuk praktikum gimana? | – | 1 | 2 |
| siapa yang bisa saya **hubungi**? | – | 1 | 1 |
| di mana **alamat** lab? | – | 1 | 1 |
| pakaian untuk **mahasiswi** | 2 | 1 | 1 |
| jadwal hari senin lab multimedia | 1 | 4 | 1 |
| kelas TI_SO-2 | 1 | – | 2 |
| software lab microcontroller | 1 | – | 1 |
| jadwal hari rabu di lab Computer Vision | 1 | 5 | 1 |
| jadwal kak *‹nama asisten›* | 1 | 3 | 1 |

## Temuan

1. **BM25 sangat andal untuk fakta persis** (93% Hit@1): nama, kode kelas, hari, nama lab. Tetapi
   BM25 **gagal pada sinonim** ("telat", "hubungi", "alamat", "edit video").
2. **Model embedding kecil (MiniLM) tidak cukup.** Ia kuat untuk sinonim, tetapi **jatuh di
   pertanyaan persis** (13% Hit@1). Ia sering tertukar antar hari dan antar lab karena chunk
   jadwal mirip satu sama lain. Panjang input model ini juga terbatas (sekitar 128 token),
   sehingga chunk jadwal dan profil asisten yang panjang ikut terpotong.
3. **Model embedding yang lebih besar (Gemma) unggul di kedua jenis**: 89% Hit@1 dan **100%
   Hit@3** untuk semua pertanyaan uji.
4. **Hybrid sederhana (RRF bobot sama) justru menurunkan hasil Gemma.** Untuk pertanyaan
   sinonim, BM25 memberi peringkat yang "salah dengan yakin", sehingga menarik hasil gabungan
   ke bawah. Hybrid hanya membantu ketika embedding-nya lemah (MiniLM).
5. **Informasi jadwal ada di dua jenis chunk** (jadwal per hari/lab dan profil asisten yang
   memuat daftar tugas), sehingga keduanya kadang bersaing. Untuk RAG ini tidak salah, karena
   keduanya berisi fakta yang benar, tetapi perlu diperhatikan saat menentukan top-k.

## Batasan (penting)

- **Set uji kecil dan disusun sendiri** (27 pertanyaan) oleh orang yang sudah mengenal datanya.
  Hasilnya cenderung **optimis**. Keputusan akhir harus diambil dari **pertanyaan nyata
  mahasiswa** (log pertanyaan, Fase 0 rencana hybrid).
- Latensi dan waktu indeks diukur di laptop, bukan di VPS ICLabs, yang CPU-nya dipakai bersama
  website dan API.
- Gemma butuh sekitar 1,2 GB disk dan memori sebanding saat berjalan, serta sekitar 60 detik
  CPU untuk mengindeks ulang 98 chunk **setiap sync**. Ini bisa dihemat dengan hanya
  meng-embed ulang chunk yang berubah.

## Rekomendasi sementara

| Pilihan | Kapan |
|---|---|
| **Embedding Gemma sebagai retriever utama** | Jika server mampu menampung model sekitar 1,2 GB dan beban CPU saat indeks ulang. Hasil terbaik di eksperimen ini |
| **BM25 sebagai cadangan** | Selalu tersedia, gratis, < 1 ms. Dipakai jika model embedding belum siap atau gagal dimuat |
| Hindari MiniLM dan RRF bobot sama | Keduanya kalah dari Gemma saja |

Langkah berikutnya: ulangi eksperimen ini dengan **set evaluasi dari pertanyaan nyata**, lalu
ukur memori dan CPU Gemma **di server sungguhan** sebelum memutuskan.

## Putaran 2: BM25 + kamus sinonim (12 Nov 2026)

Kelemahan BM25 di putaran 1 hampir seluruhnya ada pada **sinonim**. Karena itu ditambahkan
kamus sinonim ([app/rag/synonyms.py](../../app/rag/synonyms.py)): kata sehari-hari ("telat",
"hp", "cewek", "edit video") diperluas ke kata yang ada di data ("toleransi keterlambatan",
"handphone", "wanita", "Adobe Premiere"). Bobot kata hasil perluasan adalah 0,7, lebih kecil
daripada kata asli user (1,0).

Ditambahkan juga grup uji **"baru"** (15 parafrase) yang tidak dipakai saat menyusun kamus.
Total ada **42 pertanyaan**.

| Metode | Sinonim Hit@1 | Baru Hit@1 | Persis Hit@1 | **Semua Hit@1 / Hit@3** | MRR | Latensi | Indeks |
|---|---|---|---|---|---|---|---|
| BM25 | 58% | 80% | 93% | 79% / 83% | 0.81 | < 1 ms | 0 s |
| **BM25 + sinonim** | 92% | 100% | 93% | **95% / 98%** | 0.97 | **< 1 ms** | **0 s** |
| Embedding Gemma | 83% | 87% | 93% | 88% / 98% | 0.93 | ~28 ms | ~37 s |
| Hybrid (BM25+sinonim) + Gemma, RRF | 100% | 100% | 93% | 98% / 100% | 0.99 | ~24 ms | ~37 s |

### Temuan putaran 2

1. **Kamus sinonim menutup hampir semua kekalahan BM25.** Pertanyaan seperti "telat",
   "hubungi", "alamat", dan "edit video" naik dari tidak ditemukan menjadi peringkat 1. Biayanya
   nol: tanpa model, tanpa memori tambahan, latensi tetap di bawah 1 ms.
2. **BM25 + sinonim melampaui Gemma** di set ini (95% vs 88% Hit@1).
3. **Hybrid BM25+sinonim + Gemma adalah yang terbaik** (98%), tetapi hanya unggul tipis dan
   membawa seluruh biaya Gemma (model sekitar 1,2 GB dan indeks ulang setiap sync).
4. Satu kelemahan tersisa di semua metode: "jadwal sistem operasi" (BM25 peringkat 5), karena
   chunk dokumen modul dan profil asisten juga memuat nama mata kuliah itu.

### Peringatan: hasil ini terlalu optimis untuk BM25 + sinonim

Kamus sinonim dan grup "baru" **disusun oleh orang yang sama, pada sesi yang sama**. Grup
"baru" memang tidak dipakai untuk menyusun kamus, tetapi penyusunnya sudah tahu kata-kata apa
yang ada di kamus. Jadi angka 100% di grup "baru" **tidak membuktikan** bahwa kamus akan
bekerja sebaik ini untuk pertanyaan mahasiswa sungguhan. Kamus hanya menolong kata yang sudah
didaftarkan, sedangkan embedding bisa menangani kata yang belum pernah dilihat.

Uji yang adil baru bisa dilakukan dengan **pertanyaan nyata dari log**, yang ditulis oleh
orang yang tidak melihat kamus.

### Keputusan sementara

- **Pakai BM25 + sinonim** untuk Fase 1. Kualitasnya setara atau lebih baik daripada Gemma di
  set ini, tanpa biaya server.
- **Kamus dirawat dari log**: kata yang sering muncul di pertanyaan yang tidak terjawab
  ditambahkan ke `SYNONYMS`.
- **Gemma tetap jadi opsi** (sebaiknya sebagai hybrid dengan BM25+sinonim) jika log
  menunjukkan banyak pertanyaan dengan kata yang tidak ada di kamus, dan server mampu.

> **Lanjutan:** retriever hybrid BM25 + sinonim + Gemma diimplementasikan di aplikasi (v2.6.0) dan
> diuji pada router lengkap di [06-hybrid-gemma.md](06-hybrid-gemma.md).
> TF-IDF dan BM25 + stemmer Sastrawi dibandingkan di [08-eksperimen-tfidf-sastrawi.md](08-eksperimen-tfidf-sastrawi.md).

## Cara mengulang

```powershell
pip install -r requirements-experiment.txt
$env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
python -m experiments.retrieval_compare --models minilm gemma --detail
```
