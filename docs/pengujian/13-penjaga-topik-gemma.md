# 13. Eksperimen Penjaga Topik dengan Gemma

**Tanggal:** 18 November 2026
**Versi aplikasi:** 2.6.0 (commit `cf3fdb1`, aplikasi tidak diubah)
**Skrip:** [experiments/guard_gemma.py](../../experiments/guard_gemma.py)
**Indeks pengujian:** [README](README.md) · lanjutan dari [10](10-klasifikasi-intent.md)

## Ringkasan

| Pertanyaan | Jawaban |
|---|---|
| Apakah penjaga mengurangi jawaban keliru untuk pertanyaan jebakan? | **Ya, sebagian.** Dari 40 jebakan, yang dijawab turun dari **40 menjadi 25** (varian terbaik) |
| Apakah pertanyaan valid ikut ditolak? | **Tidak ada** dari 49 pertanyaan valid yang dikenali matcher |
| Berapa biayanya? | **~33 ms per pertanyaan** di CPU laptop, untuk semua pertanyaan yang dijawab matcher |
| Keputusan | **Belum dipasang.** 62% jebakan masih lolos. Angka 88% di dokumen 10 tidak terulang setelah ambang dibuat aman |

## Tujuan

[Dokumen 10](10-klasifikasi-intent.md) menemukan matcher menjawab semua pertanyaan jebakan, yaitu
pertanyaan di luar topik yang memuat kata kunci lab. Eksperimen ini menguji apakah Gemma bisa menolak
pertanyaan seperti itu **tanpa mengganggu pertanyaan yang sudah dijawab benar**.

## Alur yang diuji

```
Pertanyaan -> matcher mengenali kategori?
                 tidak -> retrieval (seperti sekarang)
                 ya    -> penjaga menghitung P(di luar topik)
                            P < ambang  -> jawaban matcher
                            P >= ambang -> matcher diabaikan, masuk retrieval
```

| Varian | Aturan |
|---|---|
| **Tanpa penjaga** | Aplikasi sekarang |
| **Penjaga** | Veto jika P ≥ ambang |
| **Penjaga + pengecualian** | Sama, tetapi tidak pernah memveto pertanyaan yang menyebut lab, asisten, atau mata kuliah yang ada di data |

## Setup

| | |
|---|---|
| Model | Vektor EmbeddingGemma → regresi logistik biner (di luar topik vs bertopik) |
| Data latih | 1.052 sintetis + 107 log berlabel |
| Validasi (memilih ambang) | Log dengan validasi silang 5 lipatan + 82 pertanyaan uji dari dokumen 10 |
| **Holdout (penilaian akhir)** | **50 pertanyaan valid + 40 jebakan baru**, ditulis sebelum hasil apa pun dilihat dan dinilai sekali |
| Syarat ambang | Ambang terendah dengan veto keliru ≤ 2% pada validasi |
| Penilaian | Alur `answer()` aplikasi yang lengkap, mode hybrid |

```powershell
$env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
python -m experiments.guard_gemma
```

## Hasil

### Pemilihan ambang (validasi)

| Varian | Ambang terkunci | Veto keliru | Di luar topik ditolak |
|---|---|---|---|
| Penjaga | 0,70 | 1 dari 90 (1,1%) | 5 dari 21 (24%) |
| Penjaga + pengecualian | 0,45 | 1 dari 90 (1,1%) | 10 dari 21 (48%) |

### Holdout

| Varian | Valid dijawab benar | Veto keliru | **Jebakan masih dijawab** | Jebakan ditolak |
|---|---|---|---|---|
| Tanpa penjaga (sekarang) | 48 dari 50 | – | **40 dari 40 (100%)** | 0 |
| Penjaga, ambang 0,70 | 48 dari 50 | 0 | 34 dari 40 (85%) | 6 |
| **Penjaga + pengecualian, ambang 0,45** | **48 dari 50** | **0** | **25 dari 40 (62%)** | **15** |

Dengan sampel sekecil ini, tingkat penolakan jebakan 15 dari 40 (38%) berada di rentang kepercayaan 95%
sekitar **24–53%**. Veto keliru 0 dari 49 masih sejalan dengan tingkat sebenarnya hingga sekitar **7%**.

## Temuan

1. **Pengecualian entitas sangat membantu.** Pertanyaan yang menyebut nama lab atau asisten aman dari
   veto, sehingga ambang bisa diturunkan dari 0,70 ke 0,45. Jebakan yang ditolak naik dari 6 ke 15.
2. **Tidak ada pertanyaan valid yang dirugikan di holdout.** Dua pertanyaan valid yang gagal memang
   sudah gagal tanpa penjaga.
3. **Jebakan yang lolos umumnya mirip pertanyaan lab:** *"format cv lamaran kerja"* (P = 0,14),
   *"alamat kantor samsat makassar"* (0,04), *"logo partai politik"* (0,08), *"aturan puasa ramadan"* (0,13).
   Modelnya masih mengikuti kata seperti "format", "alamat", dan "aturan".
4. **Angka di dokumen 10 terlalu optimis untuk dipakai langsung.** Gemma menolak 88% jebakan di sana, tetapi
   memakai ambang tanpa batas veto keliru dan menolak 12% pertanyaan bertopik. Setelah pertanyaan valid
   dilindungi, penolakan jebakan menjadi 38%.
5. **Biaya tambahan nyata.** Pertanyaan rule-based sekarang dijawab dalam hitungan milidetik, penjaga
   menambah ~33 ms pada setiap pertanyaan tersebut. Penjaga juga hanya aktif saat Gemma sudah dimuat.

## Batasan

- Holdout ditulis pengembang dan jebakannya sengaja memuat kata kunci. Proporsinya tidak mewakili
  pertanyaan nyata, sehingga 62% **bukan** perkiraan di production.
- Ambang dipilih dari hanya 21 pertanyaan di luar topik yang dikenali matcher.
- Satu model, satu pembagian data, dan satu kali penilaian holdout.

## Rekomendasi

1. **Jangan pasang penjaga dulu.** Manfaatnya terukur tetapi 62% jebakan masih lolos, dan menambah
   dependensi scikit-learn serta ~33 ms per pertanyaan.
2. **Dahulukan perbaikan di [dokumen 11](11-ketepatan-jawaban.md).** Kegagalan di sana menyangkut
   pertanyaan yang memang ditanyakan mahasiswa.
3. **Ulangi eksperimen ini setelah ada log production.** Tambahkan pertanyaan di luar topik yang nyata
   ke data latih. Holdout di dokumen ini sudah terpakai, jadi penilaian berikutnya perlu holdout baru.
