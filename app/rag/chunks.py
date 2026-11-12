"""
Memecah knowledge base menjadi potongan (chunk) teks yang bisa dicari retriever.

Satu chunk = satu kesatuan informasi yang masuk akal dikirim ke LLM:
  jadwal       satu hari x satu lab        jadwal:senin:multimedia
  laboratorium satu lab                    lab:data-science
  asisten      satu orang (+ jadwal tugas) asisten:18
  peraturan    satu bagian                 peraturan:durasi-toleransi-waktu
  sanksi       semua sanksi                sanksi
  pakaian      satu gender                 pakaian:pria / pakaian:wanita
  kontak, pimpinan                         kontak, pimpinan
  dokumen      satu jenis                  dokumen:modul, dokumen:sop, ...
"""
import re
from collections import defaultdict
from dataclasses import dataclass

from app.services.entities import HARI


@dataclass(frozen=True)
class Chunk:
    id: str
    section: str
    title: str
    text: str


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def _pretty(name: str | None) -> str:
    name = (name or "").strip()
    return name.title() if name.isupper() else name


def _names(people: list[dict]) -> str:
    return ", ".join(f"{_pretty(a.get('nama'))} ({a.get('peran')})" for a in people or [] if a.get("nama"))


def _jadwal_chunks(jadwal: list[dict]) -> list[Chunk]:
    groups = defaultdict(list)
    for j in jadwal:
        groups[(j.get("hari"), j.get("lab"))].append(j)
    order = {h: i for i, h in enumerate(HARI)}
    out = []
    for (hari, lab), rows in sorted(groups.items(), key=lambda g: (order.get(g[0][0], 99), g[0][1] or "")):
        lines = []
        for j in sorted(rows, key=lambda r: r.get("mulai") or ""):
            line = f"{j.get('mulai')}-{j.get('selesai')} {j.get('mata_kuliah')} kelas {j.get('kelas')}"
            if j.get("prodi"):
                line += f" prodi {j['prodi']}"
            if j.get("dosen"):
                line += f", dosen {j['dosen']}"
            if j.get("asisten"):
                line += f", asisten {_names(j['asisten'])}"
            lines.append(line)
        title = f"Jadwal praktikum hari {hari} di lab {lab}"
        out.append(Chunk(f"jadwal:{slug(hari)}:{slug(lab)}", "jadwal", title, title + ":\n" + "\n".join(lines)))
    return out


def _lab_chunks(labs: list[dict]) -> list[Chunk]:
    out = []
    for lab in labs:
        jenis = lab.get("jenis") or "Praktikum"
        title = f"{'Ruang riset' if jenis == 'Riset' else 'Laboratorium'} {lab.get('nama')}"
        parts = [f"{title} (jenis {jenis})."]
        if lab.get("kapasitas"):
            parts.append(f"Kapasitas {lab['kapasitas']} orang.")
        if lab.get("jumlah_pc"):
            parts.append(f"Jumlah PC {lab['jumlah_pc']} unit.")
        if lab.get("hardware"):
            parts.append("Spesifikasi hardware: " + "; ".join(f"{k}: {v}" for k, v in lab["hardware"].items()) + ".")
        if lab.get("software"):
            parts.append("Software terpasang: " + ", ".join(lab["software"]) + ".")
        if lab.get("fasilitas"):
            parts.append("Fasilitas pendukung: " + ", ".join(lab["fasilitas"]) + ".")
        if lab.get("deskripsi"):
            parts.append(lab["deskripsi"].strip())
        out.append(Chunk(f"lab:{lab.get('slug') or slug(lab.get('nama'))}", "laboratorium", title, " ".join(parts)))
    return out


def _asisten_chunks(asisten: list[dict], jadwal: list[dict]) -> list[Chunk]:
    out = []
    for p in asisten:
        nama = _pretty(p.get("nama"))
        parts = [f"Asisten lab {nama}."]
        info = [p.get("jenjang"), f"prodi {p['prodi']}" if p.get("prodi") else None,
                f"angkatan {p['angkatan']}" if p.get("angkatan") else None,
                f"asisten sejak {p['mulai_asisten']}" if p.get("mulai_asisten") else None]
        parts.append(", ".join(i for i in info if i) + ".")
        if p.get("keahlian"):
            parts.append("Keahlian: " + ", ".join(p["keahlian"]) + ".")
        if p.get("koordinator_lab"):
            parts.append("Koordinator lab: " + ", ".join(p["koordinator_lab"]) + ".")
        tugas = [
            f"{j.get('hari')} {j.get('mulai')}-{j.get('selesai')} {j.get('mata_kuliah')} kelas {j.get('kelas')} "
            f"di lab {j.get('lab')} sebagai {a.get('peran')}"
            for j in jadwal for a in j.get("asisten") or []
            if a.get("id") == p.get("id") or (a.get("nama") or "").lower() == (p.get("nama") or "").lower()
        ]
        if tugas:
            parts.append("Jadwal tugas: " + "; ".join(tugas) + ".")
        out.append(Chunk(f"asisten:{p.get('id')}", "asisten", f"Asisten {nama}", " ".join(parts)))
    return out


def build_chunks(kb: dict) -> list[Chunk]:
    """Bangun semua chunk dari isi knowledge base (KB hasil sync + data manual)"""
    def section(name):
        value = kb.get(name)
        return value if isinstance(value, list) else []

    chunks: list[Chunk] = []
    chunks += _jadwal_chunks(section("jadwal"))
    chunks += _lab_chunks(section("laboratorium"))
    chunks += _asisten_chunks(section("asisten"), section("jadwal"))

    for p in section("peraturan"):
        title = f"Peraturan: {p.get('judul')}"
        chunks.append(Chunk(f"peraturan:{slug(p.get('judul'))}", "peraturan", title,
                            title + ".\n" + "\n".join(p.get("butir") or [])))
    if section("sanksi"):
        body = "\n".join(f"{s.get('judul')}: {' '.join(s.get('butir') or [])}" for s in section("sanksi"))
        chunks.append(Chunk("sanksi", "sanksi", "Sanksi pelanggaran", "Sanksi pelanggaran di lab:\n" + body))

    pakaian = kb.get("pakaian") if isinstance(kb.get("pakaian"), dict) else {}
    for gender, label in (("pria", "pria (laki-laki)"), ("wanita", "wanita (perempuan)")):
        if pakaian.get(gender):
            title = f"Aturan pakaian praktikan {label}"
            chunks.append(Chunk(f"pakaian:{gender}", "pakaian", title, title + ":\n" + "\n".join(pakaian[gender])))

    if section("kontak"):
        body = "\n".join(f"{k.get('label')}: {k.get('nilai')}" for k in section("kontak"))
        chunks.append(Chunk("kontak", "kontak", "Kontak dan lokasi ICLabs", "Kontak dan lokasi ICLabs:\n" + body))

    staf = [f"{p.get('jabatan')}: {p.get('nama')}" for p in section("pimpinan")]
    staf += [f"{k.get('jabatan')}: {k.get('nama')}" for k in section("koordinator_asisten")]
    if staf:
        chunks.append(Chunk("pimpinan", "pimpinan", "Pimpinan dan staf ICLabs",
                            "Pimpinan dan staf ICLabs:\n" + "\n".join(staf)))

    label = {"MODUL": "Modul praktikum", "SOP": "SOP laboratorium",
             "FORMAT_PEDOMAN": "Pedoman format penulisan laporan", "FORMAT_UNDUHAN": "File unduhan"}
    by_jenis = defaultdict(list)
    for d in section("dokumen"):
        by_jenis[d.get("jenis")].append(d)
    for jenis, docs in by_jenis.items():
        title = label.get(jenis, f"Dokumen {jenis}")
        lines = [f"{d.get('judul')}" + (f" ({d['prodi']})" if d.get("prodi") else "") +
                 (f" {d['url']}" if d.get("url") else "") for d in docs]
        chunks.append(Chunk(f"dokumen:{slug(jenis)}", "dokumen", title, title + ":\n" + "\n".join(lines)))
    return chunks
