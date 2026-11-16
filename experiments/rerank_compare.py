"""
Eksperimen: reranker cross-encoder (BAAI/bge-reranker-v2-m3-int8) di atas kandidat BM25 / hybrid.
Hasil & pembahasan: docs/pengujian/09-eksperimen-reranker.md

Jalankan dari folder proyek (unduh model ~0,57 GB saat pertama; Gemma dari data/models):
    $env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
    python -m experiments.rerank_compare data/models
Peringatan: di CPU laptop, satu putaran butuh puluhan menit (rerank 7-15 detik per pertanyaan).
"""
import sys, time
import numpy as np
from fastembed.rerank.cross_encoder import TextCrossEncoder
from app.services import knowledge_base as kb
from app.rag.chunks import build_chunks
from app.rag.embedding import passage_text
from experiments.retrieval_compare import build_cases, bm25_ranker, embedding_ranker, rrf, evaluate, summarize

cache = sys.argv[1] if len(sys.argv) > 1 else "data/models"
sys.stdout.reconfigure(encoding="utf-8")
chunks = build_chunks(kb.KB); by = {c.id: c for c in chunks}
cases = build_cases(chunks)
bm25s = bm25_ranker(chunks, synonyms=True)
gemma, _ = embedding_ranker(chunks, "google/embeddinggemma-300m", "data/models")
hybrid = lambda q: rrf(bm25s(q), gemma(q))

t = time.perf_counter()
ce = TextCrossEncoder(model_name="BAAI/bge-reranker-v2-m3-int8", cache_dir=cache)
print(f"muat reranker: {time.perf_counter() - t:.1f}s")

def reranked(base, k):
    def rank(q):
        cand = base(q)[:k]
        scores = list(ce.rerank(q, [passage_text(by[c]) for c in cand], batch_size=k))
        order = sorted(range(len(cand)), key=lambda i: -scores[i])
        return [cand[i] for i in order] + base(q)[k:]
    return rank

ce.rerank("pemanasan", ["satu dua tiga"])  # pemanasan
methods = {
    "BM25+sinonim": bm25s,
    "Hybrid(BM25s+Gemma)": hybrid,
    "BM25s -> rerank top10": reranked(bm25s, 10),
    "BM25s -> rerank top20": reranked(bm25s, 20),
    "Hybrid -> rerank top10": reranked(hybrid, 10),
}
results = {}
print(f"\n{'Metode':24} {'Hit@1':>6} {'Hit@3':>6} {'MRR':>5} {'latensi':>9}")
for name, fn in methods.items():
    rows, lat = evaluate(cases, chunks, fn)
    results[name] = rows
    h1, h3, mrr, n = summarize(rows)["semua"]
    s = summarize(rows)
    print(f"{name:24} {h1:6.0%} {h3:6.0%} {mrr:5.2f} {lat:8.0f}ms   sinonim {s['sinonim'][0]:.0%} baru {s['baru'][0]:.0%} persis {s['persis'][0]:.0%}")

print("\nPerbedaan per pertanyaan (peringkat chunk benar):")
names = list(results)
for i, case in enumerate(cases):
    cells = [results[n][i][1] for n in names]
    if len(set(cells)) > 1:
        print(f"  {case.question[:48]:48} " + " ".join(f"{str(c or '-'):>6}" for c in cells))

# Skor reranker sebagai penjaga relevansi: skor kandidat teratas, relevan vs di luar topik
print("\nSkor reranker kandidat teratas (setelah rerank hybrid top10):")
def top_score(q):
    cand = hybrid(q)[:10]
    return max(ce.rerank(q, [passage_text(by[c]) for c in cand], batch_size=10))
inn = [top_score(c.question) for c in cases]
off_q = ["siapa presiden indonesia", "cara masak nasi goreng", "resep kue", "rekomendasi film bagus",
         "apa itu machine learning", "harga laptop gaming", "saya sedih", "berapa biaya kuliah di umi",
         "bukan itu maksud saya", "tolong buatkan tugas saya", "asdfgh", "lab", "praktikum", "info dong",
         "siapa pacar kamu", "cara daftar beasiswa", "parkir motor di mana", "jam buka perpustakaan"]
off = [top_score(q) for q in off_q]
print(f"  relevan (42):      min {min(inn):.2f}  p10 {np.percentile(inn,10):.2f}  median {np.median(inn):.2f}")
print(f"  di luar topik (18): maks {max(off):.2f}  p90 {np.percentile(off,90):.2f}  median {np.median(off):.2f}")
for q, s in sorted(zip(off_q, off), key=lambda x: -x[1])[:4]: print(f"    {s:6.2f} {q}")
for c, s in sorted(zip(cases, inn), key=lambda x: x[1])[:4]: print(f"    relevan terendah {s:6.2f} {c.question}")
