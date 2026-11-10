"""Test fitur asisten (data fixture memakai nama samaran)."""
from datetime import datetime

import pytest

from app.services import entities, knowledge_base as kb
from app.services.entities import class_matches, detect_class, detect_people
from app.services.matcher import match_category
from app.services.responder import generate_response


def ask(question):
    return generate_response(match_category(question), question)


# --- matcher -----------------------------------------------------------------------------

@pytest.mark.parametrize("question, expected", [
    ("siapa asisten sistem operasi kelas A2", "asisten"),
    ("asisten lab multimedia hari sabtu", "asisten"),
    ("jadwal kak citra", "jadwal"),               # handler jadwal meneruskan ke profil asisten
    ("jadwal asisten citra", "asisten"),          # seri jadwal/asisten -> asisten (TIE_BREAKS)
    ("citra lestari ngajar apa?", "asisten"),     # tanpa keyword, hanya nama
    ("asisten yang ahli python", "asisten"),
    ("siapa koordinator asisten", "asisten"),     # bukan pimpinan
    ("berapa jumlah aslab", "asisten"),
    ("siapa kepala lab", "pimpinan"),
    ("jadwal hari senin", "jadwal"),
])
def test_match_asisten(question, expected):
    assert match_category(question) == expected


# --- entities ----------------------------------------------------------------------------

def test_detect_class():
    assert detect_class("asisten kelas a2") == "A2"
    assert detect_class("jadwal kelas B12 dong") == "B12"
    assert detect_class("kelas berapa") is None
    assert class_matches("TI_SO-2 (A2)", "A2")
    assert not class_matches("TI_SO-2 (A21)", "A2")


PEOPLE = kb.section("asisten")


@pytest.mark.parametrize("text, expected_ids", [
    ("budi santoso ngajar apa", [1]),     # nama lengkap -> pasti
    ("kak citra", [2]),                   # bagian nama unik
    ("Kak LESTARI", [2]),                 # tidak peka huruf besar/kecil
    ("kak budi", [1, 3]),                 # ambigu
    ("jadwal hari senin", []),
])
def test_detect_people(text, expected_ids):
    assert [p["id"] for p in detect_people(text, PEOPLE)] == expected_ids


def test_detect_people_ignores_common_and_keyword_parts():
    people = [{"id": 9, "nama": "Putri Senin Jadwal"}]
    assert detect_people("jadwal hari senin putri", people) == []


# --- jawaban -------------------------------------------------------------------------------

def test_assistants_of_class_with_roles():
    resp = ask("siapa asisten sistem operasi kelas A2")
    assert resp.startswith("Asisten praktikum mata kuliah Sistem Operasi kelas A2 (1 sesi)")
    assert ("Dewi Anggraini (Asisten Utama), Budi Santoso (Asisten Pendukung), "
            "Citra Lestari (Pendamping Teknis)") in resp


def test_names_from_directory_are_prettified():
    # di jadwal tertulis "BUDI HARTONO", di direktori "DEWI ANGGRAINI"
    resp = ask("asisten jaringan komputer kelas A1")
    assert "Budi Hartono (Asisten Pendukung)" in resp and "Dewi Anggraini (Asisten Utama)" in resp
    assert "BUDI" not in resp and "DEWI" not in resp


def test_session_without_assistants():
    assert "Asisten: belum ditentukan" in ask("asisten sistem operasi kelas A4")


def test_profile_with_schedule():
    resp = ask("budi santoso ngajar apa?")
    assert resp.startswith("Budi Santoso – Asisten 2, TI angkatan 2023, asisten sejak 2025.")
    assert "Keahlian: Python, Networking" in resp and "Koordinator lab: IoT" in resp
    assert "Bertugas di 3 sesi praktikum" in resp
    assert "Selasa 09:40–12:10 Jaringan Komputer" in resp and "(Asisten Utama)" in resp


def test_profile_filtered_by_day():
    resp = ask("jadwal kak citra hari jumat")
    assert "Bertugas di 1 sesi praktikum hari Jumat" in resp and "Pemrograman Mobile" in resp


def test_profile_no_schedule_that_day():
    assert "Tidak ada jadwal tugas praktikum hari Kamis." in ask("jadwal kak citra hari kamis")


def test_jadwal_category_delegates_to_person():
    resp = generate_response("jadwal", "jadwal citra lestari")
    assert resp.startswith("Citra Lestari")


def test_ambiguous_name_asks_full_name():
    resp = ask("jadwal kak budi")
    assert "Budi Santoso" in resp and "Budi Hartono" in resp and "nama lengkap" in resp


@pytest.mark.parametrize("question, expected, not_expected", [
    ("asisten yang ahli python", "Budi Santoso (Python)", "Citra"),
    ("asisten keahlian jaringan", "Budi Santoso (Networking)", "Citra"),          # sinonim -> network
    ("siapa asisten yang jago edit video", "Citra Lestari (Videographer & Video Editing)", "Budi"),
    ("asisten ahli keamanan", "Dewi Anggraini (Cybersecurity)", "Budi"),
])
def test_skill_search(question, expected, not_expected):
    resp = ask(question)
    assert expected in resp and not_expected not in resp
    assert "3 dari 4 asisten" in resp   # jujur soal data keahlian yang belum lengkap


def test_skill_not_found():
    assert ask("asisten yang ahli blockchain").startswith("Maaf, belum ada asisten dengan keahlian")


def test_koordinator_asisten():
    resp = ask("siapa koordinator asisten")
    assert "Koordinator Asisten: Koordinator X" in resp and "Koordinator lab IoT: Budi Santoso" in resp


def test_summary():
    resp = ask("berapa jumlah asisten")
    assert resp.startswith("ICLabs memiliki 4 asisten aktif.")
    assert "Asisten 2 (2):" in resp and "Dewi Anggraini" in resp


def test_no_current_location_feature(monkeypatch):
    """Privasi: 'sekarang' hanya berarti hari ini, tidak pernah menebak posisi saat ini"""
    sabtu_pagi = datetime(2026, 11, 14, 8, 0, tzinfo=entities.WITA)
    monkeypatch.setattr(entities, "now_wita", lambda: sabtu_pagi)
    resp = ask("kak citra sekarang di mana")
    assert "sedang" not in resp.lower() and "berada" not in resp.lower()
