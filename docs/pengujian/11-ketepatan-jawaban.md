# 11. Uji Ketepatan Jawaban Akhir

**Tanggal:** 18 November 2026
**Versi aplikasi:** 2.6.0 (commit `cf3fdb1`, aplikasi tidak diubah)
**Skrip:** [scripts/answer_accuracy.py](../../scripts/answer_accuracy.py)
**Indeks pengujian:** [README](README.md) · melengkapi [07](07-end-to-end.md)

## Ringkasan

| Pertanyaan | Jawaban |
|---|---|
| Seberapa tepat jawaban akhir? | **396 dari 432 (92%)** di mode BM25 maupun hybrid |
| Untuk pertanyaan yang ejaannya benar dan datanya ada? | **389 dari 400 (97%)** |
| Apakah bot pernah menyebut fakta yang bertentangan dengan data? | **Tidak ditemukan** pada 36 kegagalan. Semuanya jawaban terlalu umum, tidak terfilter, atau tidak terjawab |
| Kelemahan terbesar | **Ejaan dan singkatan nama lab/mata kuliah (2 dari 18 benar)**, lalu **data yang tidak ada (5 dari 14 benar)** |
| Keputusan | Inti jawaban layak dipakai. Empat perbaikan di bagian [Rekomendasi](#rekomendasi) perlu dikerjakan |

## Tujuan

Pengujian sebelumnya hanya memeriksa kategori atau chunk yang dipilih. Pengujian ini memeriksa
**teks yang diterima pengguna**: apakah fakta yang ditanyakan ada, lengkap, dan tidak tercampur
hal yang tidak ditanyakan.

## Cara pengujian

- Server uvicorn sungguhan, permintaan lewat `POST /api/chat`, data hasil sync 14 Nov 2026
  (98 chunk, 64 sesi jadwal, 10 lab, 42 asisten, 20 dokumen).
- **Kunci jawaban dihitung langsung dari `data/knowledge_base.json`**, tidak memakai kode responder.
  Untuk jadwal, skrip memeriksa jumlah sesi secara tepat dan mencocokkan jam, mata kuliah, serta kelas
  tiap sesi.
- 432 pertanyaan: kombinasi menyeluruh dari data (mis. semua hari × semua lab), ditambah 60 pertanyaan
  alami, 14 pertanyaan tentang data yang tidak ada, dan 18 variasi ejaan/singkatan.

```powershell
python scripts/answer_accuracy.py
$env:RETRIEVAL_EMBEDDING_ENABLED="false"; python scripts/answer_accuracy.py
```

| Putusan | Arti |
|---|---|
| **Benar** | Jawaban langsung memuat semua fakta wajib, tanpa fakta terlarang |
| **Lewat saran** | Bot memberi tombol saran, dan salah satu tombol menghasilkan jawaban benar |
| **Salah** | Bot menjawab, tetapi isinya tidak sesuai yang ditanyakan atau tidak lengkap |
| **Tak terjawab** | Bot mengaku tidak paham, atau semua tombol sarannya keliru |

## Hasil

| Kelompok | Jumlah | Benar | Lewat saran | Salah | Tak terjawab | Tepat |
|---|---|---|---|---|---|---|
| Jadwal per hari | 7 | 7 | 0 | 0 | 0 | 100% |
| Jadwal per lab | 10 | 7 | 0 | 0 | 3 | 70% |
| Jadwal hari × lab | 70 | 70 | 0 | 0 | 0 | 100% |
| Jadwal per mata kuliah | 13 | 12 | 0 | 0 | 1 | 92% |
| Jadwal per kelas | 15 | 15 | 0 | 0 | 0 | 100% |
| Jadwal hari ini/besok/lusa | 3 | 3 | 0 | 0 | 0 | 100% |
| Asisten per sesi | 60 | 59 | 0 | 0 | 1 | 98% |
| Lab: spesifikasi, software, kapasitas, daftar | 25 | 25 | 0 | 0 | 0 | 100% |
| Asisten: profil dan panggilan | 84 | 84 | 0 | 0 | 0 | 100% |
| Asisten: keahlian | 29 | 28 | 0 | 1 | 0 | 97% |
| Dokumen: modul | 7 | 7 | 0 | 0 | 0 | 100% |
| Dokumen: judul | 11 | 9 | 1 | 1 | 0 | 91% |
| Pimpinan | 6 | 6 | 0 | 0 | 0 | 100% |
| Pertanyaan alami | 60 | 52 | 4 | 2 | 2 | 93% |
| **Data tidak ada** | 14 | 4 | 1 | 8 | 1 | **36%** |
| **Ejaan & singkatan** | 18 | 2 | 0 | 13 | 3 | **11%** |
| **Total (mode BM25)** | **432** | **390** | **6** | **25** | **11** | **92%** |
| **Total (mode hybrid)** | **432** | **388** | **8** | **29** | **7** | **92%** |

Kedua mode gagal pada 36 pertanyaan yang **sama**. Bedanya hanya bentuk kegagalan. Contohnya
*"jadwal lab Research Room 1"*: BM25 memberi saran yang keliru, hybrid menjawab profil ruangannya.

## Penyebab 36 kegagalan

| # | Penyebab | Jumlah | Contoh | Yang dialami pengguna |
|---|---|---|---|---|
| 1 | **Nama lab, hari, atau mata kuliah salah eja/disingkat** | 16 | "jadwal lab mulmed", "jadwal lab cv", "jadwal hari seni", "jadwal pbo", "spek lab mulmed" | Filter tidak terbaca, bot menampilkan **ringkasan seluruh jadwal** |
| 2 | **Data yang diminta tidak ada, tetapi bot tidak mengatakannya** | 8 | "jadwal biologi", "modul fisika", "siapa asisten biologi", "spesifikasi lab kimia" | Bot menampilkan seluruh jadwal, modul, atau asisten seolah relevan |
| 3 | **Skor keyword seri di matcher** | 6 | "jadwal lab Research Room 1" (jadwal = laboratorium), "jadwal Struktur Data" ("struktur" adalah keyword pimpinan) | Pertanyaan yang jelas malah masuk saran atau jawaban lain |
| 4 | **Kasus khusus** | 6 | Lihat di bawah | Beragam |

Enam kasus khusus:

| Pertanyaan | Masalah |
|---|---|
| "asisten yang ahli C++" | Tanda "++" terbuang saat tokenisasi, sehingga bot meminta pengguna menyebut bidangnya |
| "Pemutakhiran Modul Praktikum" | Judul SOP ini memuat kata "modul", sehingga yang tampil daftar modul |
| "kalau PC lab rusak gara-gara saya?" | Kata "PC" mengarah ke laboratorium, seharusnya sanksi |
| "pakaian untuk mahasiswi" | Kata "mahasiswi" tidak dikenali, sehingga aturan pria ikut tampil |
| "lab ada di lantai berapa?" | Tidak dikenali, padahal lantai ada di data kontak |
| "ada berapa lab praktikum?" | Tidak dikenali, padahal jumlahnya ada di daftar lab |

## Batasan

- **Kebenaran diukur terhadap `knowledge_base.json`**, bukan terhadap kondisi lab sebenarnya. Kesalahan
  di API ICLabs tidak akan terdeteksi.
- Pemeriksaan berbasis fakta wajib. Fakta keliru yang tidak termasuk daftar periksa bisa lolos, jadi
  temuan "tidak ada fakta yang bertentangan" hanya berlaku untuk 36 kegagalan yang diperiksa manual.
- Pertanyaan alami ditulis pengembang, sehingga belum mewakili gaya bahasa mahasiswa.
- Kelompok ejaan dan data tidak ada sengaja dibuat sulit, sehingga persentasenya bukan perkiraan
  ketepatan di production.
- Dua kunci jawaban diperbaiki setelah putaran pertama karena kuncinya yang keliru: salah ketik pada
  "iclabs memiliki", dan "template laporan" yang menuntut judul dokumen yang memang tidak ada di data.

## Rekomendasi

Urutan berdasarkan dampak dibanding usaha:

1. **Kenali alias dan typo nama lab, hari, dan mata kuliah** (16 kasus). Tambahkan alias seperti `mulmed`,
   `comvis`, `cv`, `ds`, `micro`, `pbo`, `strukdat` di `LAB_ALIASES`, lalu fuzzy match untuk entitas.
   Alias `mulmed`, `cv`, `ds`, `comvis`, dan `micro` terbukti diketik di log pertanyaan.
2. **Katakan terus terang jika data tidak ada** (8 kasus). Jika pertanyaan menyebut filter yang tidak
   dikenal, jawab "belum ada data untuk ...", jangan menampilkan seluruh daftar.
3. **Perbaiki seri keyword** (6 kasus): hapus `struktur` dari keyword pimpinan atau ganti dengan
   `struktur organisasi`, dan menangkan `jadwal` jika seri dengan `laboratorium`.
4. **Perbaiki enam kasus khusus** di atas, termasuk bug "laporan" ≈ "laboran" dari [10](10-klasifikasi-intent.md).
