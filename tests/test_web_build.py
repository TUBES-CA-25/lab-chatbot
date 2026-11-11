"""
Cek hasil build frontend (web/dist). Dilewati jika belum di-build:
    cd web && npm ci && npm run build
"""
import pytest

from app.core.config import WEB_DIST_DIR

pytestmark = pytest.mark.skipif(
    not (WEB_DIST_DIR / "index.html").is_file(), reason="web/dist belum di-build"
)


def test_page_uses_relative_script_path():
    # relatif agar tetap benar di sub-path https://iclabs.fikom.umi.ac.id/chatbot/
    html = (WEB_DIST_DIR / "index.html").read_text(encoding="utf-8")
    assert '<iclabs-chatbot mode="page">' in html
    assert 'src="static/iclabs-chatbot.js"' in html


def test_bundle_defines_web_component():
    js = (WEB_DIST_DIR / "iclabs-chatbot.js").read_text(encoding="utf-8")
    assert "iclabs-chatbot" in js
    assert "../api/" in js                 # API ditebak dari lokasi script
    assert "X-Session-ID" in js
    assert len(js.encode()) < 150_000      # tetap ringan untuk pengguna HP
