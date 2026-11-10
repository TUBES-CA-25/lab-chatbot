import pytest

from app.services.chatbot import match_category, generate_response, validate_input


@pytest.mark.parametrize("question, expected", [
    # jadwal
    ("jam berapa lab buka?", "jadwal"),
    ("kapan lab tutup", "jadwal"),
    ("jadwal lab hari ini", "jadwal"),
    ("lab dibuka hari apa saja", "jadwal"),
    ("istirahatnya jam berapa", "jadwal"),
    ("jadwl lab", "jadwal"),                      # typo
    ("Selamat pagi, jam berapa lab buka?", "jadwal"),  # sapaan + pertanyaan

    # aturan
    ("apa aturan di lab?", "aturan"),
    ("apa sanksinya kalau melanggar", "aturan"),
    ("boleh makan di lab?", "aturan"),
    ("peraturan lab apa saja", "aturan"),
    ("atran lab", "aturan"),                       # typo

    # spesifikasi
    ("berapa jumlah pc?", "spesifikasi"),
    ("os apa yang dipakai", "spesifikasi"),
    ("ram komputernya berapa", "spesifikasi"),
    ("software apa saja yang terinstall", "spesifikasi"),
    ("spek pc di lab", "spesifikasi"),
    ("ada mysql?", "spesifikasi"),

    # greeting
    ("halo", "greeting"),
    ("selamat siang", "greeting"),
    ("terima kasih", "greeting"),
    ("ok", "greeting"),

    # tidak dikenali
    ("abc", None),
    ("bukan itu maksud saya", None),   # "bukan" tidak boleh dianggap "buka"
    ("siapa presiden indonesia", None),
    ("", None),
    ("   ", None),
])
def test_match_category(question, expected):
    assert match_category(question) == expected


def test_tie_between_categories_is_ambiguous():
    # satu petunjuk jadwal ("jam") dan satu spesifikasi ("komputer") -> jangan menebak
    assert match_category("jam komputer") is None


def test_too_long_input_rejected():
    assert match_category("jadwal " * 200) is None
    valid, msg = validate_input("a" * 1000)
    assert not valid and "terlalu panjang" in msg


def test_response_jadwal_contains_hours():
    resp = generate_response("jadwal", "jam buka")
    assert "07:00" in resp and "18:00" in resp


def test_response_aturan_sanksi_vs_syarat():
    assert generate_response("aturan", "apa sanksinya").startswith("Sanksi:")
    assert generate_response("aturan", "aturan lab").startswith("Aturan lab:")


def test_response_spesifikasi():
    resp = generate_response("spesifikasi", "spek pc")
    assert "40 PC" in resp and "Windows 10" in resp and "Python" in resp


def test_response_unknown_gives_suggestion():
    resp = generate_response(None, "abc")
    assert "tidak paham" in resp and "jadwal" in resp
