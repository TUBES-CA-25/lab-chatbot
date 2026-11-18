# 12. Uji Beban

**Tanggal:** 18 November 2026
**Versi aplikasi:** 2.6.0 (commit `cf3fdb1`, aplikasi tidak diubah)
**Skrip:** [scripts/load_test.py](../../scripts/load_test.py)
**Indeks pengujian:** [README](README.md)

## Ringkasan

| Pertanyaan | Jawaban |
|---|---|
| Sanggupkah 1 worker melayani 200 pengguna aktif? | **Ya, di laptop pengujian.** 0 error, 95% jawaban di bawah **18 ms** (BM25) atau **50 ms** (hybrid) |
| Kapasitas maksimum | **466 permintaan/detik** (BM25) dan **160 permintaan/detik** (hybrid) |
| RAM server | **~90 MB** (BM25) dan **~620 MB** (hybrid) |
| Apakah rate limit bekerja di balik proxy? | **Ya.** 30 permintaan lolos, 5 ditolak (429), dan IP lain tidak ikut terblokir |
| Risiko yang ditemukan | **Mode hybrid sangat boros CPU**, dan **riwayat sesi tidak pernah dihapus dari memori** (~2 MB per 1.000 sesi) |
| Keputusan | Aplikasi aman untuk beban yang diperkirakan, tetapi **angka ini belum berlaku untuk server production**. Uji ulang mode hybrid di server sebelum diaktifkan |

## Tujuan

Mengetahui batas satu worker uvicorn, sesuai konfigurasi production, sebelum widget dipasang di semua
halaman website ICLabs.

## Setup

| | |
|---|---|
| Server | `uvicorn --workers 1 --proxy-headers --forwarded-allow-ips 127.0.0.1`, proses terpisah, log pertanyaan aktif |
| Mesin | Laptop pengembang, Windows 11, 20 CPU logis. Klien beban berjalan di mesin yang sama |
| Campuran pertanyaan | 70% dikenali rule-based, 20% masuk retrieval, 10% di luar topik |
| Rate limit | Dimatikan pada skenario A, B, D. Dinyalakan pada skenario C |

| Skenario | Cara | Durasi |
|---|---|---|
| **A. Jenuh** | 1–50 klien mengirim tanpa jeda | 20 detik per tingkat |
| **B. Realistis** | 25–200 pengguna, masing-masing bertanya tiap 3–7 detik | 40 detik per tingkat |
| **C. Rate limit** | 35 permintaan dari satu IP lewat `X-Forwarded-For`, lalu 1 dari IP lain | – |
| **D. Memori** | 20.000 sesi baru, masing-masing satu pertanyaan | Sampai selesai |

```powershell
python scripts/load_test.py --mode bm25
python scripts/load_test.py --mode hybrid
```

## Hasil

### A. Jenuh

| Klien | BM25: req/detik | p50 | p95 | p99 | Hybrid: req/detik | p50 | p95 | p99 |
|---|---|---|---|---|---|---|---|---|
| 1 | 238 | 4 ms | 5 ms | 6 ms | 88 | 6 ms | 29 ms | 32 ms |
| 5 | **466** | 10 ms | 16 ms | 23 ms | **160** | 14 ms | 98 ms | 114 ms |
| 10 | 317 | 19 ms | 90 ms | 206 ms | 160 | 16 ms | 216 ms | 240 ms |
| 20 | 235 | 35 ms | 283 ms | 447 ms | 121 | 87 ms | 531 ms | 865 ms |
| 50 | 190 | 177 ms | 755 ms | 1.194 ms | 105 | 308 ms | 1.368 ms | 2.215 ms |

Tidak ada error di semua tingkat. Setelah melewati puncak, throughput turun dan latensi naik, tetapi
server tetap melayani semua permintaan.

### B. Realistis

| Pengguna | Req/detik | BM25: p95 | p99 | CPU | RAM | Hybrid: p95 | p99 | CPU | RAM |
|---|---|---|---|---|---|---|---|---|---|
| 25 | 4,2 | 13 ms | 17 ms | 2% | 84 MB | 33 ms | 35 ms | 585% | 619 MB |
| 50 | 8,4 | 13 ms | 21 ms | 3% | 84 MB | 33 ms | 54 ms | 907% | 619 MB |
| 100 | 16,8 | 14 ms | 18 ms | 6% | 86 MB | 37 ms | 53 ms | 1.214% | 621 MB |
| 200 | 33 | 18 ms | 28 ms | 12% | 89 MB | 50 ms | 74 ms | 1.303% | 624 MB |

100% CPU = satu inti logis penuh. Tidak ada error di semua tingkat.

### C. Rate limit

| Pemeriksaan | Hasil |
|---|---|
| 35 permintaan dari IP A | 30 lolos, 5 ditolak (429) ✅ |
| 1 permintaan dari IP B setelahnya | 200 ✅ |

### D. Pertumbuhan memori

| Mode | Sebelum | Sesudah 20.000 sesi | Per 1.000 sesi |
|---|---|---|---|
| BM25 | 89 MB | 130 MB | **2,0 MB** |
| Hybrid | 624 MB | 655 MB | **1,6 MB** |

## Temuan

1. **Mode BM25 sangat ringan.** 200 pengguna aktif hanya memakai ~12% dari satu inti CPU.
2. **Mode hybrid boros CPU.** Dengan hanya 25 pengguna, proses memakai hampir 6 inti logis. Sebagian
   angka ini kemungkinan berasal dari thread ONNX Runtime yang menunggu aktif, sehingga bukan beban
   kerja murni. Tetapi di VPS dengan sedikit inti, Gemma bisa berebut CPU dengan website ICLabs.
3. **Riwayat sesi tidak pernah dihapus.** `ConversationStore` membatasi jumlah pesan per sesi, tetapi
   tidak membatasi jumlah sesi. RAM terus bertambah sampai server di-restart. Pertumbuhannya kecil
   (1.000 sesi/hari ≈ 60 MB/bulan), tetapi tidak terbatas.
4. **Waktu siap singkat:** 1,3 detik (BM25) dan 3,6 detik (hybrid, model dan embedding sudah di-cache).

## Batasan

- **Laptop 20 CPU logis jauh lebih kuat dari VPS pada umumnya.** Angka kapasitas tidak bisa dipindahkan
  langsung ke server.
- Klien beban berjalan di mesin yang sama dan ikut memakai CPU, sehingga kapasitas maksimum bisa lebih
  rendah dari kemampuan server sebenarnya.
- Apache, HTTPS, dan jaringan tidak ikut diuji.
- Tiap tingkat hanya 20–40 detik, sehingga masalah jangka panjang belum terlihat.
- Skenario realistis lebih intens dari perkiraan penggunaan nyata, karena tiap pengguna bertanya setiap
  3–7 detik.

## Rekomendasi

1. **Mulai production dengan mode BM25** (`RETRIEVAL_EMBEDDING_ENABLED=False`) jika jumlah inti CPU server
   sedikit. Aktifkan hybrid setelah diukur di server.
2. **Jika hybrid dipakai, batasi thread ONNX Runtime** agar tidak menghabiskan semua inti, lalu ukur ulang.
3. **Tambahkan batas umur atau jumlah sesi** di `ConversationStore`, misalnya hapus sesi yang tidak aktif
   selama 24 jam.
4. **Ulangi uji ini di server staging** sebelum widget dipasang di semua halaman. Jangan arahkan ke
   website production pada jam praktikum.
