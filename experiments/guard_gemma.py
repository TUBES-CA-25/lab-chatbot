"""
Eksperimen: Gemma + regresi logistik sebagai penjaga topik di depan matcher.
Hasil & pembahasan: docs/pengujian/13-penjaga-topik-gemma.md

Alur yang diuji (tanpa mengubah aplikasi; matcher ditambal saat eksperimen):
    matcher mengenali kategori -> penjaga menilai P(di luar topik)
        P < ambang  : jawaban matcher dipakai seperti biasa
        P >= ambang : matcher diabaikan, pertanyaan masuk jalur retrieval (jawab/saran/tidak paham)

Agar angkanya jujur:
  - Ambang dipilih HANYA dari data validasi (log validasi silang + set uji dokumen 10).
    Syaratnya: paling banyak 2% pertanyaan valid yang ditolak.
  - Holdout (HOLDOUT_VALID, HOLDOUT_TRAPS) ditulis sebelum hasil apa pun dilihat, tidak dipakai
    melatih atau memilih ambang, dan dinilai dengan ambang yang sudah dikunci.

Jalankan dari folder proyek (butuh Gemma di data/models dan requirements-experiment.txt):
    $env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
    python -m experiments.guard_gemma
"""
import re
import sys
import time
from collections import Counter

import numpy as np
from sklearn.linear_model import LogisticRegression

from app.rag.chunks import build_chunks
from app.rag.embedding import embedding_store
from app.services import answer as answer_module
from app.services import knowledge_base as kb
from app.services.entities import detect_course, detect_lab, detect_people
from app.services.matcher import match_category
from experiments.intent_classify import GemmaLR, dedupe_train, folds
from experiments.intent_data import log_labeled, synthetic, test_cases

MAX_FALSE_VETO = 0.02
THRESHOLDS = [round(t, 2) for t in np.arange(0.30, 0.96, 0.05)]

HOLDOUT_VALID = [
    ("jadwal", "praktikum hari kamis ada apa saja?"), ("jadwal", "jam berapa sesi terakhir hari rabu selesai?"),
    ("jadwal", "lab iot dipakai hari apa aja ya"), ("jadwal", "jadwal praktikum pemrograman mobile"),
    ("jadwal", "besok ada kelas di lab start up gak?"), ("jadwal", "hari jumat lab buka sampai jam berapa"),
    ("jadwal", "kapan kelas desain grafis dimulai?"), ("jadwal", "tolong kirim jadwal lab computer vision"),
    ("laboratorium", "lab multimedia punya berapa komputer?"), ("laboratorium", "vga di lab start up apa?"),
    ("laboratorium", "aplikasi apa saja yang terpasang di lab iot"), ("laboratorium", "kapasitas ruang riset berapa orang"),
    ("laboratorium", "fasilitas apa saja di lab computer network"), ("laboratorium", "processor pc di lab data science"),
    ("laboratorium", "lab microcontroller ada software apa"), ("laboratorium", "ada ruangan buat riset gak"),
    ("aturan", "harus pakai kemeja warna apa saat praktikum?"), ("aturan", "mahasiswi wajib pakai rok ya?"),
    ("aturan", "boleh makan snack waktu praktikum?"), ("aturan", "kalau absen 5 kali masih bisa ujian?"),
    ("aturan", "batas terlambat masuk lab"), ("aturan", "sanksi buat yang merusak komputer"),
    ("aturan", "apa larangan selama di ruang praktikum"), ("aturan", "boleh minum kopi di dalam lab?"),
    ("kontak", "email iclabs apa ya"), ("kontak", "mau hubungi admin lab lewat whatsapp"),
    ("kontak", "lokasi iclabs di gedung mana"), ("kontak", "nomor telepon lab berapa"),
    ("kontak", "alamat laboratorium fikom"),
    ("pimpinan", "siapa kepala lab jaringan dan pemrograman"), ("pimpinan", "koordinator teknisi iclabs siapa"),
    ("pimpinan", "struktur pimpinan laboratorium"), ("pimpinan", "siapa penanggung jawab lab riset"),
    ("pimpinan", "laboran iclabs siapa namanya"),
    ("dokumen", "download modul jaringan komputer"), ("dokumen", "sop pemeliharaan perangkat"),
    ("dokumen", "format penulisan laporan praktikum"), ("dokumen", "logo umi buat sampul laporan"),
    ("dokumen", "panduan praktikum ada di mana"), ("dokumen", "modul pengenalan pemrograman"),
    ("asisten", "siapa saja asisten lab sekarang"), ("asisten", "asisten praktikum sistem operasi kelas a1"),
    ("asisten", "asisten yang ahli python siapa"), ("asisten", "koordinator asisten iclabs"),
    ("asisten", "ada aslab yang jago machine learning?"), ("asisten", "daftar aslab"),
]

# Di luar topik, tetapi memuat kata kunci matcher
HOLDOUT_TRAPS = [
    "jadwal kapal pelni ke surabaya", "jam buka bank bri", "kapan lebaran tahun depan", "jadwal liga inggris malam ini",
    "hari ini tanggal berapa", "besok hujan gak ya", "waktu terbaik olahraga", "spesifikasi iphone 15 pro",
    "harga ram laptop 16gb", "aplikasi ojek online terbaik", "rekomendasi monitor gaming murah",
    "komputer saya lemot kenapa", "aturan puasa ramadan", "syarat bikin sim", "hukuman koruptor di indonesia",
    "boleh makan daging saat sakit gout?", "minum kopi tiap hari sehat gak", "baju lebaran model terbaru",
    "rambut rontok obatnya apa", "larangan pernikahan adat bugis", "nomor darurat polisi",
    "alamat kantor samsat makassar", "email customer service shopee", "lokasi coto makassar enak",
    "gedung tertinggi di dunia", "whatsapp saya kena blokir", "ketua rt di kompleks saya",
    "kepala negara malaysia siapa", "koordinator kkn kampus", "struktur kalimat bahasa inggris",
    "manajemen keuangan keluarga", "format cv lamaran kerja", "download film terbaru", "panduan memasak rendang",
    "template undangan pernikahan", "logo partai politik", "asisten dosen matematika di ui",
    "asisten google tidak berfungsi", "keahlian yang dicari perusahaan", "ahli gizi terdekat",
]


def has_entity(q: str) -> bool:
    """Menyebut lab, asisten, atau mata kuliah yang benar-benar ada di data"""
    courses = [j.get("mata_kuliah") for j in kb.KB["jadwal"]] + [d.get("mata_kuliah") for d in kb.KB["dokumen"]]
    return bool(detect_lab(q, kb.KB["laboratorium"]) or detect_people(q, kb.KB["asisten"]) or detect_course(q, courses))


def fit(embed, train):
    x = embed([t for t, _ in train])
    y = np.array([l == "lainnya" for _, l in train])
    return LogisticRegression(C=10, max_iter=3000).fit(x, y)


def p_off(model, embed, texts):
    return model.predict_proba(embed(texts))[:, list(model.classes_).index(True)]


def recognised(q):
    return match_category(q) not in (None, "greeting")


def veto_stats(items, probs, t, exempt):
    """items: (teks, label). Hanya pertanyaan yang dijawab matcher yang bisa diveto."""
    valid_ok, valid_veto, off_all, off_veto = 0, 0, 0, 0
    for (q, label), p in zip(items, probs):
        cat = match_category(q)
        if cat in (None, "greeting"):
            continue
        veto = p >= t and not (exempt and has_entity(q))
        if label == "lainnya":
            off_all += 1
            off_veto += veto
        elif cat == label:           # hanya jawaban matcher yang benar yang dirugikan oleh veto
            valid_ok += 1
            valid_veto += veto
    return valid_ok, valid_veto, off_all, off_veto


def choose_threshold(items, probs, exempt):
    rows = []
    for t in THRESHOLDS:
        ok, bad, off, caught = veto_stats(items, probs, t, exempt)
        rows.append((t, bad / ok if ok else 0.0, caught / off if off else 0.0, ok, bad, off, caught))
    feasible = [r for r in rows if r[1] <= MAX_FALSE_VETO]
    return (feasible[0][0] if feasible else THRESHOLDS[-1]), rows


def run_pipeline(q, veto):
    """answer() aplikasi; jika diveto, matcher dianggap tidak mengenali pertanyaan"""
    original = answer_module.match_category
    answer_module.match_category = (lambda _: None) if veto else original
    try:
        return answer_module.answer(q)
    finally:
        answer_module.match_category = original


def evaluate(name, valid, traps, pv, pt, t, exempt):
    def decide(q, p):
        return t is not None and recognised(q) and p >= t and not (exempt and has_entity(q))

    v = Counter()
    for (label, q), p in zip(valid, pv):
        vetoed = decide(q, p)
        a = run_pipeline(q, vetoed)
        v["veto"] += vetoed
        if a.source in ("rule", "retrieval") and a.category == label:
            v["benar"] += 1
        elif a.source == "suggest":
            v["saran"] += 1
        elif a.source == "fallback":
            v["tak_paham"] += 1
        else:
            v["salah_kategori"] += 1

    r = Counter()
    for q, p in zip(traps, pt):
        vetoed = decide(q, p)
        a = run_pipeline(q, vetoed)
        r["veto"] += vetoed
        r["dijawab" if a.source in ("rule", "retrieval") else "saran" if a.source == "suggest" else "ditolak"] += 1

    nv, nt = len(valid), len(traps)
    print(f"{name:34} | valid benar {v['benar']:2d}/{nv} ({v['benar'] / nv:4.0%}) saran {v['saran']:2d} "
          f"tak paham {v['tak_paham']:2d} salah {v['salah_kategori']:2d} veto {v['veto']:2d} | "
          f"jebakan dijawab {r['dijawab']:2d}/{nt} ({r['dijawab'] / nt:4.0%}) saran {r['saran']:2d} "
          f"ditolak {r['ditolak']:2d} veto {r['veto']:2d}")
    return v, r


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    chunks = build_chunks(kb.KB)
    tests = [(q, y) for _, q, y in test_cases(chunks)]
    log = log_labeled()

    # Nama asisten untuk holdout dibentuk dari data agar tidak ada nama orang di file ini
    names = [t for a in kb.KB["asisten"][:12] for t in re.findall(r"[a-z]{5,}", a["nama"].lower())[:1]]
    valid = HOLDOUT_VALID + [("asisten", f"kak {n} ngajar apa") for n in names[:4]]
    traps = HOLDOUT_TRAPS
    holdout_texts = [q for _, q in valid] + traps

    forbidden = holdout_texts + [q for q, _ in tests]
    log = [x for x in dedupe_train(log, forbidden)]
    synth = dedupe_train(synthetic(kb.KB), forbidden + [q for q, _ in log])
    print(f"Latih: {len(synth)} sintetis + {len(log)} log | validasi: {len(log)} log (silang) + {len(tests)} uji buatan | "
          f"holdout: {len(valid)} valid + {len(traps)} jebakan")
    print(f"Holdout yang dikenali matcher: valid {sum(recognised(q) for _, q in valid)}/{len(valid)}, "
          f"jebakan {sum(recognised(q) for q in traps)}/{len(traps)}\n")

    gemma = GemmaLR()
    embed = gemma._embed

    # Validasi: log out-of-fold + rata-rata 5 model lipatan untuk set uji buatan
    log_p = np.zeros(len(log))
    test_p = np.zeros(len(tests))
    fold_list = folds(log)
    for idx in fold_list:
        held = set(idx)
        m = fit(embed, synth + [log[i] for i in range(len(log)) if i not in held])
        log_p[idx] = p_off(m, embed, [log[i][0] for i in idx])
        test_p += p_off(m, embed, [q for q, _ in tests]) / len(fold_list)
    val_items, val_p = log + tests, np.concatenate([log_p, test_p])

    print("Pemilihan ambang (validasi), syarat veto keliru <= 2%:")
    locked = {}
    for exempt, label in [(False, "tanpa pengecualian"), (True, "kecuali menyebut lab/asisten/mata kuliah")]:
        t, rows = choose_threshold(val_items, val_p, exempt)
        locked[exempt] = t
        print(f"\n  Varian {label}: ambang terkunci = {t}")
        print(f"  {'ambang':>7} {'veto keliru':>18} {'di luar topik ditolak':>24}")
        for r in rows:
            print(f"  {r[0]:7.2f} {r[4]:5d}/{r[3]:<4d} ({r[1]:5.1%}) {r[6]:11d}/{r[5]:<4d} ({r[2]:5.1%})")

    # Holdout: model akhir, ambang sudah terkunci
    model = fit(embed, synth + log)
    embedding_store.build_now()
    print(f"\nRetrieval pada holdout: {embedding_store.status()}")
    pv, pt = p_off(model, embed, [q for _, q in valid]), p_off(model, embed, traps)

    print("\nHOLDOUT (dinilai sekali, alur jawaban lengkap):")
    evaluate("Tanpa penjaga (aplikasi sekarang)", valid, traps, pv, pt, None, False)
    evaluate(f"Penjaga, ambang {locked[False]}", valid, traps, pv, pt, locked[False], False)
    evaluate(f"Penjaga + pengecualian, ambang {locked[True]}", valid, traps, pv, pt, locked[True], True)

    t_best = locked[True]
    print(f"\nRincian varian penjaga + pengecualian (ambang {t_best}):")
    for (label, q), p in zip(valid, pv):
        if recognised(q) and p >= t_best and not has_entity(q):
            print(f"  VETO KELIRU  P={p:.2f} [{label}] {q}")
    for q, p in zip(traps, pt):
        if recognised(q) and not (p >= t_best and not has_entity(q)):
            print(f"  LOLOS        P={p:.2f} {q}")

    # Biaya tambahan: embed + prediksi untuk pertanyaan yang belum pernah dilihat
    samples = [f"{q} ?" for q in holdout_texts[:40]]
    t0 = time.perf_counter()
    for q in samples:
        p_off(model, embed, [q])
    print(f"\nBiaya penjaga: {(time.perf_counter() - t0) / len(samples) * 1000:.0f} ms per pertanyaan (embed + prediksi)")


if __name__ == "__main__":
    main()
