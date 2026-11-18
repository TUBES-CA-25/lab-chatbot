"""
Uji ketepatan jawaban akhir: apakah TEKS yang diterima pengguna benar dan lengkap menurut data.
Dokumentasi & hasil: docs/pengujian/11-ketepatan-jawaban.md

Server uvicorn sungguhan + data asli. Kunci jawaban dihitung langsung dari
data/knowledge_base.json saat dijalankan, jadi tidak ada nama orang di file ini.

Jalankan dari folder proyek:
    python scripts/answer_accuracy.py                                    # mode hybrid
    $env:RETRIEVAL_EMBEDDING_ENABLED="false"; python scripts/answer_accuracy.py   # BM25 saja
    python scripts/answer_accuracy.py --out hasil.json                   # simpan semua kesalahan

Putusan per pertanyaan:
    benar        jawaban langsung memuat semua fakta wajib, tanpa fakta terlarang
    lewat saran  bot memberi tombol saran, dan salah satu tombol menghasilkan jawaban benar
    salah        bot menjawab, tetapi isinya keliru / kurang lengkap
    tak terjawab bot mengaku tidak paham, atau semua tombol sarannya keliru
"""
import argparse, json, os, re, sys, tempfile, threading, time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("RETRIEVAL_EMBEDDING_ENABLED", "true")
os.environ.update(ICLABS_SYNC_ENABLED="false", QUESTION_LOG_ENABLED="false", RATE_LIMIT="false",
                  LOG_DIR=tempfile.mkdtemp())
sys.path.insert(0, os.getcwd())
sys.stdout.reconfigure(encoding="utf-8")

import httpx, uvicorn
from app.services import knowledge_base as kb
from app.services.entities import HARI, now_wita

PORT = 8132
KB = kb.KB
JADWAL, LABS, ASISTEN, DOKUMEN, PIMPINAN = (KB["jadwal"], KB["laboratorium"], KB["asisten"],
                                            KB["dokumen"], KB["pimpinan"])
NAMES = {a["id"]: a["nama"] for a in ASISTEN}


@dataclass
class Case:
    group: str
    q: str
    need: list[str] = field(default_factory=list)    # semua harus ada di jawaban
    forbid: list[str] = field(default_factory=list)  # tidak boleh ada di jawaban
    rows: list[dict] | None = None                   # sesi jadwal yang harus tampil, tepat sebanyak ini


def low(text) -> str:
    return re.sub(r"\s+", " ", str(text).replace("\u00a0", " ")).lower()


def code_of(kelas: str | None) -> str | None:
    m = re.search(r"\(\s*([A-Za-z]\d{1,2})\s*\)", kelas or "")
    return m.group(1).upper() if m else None


def check(case: Case, response: str) -> str | None:
    """None jika benar, selain itu alasan kesalahannya"""
    text = low(response)
    missing = [n for n in case.need if low(n) not in text]
    if missing:
        return f"kurang: {missing[:4]}"
    extra = [f for f in case.forbid if low(f) in text]
    if extra:
        return f"terlarang: {extra[:4]}"
    if case.rows is not None:
        lines = [low(l) for l in response.splitlines() if re.match(r"\s*•\s", l)]
        sessions = [l for l in lines if re.search(r"\d\d:\d\d–\d\d:\d\d", l)]
        if len(sessions) != len(case.rows):
            return f"jumlah sesi {len(sessions)}, seharusnya {len(case.rows)}"
        for j in case.rows:
            parts = [f"{j['mulai']}–{j['selesai']}", j.get("mata_kuliah"), j.get("kelas")]
            if not any(all(low(p) in l for p in parts if p) for l in sessions):
                return f"sesi hilang: {parts}"
    return None


# --- Penyusun kasus uji -----------------------------------------------------------------------

def jadwal_case(group, q, rows):
    if rows:
        return Case(group, q, rows=rows)
    return Case(group, q, need=["tidak ada jadwal"])


def build_cases() -> list[Case]:
    cases: list[Case] = []
    days = HARI
    lab_names = [l["nama"] for l in LABS]
    courses = sorted({j["mata_kuliah"] for j in JADWAL if j.get("mata_kuliah")})

    # 1. Jadwal: semua hari, lab, hari x lab, mata kuliah, kode kelas
    for h in days:
        cases.append(jadwal_case("jadwal per hari", f"jadwal hari {h.lower()}",
                                 [j for j in JADWAL if j["hari"] == h]))
    for lab in lab_names:
        cases.append(jadwal_case("jadwal per lab", f"jadwal lab {lab}", [j for j in JADWAL if j["lab"] == lab]))
        for h in days:
            cases.append(jadwal_case("jadwal hari x lab", f"jadwal hari {h.lower()} lab {lab}",
                                     [j for j in JADWAL if j["lab"] == lab and j["hari"] == h]))
    for mk in courses:
        cases.append(jadwal_case("jadwal per mata kuliah", f"jadwal {mk}",
                                 [j for j in JADWAL if j["mata_kuliah"] == mk]))
    for code in sorted({code_of(j.get("kelas")) for j in JADWAL} - {None}):
        cases.append(jadwal_case("jadwal per kelas", f"jadwal kelas {code}",
                                 [j for j in JADWAL if code_of(j.get("kelas")) == code]))

    # 2. Hari relatif
    now = now_wita().weekday()
    for word, delta in [("hari ini", 0), ("besok", 1), ("lusa", 2)]:
        h = HARI[(now + delta) % 7]
        cases.append(jadwal_case("jadwal hari relatif", f"jadwal praktikum {word}",
                                 [j for j in JADWAL if j["hari"] == h]))

    # 3. Asisten per sesi: mata kuliah + kelas -> nama semua asisten yang bertugas
    seen = set()
    for j in JADWAL:
        code = code_of(j.get("kelas"))
        key = (j["mata_kuliah"], code)
        if not code or key in seen:
            continue
        seen.add(key)
        rows = [x for x in JADWAL if x["mata_kuliah"] == j["mata_kuliah"] and code_of(x.get("kelas")) == code]
        need = [NAMES.get(a.get("id"), a["nama"]).strip() for x in rows for a in x.get("asisten") or []]
        cases.append(Case("asisten per sesi", f"siapa asisten {j['mata_kuliah']} kelas {code}",
                          need=need, rows=rows))

    # 4. Laboratorium
    for lab in LABS:
        n = lab["nama"]
        if lab.get("hardware"):
            cases.append(Case("lab: spesifikasi", f"spesifikasi lab {n}", need=list(lab["hardware"].values()),
                              forbid=["software:"]))
        if lab.get("software"):
            cases.append(Case("lab: software", f"software lab {n}", need=lab["software"], forbid=["spesifikasi pc:"]))
        need = [f"kapasitas {lab['kapasitas']} orang"] + ([f"{lab['jumlah_pc']} pc"] if lab.get("jumlah_pc") else [])
        cases.append(Case("lab: kapasitas", f"kapasitas lab {n}", need=need))
    cases.append(Case("lab: daftar", "daftar lab", need=lab_names))

    # 5. Asisten: profil, panggilan, keahlian
    for a in ASISTEN:
        sesi = sum(any(x.get("id") == a["id"] for x in j.get("asisten") or []) for j in JADWAL)
        need = list(a.get("keahlian") or []) + [a["jenjang"]] if a.get("jenjang") else list(a.get("keahlian") or [])
        need.append(f"bertugas di {sesi} sesi" if sesi else "tidak ada jadwal tugas")
        cases.append(Case("asisten: profil", f"profil asisten {a['nama']}", need=need))
    parts = defaultdict(set)
    common = {"muhammad", "muh", "moh", "andi", "nur", "sitti", "siti", "putri", "putra", "dwi", "sri", "abdul",
              "ahmad", "ahmed", "nurul", "dan", "bin", "binti"}
    for a in ASISTEN:
        for t in re.findall(r"[a-z]+", a["nama"].lower()):
            if len(t) >= 4 and t not in common:
                parts[t].add(a["id"])
    for a in ASISTEN:
        token = next((t for t in re.findall(r"[a-z]+", a["nama"].lower()) if parts.get(t) == {a["id"]}), None)
        if token:
            cases.append(Case("asisten: panggilan", f"jadwal kak {token}", need=[a["nama"]]))
    for skill in sorted({s for a in ASISTEN for s in a.get("keahlian") or []}):
        cases.append(Case("asisten: keahlian", f"asisten yang ahli {skill}",
                          need=[a["nama"] for a in ASISTEN if skill in (a.get("keahlian") or [])]))

    # 6. Dokumen
    modul = [d for d in DOKUMEN if d["jenis"] == "MODUL"]
    for mk in sorted({d["mata_kuliah"] for d in modul}):
        mine = [d["url"] for d in modul if d["mata_kuliah"] == mk]
        cases.append(Case("dokumen: modul", f"modul {mk}", need=mine,
                          forbid=[d["url"] for d in modul if d["mata_kuliah"] != mk]))
    for d in DOKUMEN:
        if d["jenis"] != "MODUL":
            cases.append(Case("dokumen: judul", d["judul"], need=[d["judul"]] + ([d["url"]] if d.get("url") else [])))

    # 7. Pimpinan
    for p in PIMPINAN:
        cases.append(Case("pimpinan", f"siapa {p['jabatan'].lower()}", need=[p["nama"]]))

    # 8. Pertanyaan alami dengan fakta tertentu
    lab = {l["nama"]: l for l in LABS}
    praktikum = sum(l["jenis"] != "Riset" for l in LABS)
    riset = len(LABS) - praktikum
    senin, sabtu = [j for j in JADWAL if j["hari"] == "Senin"], [j for j in JADWAL if j["hari"] == "Sabtu"]
    pim = {p["jabatan"]: p["nama"] for p in PIMPINAN}
    wa = next(k["nilai"] for k in KB["kontak"] if k["jenis"] == "WHATSAPP").split(" (")[0]
    email = next(k["nilai"] for k in KB["kontak"] if k["jenis"] == "EMAIL")
    natural = [
        ("berapa toleransi keterlambatan?", ["5 menit"]),
        ("telat berapa menit masih boleh masuk?", ["5 menit"]),
        ("kalau telat masuk praktikum gimana?", ["5 menit"]),
        ("hari jumat siang toleransi telatnya berapa?", ["10 menit"]),
        ("praktikum kurikulum 2025 berapa menit?", ["200 menit"]),
        ("durasi praktikum kurikulum 2021", ["150 menit"]),
        ("praktikum berlangsung berapa lama?", ["200 menit", "150 menit"]),
        ("minimal berapa kali hadir biar bisa ikut uas?", ["10 kali"]),
        ("minimal pertemuan supaya bisa ikut uas", ["10 kali"]),
        ("berapa kali harus datang supaya bisa ikut ujian akhir?", ["10 kali"]),
        ("berapa persen kehadiran minimal praktikum?", ["75%"]),
        ("total pertemuan praktikum berapa kali?", ["14 kali"]),
        ("boleh merokok di lab?", ["merokok"]),
        ("boleh bawa minuman ke ruang praktikum?", ["minuman"]),
        ("boleh ngemil di dalam ruangan praktikum?", ["makanan"]),
        ("boleh bawa hp ke meja praktikum?", ["handphone"]),
        ("flashdisk boleh dibawa ke meja praktikum?", ["flashdisk", "seizin"]),
        ("boleh pindahin perangkat lab?", ["memindahkan perangkat"]),
        ("kalau merusak komputer lab sanksinya apa?", ["mengganti kerusakan"]),
        ("kalau PC lab rusak gara-gara saya?", ["mengganti kerusakan"]),
        ("hukuman kalau melanggar aturan", ["tidak diperkenankan mengikuti praktikum"]),
        ("sanksi pelanggaran lainnya apa?", ["teguran"]),
        ("warna kemeja praktikan pria apa?", ["kemeja putih"], ["jilbab"]),
        ("celana jeans boleh untuk pria?", ["bukan dari bahan jeans"], ["jilbab"]),
        ("rambut cowok harus gimana?", ["rambut rapi"], ["jilbab"]),
        ("aturan pakaian perempuan", ["jilbab", "rok panjang"], ["celana kain"]),
        ("aturan pakaian laki-laki", ["celana kain"], ["jilbab"]),
        ("aturan baju cowok", ["celana kain"], ["jilbab"]),
        ("pakaian untuk mahasiswi", ["jilbab"], ["celana kain"]),
        ("jilbab pasmina boleh?", ["bukan pasmina"]),
        ("ukuran jilbab praktikum berapa?", ["130"]),
        ("kaos kaki wanita minimal berapa cm?", ["10 cm"], ["celana kain"]),
        ("boleh pakai make up tebal?", ["make up"]),
        ("email lab apa?", [email]),
        ("nomor wa lab", [wa]),
        ("siapa yang bisa saya hubungi?", [wa]),
        ("alamat lab di mana?", ["urip sumoharjo"]),
        ("lab ada di lantai berapa?", ["lt. 2"]),
        ("di gedung mana iclabs?", ["gedung fikom"]),
        ("ada berapa lab praktikum?", [f"{praktikum} laboratorium"]),
        ("ada berapa ruang riset?", [f"{riset} ruang riset"]),
        ("berapa jumlah asisten?", [f"{len(ASISTEN)} asisten"]),
        ("lab mana yang cocok buat edit video?", ["premiere"]),
        ("lab buat belajar arduino", ["arduino"]),
        ("lab yang bisa buat ngoding android", ["android studio"]),
        ("lab untuk tugas akhir mahasiswa", ["research room"]),
        ("ruangan untuk penelitian dosen", ["research room"]),
        ("prosesor lab iot apa?", [lab["IoT"]["hardware"]["Processor"]]),
        ("ram lab multimedia berapa?", [lab["Multimedia"]["hardware"]["RAM"]]),
        ("gpu lab data science apa?", [lab["Data Science"]["hardware"]["GPU"]]),
        ("berapa pc di lab computer network?", [f"{lab['Computer Network']['jumlah_pc']} pc"]),
        ("lab start up muat berapa orang?", [f"kapasitas {lab['Start Up']['kapasitas']} orang"]),
        ("siapa koordinator asisten?", [KB["koordinator_asisten"][0]["nama"]]),
        ("siapa laboran lab?", [pim["Laboran"]]),
        ("siapa kepala lab komputasi dasar", [pim["Kepala Lab Komputasi Dasar"]]),
        ("jam berapa lab mulai hari senin?", [min(j["mulai"] for j in senin)]),
        ("lab tutup jam berapa hari sabtu?", [max(j["selesai"] for j in sabtu)]),
        ("ada praktikum hari minggu?", ["tidak ada jadwal"]),
        ("template laporan praktikum", ["buku panduan lengkap"]),
        ("file logo umi untuk laporan", ["logo"]),
    ]
    for row in natural:
        cases.append(Case("pertanyaan alami", row[0], need=row[1], forbid=list(row[2]) if len(row) > 2 else []))

    # 9. Data tidak ada: bot harus jujur, bukan menjawab hal lain seolah-olah relevan
    summary = "jadwal praktikum periode aktif"
    urls = [d["url"] for d in modul]
    for q, need, forbid in [
        ("jadwal biologi", [], [summary]),
        ("jadwal praktikum kimia dasar", [], [summary]),
        ("jadwal lab kimia", [], [summary]),
        ("jadwal kak zulkarnaenxyz", [], [summary]),
        ("jadwal kelas Z9", ["tidak ada jadwal"], []),
        ("jadwal hari minggu", ["tidak ada jadwal"], []),
        ("jadwal lab research room 1", ["tidak ada jadwal"], []),
        ("modul fisika", [], urls),
        ("modul basis data ii", [], urls),
        ("modul struktur data", [], urls),
        ("spesifikasi lab kimia", [], ["iclabs memiliki"]),
        ("asisten yang ahli memasak", ["belum ada asisten"], []),
        ("asisten yang jago main gitar", ["belum ada asisten"], []),
        ("siapa asisten biologi", [], ["asisten aktif"]),
    ]:
        cases.append(Case("data tidak ada", q, need=need, forbid=forbid))

    # 10. Ejaan dan singkatan untuk hari / lab / mata kuliah (sebagian dari log pertanyaan)
    by_lab = lambda n: [j for j in JADWAL if j["lab"] == n]
    by_day = lambda h: [j for j in JADWAL if j["hari"] == h]
    by_mk = lambda m: [j for j in JADWAL if j["mata_kuliah"] == m]
    for q, rows in [
        ("jadwal hari seni", by_day("Senin")),
        ("jadwal hari selasaa", by_day("Selasa")),
        ("jadwal hari jum'at", by_day("Jumat")),
        ("jadwal lab multimdia", by_lab("Multimedia")),
        ("jadwal lab mulmed", by_lab("Multimedia")),
        ("jadwal lab comvis", by_lab("Computer Vision")),
        ("jadwal lab cv", by_lab("Computer Vision")),
        ("jadwal lab ds", by_lab("Data Science")),
        ("jadwal lab micro", by_lab("Microcontroller")),
        ("jadwal lab startup", by_lab("Start Up")),
        ("jadwal sistem oprasi", by_mk("Sistem Operasi")),
        ("jadwal pbo", by_mk("Pemrograman Berorientasi Objek")),
        ("jadwal strukdat", by_mk("Struktur Data")),
    ]:
        cases.append(jadwal_case("ejaan & singkatan", q, rows))
    for q, name in [("spesifikasi lab data scince", "Data Science"), ("spek lab mulmed", "Multimedia"),
                    ("lab cv", "Computer Vision"), ("lab ds", "Data Science"), ("lab micro", "Microcontroller")]:
        cases.append(Case("ejaan & singkatan", q, need=list(lab[name]["hardware"].values())))
    return cases


# --- Menjalankan ------------------------------------------------------------------------------

def judge(client, case: Case):
    d = client.post("/api/chat", json={"message": case.q}).json()
    response, source = d["response"], d["source"]
    if source == "fallback":
        return "tak terjawab", "bot tidak paham", d
    if source == "suggest":
        for s in d.get("suggestions") or []:
            follow = client.post("/api/chat", json={"message": s["message"]}).json()
            if check(case, follow["response"]) is None:
                return "lewat saran", s["label"], d
        return "tak terjawab", "tidak ada tombol saran yang benar", d
    why = check(case, response)
    return ("benar", "", d) if why is None else ("salah", why, d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="simpan rincian kesalahan ke file JSON (berisi nama asisten, jangan di-commit)")
    args = ap.parse_args()

    server = uvicorn.Server(uvicorn.Config("app.main:app", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    client = httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=60)
    while client.get("/api/health").json()["retrieval"]["embedding"].get("state") not in ("ready", "failed", "disabled"):
        time.sleep(0.5)
    method = client.get("/api/health").json()["retrieval"]["method"]

    cases = build_cases()
    tally, fails = defaultdict(Counter), []
    for case in cases:
        verdict, why, d = judge(client, case)
        tally[case.group][verdict] += 1
        if verdict not in ("benar", "lewat saran"):
            fails.append({"grup": case.group, "pertanyaan": case.q, "putusan": verdict, "alasan": why,
                          "kategori": d.get("category"), "sumber": d.get("source"),
                          "jawaban": d["response"][:300]})
    server.should_exit = True

    cols = ["benar", "lewat saran", "salah", "tak terjawab"]
    print(f"\nMode retrieval: {method}  |  {len(cases)} pertanyaan\n")
    print(f"{'Kelompok':26} {'n':>4} " + " ".join(f"{c:>12}" for c in cols) + f" {'tepat':>7}")
    total = Counter()
    for group, c in tally.items():
        n = sum(c.values())
        total.update(c)
        print(f"{group:26} {n:4d} " + " ".join(f"{c[k]:12d}" for k in cols) + f" {(c['benar'] + c['lewat saran']) / n:7.0%}")
    n = sum(total.values())
    print(f"{'TOTAL':26} {n:4d} " + " ".join(f"{total[k]:12d}" for k in cols) + f" {(total['benar'] + total['lewat saran']) / n:7.0%}")

    if args.out:
        Path(args.out).write_text(json.dumps(fails, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nRincian {len(fails)} kesalahan: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
