# 03. Pengujian Tampilan Web (UI)

**Tanggal:** 11 November 2026
**Versi aplikasi:** 2.4.0 (Preact web component `<iclabs-chatbot>`)
**Indeks pengujian:** [README](README.md)

## Tujuan

Memastikan tampilan chatbot di folder [web/](../../web/) tampil benar di setiap mode yang akan
dipakai di website ICLabs, mengikuti panduan warna ICLabs, dan berfungsi di layar HP.

## Lingkup

| Diuji | Tidak diuji |
|---|---|
| Mode halaman (`/chatbot/`) dan mode widget (tombol melayang) | Firefox dan Safari (iOS) |
| Tema siang dan malam (kelas `night-mode`) | Pemasangan langsung di website Sumber Daya ICLabs |
| Lebar HP (390 px) dan desktop (1280 px) | Pembaca layar (screen reader) secara menyeluruh |
| Error di console browser | Uji pengguna (UAT) |
| Hasil build: path relatif, ukuran bundle | |

## Lingkungan

| | |
|---|---|
| Browser | Google Chrome, mode headless (`--headless=new`) |
| Server | Backend FastAPI dijalankan di dalam proses skrip uji (port 8766), sync dimatikan |
| Data | Knowledge base lokal hasil sync; 3 pertanyaan contoh dikirim lebih dulu agar ada riwayat chat: "jadwal hari senin", "modul jaringan komputer", "boleh terlambat berapa menit?" |
| Build | `npm run build` (type-check TypeScript, lalu Vite) |

## A. Otomatis: cek hasil build

**File:** [tests/test_web_build.py](../../tests/test_web_build.py), ikut berjalan di pytest dan CI.
Dilewati jika `web/dist` belum di-build.

```powershell
cd web; npm ci; npm run build; cd ..
python -m pytest tests/test_web_build.py -v
```

| Skenario | Harapan | Status |
|---|---|---|
| `test_page_uses_relative_script_path` | `index.html` memuat `<iclabs-chatbot mode="page">` dan script dengan **path relatif**, agar benar di sub-path `/chatbot/` | ✅ |
| `test_bundle_defines_web_component` | Bundle mendefinisikan `iclabs-chatbot`, API ditebak dari lokasi script (`../api/`), mengirim `X-Session-ID`, ukuran **< 150 KB** | ✅ (sekitar 16 KB gzip) |
| Type-check TypeScript (`tsc --noEmit`) | Tanpa error | ✅ |

## B. Manual: screenshot

### Cara menjalankan

Skrip uji menjalankan backend, mengirim 3 pertanyaan contoh, lalu mengambil screenshot dengan
Chrome headless untuk setiap skenario dan mencatat error console:

```powershell
chrome --headless=new --window-size=1280,860 --screenshot=page.png "http://127.0.0.1:8766/?mode=page"
```

Untuk mencoba sendiri secara interaktif: `cd web; npm run dev`, lalu buka
http://localhost:5173. Halaman dev punya tombol untuk mengganti mode dan tema.

### Hasil

| Skenario | Ukuran | Harapan | Status |
|---|---|---|---|
| Halaman, siang | 1280×860 | Kartu chat di tengah, header gradien biru ICLabs, gelembung pesan, saran cepat, catatan privasi | ✅ |
| Halaman, malam | 1280×860 | Warna malam ICLabs (latar `#0b0f19`, aksen `#60a5fa`) | ✅ |
| Widget tertutup | 1280×500 | Tombol chat melayang di pojok kanan bawah | ✅ |
| Widget terbuka, desktop | 1280×860 | Panel 400 px di pojok kanan bawah | ✅ |
| Widget terbuka, HP | 390×844 | Panel **memenuhi layar**; tombol Esc menutup panel | ✅ |
| Link modul/SOP | | Hanya URL `http(s)` yang menjadi link, bisa diklik, ditampilkan ringkas; teks lain tetap teks biasa | ✅ |
| Riwayat dan session | | Riwayat muncul kembali setelah halaman dibuka ulang (kunci session sama dengan tampilan lama) | ✅ |
| Error console | | Tidak ada error JavaScript | ✅ |

## Bug yang ditemukan

| Bug | Penyebab | Perbaikan | Pencegah regresi |
|---|---|---|---|
| **Widget tampil gelap padahal website ICLabs sedang mode siang** (misalnya HP pengguna diatur ke mode gelap) | Widget juga membaca `localStorage` dan mode gelap sistem operasi sebagai cadangan | Tema **hanya** mengikuti kelas `night-mode` website ICLabs ([web/src/lib/theme.ts](../../web/src/lib/theme.ts)) | Belum ada test otomatis; dicek manual |
| Screenshot halaman uji kosong | Path relatif halaman uji salah (kesalahan alat uji, bukan aplikasi) | Halaman uji diperbaiki | – |
| Screenshot "HP" ternyata terlalu lebar | Chrome punya lebar jendela minimum sekitar 500 px (kesalahan alat uji) | Diulang dengan iframe selebar 390 px | – |

## Batasan

- Hanya diuji di **Chrome**. Safari iOS punya perilaku berbeda untuk elemen tetap (`position:
  fixed`) dan keyboard virtual, sehingga **perlu dicek di HP sungguhan**.
- Screenshot disimpan di folder sementara dan **tidak dimasukkan ke repo**, karena memuat nama
  asisten dari data asli, sementara konfirmasi lab soal penampilan data asisten masih ditunggu.

## Tindak lanjut

- Uji di HP sungguhan (Android Chrome dan iPhone Safari) setelah deploy.
- Uji setelah widget dipasang di website Sumber Daya ICLabs, untuk memastikan CSS website tidak
  bentrok (Shadow DOM seharusnya mencegah ini).
- Fase 1 menambah tombol saran "Maksud Anda…?", sehingga skenario screenshot perlu ditambah.
