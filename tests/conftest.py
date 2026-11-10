"""
Konfigurasi test. Dijalankan pytest SEBELUM file test lain di-import, jadi
environment variable di sini sudah berlaku saat app.core.config dibaca.

- Sync API ICLabs dimatikan: test tidak boleh bergantung pada internet.
- Knowledge base memakai data fixture yang tetap, bukan hasil sync yang berubah-ubah.
"""
import os

os.environ["ICLABS_SYNC_ENABLED"] = "false"
os.environ["KB_FILE"] = "tests/fixtures/knowledge_base.json"
os.environ["RATE_LIMIT"] = "true"
