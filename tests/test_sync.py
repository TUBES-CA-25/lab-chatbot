"""
Test integrasi API ICLabs memakai API palsu (httpx.MockTransport), tanpa internet.
Bentuk respons meniru API pusat production (routes/api.php grup sumber-daya).
"""
import json

import httpx
import pytest

from app.integrations.iclabs import IclabsClient
from app.services import knowledge_base as kb
from app.services.sync import SOURCES, sync_knowledge_base

BASE = "https://iclabs.test"

API = "/api/v1/sumber-daya"

FAKE = {
    f"{API}/jadwal-praktikum": [{
        "hari": "Senin", "waktuMulai": "07:00:00", "waktuSelesai": "10:20:00", "namaLab": "Data Science",
        "namaMatakuliah": "Sistem Operasi", "kodeMatakuliah": "X1", "kelas": "TI_SO-1 (A1)", "prodi": "TI",
        "dosen": "Dosen A", "namaAsisten1": "Asisten A", "namaAsisten2": None, "namaPendamping": None,
        "penugasan_asisten": [], "status": "AKTIF",           # format lama: pakai namaAsisten1
    }, {
        "hari": "Selasa", "waktuMulai": "09:40:00", "waktuSelesai": "12:10:00", "namaLab": "IoT",
        "namaMatakuliah": "Jaringan Komputer", "kelas": "TI_JARKOM-2 (A2)", "prodi": "TI", "status": "AKTIF",
        "penugasan_asisten": [
            {"id_asisten": 7, "nama": "ASISTEN B", "kode_peran_penugasan": "ASISTEN_UTAMA"},
            {"id_asisten": 8, "nama": "Asisten C", "kode_peran_penugasan": "PENDAMPING_TEKNIS"},
        ],
    }],
    f"{API}/asisten": [
        {"id": 7, "nama": "Asisten B", "email": "rahasia@example.test", "bio": "bio rahasia",
         "angkatan": 2023, "tahun_masuk_asisten": 2025, "foto_url": "https://foto.test/7",
         "jenjang_asisten": {"kode": "ASISTEN_2", "nama": "Asisten 2"},
         "program_studi": {"kode": "TI", "nama": "Teknik Informatika"},
         "status": {"kode": "AKTIF", "nama": "Aktif"}, "keahlian": ["Python"],
         "tautan_profil": [{"url": "https://github.test/b"}],
         "laboratorium_koordinator": [{"id": 2, "kode": "LAB-IOT", "nama": "IoT"}]},
        {"id": 9, "nama": "Nonaktif", "status": {"kode": "NONAKTIF"}, "keahlian": []},
    ],
    f"{API}/koordinator-asisten": [
        {"nama": "Koordinator X", "jabatan": "Koordinator Asisten", "email": "rahasia@example.test"},
    ],
    f"{API}/laboratorium": [
        {"id_laboratorium": 4, "kode": "LAB-DATA-SCIENCE", "nama": "Data Science", "jumlah_pc": 26,
         "processor": "Intel i7", "ram": "16 GB", "storage": "", "gpu": None, "monitor": "24 Inch",
         "software": "Git, Visual Studio Code, ", "fasilitas_pendukung": "AC, Proyektor",
         "jenis": {"kode": "PRAKTIKUM", "nama": "Praktikum"}, "status_operasional": {"nama": "Operasional"},
         "ruang": {"kapasitas": 26}, "deskripsi": "Lab DS"},
        {"id_laboratorium": 8, "kode": "LAB-RISET-1", "nama": "Research Room 1", "jumlah_pc": 0,
         "software": None, "fasilitas_pendukung": None, "jenis": {"nama": "Riset"},
         "ruang": {"kapasitas": 12}, "deskripsi": "Ruang riset"},
    ],
    f"{API}/pimpinan": [
        {"nama": "Kepala A", "jabatan": "Komputasi Dasar", "kode_jabatan": "KEPALA_LAB_2",
         "email": "rahasia@example.test", "urutan_tampil": 2},
        {"nama": "Laboran B", "jabatan": "Laboran", "kode_jabatan": "LABORAN", "urutan_tampil": 4},
    ],
    f"{API}/aturan-laboratorium?jenis=PERATURAN": [
        {"judul": "B", "deskripsi": "poin 2", "urutan": 2, "aktif": 1},
        {"judul": "A", "deskripsi": "poin 1a\r\npoin 1b\r\n", "urutan": 1, "aktif": 1},
        {"judul": "Nonaktif", "deskripsi": "x", "urutan": 0, "aktif": 0},
    ],
    f"{API}/aturan-laboratorium?jenis=SANKSI": [
        {"judul": "Merusak", "deskripsi": "Ganti rugi", "urutan": 0, "aktif": 1},
    ],
    f"{API}/kontak": [
        {"kode_jenis": "LOKASI", "nama_jenis": "Lokasi", "nilai": "Gedung FIKOM\nMakassar", "tautan": None, "urutan": 1, "aktif": 1},
    ],
    f"{API}/dokumen-portal": [
        {"jenis": "SOP", "judul": "SOP A", "url_eksternal": None, "url_berkas": f"{BASE}/berkas/1", "urutan": 0, "aktif": 1},
        {"jenis": "FORMAT_UNDUHAN", "judul": "Logo", "url_eksternal": "https://drive.test/logo", "url_berkas": None, "urutan": 0, "aktif": 1},
    ],
}


def make_client(fail: set[str] = frozenset(), redirect: bool = False) -> IclabsClient:
    def handler(request: httpx.Request) -> httpx.Response:
        key = request.url.path + (f"?{request.url.query.decode()}" if request.url.query else "")
        # redirect harus diikuti (follow_redirects=True)
        if redirect and key.startswith(API):
            return httpx.Response(301, headers={"Location": key.replace(API, "/moved")})
        key = key.replace("/moved", API)
        if any(f in key for f in fail):
            return httpx.Response(500, json={"message": "error"})
        if key not in FAKE:
            return httpx.Response(404, json={"message": "not found"})
        return httpx.Response(200, json={"data": FAKE[key]})

    return IclabsClient(base_url=BASE, transport=httpx.MockTransport(handler))


@pytest.fixture
def kb_path(tmp_path):
    yield tmp_path / "knowledge_base.json"
    kb.load_knowledge_base()  # kembalikan KB fixture untuk test lain


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_sync_normalizes_all_sources(kb_path):
    summary = sync_knowledge_base(client=make_client(redirect=True), path=kb_path)
    assert all(isinstance(v, int) for v in summary.values()), summary

    data = read(kb_path)
    assert data["jadwal"][0] == {
        "hari": "Senin", "mulai": "07:00", "selesai": "10:20", "lab": "Data Science",
        "mata_kuliah": "Sistem Operasi", "kode": "X1", "kelas": "TI_SO-1 (A1)", "prodi": "TI",
        "dosen": "Dosen A", "asisten": [{"id": None, "nama": "Asisten A", "peran": "Asisten Utama"}],
        "tipe": "praktikum", "status": "AKTIF",
    }
    assert data["jadwal"][1]["asisten"] == [
        {"id": 7, "nama": "ASISTEN B", "peran": "Asisten Utama"},
        {"id": 8, "nama": "Asisten C", "peran": "Pendamping Teknis"},
    ]
    assert data["asisten"] == [{                                      # yang nonaktif dibuang
        "id": 7, "nama": "Asisten B", "prodi": "TI", "angkatan": 2023, "mulai_asisten": 2025,
        "jenjang": "Asisten 2", "keahlian": ["Python"], "koordinator_lab": ["IoT"],
    }]
    assert data["koordinator_asisten"] == [{"nama": "Koordinator X", "jabatan": "Koordinator Asisten"}]
    ds, riset = data["laboratorium"]
    assert ds["slug"] == "data-science" and ds["kapasitas"] == 26 and ds["jenis"] == "Praktikum"
    assert ds["hardware"] == {"Processor": "Intel i7", "RAM": "16 GB", "Monitor": "24 Inch"}  # field kosong dibuang
    assert ds["software"] == ["Git", "Visual Studio Code"] and ds["fasilitas"] == ["AC", "Proyektor"]
    assert riset["slug"] == "riset-1" and riset["jumlah_pc"] is None and riset["software"] == []
    assert data["pimpinan"][0]["jabatan"] == "Kepala Lab Komputasi Dasar"
    assert [p["judul"] for p in data["peraturan"]] == ["A", "B"]        # urut, yang nonaktif dibuang
    assert data["peraturan"][0]["butir"] == ["poin 1a", "poin 1b"]
    assert data["kontak"][0]["nilai"] == "Gedung FIKOM Makassar"  # baris baru dirapikan
    assert {d["url"] for d in data["dokumen"]} == {f"{BASE}/berkas/1", "https://drive.test/logo"}
    assert data["meta"]["gagal"] == {}


def test_sync_does_not_store_private_fields(kb_path):
    sync_knowledge_base(client=make_client(), path=kb_path)
    text = kb_path.read_text(encoding="utf-8")
    for private in ("rahasia@example.test", "bio rahasia", "https://foto.test", "github.test"):
        assert private not in text, private


def test_partial_failure_keeps_previous_data(kb_path):
    kb_path.write_text(json.dumps({
        "kontak": [{"label": "Email", "nilai": "lama@example.test"}],
        "bagian_usang": [1, 2, 3],
    }), encoding="utf-8")

    summary = sync_knowledge_base(client=make_client(fail={"/kontak"}), path=kb_path)

    data = read(kb_path)
    assert summary["kontak"].startswith("gagal")
    assert data["kontak"][0]["nilai"] == "lama@example.test"   # data lama dipertahankan
    assert len(data["jadwal"]) == 2                             # sumber lain tetap ter-update
    assert "bagian_usang" not in data                           # bagian di luar SOURCES dibuang
    assert "kontak" in data["meta"]["gagal"]


def test_total_failure_without_previous_data_writes_nothing(kb_path):
    summary = sync_knowledge_base(client=make_client(fail={"/"}), path=kb_path)
    assert len(summary) == len(SOURCES)
    assert not kb_path.exists()


def test_sync_reloads_knowledge_base(kb_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "kb_file", str(kb_path))
    sync_knowledge_base(client=make_client(), path=kb_path)
    assert kb.KB["laboratorium"][0]["nama"] == "Data Science"
    assert "pakaian" in kb.KB   # data manual tetap ikut dimuat
