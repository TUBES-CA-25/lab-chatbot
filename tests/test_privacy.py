import pytest

from app.services.privacy import hash_session, redact


@pytest.mark.parametrize("text, expected", [
    ("NIM saya 13020220123", "NIM saya [NIM]"),
    ("email budi.s@student.umi.ac.id ya", "email [EMAIL] ya"),
    ("13020220123@student.umi.ac.id", "[EMAIL]"),
    ("hubungi 081234567890", "hubungi [HP]"),
    ("wa +62 822-9394-7428 kak", "wa [HP] kak"),
    ("nomor 6282293947428", "nomor [HP]"),
    ("hp 0812 3456 7890", "hp [HP]"),
    ("hp 0812.3456.7890", "hp [HP]"),
])
def test_redact_personal_data(text, expected):
    assert redact(text) == expected


@pytest.mark.parametrize("text", [
    "jadwal hari senin jam 07:00",
    "boleh terlambat 5 menit?",
    "kurikulum 2025",
    "kode 130106RP4",
    "lab research room 1",
    "",
])
def test_redact_keeps_normal_text(text):
    assert redact(text) == text


def test_hash_session():
    a = hash_session("6f1c0b2e-0000-4000-8000-000000000001")
    assert a == hash_session("6f1c0b2e-0000-4000-8000-000000000001")   # konsisten
    assert len(a) == 12 and "6f1c" not in a
    assert a != hash_session("6f1c0b2e-0000-4000-8000-000000000002")
    assert a != hash_session("6f1c0b2e-0000-4000-8000-000000000001", salt="lain")
    assert hash_session(None) is None
