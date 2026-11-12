# 02. Pengujian Integrasi API ICLabs (Sync)

**Tanggal terakhir dijalankan:** 12 November 2026
**Versi aplikasi:** 2.4.0
**Indeks pengujian:** [README](README.md)

## Tujuan

Memastikan data dari API pusat ICLabs (`https://iclabs.fikom.umi.ac.id/api/v1/sumber-daya/…`)
diambil, dinormalisasi, dan disimpan dengan benar, serta chatbot **tetap berjalan** saat API
gagal sebagian atau seluruhnya.

## Lingkup

| Diuji | Tidak diuji |
|---|---|
| Normalisasi 9 sumber data (jadwal, lab, pimpinan, asisten, koordinator asisten, peraturan, sanksi, kontak, dokumen) | Perubahan format API di masa depan (hanya bisa dideteksi saat terjadi) |
| Field pribadi tidak tersimpan | Beban API production akibat sync |
| Kegagalan sebagian dan total | Sync berkala di server production (belum deploy) |
| Redirect diikuti | |

Pengujian dilakukan dua cara:
- **A. Otomatis**, dengan API palsu (`httpx.MockTransport`), tanpa internet.
- **B. Manual**, dengan API production sungguhan.

---

## A. Otomatis: API palsu

**File:** [tests/test_sync.py](../../tests/test_sync.py). Bentuk respons API palsu meniru API
pusat production.

```powershell
python -m pytest tests/test_sync.py -v
```

| Skenario | Harapan | Status |
|---|---|---|
| `test_sync_normalizes_all_sources` | Semua sumber dinormalisasi: asisten nonaktif dibuang, peran asisten per kelas, field hardware kosong dibuang, software dipisah per koma, peraturan nonaktif dibuang dan diurutkan, `meta.gagal` kosong | ✅ |
| `test_sync_does_not_store_private_fields` | Email, bio, foto, dan tautan pribadi asisten **tidak** ada di file hasil sync | ✅ |
| `test_partial_failure_keeps_previous_data` | Satu sumber gagal (kontak), maka data kontak lama dipertahankan, sumber lain tetap ter-update, bagian usang dibuang, kegagalan dicatat di `meta.gagal` | ✅ |
| `test_total_failure_without_previous_data_writes_nothing` | Semua sumber gagal dan belum ada data lama, maka tidak ada file yang ditulis | ✅ |
| `test_sync_reloads_knowledge_base` | Setelah sync, knowledge base di memori langsung diperbarui dan data manual (pakaian) tetap ikut | ✅ |

Redirect juga diuji lewat parameter `redirect=True` pada API palsu.

---

## B. Manual: API production

### Cara menjalankan

Sync uji ditulis ke **file sementara**, sehingga data lokal `data/knowledge_base.json` tidak
berubah:

```powershell
$env:ICLABS_SYNC_ENABLED="false"
python -c "from pathlib import Path; from app.services.sync import sync_knowledge_base; print(sync_knowledge_base(path=Path('sync-test.json')))"
```

Sync biasa (menimpa data lokal): `python -m app.services.sync`.

### Hasil 12 November 2026, 19:56 WITA

| Sumber | Jumlah data | Status |
|---|---|---|
| jadwal | 64 | ✅ |
| laboratorium | 10 (7 praktikum, 3 ruang riset) | ✅ |
| pimpinan | 6 | ✅ |
| asisten | 42 (aktif saja) | ✅ |
| koordinator asisten | 1 | ✅ |
| peraturan | 3 | ✅ |
| sanksi | 3 | ✅ |
| kontak | 3 | ✅ |
| dokumen | 20 | ✅ |

- **Durasi:** 0,6 detik untuk 9 sumber.
- **`meta.gagal`:** kosong.
- **Data pribadi:** tidak ada field `email`, `bio`, atau `foto` asisten di file hasil. Satu-satunya
  alamat email adalah email resmi lab di bagian kontak.
- Data ini menghasilkan **98 chunk** untuk retriever (lihat [04](04-eksperimen-retrieval.md)).

### Ketahanan saat gagal, terbukti di kondisi nyata

Sync lokal pada **11 November 2026, 18:34 WITA** gagal terhubung ke 7 sumber (`ConnectError`,
dan satu `RemoteProtocolError` di kontak). Sesuai rancangan:
- data lama dari sync sebelumnya **dipertahankan**, dan chatbot tetap bisa menjawab;
- kegagalan tercatat di `meta.gagal` dan terlihat di `/api/health`.

Penyebab pastinya (jaringan laptop atau server) tidak diketahui. Sync berikutnya pada 12
November berhasil penuh.

### Masalah data dari API (bukan bug chatbot)

Masalah ini perlu diperbaiki **di data Sumber Daya ICLabs** oleh tim lab:

| Masalah | Dampak di chatbot | Status |
|---|---|---|
| Software lab Start Up tertulis "Adobe After**,** Effects" | Muncul sebagai dua software terpisah: "Adobe After" dan "Effects" | Belum diperbaiki |
| 3 ruang riset tidak punya data hardware/software | Chatbot menampilkan deskripsi ruangan saja (sudah ditangani) | Sesuai harapan |
| 16 dari 42 asisten belum mengisi keahlian | Pencarian "asisten yang jago X" tidak menemukan mereka | Belum diperbaiki |

### Bug integrasi yang ditemukan sebelumnya

| Bug | Penyebab | Perbaikan | Test pencegah regresi |
|---|---|---|---|
| Sync dari API lama gagal | API PHP lama membalas **301 redirect** dan bentuk responsnya berbeda | Pindah ke API pusat `/api/v1/sumber-daya/…`, client memakai `follow_redirects=True` | Skenario redirect di `test_sync.py` |
| Bagian lama tertinggal di file setelah sumber diganti | Data lama disalin utuh | Hanya bagian yang ada di `SOURCES` yang dipertahankan | `test_partial_failure_keeps_previous_data` (`bagian_usang`) |

## Batasan

- API palsu hanya meniru bentuk respons yang **diketahui saat ini**.
- Sync berkala (setiap 60 menit) belum diamati berjalan di server production.

## Tindak lanjut

- Setelah deploy: pantau `knowledge_base.failed_sources` di `/api/health`.
- Laporkan tiga masalah data di atas ke tim Sumber Daya ICLabs.
