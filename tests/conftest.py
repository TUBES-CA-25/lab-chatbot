"""
Konfigurasi test. Dijalankan pytest SEBELUM file test lain di-import, jadi
environment variable di sini sudah berlaku saat app.core.config dibaca.

- Sync API ICLabs dimatikan: test tidak boleh bergantung pada internet.
- Knowledge base memakai data fixture yang tetap, bukan hasil sync yang berubah-ubah.
"""
import os
import tempfile

os.environ["ICLABS_SYNC_ENABLED"] = "false"
os.environ["KB_FILE"] = "tests/fixtures/knowledge_base.json"
os.environ["RATE_LIMIT"] = "true"
os.environ["QUESTION_LOG_ENABLED"] = "false"   # diaktifkan per test ke folder sementara
os.environ["QUESTION_LOG_SALT"] = "salt-test"
os.environ["RETRIEVAL_EMBEDDING_ENABLED"] = "false"   # jangan muat model 1,2 GB; hybrid dites dgn embedder palsu
os.environ["VIEW_DIR"] = "view"   # test tampilan lama tidak bergantung pada build web/
os.environ["LOG_DIR"] = tempfile.mkdtemp(prefix="chatbot-test-logs-")  # jangan kotori logs/ asli
