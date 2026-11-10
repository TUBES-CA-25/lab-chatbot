from datetime import datetime

import pytest

from app.services import entities, knowledge_base as kb
from app.services.responder import NOT_SYNCED, generate_response


def ask(category, question):
    return generate_response(category, question)


# --- jadwal -----------------------------------------------------------------------

def test_jadwal_summary_per_day():
    resp = ask("jadwal", "jam berapa lab buka?")
    assert "Senin: 07:00–16:50 (3 sesi)" in resp
    assert "Sabtu: 07:00–10:20 (1 sesi)" in resp
    assert "Minggu" not in resp


def test_jadwal_by_day():
    resp = ask("jadwal", "jadwal hari senin")
    assert resp.startswith("Jadwal hari Senin (3 sesi)")
    assert "Sistem Operasi" in resp and "Pemrograman Mobile" not in resp


def test_jadwal_by_day_and_lab():
    resp = ask("jadwal", "jadwal lab multimedia hari sabtu")
    assert resp.startswith("Jadwal hari Sabtu di lab Multimedia (1 sesi)")
    assert "Sistem Operasi" in resp and "@" not in resp  # lab tidak diulang di tiap baris


def test_jadwal_by_course():
    resp = ask("jadwal", "jadwal sistem operasi")
    assert "(2 sesi)" in resp and "Senin 13:00–16:50" in resp


def test_jadwal_lab_vs_course():
    assert "mata kuliah Jaringan Komputer (2 sesi)" in ask("jadwal", "jadwal jaringan komputer")
    assert "di lab Computer Network (1 sesi)" in ask("jadwal", "jadwal lab jaringan komputer")


def test_jadwal_empty_day():
    assert ask("jadwal", "jadwal hari minggu") == "Tidak ada jadwal praktikum hari Minggu."


def test_jadwal_hari_ini(monkeypatch):
    jumat = datetime(2026, 11, 13, 8, 0, tzinfo=entities.WITA)
    monkeypatch.setattr(entities, "now_wita", lambda: jumat)
    assert ask("jadwal", "jadwal hari ini").startswith("Jadwal hari Jumat (1 sesi)")


# --- laboratorium -------------------------------------------------------------------

def test_lab_list():
    resp = ask("laboratorium", "daftar lab")
    assert "4 laboratorium praktikum" in resp
    assert "Computer Network – kapasitas 24, 15 PC" in resp
    assert "1 ruang riset" in resp and "Research Room 1 – kapasitas 12 orang" in resp


def test_riset_room_without_specs_shows_description():
    resp = ask("laboratorium", "fasilitas research room 1")
    assert resp.startswith("Research Room 1: kapasitas 12 orang.")
    assert "penelitian dosen dan mahasiswa" in resp and "PC" not in resp


def test_lab_detail_full():
    resp = ask("laboratorium", "lab data science")
    assert "kapasitas 26 orang, 26 PC" in resp
    assert "GPU: GTX 1650" in resp and "Postman" in resp and "TV 75 Inch" in resp


def test_lab_software_only():
    resp = ask("laboratorium", "software di lab multimedia")
    assert "Adobe Photoshop" in resp and "Spesifikasi PC" not in resp


def test_lab_hardware_only():
    resp = ask("laboratorium", "spesifikasi lab iot")
    assert "Intel Core i5-7100" in resp and "Software" not in resp


# --- aturan ---------------------------------------------------------------------------

def test_aturan_all_sections():
    resp = ask("aturan", "aturan lab")
    assert resp.startswith("Peraturan praktikum")
    assert "Kehadiran & Akademik" in resp and "Larangan Umum & Etika" in resp


@pytest.mark.parametrize("question, section", [
    ("berapa minimal kehadiran?", "Kehadiran & Akademik"),
    ("boleh terlambat berapa menit", "Durasi & Toleransi Waktu"),   # terlambat ~ keterlambatan
    ("boleh makan di lab?", "Larangan Umum & Etika"),               # makan ~ makanan
])
def test_aturan_relevant_section_only(question, section):
    resp = ask("aturan", question)
    assert resp.startswith(section)
    assert resp.count("&") == 1  # hanya satu bagian yang ditampilkan


def test_sanksi():
    resp = ask("aturan", "apa sanksinya")
    assert resp.startswith("Sanksi") and "Merusak Fasilitas" in resp


@pytest.mark.parametrize("question, pria, wanita", [
    ("aturan pakaian", True, True),
    ("aturan pakaian wanita", False, True),
    ("pakaian laki-laki", True, False),
])
def test_pakaian(question, pria, wanita):
    resp = ask("aturan", question)
    assert ("pria" in resp) == pria
    assert ("wanita" in resp) == wanita


# --- kontak, pimpinan, dokumen ----------------------------------------------------------

def test_kontak():
    resp = ask("kontak", "kontak lab")
    assert "Email: fikom.iclabs@umi.ac.id" in resp and "Gedung FIKOM" in resp


def test_pimpinan_sorted():
    resp = ask("pimpinan", "siapa kepala lab")
    assert resp.index("Kepala A") < resp.index("Laboran B")


def test_dokumen_modul_by_course():
    resp = ask("dokumen", "modul jaringan komputer")
    assert "Modul Jaringan Komputer (TI)" in resp and "Algoritma" not in resp
    assert "https://example.test/modul/19" in resp


def test_dokumen_sop():
    resp = ask("dokumen", "sop lab")
    assert resp.startswith("SOP laboratorium") and "Modul" not in resp


def test_dokumen_all_when_unspecified():
    resp = ask("dokumen", "dokumen lab")
    assert "Modul praktikum" in resp and "SOP laboratorium" in resp


# --- umum -------------------------------------------------------------------------------

def test_unknown_gives_suggestion():
    resp = ask(None, "abc")
    assert "tidak paham" in resp and "jadwal" in resp


def test_missing_section_says_not_synced(monkeypatch):
    monkeypatch.delitem(kb.KB, "jadwal")
    assert ask("jadwal", "jadwal senin") == NOT_SYNCED.format(bagian="jadwal")
