# 06. Pengujian Retrieval Hybrid BM25 + Gemma

**Tanggal:** 13 November 2026
**Versi aplikasi:** 2.6.0
**Indeks pengujian:** [README](README.md)
**Terkait:** [05 Fallback retrieval](05-fallback-retrieval.md) (mode BM25),
[04 Eksperimen retrieval](04-eksperimen-retrieval.md)

## Tujuan

Mengganti pencarian BM25 + sinonim di jalur fallback dengan **gabungan BM25 + sinonim dan
embedding Gemma** (`google/embeddinggemma-300m`), lalu memastikan:
1. kualitas jawaban dan saran tidak turun dibanding BM25 saja,
2. bot tetap tidak menjawab pertanyaan di luar topik,
3. aplikasi tetap berjalan normal jika model tidak tersedia,
4. biaya server (RAM, disk, CPU) terukur.

## Rancangan

```
pertanyaan tidak dikenali rule-based
   ├── BM25 + sinonim ── hanya ikut jika cocok lewat kata khas & keyakinan ≥ 0,12
   └── Gemma ─────────── hanya chunk dengan kemiripan ≥ 0,30
            ▼ digabung (Reciprocal Rank Fusion; skor seri → pilihan Gemma)
   ├── BM25 & Gemma memilih chunk teratas yang SAMA, kemiripan ≥ 0,45,
   │   unggul ≥ 0,05 dari chunk kedua Gemma ──────────────► jawab       (source: retrieval)
   ├── kemiripan ≥ 0,40, atau BM25 yakin (≥ 0,35) ────────► saran       (source: suggest)
   └── lainnya ───────────────────────────────────────────► tidak paham (source: fallback)
```

| Komponen | File |
|---|---|
| Model, cache embedding, pembangunan indeks di latar belakang | [app/rag/embedding.py](../../app/rag/embedding.py) |
| Logika hybrid | `_retrieve_hybrid` di [app/rag/fallback.py](../../app/rag/fallback.py) |
| Status di `/api/health` | [app/api/routes/health.py](../../app/api/routes/health.py) |

**Ketahanan:** model dimuat di thread latar belakang. Jika model dimatikan
(`RETRIEVAL_EMBEDDING_ENABLED=False`), belum siap, gagal diunduh atau dimuat, atau RAM habis,
retrieval otomatis memakai mode BM25 dari pengujian 05.

## Kalibrasi ambang

Sinyal diukur dengan model asli pada 42 pertanyaan relevan dan 22 pertanyaan di luar topik.

| Sinyal | Relevan | Di luar topik |
|---|---|---|
| Kemiripan Gemma tertinggi | 0,28–0,68 (umumnya > 0,40) | 0,14–0,39 |
| BM25 & Gemma sepakat soal chunk teratas | 34 dari 42 | 2 dari 22 ("praktikum", "biaya kuliah"), keduanya dengan kemiripan < 0,40 |

**Kesepakatan kedua metode** adalah sinyal terkuat bahwa chunk teratas benar. Karena itu jawaban
langsung hanya diberikan jika keduanya sepakat.

## Hasil: router lengkap, data asli, model asli

### 42 pertanyaan relevan

| Jalur | BM25 saja (v2.5.0) | **Hybrid (v2.6.0)** |
|---|---|---|
| Rule-based (tidak berubah) | 33 | 33 |
| Retrieval: dijawab | 4, semua benar | 4, semua benar |
| Saran | 5, semua memuat chunk benar | 5, semua memuat chunk benar |
| Fallback | 0 | 0 |

Perbedaan kecil: untuk "lab buat belajar arduino", Lab Microcontroller kini muncul sebagai saran
**kedua** (Gemma menempatkan Lab IoT di atas), bukan pertama.

### Pertanyaan di luar topik

| | BM25 saja | **Hybrid** |
|---|---|---|
| Dijawab | 0 | 0 |
| Saran | 2 ("machine learning", "biaya kuliah") | **1** ("machine learning") |
| Fallback | sisanya | sisanya |

### Pertanyaan dengan kata di luar kamus sinonim

Ini jenis pertanyaan yang **diharapkan** menjadi keunggulan Gemma. Uji kecil, 8 pertanyaan.
Kolom "Router" menunjukkan siapa yang menangani pertanyaan di aplikasi sungguhan. Lapisan
retrieval hanya dipakai jika rule-based tidak mengenali pertanyaan.

| Pertanyaan | Router | Retrieval BM25 saja | Retrieval hybrid |
|---|---|---|---|
| kalau sakit tidak bisa ikut praktikum gimana | retrieval | saran: peraturan kehadiran | sama |
| dosen pembimbing riset | retrieval | saran: ruang riset | sama |
| siapa yang ngurus peminjaman barang | retrieval | saran: SOP | tidak paham ❌ |
| ruang yang ada proyektornya | retrieval | saran: ruang riset | tidak paham |
| pengen bikin film pendek | retrieval | tidak paham | tidak paham |
| lab yang komputernya paling kencang | rule-based (lab) | (tidak dipakai) | (tidak dipakai) |
| mau minjam ruangan buat rapat | rule-based (lab) | (tidak dipakai) | (tidak dipakai) |
| boleh pakai sandal? | rule-based (aturan) | (tidak dipakai) | (tidak dipakai) |

Untuk 5 pertanyaan yang benar-benar sampai ke retrieval, **hybrid tidak menang di satu pun**,
dan memberi "tidak paham" di 2 pertanyaan yang oleh BM25 saja diberi saran yang masuk akal.

Hybrid lebih **ketat**: saran dari BM25 saja baru diberikan jika keyakinan BM25 ≥ 0,35 (mode
BM25 cukup 0,12), karena dalam mode hybrid Gemma yang menjadi penjaga utama relevansi.

### Kesimpulan jujur

Pada set uji yang ada, **hybrid belum terbukti lebih baik daripada BM25 + sinonim**: hasil
pertanyaan relevan sama, hybrid sedikit lebih baik menolak pertanyaan di luar topik (1 vs 2
saran), dan untuk kata di luar kamus hybrid justru lebih sering menjawab "tidak paham".
Biayanya: ~0,6–0,9 GB RAM dan 1,2 GB disk.

Keunggulan Gemma yang diharapkan (memahami kata yang belum ada di kamus) **hanya bisa dibuktikan
dengan pertanyaan nyata mahasiswa**. Bandingkan `sumber` dan `referensi` di log pertanyaan
setelah deploy, lalu putuskan apakah mode hybrid dipertahankan (`RETRIEVAL_EMBEDDING_ENABLED`).

## Biaya sumber daya (laptop pengembang, CPU, Windows 11)

| | Hasil |
|---|---|
| RAM proses | 46 MB tanpa model → **~620 MB** dengan model (puncak ~910 MB saat dimuat) |
| Disk | 1,2 GB model + 317 KB cache embedding |
| Indeks pertama (98 chunk) | 37 detik (eksperimen 04) hingga 271 detik (saat CPU dipakai proses lain). **Sekali saja** |
| Start ulang (cache di disk) | ~9 detik memuat model, **0 chunk di-embed ulang** |
| Sync tiap jam (data sama) | 0,04 detik, 0 chunk di-embed ulang |
| Latensi per pertanyaan | ~300 ms untuk pertanyaan pertama setelah start, lalu **30–60 ms** |

## Pengujian otomatis

**File:** [tests/test_hybrid.py](../../tests/test_hybrid.py) (15 test), memakai **embedder
palsu** yang bisa dikendalikan. Test menentukan chunk mana yang "dipilih Gemma" beserta
kemiripannya, tanpa mengunduh model. Total suite: **268 lulus**.

| Skenario | Status |
|---|---|
| BM25 & Gemma sepakat dan yakin → jawab | ✅ |
| Keduanya tidak sepakat → saran berisi pilihan keduanya | ✅ |
| Sepakat tetapi dua chunk sama mirip → saran | ✅ |
| Sepakat tetapi kemiripan rendah → tidak menjawab | ✅ |
| Gemma menemukan chunk yang tidak ditemukan BM25 (kata di luar kamus) → saran | ✅ |
| Di luar topik → fallback | ✅ |
| Sync dengan data sama → 0 embedding ulang; satu chunk berubah → hanya 1 yang di-embed ulang | ✅ |
| Cache di disk bertahan setelah restart; cache rusak dibangun ulang | ✅ |
| Model gagal dimuat (mis. `MemoryError`) atau belum siap → BM25 saja | ✅ |
| `/api/health` menampilkan `retrieval.method` (`hybrid`/`bm25`) dan status model | ✅ |
| **Menyalakan aplikasi saat test tidak pernah memuat atau mengunduh model asli** | ✅ |

## Bug yang ditemukan selama pengujian

| Bug | Penyebab | Perbaikan | Test pencegah regresi |
|---|---|---|---|
| Chunk yang jelas juara di satu metode kalah oleh chunk "lumayan" di kedua daftar (mis. jadwal yang memuat kata "praktikum") | Ekor panjang ranking ikut dihitung RRF | Hanya hasil Gemma dengan kemiripan ≥ 0,30 dan hasil BM25 dengan skor ≥ 30% skor teratas yang digabung | `test_disagreement_becomes_suggestion` |
| Temuan Gemma kalah oleh kecocokan BM25 yang kebetulan ("film pendek" → "kuku dipotong pendek") | BM25 dengan keyakinan sangat rendah tetap ikut digabung | BM25 hanya ikut jika lolos syarat kata khas & keyakinan ≥ 0,12; skor seri dimenangkan Gemma | `test_gemma_finds_what_bm25_cannot` |
| Test `/api/health` memicu pemuatan model asli di latar belakang (di CI akan mengunduh 1,2 GB) | Mode hybrid diaktifkan sebelum aplikasi dinyalakan di test | Urutan test diperbaiki; `conftest.py` mematikan mode hybrid | `test_app_startup_does_not_load_model_in_tests` |

## Batasan

- Semua set uji disusun pengembang, dan pertanyaan "kata di luar kamus" hanya 8.
- Biaya diukur di laptop, bukan VPS ICLabs. RAM VPS **wajib dicek** sebelum deploy
  ([deploy.md](../deploy.md#retrieval-hybrid-model-gemma-cek-kapasitas-server-dulu)).
- Model `embeddinggemma-300m` tunduk pada *Gemma Terms of Use* dari Google. Penggunaan untuk
  layanan informasi kampus umumnya diperbolehkan, tetapi baca ketentuannya sebelum rilis.

## Tindak lanjut

- Setelah deploy, bandingkan hybrid vs BM25 memakai pertanyaan nyata dari log: berapa yang dijawab
  atau diberi saran dengan benar oleh masing-masing.
- Jika hybrid tidak memberi nilai tambah yang berarti, matikan untuk menghemat ~0,6 GB RAM server.
