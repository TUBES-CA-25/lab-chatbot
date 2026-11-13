# Rencana: Chatbot Hybrid (Rule-based + RAG)

**Status:** Fase 1 tanpa LLM selesai (v2.5.0), retriever hybrid BM25 + Gemma (13 Nov 2026, v2.6.0); Fase 2 (LLM) ditunda
**Dibuat:** 10 November 2026

## 1. Latar belakang

Chatbot saat ini **rule-based**. Pertanyaan dicocokkan lewat keyword, lalu jawaban disusun
dari template berdasarkan data API ICLabs (lihat [README](../README.md#cara-kerja)).

| | Rule-based (sekarang) |
|---|---|
| ✅ | Jawaban selalu persis dari data, cepat, gratis, bisa offline, mudah dites |
| ❌ | Hanya paham pola yang sudah diprogram; jawaban kaku; setiap jenis pertanyaan baru perlu kode baru |

Contoh pertanyaan yang belum bisa dijawab dengan baik:

- *"Kalau saya telat 7 menit masih boleh masuk?"* (perlu menalar aturan toleransi 5 menit)
- *"Lab mana yang cocok buat edit video?"* (perlu mencocokkan kebutuhan dengan software)
- *"Hari Selasa ada praktikum yang pakai lab IoT jam 1 siang?"*
- *"Saya cewek, boleh pakai pasmina?"*

## 2. Tujuan

1. Pertanyaan bebas dan rumit tetap terjawab, dengan jawaban yang **hanya bersumber dari
   data ICLabs**.
2. Pertanyaan umum yang sudah dikuasai rule-based **tetap dijawab oleh rule-based**, supaya
   akurat, cepat, dan tanpa biaya.
3. Chatbot **tetap berfungsi** saat layanan LLM gagal atau dimatikan.

**Di luar cakupan:** percakapan umum di luar topik lab, pengambilan data pribadi, dan aksi
yang mengubah data (misalnya booking lab).

## 3. Arsitektur

```
pertanyaan
   │
   ▼
matcher (sekarang) ──► yakin? ──ya──► responder template ─────────────────► jawaban
   │                                                                       (source: rule)
   └── tidak yakin / tidak dikenali
          │
          ▼
       retriever ──► potongan data relevan (top-k)
          │
          ▼
       LLM + prompt "jawab hanya dari konteks" ──► validasi ──────────────► jawaban
          │                                                                (source: llm)
          └── gagal / timeout / dimatikan ──► jawaban "tidak paham" + saran (seperti sekarang)
```

### Kapan diteruskan ke LLM (router)

| Kondisi | Jalur |
|---|---|
| Kategori jelas dan entitas lengkap ("jadwal hari senin") | Rule-based |
| `match_category()` mengembalikan `None` (tidak dikenali atau seri) | LLM |
| Kategori terdeteksi, tetapi ada pola penalaran: *kalau, apakah boleh, cocok untuk, kenapa, bagaimana jika, lebih baik* | LLM, dengan kategori sebagai petunjuk retrieval |
| Sapaan murni | Rule-based |

Fase 1 cukup memakai kondisi kedua. Kondisi ketiga ditambahkan setelah ada data evaluasi
(lihat §7).

## 4. Komponen

### 4.1 Chunking: `app/rag/chunks.py`

Ubah `knowledge_base.json` menjadi potongan teks kecil yang bisa dicari. Setiap chunk
diberi ID dan sumber, supaya jawaban bisa ditelusuri.

| Bagian | Satu chunk = | Contoh teks |
|---|---|---|
| jadwal | satu hari × satu lab | "Jadwal Selasa di lab IoT: 07:00–10:20 Jaringan Komputer (TI_JARKOM-7 B3)…" |
| laboratorium | satu lab | "Lab Multimedia: kapasitas 30, 30 PC, i7-12700F, 16 GB… Software: Adobe Premiere Pro…" |
| peraturan / sanksi | satu bagian | "Durasi & Toleransi Waktu: … toleransi keterlambatan maksimal 5 menit…" |
| pakaian | satu gender | "Pakaian praktikan wanita: … Jilbab segitiga hitam (bukan pasmina)…" |
| kontak, pimpinan | satu chunk masing-masing | |
| dokumen | satu jenis dokumen | |

Perkiraannya sekitar 80 chunk. Chunk dibuat ulang setiap kali sync selesai.

### 4.2 Retriever: `app/rag/`

> **Status (12 Nov 2026):** chunking (`app/rag/chunks.py`, 98 chunk) dan **BM25**
> (`app/rag/bm25.py`) sudah diimplementasikan dan dites. Eksperimen perbandingan ada di
> [pengujian/04-eksperimen-retrieval.md](pengujian/04-eksperimen-retrieval.md). Hasilnya: BM25 78% Hit@1, embedding
> `embeddinggemma-300m` 89% Hit@1 / 100% Hit@3, embedding kecil MiniLM hanya 44% Hit@1, dan
> RRF bobot sama tidak memperbaiki Gemma. Keputusan final menunggu set evaluasi dari
> pertanyaan nyata serta pengukuran memori dan CPU di server.
>
> **Putaran 2 (12 Nov 2026):** BM25 + kamus sinonim (`app/rag/synonyms.py`) mencapai 95% Hit@1,
> di atas Gemma (88%), tanpa biaya server. **Fase 1 memakai BM25 + sinonim**; Gemma tetap opsi.

> **Fase 1 tanpa LLM (12 Nov 2026):** atas keputusan untuk belum memakai provider LLM, jalur
> "LLM" di §3 sementara diganti **fallback retrieval**: chunk yang yakin dijawab dengan template
> rule-based (`source: retrieval`), yang ragu ditawarkan sebagai tombol "Maksud Anda…?"
> (`source: suggest`). Kode: `app/services/answer.py`, `app/rag/fallback.py`. Hasil pengujian:
> [pengujian/05-fallback-retrieval.md](pengujian/05-fallback-retrieval.md). LLM nanti
> disambungkan di titik yang sama.
>
> **Retriever hybrid (13 Nov 2026, v2.6.0):** retriever kini BM25 + sinonim **digabung** dengan
> embedding Gemma; BM25 saja menjadi cadangan otomatis. Hasil dan biaya:
> [pengujian/06-hybrid-gemma.md](pengujian/06-hybrid-gemma.md).

Karena datanya kecil, **vector database tidak diperlukan**. Ada dua pilihan, dan yang
disarankan adalah mulai dari A:

- **A. Leksikal (BM25), memanfaatkan matcher.** Tanpa dependency berat. Bisa dibantu kategori
  dan entitas yang sudah terdeteksi (misalnya entitas lab "Multimedia" menaikkan skor chunk
  lab Multimedia).
- **B. Embedding di memori.** Embedding semua chunk disimpan dalam array NumPy, lalu dicari
  dengan cosine similarity. Lebih paham sinonim ("edit video" ≈ "Adobe Premiere"). Butuh model
  embedding (API, atau lokal seperti `multilingual-e5-small`).

Keluarannya top-k chunk (k = 4–6), maksimal sekitar 2.000 token konteks.

### 4.3 LLM: `app/rag/llm.py`

Buat interface provider agar model mudah diganti:

```python
class LLMProvider(Protocol):
    def generate(self, system: str, messages: list[dict], max_tokens: int) -> str: ...
```

Implementasi: `ClaudeProvider` / `GeminiProvider` / `OllamaProvider`, dan `FakeProvider`
untuk test. Provider dipilih lewat `.env`.

### 4.4 Prompt dan guardrail

System prompt (ringkas):

```
Kamu asisten Lab ICLabs FIKOM UMI. Jawab dalam Bahasa Indonesia, singkat dan jelas.
Jawab HANYA berdasarkan KONTEKS di bawah. Jika jawabannya tidak ada di konteks,
katakan bahwa kamu tidak tahu dan sarankan menghubungi lab (sebutkan kontak dari konteks).
Jangan mengarang jam, nama, angka, atau aturan. Jangan menjawab topik di luar lab.

KONTEKS:
[jadwal:selasa:iot] ...
[peraturan:durasi] ...
```

Guardrail setelah LLM menjawab:

- **Validasi angka:** setiap jam (`HH:MM`) dan angka di jawaban harus muncul di konteks.
  Kalau tidak, jawaban ditolak dan bot memakai fallback.
- **Batas panjang** jawaban (`max_tokens`), dan timeout (misalnya 10 detik).
- Pertanyaan user diperlakukan sebagai data, bukan instruksi. Konteks dan pertanyaan dipisah
  jelas di prompt untuk mengurangi prompt injection.
- Riwayat percakapan yang dikirim ke LLM dibatasi, misalnya 3 giliran terakhir.

### 4.5 Perubahan API

`ChatResponse` mendapat dua field opsional yang tidak memecah klien lama:

```json
{
  "response": "...",
  "category": "aturan",
  "session_id": "...",
  "source": "llm",
  "references": ["peraturan:durasi"]
}
```

### 4.6 Konfigurasi baru

| Variabel | Contoh | Keterangan |
|---|---|---|
| `LLM_ENABLED` | `False` | Default mati; bot berjalan seperti sekarang |
| `LLM_PROVIDER` | `claude` / `gemini` / `ollama` | |
| `LLM_MODEL` | | Nama model |
| `LLM_API_KEY` | | Hanya di `.env`, tidak pernah di-commit |
| `LLM_TIMEOUT_SECONDS` | `10` | |
| `LLM_MAX_REQUESTS_PER_DAY` | `500` | Batas biaya |
| `RAG_TOP_K` | `5` | Jumlah chunk konteks |

## 5. Tahapan

| Fase | Isi | Hasil |
|---|---|---|
| **0. Persiapan** | Kumpulkan 50–100 pertanyaan nyata dan jawaban yang benar, termasuk yang sekarang gagal → `tests/eval/questions.yaml`. Sumbernya log pertanyaan ([plan-pengumpulan-pertanyaan.md](plan-pengumpulan-pertanyaan.md)) | Tolok ukur sebelum dan sesudah |
| **1. Fondasi** | Chunking + retriever BM25 + `FakeProvider` + router (hanya untuk `None`) + field `source` | Alur hybrid lengkap tanpa biaya, bisa dites |
| **2. LLM nyata** | Provider terpilih + prompt + guardrail validasi angka + timeout dan fallback + batas harian | Fitur aktif dengan `LLM_ENABLED=True` |
| **3. Evaluasi** | Jalankan set evaluasi; ukur akurasi, tingkat halusinasi, latensi, biaya; sesuaikan prompt dan top-k | Laporan perbandingan rule vs hybrid |
| **4. Perluasan** | Router untuk pertanyaan penalaran (§3), retriever embedding jika BM25 kurang, streaming jawaban (`async`) | Cakupan pertanyaan lebih luas |

## 6. Testing

- **Unit:** chunking (jumlah dan isi chunk), retriever (chunk benar masuk top-k), router,
  validasi angka.
- **Integrasi:** alur hybrid memakai `FakeProvider`, tanpa internet dan tanpa biaya.
- **Fallback:** provider timeout atau error, maka bot tetap menjawab seperti mode rule-based.
- **Regresi:** semua test rule-based yang sudah ada (110 test) harus tetap lulus.
- **Evaluasi (manual/terjadwal):** set evaluasi dijalankan ke provider sungguhan, tidak masuk CI.

## 7. Metrik keberhasilan

| Metrik | Target awal |
|---|---|
| Pertanyaan evaluasi yang terjawab benar | naik dari baseline rule-based (diukur di Fase 0) |
| Jawaban LLM yang memuat fakta di luar konteks (halusinasi) | 0 pada set evaluasi |
| Persentase pertanyaan yang lewat jalur LLM | < 30% (sisanya tetap rule-based) |
| Latensi jalur LLM (p95) | < 5 detik |
| Pertanyaan rule-based | tidak melambat |

## 8. Keputusan yang masih terbuka

1. **Provider LLM:** Claude API, Gemini, atau model lokal (Ollama). Pertimbangannya biaya,
   kualitas Bahasa Indonesia, kebutuhan API key, dan apakah server ICLabs mampu menjalankan
   model lokal.
2. **Retriever:** BM25 cukup, atau perlu embedding sejak awal.
3. **Data yang boleh dikirim ke layanan LLM eksternal:** konteks berisi nama dosen dan asisten
   (sudah publik di website). Sejak v2.3.0 konteks juga bisa memuat **profil asisten**
   (prodi, angkatan, keahlian, jadwal tugas), dan asisten adalah mahasiswa. Perlu dipastikan
   apakah data ini boleh dikirim ke pihak ketiga, atau nama disamarkan dulu sebelum dikirim
   lalu dikembalikan di jawaban.
4. ~~**Pencatatan pertanyaan:** apakah pertanyaan user boleh disimpan untuk evaluasi, dan
   berapa lama.~~ **Disetujui 11 November 2026.** Rinciannya ada di
   [plan-pengumpulan-pertanyaan.md](plan-pengumpulan-pertanyaan.md). Data pertanyaan hanya
   dipakai internal dan tidak dikirim ke layanan LLM eksternal.

## 9. Risiko

| Risiko | Mitigasi |
|---|---|
| LLM mengarang jam atau aturan | Prompt ketat, validasi angka, dan rule-based tetap untuk pertanyaan faktual umum |
| Biaya tak terkendali | Router (sebagian besar ke rule-based), batas harian, `max_tokens` |
| Layanan LLM down atau lambat | Timeout, lalu fallback ke rule-based |
| Prompt injection dari pertanyaan user | Konteks dan pertanyaan dipisah, guardrail output, tanpa akses aksi apa pun |
| Data API berubah format | Sudah ditangani di `integrations/iclabs.py`; chunking memakai format normalisasi |
