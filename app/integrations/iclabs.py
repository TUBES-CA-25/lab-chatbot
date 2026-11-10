"""
Client API pusat ICLabs (Back-end-integration, Laravel) - endpoint publik, read-only,
tanpa autentikasi:  {base}/api/v1/sumber-daya/...

Route-nya didefinisikan di repo Back-end-integration: routes/api.php,
grup `Route::prefix('sumber-daya')`. Normalisasi di modul ini mengikuti
respons production, bukan dokumentasi lama aplikasi Sumber Daya (PHP).
"""
from __future__ import annotations

import httpx

from app.core.config import settings

USER_AGENT = "lab-chatbot/2.1 (+https://iclabs.fikom.umi.ac.id)"


class IclabsApiError(Exception):
    pass


class IclabsClient:
    def __init__(self, base_url: str | None = None, transport: httpx.BaseTransport | None = None):
        base = (base_url or settings.iclabs_base_url).rstrip("/")
        self.base = f"{base}/api/v1/sumber-daya"
        self._http = httpx.Client(
            timeout=settings.iclabs_timeout_seconds,
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            transport=transport,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _get(self, path: str, params: dict | None = None):
        url = f"{self.base}/{path}"
        try:
            res = self._http.get(url, params=params)
            res.raise_for_status()
            body = res.json()
        except httpx.HTTPStatusError as e:
            raise IclabsApiError(f"HTTP {e.response.status_code} dari {url}") from e
        except httpx.HTTPError as e:
            raise IclabsApiError(f"{type(e).__name__} saat menghubungi {url}") from e
        except ValueError as e:
            raise IclabsApiError(f"respons bukan JSON dari {url}") from e
        if not isinstance(body, dict) or "data" not in body:
            raise IclabsApiError(f"format respons tidak dikenal dari {url}")
        return body["data"]

    # --- Endpoint -----------------------------------------------------------------

    def jadwal_praktikum(self) -> list[dict]:
        return [_norm_jadwal(x) for x in self._get("jadwal-praktikum") or []]

    def laboratorium(self) -> list[dict]:
        """Lab praktikum + ruang riset, lengkap dengan spesifikasi (sudah ada di daftar)"""
        return [_norm_lab(x) for x in self._get("laboratorium") or []]

    def pimpinan(self) -> list[dict]:
        return [_norm_pimpinan(x) for x in self._get("pimpinan") or []]

    def asisten(self) -> list[dict]:
        return [_norm_asisten(x) for x in self._get("asisten") or [] if _is_active(x)]

    def koordinator_asisten(self) -> list[dict]:
        # Hanya nama & jabatan; email/foto/bio tidak disimpan
        return [{"nama": x.get("nama"), "jabatan": x.get("jabatan")} for x in self._get("koordinator-asisten") or []]

    def aturan(self, jenis: str) -> list[dict]:
        """jenis: PERATURAN atau SANKSI"""
        rows = _active_sorted(self._get("aturan-laboratorium", {"jenis": jenis}))
        return [
            {
                "judul": x.get("judul"),
                "butir": [ln.strip() for ln in (x.get("deskripsi") or "").splitlines() if ln.strip()],
            }
            for x in rows
        ]

    def kontak(self) -> list[dict]:
        return [
            {
                "jenis": x.get("kode_jenis"),
                "label": x.get("nama_jenis"),
                "nilai": " ".join((x.get("nilai") or "").split()),  # rapikan baris baru
                "tautan": x.get("tautan"),
            }
            for x in _active_sorted(self._get("kontak"))
        ]

    def dokumen(self) -> list[dict]:
        rows = _active_sorted(self._get("dokumen-portal"), key=lambda x: (x.get("jenis") or "", x.get("urutan") or 0))
        return [
            {
                "jenis": x.get("jenis"),  # MODUL, SOP, FORMAT_PEDOMAN, FORMAT_UNDUHAN
                "judul": x.get("judul"),
                "mata_kuliah": x.get("nama_mata_kuliah"),
                "prodi": x.get("program_studi"),
                "url": x.get("url_eksternal") or x.get("url_berkas"),
            }
            for x in rows
        ]


# --- Normalisasi ---------------------------------------------------------------------

def _active_sorted(data, key=None) -> list[dict]:
    rows = [x for x in (data or []) if isinstance(x, dict) and x.get("aktif", 1)]
    return sorted(rows, key=key or (lambda x: x.get("urutan") or 0))


def _hhmm(value) -> str | None:
    return value[:5] if isinstance(value, str) and len(value) >= 5 else value


def _split_list(value) -> list[str]:
    """API mengirim software/fasilitas sebagai teks dipisah koma"""
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _nested_name(value) -> str | None:
    return value.get("nama") if isinstance(value, dict) else value


PERAN_ASISTEN = {
    "ASISTEN_UTAMA": "Asisten Utama",
    "ASISTEN_PENGAJAR_PENDUKUNG": "Asisten Pendukung",
    "PENDAMPING_TEKNIS": "Pendamping Teknis",
}
# Field lama, dipakai jika `penugasan_asisten` kosong
_ASISTEN_FALLBACK = (
    ("namaAsisten1", "idAsisten1", "Asisten Utama"),
    ("namaAsisten2", "idAsisten2", "Asisten Pendukung"),
    ("namaPendamping", "idPendamping", "Pendamping Teknis"),
)


def _norm_penugasan(x: dict) -> list[dict]:
    rows = [
        {
            "id": a.get("id_asisten"),
            "nama": a.get("nama"),
            "peran": PERAN_ASISTEN.get(a.get("kode_peran_penugasan"), a.get("kode_peran_penugasan")),
        }
        for a in x.get("penugasan_asisten") or [] if a.get("nama")
    ]
    if not rows:
        rows = [{"id": x.get(id_key), "nama": x.get(name_key), "peran": peran}
                for name_key, id_key, peran in _ASISTEN_FALLBACK if x.get(name_key)]
    return rows


def _is_active(x: dict) -> bool:
    status = x.get("status")
    kode = status.get("kode") if isinstance(status, dict) else status
    return kode in (None, "AKTIF")


def _norm_asisten(x: dict) -> dict:
    # Disimpan: data yang juga tampil di halaman publik asisten.
    # TIDAK disimpan: email, bio, foto, tautan profil.
    prodi = x.get("program_studi")
    return {
        "id": x.get("id"),
        "nama": x.get("nama"),
        "prodi": prodi.get("kode") if isinstance(prodi, dict) else prodi,
        "angkatan": x.get("angkatan"),
        "mulai_asisten": x.get("tahun_masuk_asisten"),
        "jenjang": _nested_name(x.get("jenjang_asisten")),
        "keahlian": [str(k) for k in x.get("keahlian") or []],
        "koordinator_lab": [_nested_name(lab) for lab in x.get("laboratorium_koordinator") or [] if lab],
    }


def _norm_jadwal(x: dict) -> dict:
    return {
        "hari": (x.get("hari") or "").strip().capitalize(),
        "mulai": _hhmm(x.get("waktuMulai")),
        "selesai": _hhmm(x.get("waktuSelesai")),
        "lab": x.get("namaLab"),
        "mata_kuliah": x.get("namaMatakuliah"),
        "kode": x.get("kodeMatakuliah"),
        "kelas": x.get("kelas"),
        "prodi": x.get("prodi"),
        "dosen": x.get("dosen"),
        "asisten": _norm_penugasan(x),  # [{id, nama, peran}]
        "tipe": x.get("tipe_item") or "praktikum",
        "status": x.get("status"),
    }


HARDWARE_FIELDS = {"processor": "Processor", "ram": "RAM", "storage": "Storage", "gpu": "GPU", "monitor": "Monitor"}


def _norm_lab(x: dict) -> dict:
    kode = (x.get("kode") or "").lower()
    ruang = x.get("ruang") if isinstance(x.get("ruang"), dict) else {}
    return {
        # "LAB-DATA-SCIENCE" -> "data-science", "LAB-RISET-1" -> "riset-1"
        "slug": kode.removeprefix("lab-") or str(x.get("id_laboratorium")),
        "nama": x.get("nama"),
        "jenis": _nested_name(x.get("jenis")),                  # Praktikum / Riset
        "status": _nested_name(x.get("status_operasional")),    # Operasional / ...
        "kapasitas": ruang.get("kapasitas"),
        "jumlah_pc": x.get("jumlah_pc") or None,
        "hardware": {label: x[f] for f, label in HARDWARE_FIELDS.items() if x.get(f)},
        "software": _split_list(x.get("software")),
        "fasilitas": _split_list(x.get("fasilitas_pendukung")),
        "deskripsi": x.get("deskripsi"),
    }


def _norm_pimpinan(x: dict) -> dict:
    # Hanya nama & jabatan; email/NIDN sengaja tidak disimpan
    kode = x.get("kode_jabatan") or ""
    jabatan = x.get("jabatan")
    if kode.startswith("KEPALA_LAB") and jabatan:
        jabatan = f"Kepala Lab {jabatan}"
    return {"nama": x.get("nama"), "jabatan": jabatan, "urutan": x.get("urutan_tampil")}
