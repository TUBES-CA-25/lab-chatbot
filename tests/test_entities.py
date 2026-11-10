from datetime import datetime

import pytest

from app.services.entities import WITA, detect_course, detect_day, detect_lab, resolve_lab_or_course

LABS = [
    {"slug": "computer-network", "nama": "Computer Network"},
    {"slug": "data-science", "nama": "Data Science"},
    {"slug": "startup", "nama": "Start Up"},
    {"slug": "iot", "nama": "IoT"},
]
RABU = datetime(2026, 11, 11, 10, 0, tzinfo=WITA)  # 11 Nov 2026 = Rabu


@pytest.mark.parametrize("text, expected", [
    ("jadwal hari senin", "Senin"),
    ("jadwal jum'at", "Jumat"),
    ("praktikum hari ahad", "Minggu"),
    ("jadwal hari ini", "Rabu"),
    ("jadwal sekarang", "Rabu"),
    ("besok ada praktikum?", "Kamis"),
    ("lusa", "Jumat"),
    ("jadwal lab", None),
])
def test_detect_day(text, expected):
    assert detect_day(text, now=RABU) == expected


@pytest.mark.parametrize("text, expected_slug", [
    ("spesifikasi lab data science", "data-science"),
    ("lab startup", "startup"),
    ("lab start up", "startup"),
    ("lab jarkom", "computer-network"),
    ("lab internet of things", "iot"),
    ("lab IoT", "iot"),
    ("lab biologi", None),
])
def test_detect_lab(text, expected_slug):
    lab = detect_lab(text, LABS)
    assert (lab or {}).get("slug") == expected_slug


def test_detect_course_prefers_longest_name():
    names = ["Algoritma Pemrograman", "Algoritma Pemrograman Lanjut"]
    assert detect_course("jadwal algoritma pemrograman lanjut", names) == "Algoritma Pemrograman Lanjut"
    assert detect_course("jadwal fisika", names) is None


@pytest.mark.parametrize("text, expect_lab, expect_course", [
    ("jadwal lab jaringan komputer", True, False),   # "lab ..." -> lab
    ("jadwal jaringan komputer", False, True),       # tanpa "lab" -> mata kuliah
])
def test_resolve_lab_or_course(text, expect_lab, expect_course):
    lab = detect_lab(text, LABS)
    course = detect_course(text, ["Jaringan Komputer"])
    lab, course = resolve_lab_or_course(text, lab, course)
    assert (lab is not None) == expect_lab
    assert (course is not None) == expect_course
