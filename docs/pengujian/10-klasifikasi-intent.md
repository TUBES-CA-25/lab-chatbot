# 10. Eksperimen Klasifikasi Intent (Data Sintetis + Log)

**Tanggal:** 17 November 2026
**Versi aplikasi:** 2.6.0 (commit `b4fc731`, aplikasi tidak diubah)
**Skrip:** [experiments/intent_classify.py](../../experiments/intent_classify.py) · data: [experiments/intent_data.py](../../experiments/intent_data.py)
**Indeks pengujian:** [README](README.md) · lanjutan dari [04](04-eksperimen-retrieval.md), [06](06-hybrid-gemma.md), [09](09-eksperimen-reranker.md)

## Ringkasan

| Pertanyaan | Jawaban |
|---|---|
| Apakah model klasifikasi lebih tepat dari matcher keyword? | **Ya, di set uji buatan:** IndoBERT 93% vs matcher 65%. **Di log, selisihnya kecil:** 84% vs 76% |
| Kelemahan matcher yang paling jelas | **Pertanyaan jebakan:** di luar topik tetapi mengandung keyword ("kapan wisuda", "kontak pemadam kebakaran"). Matcher salah di **16 dari 16**, model menolak 69–88% |
| Apakah data log membantu? | **Ya, untuk nama asisten dan singkatan** (ketepatan log naik 8–17 poin). Tetapi kemampuan menolak jebakan turun (Gemma 88% → 75%, IndoBERT 81% → 69%) |
| Biaya IndoBERT | Latih 4–8 menit per model di CPU laptop, prediksi ~25 ms, butuh torch + transformers (dependensi baru ~1 GB) |
| Keputusan | **Belum dipasang di aplikasi.** Data log masih terlalu sedikit (107 pertanyaan, kebanyakan dari pengembang) dan label belum divalidasi orang kedua |

## Tujuan

Menguji apakah language model jenis **encoder** bisa menggantikan atau membantu matcher keyword
([app/services/matcher.py](../../app/services/matcher.py)) dalam menentukan kategori pertanyaan.
Data latih yang dipakai adalah **data sintetis** ditambah **pertanyaan dari log**, sesuai permintaan.

## Setup

### Label (9 kelas)

Tujuh kategori matcher (`jadwal`, `laboratorium`, `aturan`, `kontak`, `pimpinan`, `dokumen`,
`asisten`), ditambah `greeting` dan **`lainnya`**. `lainnya` dipakai untuk pertanyaan di luar
topik **dan** pertanyaan yang terlalu samar ("lab", "kapan", "tes"), karena di kedua kasus bot
sebaiknya tidak menebak. "jadwal kak X" diberi label `asisten`, sesuai `TIE_BREAKS` di matcher.

### Data

| Data | Jumlah | Asal | Di-commit? |
|---|---|---|---|
| Sintetis | 1.052 (≈120 per kelas) | Templat × slot (nama lab, hari, mata kuliah dari KB; nama asisten dari KB saat dijalankan), lalu variasi gaya chat: singkatan ("brp", "jdwl"), typo acak, "kak/min/dong" | Ya (generator, tanpa nama orang) |
| Log berlabel | 107 pertanyaan unik | `data/questions/2026-11.jsonl` (11–13 Nov), **dilabeli ulang manual**. Label dari log tidak dipakai karena itu tebakan matcher | **Tidak** (`data/questions/intent_labels.jsonl`, gitignored karena berisi pertanyaan pengguna) |
| Set uji buatan | 82 | 42 pertanyaan uji retrieval ([04](04-eksperimen-retrieval.md)) dipetakan ke kategori, 18 pertanyaan di luar topik ([09](09-eksperimen-reranker.md)), **16 pertanyaan jebakan** (baru), 6 sapaan (baru) | Ya |

Sebaran label log: asisten 25, lainnya 25, laboratorium 14, dokumen 13, aturan 12, jadwal 10,
pimpinan 6, kontak 2, greeting 0. Teks yang sama persis antara data latih dan data uji dibuang
dari data latih.

### Metode

| Metode | Keterangan |
|---|---|
| **matcher** | Rule-based yang dipakai aplikasi sekarang. `None` dihitung sebagai `lainnya` |
| **tfidf** | TF-IDF kata (1–2 gram) + n-gram karakter (2–5) → regresi logistik |
| **gemma** | Vektor EmbeddingGemma (model yang sudah dipakai mode hybrid) → regresi logistik |
| **indobert** | Fine-tune `indobenchmark/indobert-base-p1` (124 juta parameter), 4 epoch, lr 3e-5, batch 16 |
| **matcher+X** | Matcher dulu; model X hanya dipakai jika matcher tidak mengenali (`None`) |
| **veto-X** | Seperti matcher+X, tetapi model boleh **menolak** jawaban matcher (jika model bilang `lainnya`) |

Semua model memakai ambang 0,5: jika peluang tertinggi < 0,5, hasilnya `lainnya`.

### Skema data latih

- **S**: sintetis saja.
- **S+L**: sintetis + log. Ketepatan **pada log** diukur dengan **validasi silang 5 lipatan**:
  pertanyaan log yang diuji tidak pernah ikut dilatih. Set uji buatan dinilai dengan suara
  terbanyak dari 5 model lipatan.

### Cara menjalankan

```powershell
pip install -r requirements-experiment.txt
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
$env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
python -m experiments.intent_classify --methods tfidf gemma indobert --detail
```

Mesin: laptop pengembang, Windows 11, CPU saja, Python 3.12, torch 2.15 (CPU),
transformers 5.23, scikit-learn 1.9.1. Satu putaran penuh memakan ~38 menit (sebagian besar
untuk 6 kali fine-tune IndoBERT).

## Hasil

**Akurasi** = persentase label tepat. **Salah-jawab** = pertanyaan berlabel `lainnya` yang malah
diberi kategori; ini kesalahan paling berbahaya karena bot menjawab hal yang tidak ditanyakan.
**Tolak** = pertanyaan bertopik yang dijawab `lainnya`.

| Metode | Data | Uji buatan | F1 | Salah-jawab | Tolak | **Log** | F1 | Salah-jawab | Tolak |
|---|---|---|---|---|---|---|---|---|---|
| matcher (sekarang) | – | 65% | 0,70 | 53% | 19% | 76% | 0,81 | 12% | 23% |
| tfidf | S | 83% | 0,84 | 35% | 4% | 71% | 0,67 | 28% | 27% |
| tfidf | S+L | 82% | 0,84 | 35% | 6% | 82% | 0,85 | 20% | 17% |
| matcher+tfidf | S+L | 72% | 0,75 | 56% | 4% | 84% | 0,85 | 24% | 9% |
| veto-tfidf | S+L | 79% | 0,80 | 35% | 6% | 79% | 0,81 | 20% | 17% |
| gemma | S | 89% | 0,90 | **9%** | 12% | 64% | 0,64 | 4% | 43% |
| gemma | S+L | 83% | 0,86 | 21% | 15% | 81% | 0,85 | **0%** | 24% |
| matcher+gemma | S+L | 68% | 0,72 | 59% | 8% | **86%** | **0,89** | 12% | 10% |
| veto-gemma | S+L | 80% | 0,82 | 21% | 15% | 78% | 0,81 | **0%** | 24% |
| indobert | S | **93%** | **0,94** | 15% | 2% | 73% | 0,65 | 12% | 30% |
| **indobert** | **S+L** | **93%** | 0,93 | 18% | **0%** | 84% | 0,85 | 32% | 10% |
| matcher+indobert | S+L | 74% | 0,76 | 56% | 0% | 82% | 0,82 | 44% | 5% |
| veto-indobert | S+L | 90% | 0,89 | 18% | 0% | 81% | 0,82 | 32% | 10% |

### Set uji buatan per kelompok

| Metode | Data | Topik (42) | Luar topik (18) | **Jebakan (16)** | Sapaan (6) |
|---|---|---|---|---|---|
| matcher | – | 74% | 89% | **0%** | 100% |
| tfidf | S+L | 93% | 89% | 38% | 100% |
| gemma | S | 88% | 94% | **88%** | 83% |
| gemma | S+L | 88% | 83% | 75% | 67% |
| indobert | S | 98% | 89% | 81% | 100% |
| indobert | S+L | **100%** | 94% | 69% | 100% |
| veto-indobert | S+L | 95% | 94% | 69% | 100% |

### Biaya (skema S, CPU laptop)

| Metode | Latih | Prediksi per pertanyaan | Dependensi tambahan |
|---|---|---|---|
| tfidf | 2 detik | ~3 ms | scikit-learn |
| gemma | 43 detik (termasuk meng-embed 1.052 contoh) | ~0,2 ms setelah vektor pertanyaan ada (+30–60 ms embed, sudah terjadi di mode hybrid) | scikit-learn; model Gemma sudah dipakai aplikasi |
| indobert | **4–8 menit** per model | **~25 ms** | torch + transformers (~1 GB disk), bobot model ~0,5 GB |

Pengukuran RAM per metode tidak bisa dipercaya karena semua metode berjalan di proses yang sama
berurutan. Saat fine-tune IndoBERT, proses memakai ~2,1 GB RAM.

## Temuan

1. **Matcher gagal total di pertanyaan jebakan.** Kata seperti "jadwal", "kontak", "kepala",
   "format", "spesifikasi" langsung memicu kategori tanpa melihat konteks: *"kontak pemadam
   kebakaran"* → kontak, *"kepala sekolah sma saya"* → pimpinan, *"spesifikasi hp samsung
   terbaru"* → laboratorium. Semua model yang dilatih memahami bahwa konteks ini bukan lab.
   Ini juga memastikan masalah matcher yang sudah dicatat sebelumnya ("kapan wisuda", "cuaca
   hari ini").
2. **IndoBERT paling tepat untuk pertanyaan bertopik:** 42/42 benar (S+L), termasuk parafrase
   yang gagal di matcher dan model lain (*"minimal pertemuan supaya bisa ikut uas"*, *"lab untuk
   tugas akhir mahasiswa"*). Tidak ada pertanyaan bertopik yang ditolak.
3. **Data sintetis saja tidak cukup untuk pertanyaan nyata.** Ketepatan di log hanya 64–73%.
   Pertanyaan log jauh lebih pendek dan kasar dari templat: nama asisten saja ("aan",
   "kak mufli"), singkatan lab ("lab cv", "lab mulmed"), satu kata ("kepala", "sampul").
4. **Menambah log menaikkan ketepatan di log** (gemma 64% → 81%, indobert 73% → 84%), **tetapi
   melemahkan penolakan.** Log berisi banyak kata tunggal bertopik ("modul", "kepala", "format"),
   sehingga model belajar "kata pendek = bertopik". Akibatnya, kata samar di log (*"NIM"*,
   *"chatbot"*, *"iclabs"*, *"peminjaman"*, *"inventaris"*) dijawab IndoBERT dengan kategori
   (salah-jawab log 32%), dan penolakan jebakan turun.
5. **Menggabungkan matcher + model (matcher+X) memberi skor log tertinggi (86%), tetapi
   mewarisi kelemahan matcher:** jebakan tetap 0%. Varian **veto** memperbaiki jebakan, tetapi
   ikut mewarisi penolakan model, sehingga tidak lebih baik dari model saja.
6. **Kesalahan yang tidak bisa diperbaiki model mana pun:** typo yang tidak ada di data
   (*"rambur"*, *"laprak"*), istilah yang tidak muncul di data latih (*"web developer"* untuk
   keahlian asisten), dan *"asisten rumah tangga"*.
7. **Bug matcher yang ditemukan:** *"laporan praktikum"* → `pimpinan`. Sudah dicek:
   `score_categories("laporan praktikum")` = `{"pimpinan": 0.8}`, yaitu fuzzy match "laporan" ≈
   "laboran" (keyword pimpinan). Belum diperbaiki.

## Batasan

- **Set uji buatan, templat sintetis, dan label log ditulis oleh pihak yang sama** (pengembang
  dengan bantuan Claude). Templat tidak menyalin set uji (dicek otomatis), tetapi gaya bahasanya
  mirip, jadi angka set uji buatan cenderung **optimis**. Angka log lebih realistis.
- **Log kecil dan bias:** 107 pertanyaan dari 3 hari, sebagian besar ketikan pengembang saat
  menguji (nama sendiri, "tes", satu kata). Belum mewakili mahasiswa sungguhan.
- **Label log dibuat satu orang** dan beberapa kasus memang ambigu ("hp", "computer",
  "nomor asisten"). Belum ada orang kedua yang memeriksa.
- Kelas `kontak` hanya 2 contoh di log dan `greeting` 0, sehingga metrik log untuk kelas itu
  tidak berarti.
- Fine-tune IndoBERT dijalankan dengan satu seed dan satu set hiperparameter, tanpa penyetelan.

## Rekomendasi

1. **Jangan ganti matcher dengan model sekarang.** Keunggulan IndoBERT terbesar terlihat di set
   uji buatan yang optimis, sedangkan di log selisihnya hanya 8 poin dan salah-jawabnya lebih
   tinggi (32% vs 12%).
2. **Kumpulkan log production 2–4 minggu**, lalu labeli (target ≥ 500 pertanyaan unik, dicek
   orang kedua) dan ulangi eksperimen ini. Skripnya sudah siap; cukup tambahkan baris ke
   `data/questions/intent_labels.jsonl`.
3. **Kandidat paling murah untuk dicoba berikutnya: Gemma + regresi logistik sebagai penjaga
   relevansi.** Gemma sudah dimuat di mode hybrid, prediksinya ~0,2 ms, tidak butuh torch, dan
   salah-jawabnya paling rendah (9% di uji buatan, 0% di log dengan S+L). Bentuk yang
   dipertimbangkan: model hanya **menolak** jawaban matcher untuk pertanyaan yang jelas di luar
   topik, dengan ambang yang lebih tinggi agar pertanyaan bertopik tidak ikut ditolak.
4. **IndoBERT layak dipertimbangkan setelah data cukup.** Untuk dipakai di server, model perlu
   diekspor ke ONNX agar tidak membawa torch ke production.
5. Perbaiki bug fuzzy "laporan" ≈ "laboran" di matcher secara terpisah (ringan, rule-based).
