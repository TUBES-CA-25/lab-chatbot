# Panduan Deploy: Chatbot ICLabs

Chatbot dijalankan di VPS ICLabs, di samping aplikasi ICLabs lain:

```
https://iclabs.fikom.umi.ac.id/chatbot/   ──Apache (ProxyPass)──►   uvicorn 127.0.0.1:8010
                                                                     (systemd: iclabs-chatbot)
```

| | Nilai |
|---|---|
| Folder aplikasi | `/var/www/iclabs.fikom.umi.ac.id/s/chatbot` |
| Service | `iclabs-chatbot` (systemd), user `labfikom`, group `www-data` |
| Port internal | `8010`, hanya `127.0.0.1` (tidak terbuka ke internet) |
| URL publik | `https://iclabs.fikom.umi.ac.id/chatbot/` |
| Deploy otomatis | GitHub Actions, setiap push ke branch **`production`** |

> Jika folder, port, atau user berbeda di server, sesuaikan di `deploy/iclabs-chatbot.service`,
> `deploy/apache-chatbot.conf`, dan `.github/workflows/deploy.yml`.

---

## 1. Setup pertama kali (sekali saja, oleh admin server)

### 1.1 Prasyarat

```bash
python3.12 --version            # wajib Python 3.12
sudo ss -ltnp | grep 8010       # pastikan port 8010 belum dipakai
```

Jika Python 3.12 belum ada (Ubuntu): `sudo apt install python3.12 python3.12-venv`.

### 1.2 Clone dan siapkan virtualenv

```bash
cd /var/www/iclabs.fikom.umi.ac.id/s
git clone -b production https://github.com/TUBES-CA-25/lab-chatbot.git chatbot
cd chatbot
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p data logs web/dist
sudo chown -R labfikom:www-data /var/www/iclabs.fikom.umi.ac.id/s/chatbot
```

Repo bersifat private, jadi server memerlukan akses baca ke repo, misalnya
**deploy key** read-only di *Settings → Deploy keys* repo `TUBES-CA-25/lab-chatbot`,
sama seperti repo ICLabs lain.

> **Frontend** (`web/dist`) dikirim oleh GitHub Actions setiap deploy, jadi server **tidak
> perlu Node.js**. Sebelum deploy pertama, `/chatbot/` menampilkan tampilan lama (`view/`).

### 1.3 Buat `.env` produksi

```bash
cp .env.example .env
chmod 640 .env
nano .env
```

Nilai yang **wajib** diperiksa:

```dotenv
DEBUG=False
LOG_LEVEL=INFO
CORS_ORIGINS=https://iclabs.fikom.umi.ac.id

ICLABS_BASE_URL=https://iclabs.fikom.umi.ac.id
ICLABS_SYNC_ENABLED=True

QUESTION_LOG_ENABLED=True
QUESTION_LOG_RETENTION_DAYS=180
# isi dengan nilai acak, JANGAN dibagikan / di-commit:
#   python3.12 -c "import secrets; print(secrets.token_hex(32))"
QUESTION_LOG_SALT=<hasil perintah di atas>
```

`QUESTION_LOG_SALT` jangan diubah setelah berjalan, karena hash sesi lama dan baru tidak
akan bisa dihubungkan lagi.

#### Retrieval hybrid (model Gemma): cek kapasitas server dulu

Sejak v2.6.0, pertanyaan yang tidak dikenali rule-based dicari memakai BM25 **dan** model
embedding `google/embeddinggemma-300m`. Model ini berjalan di CPU (tanpa GPU), tetapi butuh:

| Sumber daya | Kebutuhan (diukur di laptop pengembang) |
|---|---|
| Disk | ~1,2 GB di `data/models/` (diunduh otomatis dari Hugging Face saat start pertama) |
| RAM | ~0,6 GB saat berjalan, puncak ~0,9 GB saat model dimuat |
| CPU | Sekali saja saat pertama: 40 detik–4,5 menit untuk meng-embed ~100 chunk (hasilnya di-cache di disk). Setelah itu ~30–60 ms per pertanyaan yang tidak dikenali rule-based |

Cek sebelum deploy:

```bash
free -h        # kolom "available" sebaiknya > 1,5 GB setelah website & API ICLabs berjalan
df -h /var/www # sisa disk > 2 GB
nproc; uptime  # jumlah core dan beban CPU
```

Jika RAM tidak cukup, **matikan mode hybrid**. Chatbot tetap berjalan dengan BM25 saja:

```dotenv
RETRIEVAL_EMBEDDING_ENABLED=False
```

Model dimuat di latar belakang, jadi server langsung melayani request (memakai BM25) selama
model diunduh atau dimuat. Pastikan server boleh mengakses `huggingface.co` saat start pertama,
dan folder `data/models/` bisa ditulis oleh user service. Statusnya terlihat di
`/api/health` → `retrieval.embedding.state` (`loading` → `ready`, atau `failed` beserta
pesan errornya).

### 1.4 Uji jalan manual

```bash
.venv/bin/python -m app.services.sync          # harus menampilkan jumlah data per bagian
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010 --root-path /chatbot
# di terminal lain:
curl -s http://127.0.0.1:8010/api/health
```

Hentikan dengan `Ctrl+C` setelah berhasil.

### 1.5 Pasang service systemd

```bash
sudo cp deploy/iclabs-chatbot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now iclabs-chatbot
sudo systemctl status iclabs-chatbot
```

### 1.6 Pasang konfigurasi Apache

1. Salin isi `deploy/apache-chatbot.conf` ke dalam `<VirtualHost *:443>` milik
   `iclabs.fikom.umi.ac.id`. Letakkan **sebelum** aturan yang menangkap semua path.
2. Terapkan:

```bash
sudo a2enmod proxy proxy_http headers
sudo apachectl configtest
sudo systemctl reload apache2
```

3. Buka `https://iclabs.fikom.umi.ac.id/chatbot/` dan coba bertanya.

### 1.6b Pasang widget di website ICLabs (repo Sumber Daya)

Tambahkan di template footer website (misalnya `app/views/templates/footer.php`):

```html
<iclabs-chatbot></iclabs-chatbot>
<script src="https://iclabs.fikom.umi.ac.id/chatbot/static/iclabs-chatbot.js" defer></script>
```

Widget mengikuti mode siang/malam website secara otomatis (kelas `night-mode`).

### 1.7 Izinkan GitHub Actions me-restart service

Workflow menjalankan `sudo systemctl restart iclabs-chatbot` tanpa password. Tambahkan
izin **khusus** untuk perintah itu saja:

```bash
sudo visudo -f /etc/sudoers.d/iclabs-chatbot
```

```
labfikom ALL=(root) NOPASSWD: /usr/bin/systemctl restart iclabs-chatbot, /usr/bin/journalctl -u iclabs-chatbot *
```

### 1.8 Secrets di GitHub

Di repo `TUBES-CA-25/lab-chatbot`, buka *Settings → Secrets and variables → Actions*:

| Secret | Isi |
|---|---|
| `HOST`, `PORT`, `USERNAME`, `KEY` | Akses SSH ke VPS (bisa sama dengan repo ICLabs lain) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Opsional; notifikasi deploy ke grup Telegram yang sama |

### 1.9 Buat branch `production`

```bash
git push origin main:production
```

---

## 2. Alur rilis

```
kembangkan di main  ──►  test lokal (python -m pytest)  ──►  push/merge ke production
                                                               │
                         GitHub Actions: build frontend + test → kirim web/dist → deploy → health check → Telegram
```

```bash
git checkout production
git merge main
git push origin production
```

Workflow juga bisa dijalankan manual dari tab **Actions → Deploy Chatbot ICLabs → Run workflow**.

**Jika test gagal, deploy tidak dijalankan.** Jika health check gagal setelah restart,
workflow menampilkan 50 baris log terakhir service dan mengirim notifikasi gagal.

### Rollback

```bash
git checkout production
git revert <commit-bermasalah>
git push origin production
```

---

## 3. Operasional

| Kebutuhan | Perintah / lokasi |
|---|---|
| Status service | `sudo systemctl status iclabs-chatbot` |
| Log service (stdout) | `sudo journalctl -u iclabs-chatbot -f` |
| Log aplikasi | `logs/chatbot.log` (rotasi 5 × 5 MB) |
| Status data dan sync | `curl -s http://127.0.0.1:8010/api/health` atau `https://iclabs.fikom.umi.ac.id/chatbot/api/health` |
| Sync manual | `.venv/bin/python -m app.services.sync` (lalu `sudo systemctl restart iclabs-chatbot` agar data langsung dimuat) |
| Log pertanyaan | `data/questions/YYYY-MM.jsonl`; dihapus otomatis setelah `QUESTION_LOG_RETENTION_DAYS` |
| Dokumentasi API | `https://iclabs.fikom.umi.ac.id/chatbot/docs` |

### Catatan penting

- **Satu worker saja.** Riwayat chat, rate limit, dan jadwal sync disimpan di memori.
  Jangan menambah `--workers` tanpa memindahkan penyimpanan itu ke database atau Redis.
- **Restart = riwayat chat hilang.** Ini wajar untuk versi ini. Data jadwal tidak hilang
  karena tersimpan di `data/knowledge_base.json`.
- **IP pengguna** dibaca dari header `X-Forwarded-For` yang dikirim Apache
  (`--proxy-headers --forwarded-allow-ips 127.0.0.1`). Jika rate limit tiba-tiba
  memblokir semua orang, periksa bagian ini terlebih dulu.
- **Privasi:** log aplikasi tidak memuat teks pertanyaan maupun session id asli. Data
  pertanyaan hanya ada di `data/questions/` dalam bentuk tersamarkan. Folder ini jangan
  disalin ke luar server tanpa izin.

---

## 4. Troubleshooting

| Gejala | Kemungkinan penyebab |
|---|---|
| `502 Bad Gateway` di `/chatbot/` | Service mati: `systemctl status iclabs-chatbot`, cek `journalctl` |
| Halaman tampil tanpa gaya / chat tidak terkirim | Membuka `/chatbot` tanpa `/` di akhir dan redirect Apache belum terpasang |
| `/chatbot/docs` kosong | uvicorn dijalankan tanpa `--root-path /chatbot` |
| Semua pengguna kena "Terlalu banyak permintaan" | `--proxy-headers` tidak aktif, jadi semua request terlihat dari 127.0.0.1 |
| Bot menjawab "data belum tersedia" | Sync gagal: lihat `failed_sources` di `/api/health`, coba sync manual |
| Workflow gagal di langkah restart | Aturan sudoers (§1.7) belum dipasang |
| `/chatbot/` masih tampilan lama | `web/dist` belum terkirim: cek langkah *Upload Frontend to Server* di Actions |
| Widget tidak muncul di website ICLabs | Cek console browser; pastikan URL script `/chatbot/static/iclabs-chatbot.js` bisa dibuka |
