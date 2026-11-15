"""
Eksperimen: membandingkan TF-IDF vs BM25 (stemmer ringan / Sastrawi) vs embedding vs hybrid.

Jalankan dari folder proyek:
    pip install -r requirements-experiment.txt
    python -m experiments.retrieval_compare                    # leksikal + model kecil
    python -m experiments.retrieval_compare --models gemma --cache-dir data/models
    python -m experiments.retrieval_compare --models           # leksikal saja (tanpa unduhan)

Memakai data/knowledge_base.json (hasil sync asli). Pertanyaan yang menyebut nama
asisten dibentuk dari data saat dijalankan, jadi tidak ada nama orang di file ini.

Metrik:
  Hit@1, Hit@3  : apakah chunk yang benar ada di peringkat 1 / 3 teratas
  MRR           : rata-rata 1/peringkat chunk benar pertama (1.0 = selalu nomor 1)
"""
import argparse
import math
import os
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache, partial
from typing import Callable

from app.rag.bm25 import BM25Index
from app.rag.chunks import Chunk, build_chunks
from app.rag.synonyms import expand
from app.rag.text import _URL_OR_EMAIL, analyze
from app.services import knowledge_base as kb

MODELS = {
    "minilm": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "gemma": "google/embeddinggemma-300m",
}


@dataclass
class Case:
    group: str                       # "sinonim" / "baru" (parafrase) atau "persis" (nama/kode/hari)
    question: str
    gold: Callable[[Chunk], bool]    # chunk mana yang dianggap benar


# --- Penyusun kasus uji ---------------------------------------------------------------------

def _id(*ids):
    return lambda c: c.id in ids


def _prefix(*prefixes):
    return lambda c: c.id.startswith(prefixes)


def _contains(section, *needles):
    return lambda c: c.section == section and any(n.lower() in c.text.lower() for n in needles)


def build_cases(chunks: list[Chunk]) -> list[Case]:
    data = kb.KB
    cases = [
        # Parafrase / sinonim: kata di pertanyaan TIDAK sama dengan kata di data
        Case("sinonim", "lab mana yang cocok buat edit video?", _contains("laboratorium", "premiere", "after effects")),
        Case("sinonim", "kalau telat masuk praktikum gimana?", _prefix("peraturan:durasi")),
        Case("sinonim", "boleh ngemil di dalam ruangan praktikum?", _prefix("peraturan:larangan")),
        Case("sinonim", "asisten yang jago jaringan siapa?", _contains("asisten", "network")),
        Case("sinonim", "pakaian untuk mahasiswi", _id("pakaian:wanita")),
        Case("sinonim", "aturan baju cowok", _id("pakaian:pria")),
        Case("sinonim", "berapa kali harus datang supaya bisa ikut ujian akhir?", _prefix("peraturan:kehadiran")),
        Case("sinonim", "siapa yang bisa saya hubungi?", _id("kontak")),
        Case("sinonim", "di mana alamat lab?", _id("kontak")),
        Case("sinonim", "kalau PC lab rusak gara-gara saya?", _id("sanksi")),
        Case("sinonim", "ruangan untuk penelitian dosen", _prefix("lab:riset")),
        Case("sinonim", "template laporan praktikum", _prefix("dokumen:format")),
        # Persis: nama, kode, hari, nama lab
        Case("persis", "jadwal hari senin lab multimedia", _id("jadwal:senin:multimedia")),
        Case("persis", "kelas TI_SO-2", lambda c: "ti_so-2" in c.text.lower()),
        Case("persis", "jadwal sistem operasi", _contains("jadwal", "sistem operasi")),
        Case("persis", "modul algoritma pemrograman", _id("dokumen:modul")),
        Case("persis", "spesifikasi processor lab iot", _id("lab:iot")),
        Case("persis", "software lab microcontroller", _id("lab:microcontroller")),
        Case("persis", "siapa kepala lab komputasi dasar", _id("pimpinan")),
        Case("persis", "sop penanganan barang rusak", _id("dokumen:sop")),
        Case("persis", "research room 2", _id("lab:riset-2")),
        Case("persis", "email iclabs", _id("kontak")),
        # Baru: parafrase yang TIDAK dipakai saat menyusun kamus sinonim (app/rag/synonyms.py),
        # untuk mengecek apakah kamus menggeneralisasi atau hanya "menghafal" set di atas
        Case("baru", "boleh bawa hp ke meja praktikum?", _prefix("peraturan:larangan")),
        Case("baru", "batas datang telat berapa menit?", _prefix("peraturan:durasi")),
        Case("baru", "nomor WA lab berapa?", _id("kontak")),
        Case("baru", "lab yang bisa buat ngoding android", _contains("laboratorium", "android studio")),
        Case("baru", "lab buat belajar arduino", _id("lab:microcontroller")),
        Case("baru", "hukuman kalau melanggar aturan", _id("sanksi")),
        Case("baru", "boleh pakai celana jeans?", _id("pakaian:pria")),
        Case("baru", "boleh pakai hijab warna lain?", _id("pakaian:wanita")),
        Case("baru", "berapa orang muat di research room", _prefix("lab:riset")),
        Case("baru", "file logo umi untuk laporan", _id("dokumen:format-unduhan")),
        Case("baru", "praktikum berlangsung berapa lama?", _prefix("peraturan:durasi")),
        Case("baru", "minimal pertemuan supaya bisa ikut uas", _prefix("peraturan:kehadiran")),
        Case("baru", "di gedung mana iclabs?", _id("kontak")),
        Case("baru", "lab untuk tugas akhir mahasiswa", _prefix("lab:riset")),
        Case("baru", "siapa laboran lab?", _id("pimpinan")),
    ]

    # Membedakan HARI untuk lab yang sama (titik lemah embedding)
    ids = {c.id for c in chunks}
    by_lab = defaultdict(list)
    for cid in sorted(ids):
        if cid.startswith("jadwal:"):
            _, hari, lab = cid.split(":", 2)
            by_lab[lab].append(hari)
    lab, days = max(by_lab.items(), key=lambda kv: len(kv[1]))
    lab_name = next(c.title.split(" di lab ")[1] for c in chunks if c.id == f"jadwal:{days[0]}:{lab}")
    for hari in days[:3]:
        cases.append(Case("persis", f"jadwal hari {hari} di lab {lab_name}", _id(f"jadwal:{hari}:{lab}")))

    # Nama asisten (dipilih dari data)
    asisten = [a for a in data.get("asisten", []) if a.get("nama")]
    token_owner = defaultdict(set)
    for a in asisten:
        for t in analyze(a["nama"]):
            token_owner[t].add(a["id"])
    unique = next(((a, t) for a in asisten for t in analyze(a["nama"])
                   if len(t) >= 5 and len(token_owner[t]) == 1), None)
    if unique:
        a, part = unique
        cases.append(Case("persis", f"jadwal kak {part}",
                          lambda c, a=a: c.id == f"asisten:{a['id']}" or a["nama"].lower() in c.text.lower()))
    skilled = next((a for a in asisten if a.get("keahlian") and a is not (unique or (None,))[0]), None)
    if skilled:
        cases.append(Case("persis", f"{skilled['nama']} keahliannya apa", _id(f"asisten:{skilled['id']}")))
    return cases


# --- Metode retrieval ---------------------------------------------------------------------------

def bm25_ranker(chunks, synonyms=False, analyzer=analyze):
    index = BM25Index(chunks, analyzer=analyzer)
    return lambda q: [h.chunk.id for h in index.search(q, k=len(chunks), synonyms=synonyms)]


def sastrawi_analyzer():
    """analyze() yang sama (tokenisasi, stopword) tetapi stemmer diganti Sastrawi"""
    from Sastrawi.Stemmer.StemmerFactory import StemmerFactory

    stemmer = StemmerFactory().create_stemmer()
    return partial(analyze, stemmer=lru_cache(maxsize=None)(stemmer.stem))


def _doc_text(c: Chunk) -> str:
    return f"{c.title} {c.title} {c.text}"   # sama dengan BM25: judul dihitung dua kali


class TfIdf:
    """
    TF-IDF + cosine similarity (sublinear tf = 1 + log tf, idf = log((1+N)/(1+df)) + 1,
    vektor dinormalisasi). Sama dengan pengaturan umum scikit-learn TfidfVectorizer.
    """

    def __init__(self, docs: list[list[str]]):
        n = len(docs)
        df = Counter(t for d in docs for t in set(d))
        self.idf = {t: math.log((1 + n) / (1 + f)) + 1 for t, f in df.items()}
        self.vecs = [self._vec(Counter(d)) for d in docs]

    def _vec(self, tf: dict[str, float]) -> dict[str, float]:
        v = {t: (1 + math.log(f)) * self.idf[t] for t, f in tf.items() if f > 0 and t in self.idf}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    def rank(self, query_tf: dict[str, float]) -> list[int]:
        q = self._vec(query_tf)
        scores = [sum(w * d.get(t, 0.0) for t, w in q.items()) for d in self.vecs]
        return sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: -scores[i])


def tfidf_ranker(chunks, synonyms=False):
    """TF-IDF kata, memakai tokenisasi + stemmer yang sama dengan BM25 (perbandingan adil)"""
    model = TfIdf([analyze(_doc_text(c)) for c in chunks])

    def rank(q):
        # bobot sinonim 0,7 diperlakukan sebagai frekuensi pecahan (tf < 1 -> log negatif dihindari)
        terms = expand(q) if synonyms else Counter(analyze(q))
        tf = {t: (w if w >= 1 else 1 + math.log(1 + w)) for t, w in terms.items()}
        return [chunks[i].id for i in model.rank(tf)]
    return rank


def _char_ngrams(text: str, lo=3, hi=5) -> list[str]:
    text = _URL_OR_EMAIL.sub(" ", text.lower())
    out = []
    for word in re.findall(r"[a-z0-9_-]+", text):
        w = f" {word} "
        out.extend(w[i:i + n] for n in range(lo, hi + 1) for i in range(len(w) - n + 1))
    return out


def tfidf_char_ranker(chunks):
    """TF-IDF n-gram karakter 3-5: tanpa stemmer & stopword, tahan typo dan imbuhan"""
    model = TfIdf([_char_ngrams(_doc_text(c)) for c in chunks])
    return lambda q: [chunks[i].id for i in model.rank(Counter(_char_ngrams(q)))]


def embedding_ranker(chunks, model_name, cache_dir):
    import numpy as np
    from fastembed import TextEmbedding

    model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)
    t0 = time.perf_counter()
    docs = np.array(list(model.passage_embed([f"{c.title}. {c.text}" for c in chunks])))
    docs /= np.linalg.norm(docs, axis=1, keepdims=True)
    index_s = time.perf_counter() - t0

    def rank(q):
        v = np.array(list(model.query_embed([q])))[0]
        v /= np.linalg.norm(v)
        order = np.argsort(-(docs @ v))
        return [chunks[i].id for i in order]
    return rank, index_s


def rrf(*rankings, k=60):
    """Reciprocal Rank Fusion: gabungkan peringkat beberapa metode"""
    scores = defaultdict(float)
    for ranking in rankings:
        for pos, cid in enumerate(ranking):
            scores[cid] += 1 / (k + pos + 1)
    return sorted(scores, key=scores.get, reverse=True)


# --- Evaluasi ----------------------------------------------------------------------------------

def evaluate(cases, chunks, rank_fn):
    by_id = {c.id: c for c in chunks}
    rows, latencies = [], []
    for case in cases:
        t0 = time.perf_counter()
        ranking = rank_fn(case.question)
        latencies.append((time.perf_counter() - t0) * 1000)
        pos = next((i + 1 for i, cid in enumerate(ranking[:10]) if case.gold(by_id[cid])), None)
        rows.append((case, pos, ranking[:3]))
    return rows, statistics.median(latencies)


def summarize(rows):
    out = {}
    for group in ("sinonim", "baru", "persis", "semua"):
        sel = [p for c, p, _ in rows if group == "semua" or c.group == group]
        out[group] = (
            sum(1 for p in sel if p == 1) / len(sel),
            sum(1 for p in sel if p and p <= 3) / len(sel),
            sum(1 / p for p in sel if p) / len(sel),
            len(sel),
        )
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="*", default=["minilm"], choices=list(MODELS))
    parser.add_argument("--cache-dir", default=os.environ.get("FASTEMBED_CACHE_PATH"))
    parser.add_argument("--detail", action="store_true", help="tampilkan hasil per pertanyaan")
    parser.add_argument("--no-sastrawi", action="store_true", help="lewati varian Sastrawi")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    chunks = build_chunks(kb.KB)
    cases = build_cases(chunks)
    counts = ", ".join(f"{sum(c.group == g for c in cases)} {g}" for g in ("sinonim", "baru", "persis"))
    print(f"Chunk: {len(chunks)} | Pertanyaan uji: {len(cases)} ({counts})\n")

    def timed(build):
        t = time.perf_counter()
        fn = build()
        return fn, time.perf_counter() - t

    methods = {
        "TF-IDF": timed(lambda: tfidf_ranker(chunks)),
        "TF-IDF+sinonim": timed(lambda: tfidf_ranker(chunks, synonyms=True)),
        "TF-IDF-char": timed(lambda: tfidf_char_ranker(chunks)),
        "BM25": timed(lambda: bm25_ranker(chunks)),
        "BM25+sinonim": timed(lambda: bm25_ranker(chunks, synonyms=True)),
    }
    if not args.no_sastrawi:
        sastrawi = sastrawi_analyzer()
        methods["BM25-Sastrawi"] = timed(lambda: bm25_ranker(chunks, analyzer=sastrawi))
        methods["BM25-Sastrawi+sinonim"] = timed(lambda: bm25_ranker(chunks, synonyms=True, analyzer=sastrawi))
    bm25s = methods["BM25+sinonim"][0]
    for key in args.models:
        rank, index_s = embedding_ranker(chunks, MODELS[key], args.cache_dir)
        methods[f"Embedding-{key}"] = (rank, index_s)
        methods[f"Hybrid(BM25s+{key})"] = ((lambda q, r=rank: rrf(bm25s(q), r(q))), index_s)

    results = {}
    print(f"{'Metode':24} {'grup':8} {'Hit@1':>6} {'Hit@3':>6} {'MRR':>5}   {'latensi':>8} {'indeks':>7}")
    for name, (fn, index_s) in methods.items():
        rows, latency = evaluate(cases, chunks, fn)
        results[name] = rows
        for group, (h1, h3, mrr, n) in summarize(rows).items():
            extra = f"   {latency:6.1f}ms {index_s:6.1f}s" if group == "semua" else ""
            print(f"{name:24} {group:8} {h1:6.0%} {h3:6.0%} {mrr:5.2f}{extra}")
        print()

    if args.detail:
        print("Peringkat chunk benar per pertanyaan (- = tidak ada di 10 besar):")
        names = list(results)
        print(f"{'grup':8} {'pertanyaan':52} " + " ".join(f"{n[:14]:>14}" for n in names))
        for i, case in enumerate(cases):
            cells = [results[n][i][1] for n in names]
            print(f"{case.group:8} {case.question[:52]:52} " + " ".join(f"{(c or '-'):>14}" for c in cells))


if __name__ == "__main__":
    main()
