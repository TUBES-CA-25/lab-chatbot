# Rencana: Pengumpulan Pertanyaan Pengguna

**Status:** langkah 1–3 selesai (v2.2.0); langkah 4 (skrip laporan) dan 5 (pengumpulan di production) belum
**Disetujui:** 11 November 2026
**Terkait:** Fase 0 di [plan-hybrid-rag.md](plan-hybrid-rag.md#5-tahapan)

## 1. Tujuan

Menyimpan pertanyaan yang diajukan ke chatbot sebagai data terstruktur untuk:

1. **Menemukan pertanyaan yang gagal dijawab** (kategori `None` atau ambigu), sebagai dasar
   menambah keyword atau kategori baru.
2. **Menyusun set evaluasi** dari pertanyaan nyata mahasiswa (Fase 0 rencana hybrid).
3. **Statistik penggunaan**: topik terpopuler dan jam ramai.
4. **Data latih** jika nanti memakai klasifikasi berbasis machine learning.

**Di luar cakupan:** melacak individu, menyimpan identitas pengguna, dan membagikan data
ke pihak ketiga.

## 2. Kondisi saat ini

Pertanyaan sudah tercatat di `logs/chatbot.log` (`User message: ...`), tetapi:

- formatnya teks bebas dan tercampur dengan log aplikasi lain,
- berisi session id asli,
- terhapus otomatis oleh rotasi log (5 file × 5 MB).

Log aplikasi tetap dipakai untuk debugging. Data pertanyaan dipisah ke penyimpanan sendiri.

**Perubahan pada log aplikasi:** agar penyamaran tidak sia-sia, log aplikasi **tidak lagi
menulis teks pertanyaan mentah dan session id asli**. Yang dicatat cukup hash sesi, kategori,
dan panjang pesan. Teks pertanyaan hanya boleh muncul di log level `DEBUG` (mati di produksi),
itu pun setelah disamarkan. File `logs/chatbot.log` lama yang berisi pertanyaan mentah dihapus
saat fitur ini dirilis.

## 3. Data yang disimpan

Satu baris per pertanyaan, format JSON Lines (`data/questions/YYYY-MM.jsonl`):

```json
{
  "waktu": "2026-11-11T09:12:03+08:00",
  "pertanyaan": "boleh telat 7 menit? NIM saya [NIM]",
  "kategori": "aturan",
  "terjawab": true,
  "sumber": "rule",
  "referensi": [],
  "sesi": "3f9a1c…",
  "versi_bot": "2.1.0"
}
```

| Field | Keterangan |
|---|---|
| `waktu` | Zona WITA |
| `pertanyaan` | Teks pertanyaan **setelah** data pribadi disamarkan (§4) |
| `kategori` | Hasil matcher; `null` jika tidak dikenali |
| `terjawab` | `false` jika kategori `null` atau data bagian tersebut belum tersinkron |
| `sumber` | `rule`, `retrieval` (dijawab dari pencarian data), `suggest` (bot menawarkan saran), atau `fallback` (tidak paham). Sejak v2.5.0; nanti `llm` untuk jalur LLM |
| `referensi` | ID potongan data yang dipakai jalur `retrieval`/`suggest` (mis. `peraturan:durasi-toleransi-waktu`), untuk mengecek apakah jawabannya tepat |
| `sesi` | Hash session id (§4), untuk mengelompokkan pertanyaan lanjutan dalam satu percakapan |
| `versi_bot` | Untuk membandingkan kinerja antar versi |

**Tidak disimpan:** alamat IP, user agent, session id asli, maupun jawaban bot. Jawaban bisa
dibuat ulang dari kategori dan pertanyaannya.

## 4. Perlindungan privasi

| Aturan | Implementasi |
|---|---|
| Penyamaran data pribadi di dalam pertanyaan | Regex sebelum disimpan: NIM menjadi `[NIM]`, nomor HP menjadi `[HP]`, email menjadi `[EMAIL]` |
| Session id tidak bisa dilacak balik | `sha256(session_id + SALT)`, 12 karakter pertama; `SALT` di `.env` |
| Transparansi | Teks kecil di tampilan: *"Pertanyaan disimpan tanpa identitas untuk meningkatkan layanan chatbot."* |
| Masa simpan | Default 1 semester (`QUESTION_LOG_RETENTION_DAYS=180`); file bulanan yang lebih lama dihapus otomatis |
| Tidak masuk git | `data/questions/` ditambahkan ke `.gitignore` |
| Bisa dimatikan | `QUESTION_LOG_ENABLED=False` |
| Tidak dikirim ke LLM eksternal | Data pertanyaan hanya dipakai internal (keputusan #4 rencana hybrid) |

Penyamaran dirancang **hati-hati berlebih**: lebih baik ada angka biasa yang ikut disamarkan
daripada data pribadi yang lolos.

**Nama orang di pertanyaan tidak disamarkan.** Sejak chatbot bisa menjawab tentang asisten
(v2.3.0), pertanyaan seperti *"jadwal kak Budi"* akan tersimpan beserta namanya. Ini
disengaja: nama asisten sudah publik di website ICLabs, dan nama itu dibutuhkan untuk
mengevaluasi apakah bot mengenali orang yang dimaksud. Jika kebijakan lab berubah, nama
dari direktori asisten bisa diganti `[NAMA]` sebelum disimpan.

## 5. Komponen

| Komponen | Lokasi | Fungsi |
|---|---|---|
| Penyamaran | `app/services/privacy.py` | `redact(text) -> str`, `hash_session(id) -> str` |
| Penyimpanan | `app/storage/question_log.py` | Tulis per baris (dengan lock), rotasi bulanan, hapus file kedaluwarsa |
| Pemanggilan | `app/api/routes/chat.py` | Satu baris setelah jawaban disusun; kegagalan menulis log **tidak boleh** menggagalkan chat |
| Laporan | `python -m app.tools.question_report` | Ringkasan: total, % terjawab, kategori terbanyak, 20 pertanyaan tidak terjawab terbanyak |
| Ekspor evaluasi | `python -m app.tools.question_report --export-eval` | Draf `tests/eval/questions.yaml` untuk dilengkapi jawaban benarnya secara manual |
| Tampilan | `view/index.html` | Teks transparansi di bawah kolom input |

Konfigurasi baru:

| Variabel | Default |
|---|---|
| `QUESTION_LOG_ENABLED` | `True` |
| `QUESTION_LOG_DIR` | `data/questions` |
| `QUESTION_LOG_RETENTION_DAYS` | `180` |
| `QUESTION_LOG_SALT` | wajib diisi di `.env` produksi |

## 6. Pengembangan lanjutan (opsional)

- **Feedback 👍/👎** per jawaban (`POST /api/feedback`) untuk menemukan jawaban yang
  *salah*, bukan hanya yang tidak terjawab.
- **Pindah ke SQLite** (Level 4) agar mudah di-query dan dipakai dashboard admin.
- **Dashboard admin** untuk statistik dan daftar pertanyaan tidak terjawab.

## 7. Testing

- Penyamaran: NIM, nomor HP (format `08…`, `+62…`, dengan spasi atau strip), dan email
  tersamarkan; teks biasa tidak berubah.
- Hash sesi konsisten untuk id yang sama, berbeda untuk salt berbeda, dan id asli tidak
  muncul di file.
- Chat tetap berhasil walau penulisan log gagal (misalnya folder tidak bisa ditulis).
- File kedaluwarsa terhapus; file dalam masa simpan tetap ada.
- Test memakai folder sementara (`tmp_path`), tidak pernah menulis ke `data/questions/`.

## 8. Tahapan

| Langkah | Isi |
|---|---|
| 1 | Penyamaran + hash sesi + test; log aplikasi berhenti menulis pertanyaan mentah |
| 2 | Penyimpanan JSONL + pemanggilan di `/api/chat` + konfigurasi + test |
| 3 | Teks transparansi di tampilan |
| 4 | Skrip laporan dan ekspor draf set evaluasi |
| 5 | Jalankan di production minimal 2–4 minggu, lalu susun set evaluasi (Fase 0 hybrid) |
