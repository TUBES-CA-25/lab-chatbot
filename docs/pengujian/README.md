# Dokumentasi Pengujian

Folder ini mencatat **setiap pengujian** chatbot ICLabs: apa yang diuji, bagaimana caranya,
hasilnya, dan bug yang ditemukan. Setiap pengujian baru ditambahkan sebagai file bernomor
memakai [templat](#templat-dokumen-pengujian-baru) di bawah.

## Ringkasan

| No | Pengujian | Jenis | Cara | Terakhir dijalankan | Hasil |
|---|---|---|---|---|---|
| 01 | [Unit & integrasi backend](01-unit-integrasi.md) | Otomatis (pytest) | Lokal + CI setiap deploy | 15 Nov 2026 | ✅ 269 lulus, 0 gagal |
| 02 | [Integrasi API ICLabs (sync)](02-integrasi-api-iclabs.md) | Otomatis (API palsu) + manual (API production) | Lokal | 11 Nov 2026 | ✅ 9 sumber tersinkron; 3 masalah data dicatat |
| 03 | [Tampilan web (UI)](03-tampilan-web.md) | Manual visual (screenshot) + otomatis (cek build) | Lokal, Chrome headless | 11 Nov 2026 | ✅ 1 bug tema ditemukan dan diperbaiki |
| 04 | [Eksperimen retrieval (BM25 vs embedding)](04-eksperimen-retrieval.md) | Eksperimen | Lokal, CPU laptop | 12 Nov 2026 | BM25 + sinonim 95% Hit@1, Gemma 88% |
| 05 | [Fallback retrieval (Fase 1 hybrid)](05-fallback-retrieval.md) | Otomatis (pytest) + evaluasi router + screenshot | Lokal | 12 Nov 2026 | ✅ 9/9 pertanyaan yang dulu gagal kini dijawab/diberi saran benar; 0 jawaban untuk 18 pertanyaan di luar topik |
| 06 | [Retrieval hybrid BM25 + Gemma](06-hybrid-gemma.md) | Otomatis (embedder palsu) + evaluasi model asli + pengukuran sumber daya | Lokal, CPU laptop | 13 Nov 2026 | ⚠️ Berjalan benar, tetapi belum lebih baik dari BM25 + sinonim di set uji; ~0,6 GB RAM |
| 07 | [End-to-end sistem](07-end-to-end.md) | Otomatis (`scripts/e2e_check.py`) + screenshot HP | Lokal, server uvicorn sungguhan, data asli | 13 Nov 2026 | ✅ 72/72 (hybrid) dan 72/72 (BM25 saja) |
| 08 | [Laporan 15 Nov: TF-IDF dan BM25 + Sastrawi](08-eksperimen-tfidf-sastrawi.md) | Eksperimen + pytest + end-to-end | Lokal, CPU laptop | 15 Nov 2026 | TF-IDF 74% / 93% (dgn sinonim) < BM25 79% / 95%; Sastrawi 81% / 95% tetapi ~10.000× lebih lambat; ✅ 269 test, ✅ e2e 72/72 |
| 09 | [Eksperimen reranker (cross-encoder)](09-eksperimen-reranker.md) | Eksperimen | Lokal, CPU laptop | 16 Nov 2026 | ❌ Tidak dipakai: 93–95% Hit@1 (tidak lebih baik dari 95–98%), 7–15 detik per pertanyaan |
| 10 | [Klasifikasi intent (data sintetis + log)](10-klasifikasi-intent.md) | Eksperimen (fine-tune IndoBERT, validasi silang) | Lokal, CPU laptop | 17 Nov 2026 | ⚠️ Belum dipakai: IndoBERT 93% di uji buatan vs matcher 65%, tetapi di log 84% vs 76%; matcher salah di 16/16 pertanyaan jebakan |
| 11 | [Ketepatan jawaban akhir](11-ketepatan-jawaban.md) | Otomatis (`scripts/answer_accuracy.py`), kunci jawaban dari data | Lokal, server uvicorn sungguhan, data asli | 18 Nov 2026 | ⚠️ 396/432 (92%) di BM25 dan hybrid; 4 kelompok perbaikan dicatat, terbesar ejaan/singkatan nama lab |
| 12 | [Uji beban](12-uji-beban.md) | Otomatis (`scripts/load_test.py`) | Lokal, CPU laptop, 1 worker | 18 Nov 2026 | ✅ 200 pengguna aktif tanpa error (p95 18 ms BM25, 50 ms hybrid); ⚠️ hybrid boros CPU, sesi tidak pernah dihapus dari memori |
| 13 | [Penjaga topik Gemma](13-penjaga-topik-gemma.md) | Eksperimen dengan holdout | Lokal, CPU laptop | 18 Nov 2026 | ❌ Belum dipakai: jebakan yang dijawab turun 40 → 25 dari 40, tanpa veto keliru, +33 ms per pertanyaan |

## Menjalankan semua pengujian otomatis

```powershell
# Backend (tanpa internet, ~1 detik)
python -m pytest

# Frontend: type-check dan build, lalu test build ikut berjalan di pytest
cd web; npm ci; npm run build; cd ..
python -m pytest tests/test_web_build.py -v

# End-to-end: server sungguhan + data asli (sebelum setiap rilis)
python scripts/e2e_check.py

# Ketepatan jawaban akhir dan uji beban (lokal, butuh data hasil sync asli)
python scripts/answer_accuracy.py
python scripts/load_test.py --mode bm25

# Eksperimen retrieval (opsional, butuh data hasil sync asli)
pip install -r requirements-experiment.txt
$env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
python -m experiments.retrieval_compare --models gemma --detail
```

Di GitHub Actions ([deploy.yml](../../.github/workflows/deploy.yml)), job `test` menjalankan
`npm run build` lalu `pytest` sebelum deploy. **Deploy dibatalkan jika ada test yang gagal.**

## Pengujian yang belum dilakukan

| Pengujian | Kenapa perlu | Kapan |
|---|---|---|
| **Set evaluasi dari pertanyaan nyata** | Semua tolok ukur jawaban sejauh ini memakai pertanyaan buatan pengembang (cenderung optimis) | Setelah 2–4 minggu log pertanyaan di production |
| **Uji di server production** | Latensi, memori, dan perilaku di balik Apache `/chatbot/` belum diukur di VPS sungguhan | Setelah deploy pertama |
| **Uji beban di server** | Uji lokal sudah ada ([12](12-uji-beban.md)), tetapi kapasitas VPS yang dipakai bersama website ICLabs belum diukur | Sebelum widget dipasang di semua halaman |
| **Uji pengguna (UAT)** | Apakah mahasiswa paham jawaban dan tampilan | Bersama tim lab |
| **Lintas browser** | UI baru dicek di Chrome saja; belum Firefox dan Safari (iOS) | Sebelum rilis widget |
| **Audit aksesibilitas** | Label, kontras, dan navigasi keyboard baru dicek manual | Opsional |

## Templat dokumen pengujian baru

Salin ke file baru `NN-nama-pengujian.md`, lalu tambahkan barisnya ke tabel ringkasan.

```markdown
# NN. Judul Pengujian

**Tanggal:** DD MMM YYYY
**Versi aplikasi:** x.y.z (commit `abc1234`)
**Penguji:** nama / peran

## Tujuan
Apa yang ingin dibuktikan atau diukur.

## Lingkup
Bagian yang diuji dan yang TIDAK diuji.

## Lingkungan
Mesin, OS, versi Python/Node/browser, data yang dipakai (fixture / hasil sync / production).

## Skenario dan cara menjalankan
Langkah atau perintah yang bisa diulang orang lain.

## Hasil
Tabel hasil: skenario, harapan, hasil aktual, status (✅/❌).

## Bug yang ditemukan
| Bug | Penyebab | Perbaikan | Test pencegah regresi |

## Batasan
Apa yang membuat hasil ini belum tentu berlaku di kondisi lain.

## Tindak lanjut
```
