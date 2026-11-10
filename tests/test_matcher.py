import pytest

from app.services.matcher import match_category, validate_input


@pytest.mark.parametrize("question, expected", [
    # jadwal
    ("jam berapa lab buka?", "jadwal"),
    ("kapan lab tutup", "jadwal"),
    ("jadwal lab hari ini", "jadwal"),
    ("lab dibuka hari apa saja", "jadwal"),
    ("jadwl praktikum", "jadwal"),                      # typo
    ("Selamat pagi, jam berapa lab buka?", "jadwal"),   # sapaan + pertanyaan
    ("jadwal hari senin", "jadwal"),
    ("senin ada praktikum apa", "jadwal"),              # hanya nama hari
    ("jadwal lab multimedia", "jadwal"),                # jadwal mengalahkan nama lab

    # laboratorium
    ("berapa jumlah pc?", "laboratorium"),
    ("spesifikasi lab data science", "laboratorium"),
    ("ram komputernya berapa", "laboratorium"),
    ("software apa saja yang terinstall", "laboratorium"),
    ("lab multimedia", "laboratorium"),                 # hanya nama lab
    ("daftar lab", "laboratorium"),

    # aturan
    ("apa aturan di lab?", "aturan"),
    ("apa sanksinya kalau melanggar", "aturan"),
    ("boleh makan di lab?", "aturan"),
    ("berapa minimal kehadiran?", "aturan"),
    ("boleh terlambat berapa menit", "aturan"),
    ("aturan pakaian wanita", "aturan"),
    ("harus sopan?", "aturan"),
    ("atran lab", "aturan"),                            # typo

    # kontak
    ("kontak lab", "kontak"),
    ("dimana lokasi lab", "kontak"),
    ("nomor whatsapp admin", "kontak"),

    # pimpinan
    ("siapa kepala lab?", "pimpinan"),
    ("struktur pengelola lab", "pimpinan"),

    # dokumen
    ("modul jaringan komputer", "dokumen"),            # "jaringan komputer" bukan keyword lab
    ("sop lab", "dokumen"),
    ("format penulisan laporan", "dokumen"),
    ("download logo umi", "dokumen"),

    # greeting
    ("halo", "greeting"),
    ("selamat siang", "greeting"),
    ("terima kasih", "greeting"),

    # tidak dikenali
    ("abc", None),
    ("bukan itu maksud saya", None),   # "bukan" tidak boleh dianggap "buka"
    ("siapa presiden indonesia", None),
    ("", None),
    ("   ", None),
])
def test_match_category(question, expected):
    assert match_category(question) == expected


def test_sopan_is_not_sop():
    # "sopan" = "sop" + "an", tapi keyword pendek tidak dicocokkan lewat imbuhan
    assert match_category("harus sopan") != "dokumen"


def test_tie_between_categories_is_ambiguous():
    # satu petunjuk jadwal ("jam") dan satu laboratorium ("komputer") -> jangan menebak
    assert match_category("jam komputer") is None


def test_too_long_input_rejected():
    assert match_category("jadwal " * 200) is None
    valid, msg = validate_input("a" * 1000)
    assert not valid and "terlalu panjang" in msg
