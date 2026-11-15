# 01. Pengujian Unit & Integrasi Backend

**Tanggal terakhir dijalankan:** 15 November 2026
**Versi aplikasi:** 2.6.0 (retrieval hybrid BM25 + Gemma)
**Alat:** pytest 9.2.0
**Indeks pengujian:** [README](README.md)

## Tujuan

Memastikan setiap bagian backend (pencocokan pertanyaan, deteksi entitas, isi jawaban, data,
sync API, privasi, log pertanyaan, retriever, dan endpoint HTTP) bekerja sesuai harapan, dan
**perilaku lama tidak rusak** setiap kali ada perubahan.

## Lingkungan

| | |
|---|---|
| Mesin | Laptop pengembang, Windows 11 |
| Python | 3.12.3 (virtualenv `.venv`) |
| Internet | **Tidak dibutuhkan.** Sync API dimatikan, API ICLabs diganti API palsu |
| Data | [tests/fixtures/knowledge_base.json](../../tests/fixtures/knowledge_base.json) + [data/manual.json](../../data/manual.json) |
| CI | GitHub Actions, job `test` di [deploy.yml](../../.github/workflows/deploy.yml) |

[tests/conftest.py](../../tests/conftest.py) mengatur environment **sebelum** aplikasi dimuat:

| Variabel | Nilai | Alasan |
|---|---|---|
| `ICLABS_SYNC_ENABLED` | `false` | Test tidak boleh bergantung pada internet atau data yang berubah |
| `KB_FILE` | `tests/fixtures/knowledge_base.json` | Data tetap, sehingga hasil test selalu sama |
| `RATE_LIMIT` | `true` | Rate limit ikut dites |
| `QUESTION_LOG_ENABLED` | `false` | Diaktifkan per test ke folder sementara |
| `QUESTION_LOG_SALT` | `salt-test` | Hash session bisa diprediksi di test |
| `VIEW_DIR` | `view` | Test tidak bergantung pada hasil build `web/` |
| `LOG_DIR` | folder sementara | Log asli di `logs/` tidak terkotori |

### Data fixture

Data fixture memakai **nama samaran**, bukan data asli asisten atau dosen:

| Bagian | Jumlah | Catatan |
|---|---|---|
| jadwal | 6 | Mencakup hari Senin, Sabtu, beberapa lab, kelas `TI_SO-2` |
| laboratorium | 5 | Computer Network, Data Science, IoT, Multimedia, Research Room 1 |
| asisten | 4 | Termasuk dua nama yang sama-sama "Budi" (uji nama ambigu) dan satu nama HURUF BESAR (uji perapian nama) |
| peraturan / sanksi / kontak / dokumen / pimpinan | 2–4 | |
| pakaian | dari `data/manual.json` | |

## Cara menjalankan

```powershell
python -m pytest                          # semua test
python -m pytest tests/test_rag.py -v     # satu file, tampilkan nama test
python -m pytest -k sinonim               # test yang namanya mengandung kata tertentu
python -m pytest -x                       # berhenti di kegagalan pertama
```

## Cakupan per file

| File | Jumlah | Yang diuji |
|---|---|---|
| [test_matcher.py](../../tests/test_matcher.py) | 43 | Penentuan kategori dari ~40 variasi pertanyaan, termasuk typo ("jadwl", "atran"), imbuhan, kata yang mirip ("sopan" ≠ "sop", "bukan" ≠ "buka"), seri antar kategori, input terlalu panjang |
| [test_fallback.py](../../tests/test_fallback.py) | 41 | Router Fase 1: pemetaan setiap chunk ke pertanyaan rule-based, jawaban retrieval, saran, fallback di luar topik, pengaturan mati, retrieval error. Lihat [05](05-fallback-retrieval.md) |
| [test_hybrid.py](../../tests/test_hybrid.py) | 15 | Retrieval hybrid dengan embedder palsu: sepakat/tidak sepakat, ambang, cache embedding, model gagal, status health, test tidak memuat model asli. Lihat [06](06-hybrid-gemma.md) |
| [test_rag.py](../../tests/test_rag.py) | 40 | Stemming, tokenisasi kode kelas, URL/email/huruf tunggal diabaikan, isi dan ID chunk, peringkat BM25, filter section, indeks dibangun ulang setelah sync, **kamus sinonim** (bobot, frasa, tidak cocok di dalam kata lain) |
| [test_asisten.py](../../tests/test_asisten.py) | 33 | Kategori asisten: deteksi kelas dan nama, peran asisten per kelas, profil dan jadwal tugas, nama ambigu, pencarian keahlian, koordinator, ringkasan |
| [test_responder.py](../../tests/test_responder.py) | 27 | Isi jawaban per kategori: jadwal (per hari, lab, mata kuliah, "hari ini"), lab (daftar, detail, hanya software/hardware), aturan, sanksi, pakaian, kontak, pimpinan, dokumen, data belum tersinkron |
| [test_entities.py](../../tests/test_entities.py) | 18 | Deteksi hari (termasuk "hari ini"/"besok" zona WITA), alias lab, mata kuliah (nama terpanjang menang), lab vs mata kuliah |
| [test_api.py](../../tests/test_api.py) | 18 | Endpoint `/api/chat`, `/api/history`, `/api/health`, validasi input, JSON rusak, session terpisah, rate limit, 404/405, dokumentasi OpenAPI, aplikasi di balik proxy `/chatbot`, field `source`/`references`/`suggestions`, klik saran |
| [test_privacy.py](../../tests/test_privacy.py) | 15 | Penyamaran email, nomor HP, NIM; teks biasa tidak berubah; hash session |
| [test_question_log.py](../../tests/test_question_log.py) | 9 | Log JSONL tersamarkan, satu file per bulan, hapus file kedaluwarsa, error tulis tidak menggagalkan chat, log aplikasi tidak memuat pertanyaan mentah, `sumber` & `referensi` tercatat |
| [test_sync.py](../../tests/test_sync.py) | 5 | Lihat [02-integrasi-api-iclabs.md](02-integrasi-api-iclabs.md) |
| [test_knowledge_base.py](../../tests/test_knowledge_base.py) | 3 | Pemuatan data fixture + manual, file hilang, JSON rusak |
| [test_web_build.py](../../tests/test_web_build.py) | 2 | Hasil build frontend memakai path relatif dan mendefinisikan web component. **Dilewati** jika `web/dist` belum di-build |
| **Total** | **269** | |

## Hasil

```
269 passed, 1 warning in 7.94s
```

| Status | Jumlah |
|---|---|
| ✅ Lulus | 269 |
| ❌ Gagal | 0 |
| ⚠️ Peringatan | 1: `StarletteDeprecationWarning` dari `fastapi.testclient` (menyarankan `httpx2`). Tidak memengaruhi aplikasi; pemasangan `httpx2` sempat ditolak, jadi dibiarkan |

### Riwayat jumlah test

| Tahap | Jumlah test |
|---|---|
| Rencana hybrid ditulis (fitur rule-based dasar) | 110 |
| + log pertanyaan, privasi, fitur asisten, frontend, chunking dan BM25 | 198 |
| + kamus sinonim (12 Nov 2026) | 208 |
| + Fase 1: fallback retrieval dan saran (12 Nov 2026) | 253 |
| + retrieval hybrid BM25 + Gemma (13 Nov 2026) | 268 |
| + analyzer/stemmer bisa ditukar (15 Nov 2026) | 269 |

## Bug yang ditemukan lewat pengujian

Setiap bug di bawah sekarang dijaga oleh test agar tidak muncul kembali (regresi).

| Bug | Penyebab | Perbaikan | Test pencegah regresi |
|---|---|---|---|
| Semua pertanyaan dianggap cocok dengan suatu kategori | `.env` lama memakai `MIN_CONFIDENCE=50`, ambang fuzzy terlalu rendah | Setting diganti `FUZZY_THRESHOLD=85` | `test_match_category` (kasus yang harus `None`) |
| "bukan itu maksud saya" dijawab jam buka lab | Fuzzy matching menganggap "bukan" ≈ "buka" | Pencocokan imbuhan eksplisit, fuzzy hanya untuk kata ≥ 5 huruf | `test_match_category` ("bukan itu maksud saya") |
| "sopan" dianggap "sop" (dokumen) | Pencocokan awalan terlalu pendek | Panjang minimum kata dasar `MIN_AFFIX_LEN=4` | `test_sopan_is_not_sop` |
| "modul jaringan komputer" masuk kategori lab | "komputer" ikut dihitung dua kali | Frasa keyword lemah dibuang sebelum skor utama | `test_match_category` ("modul jaringan komputer") |
| Nama asisten tampil HURUF BESAR | Data API apa adanya | `_pretty()` merapikan nama | `test_names_from_directory_are_prettified`, `test_names_are_prettified_in_chunks` |

## Batasan

- Test memakai **data fixture**, bukan data production. Kesalahan karena bentuk data production
  yang tidak terduga hanya tertangkap oleh pengujian 02.
- Test memastikan **perilaku yang sudah dirancang**. Test tidak mengukur seberapa sering bot
  menjawab benar untuk pertanyaan mahasiswa sungguhan; itu tugas set evaluasi (belum ada).

## Tindak lanjut

- Setiap fitur Fase 1 (router, jawaban retrieval, saran "Maksud Anda…?") wajib disertai test.
- Tambahkan kasus dari log pertanyaan nyata ke `test_matcher.py` ketika ditemukan salah kategori.
