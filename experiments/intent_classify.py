"""
Eksperimen: klasifikasi intent (pertanyaan -> kategori) dengan data sintetis + log berlabel.
Hasil & pembahasan: docs/pengujian/10-klasifikasi-intent.md

Metode:
  matcher   : rule-based yang dipakai aplikasi (app/services/matcher.py), tanpa latihan
  tfidf     : TF-IDF kata + n-gram karakter -> regresi logistik
  gemma     : vektor EmbeddingGemma (sudah dipakai mode hybrid) -> regresi logistik
  indobert  : fine-tune indobenchmark/indobert-base-p1 (124 juta parameter)
  matcher+X : matcher dulu; X hanya dipakai jika matcher tidak mengenali (None)
  veto-X    : seperti matcher+X, tetapi X boleh menolak jawaban matcher ("lainnya")

Skema data latih:
  S   : sintetis saja
  S+L : sintetis + log berlabel (data/questions/intent_labels.jsonl, gitignored).
        Ketepatan pada log diukur dengan validasi silang 5 lipatan: log yang diuji tidak ikut dilatih.

Jalankan dari folder proyek:
    pip install -r requirements-experiment.txt
    pip install torch --index-url https://download.pytorch.org/whl/cpu   # untuk indobert
    $env:ICLABS_SYNC_ENABLED="false"; $env:QUESTION_LOG_ENABLED="false"
    python -m experiments.intent_classify --methods tfidf gemma indobert --detail
"""
import argparse
import os
import random
import statistics
import sys
import time
from collections import Counter, defaultdict

import numpy as np

from app.rag.chunks import build_chunks
from app.services import knowledge_base as kb
from app.services.matcher import match_category
from experiments.intent_data import LABELS, log_labeled, synthetic, test_cases

THRESHOLD = 0.5   # peluang tertinggi di bawah ini -> "lainnya" (tidak menebak)
FOLDS = 5
SEED = 13


# --- Pengklasifikasi ---------------------------------------------------------------------------

class Classifier:
    name = ""

    def fit(self, texts, labels): ...

    def predict_proba(self, texts) -> np.ndarray: ...

    def predict(self, texts, threshold=THRESHOLD) -> list[str]:
        p = self.predict_proba(texts)
        out = []
        for row in p:
            i = int(row.argmax())
            out.append(self.classes[i] if row[i] >= threshold else "lainnya")
        return out


class TfidfLR(Classifier):
    name = "tfidf"

    def fit(self, texts, labels):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import FeatureUnion, make_pipeline

        feats = FeatureUnion([
            ("kata", TfidfVectorizer(lowercase=True, ngram_range=(1, 2), sublinear_tf=True)),
            ("char", TfidfVectorizer(lowercase=True, analyzer="char_wb", ngram_range=(2, 5),
                                     sublinear_tf=True)),
        ])
        self.model = make_pipeline(feats, LogisticRegression(C=10, max_iter=3000))
        self.model.fit(texts, labels)
        self.classes = list(self.model.classes_)
        return self

    def predict_proba(self, texts):
        return self.model.predict_proba(texts)


class GemmaLR(Classifier):
    name = "gemma"
    _model = None
    _cache: dict[str, np.ndarray] = {}

    def __init__(self, cache_dir="data/models"):
        self.cache_dir = cache_dir

    def _embed(self, texts):
        if GemmaLR._model is None:
            from fastembed import TextEmbedding
            GemmaLR._model = TextEmbedding("google/embeddinggemma-300m", cache_dir=self.cache_dir)
        todo = [t for t in dict.fromkeys(texts) if t not in self._cache]
        if todo:
            for t, v in zip(todo, GemmaLR._model.query_embed(todo)):
                self._cache[t] = v / np.linalg.norm(v)
        return np.array([self._cache[t] for t in texts])

    def fit(self, texts, labels):
        from sklearn.linear_model import LogisticRegression
        self.model = LogisticRegression(C=10, max_iter=3000).fit(self._embed(texts), labels)
        self.classes = list(self.model.classes_)
        return self

    def predict_proba(self, texts):
        return self.model.predict_proba(self._embed(texts))


class IndoBERT(Classifier):
    name = "indobert"

    def __init__(self, model_name="indobenchmark/indobert-base-p1", epochs=4, lr=3e-5,
                 batch=16, max_len=48):
        self.model_name, self.epochs, self.lr, self.batch, self.max_len = \
            model_name, epochs, lr, batch, max_len

    def fit(self, texts, labels):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        torch.manual_seed(SEED)
        self.classes = sorted(set(labels))
        idx = {c: i for i, c in enumerate(self.classes)}
        self.tok = AutoTokenizer.from_pretrained(self.model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.model_name, num_labels=len(self.classes))
        opt = torch.optim.AdamW(self.model.parameters(), lr=self.lr, weight_decay=0.01)
        steps = self.epochs * ((len(texts) + self.batch - 1) // self.batch)
        sched = torch.optim.lr_scheduler.LambdaLR(
            opt, lambda s: min(1.0, (s + 1) / (0.1 * steps)) * max(0.0, 1 - s / steps))
        y = torch.tensor([idx[l] for l in labels])
        rng = random.Random(SEED)
        self.model.train()
        t0 = time.perf_counter()
        for epoch in range(self.epochs):
            order = list(range(len(texts)))
            rng.shuffle(order)
            total = 0.0
            for b in range(0, len(order), self.batch):
                ids = order[b:b + self.batch]
                enc = self.tok([texts[i] for i in ids], padding=True, truncation=True,
                               max_length=self.max_len, return_tensors="pt")
                loss = self.model(**enc, labels=y[ids]).loss
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                opt.step(); sched.step(); opt.zero_grad()
                total += loss.item() * len(ids)
            print(f"      epoch {epoch + 1}/{self.epochs} loss {total / len(texts):.3f} "
                  f"({time.perf_counter() - t0:.0f}s)", flush=True)
        self.train_seconds = time.perf_counter() - t0
        self.model.eval()
        return self

    def predict_proba(self, texts):
        import torch
        out = []
        with torch.no_grad():
            for b in range(0, len(texts), 64):
                enc = self.tok(texts[b:b + 64], padding=True, truncation=True,
                               max_length=self.max_len, return_tensors="pt")
                out.append(torch.softmax(self.model(**enc).logits, -1).numpy())
        return np.concatenate(out)


FACTORIES = {"tfidf": TfidfLR, "gemma": GemmaLR, "indobert": IndoBERT}


def matcher_predict(texts):
    return [match_category(t) or "lainnya" for t in texts]


def combine(rule_preds, model_preds):
    """matcher dulu; model hanya jika matcher tidak mengenali"""
    return [r if r != "lainnya" else m for r, m in zip(rule_preds, model_preds)]


def veto(rule_preds, model_preds):
    """seperti combine, tetapi model boleh menolak ("lainnya") jawaban matcher"""
    return ["lainnya" if m == "lainnya" else (r if r != "lainnya" else m)
            for r, m in zip(rule_preds, model_preds)]


# --- Metrik ---------------------------------------------------------------------------------

def metrics(gold, pred):
    acc = sum(g == p for g, p in zip(gold, pred)) / len(gold)
    f1s = []
    for c in LABELS:
        tp = sum(g == c and p == c for g, p in zip(gold, pred))
        fp = sum(g != c and p == c for g, p in zip(gold, pred))
        fn = sum(g == c and p != c for g, p in zip(gold, pred))
        if tp + fp + fn:
            f1s.append(2 * tp / (2 * tp + fp + fn))
    off = [p for g, p in zip(gold, pred) if g == "lainnya"]
    on = [(g, p) for g, p in zip(gold, pred) if g != "lainnya"]
    return {
        "acc": acc,
        "macro_f1": statistics.mean(f1s),
        # pertanyaan di luar topik yang malah dijawab dengan kategori (lebih berbahaya)
        "salah_jawab_luar": sum(p != "lainnya" for p in off) / len(off) if off else 0.0,
        # pertanyaan bertopik yang ditolak ("lainnya")
        "tolak_topik": sum(p == "lainnya" for _, p in on) / len(on) if on else 0.0,
    }


def by_group(groups, gold, pred):
    acc = defaultdict(list)
    for g, y, p in zip(groups, gold, pred):
        acc[g.split(":")[0]].append(y == p)
    return {g: sum(v) / len(v) for g, v in acc.items()}


def dedupe_train(train, forbidden):
    """Buang contoh latih yang teksnya sama dengan teks uji (tanpa beda huruf besar/kecil)"""
    forbidden = {t.lower().strip() for t in forbidden}
    seen, out = set(), []
    for t, l in train:
        k = t.lower().strip()
        if k not in forbidden and k not in seen:
            seen.add(k)
            out.append((t, l))
    return out


def folds(items, k=FOLDS, seed=SEED):
    """Lipatan bertingkat per label agar label kecil (kontak) tersebar"""
    rng = random.Random(seed)
    by = defaultdict(list)
    for i, (_, l) in enumerate(items):
        by[l].append(i)
    out = [[] for _ in range(k)]
    n = 0
    for l in sorted(by):
        idx = by[l]
        rng.shuffle(idx)
        for i in idx:
            out[n % k].append(i)
            n += 1
    return out


def rss_mb():
    try:
        import psutil
        return psutil.Process().memory_info().rss / 2**20
    except ImportError:
        return float("nan")


# --- Main -----------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--methods", nargs="*", default=["tfidf", "gemma", "indobert"])
    ap.add_argument("--per-label", type=int, default=120)
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--detail", action="store_true", help="tampilkan kesalahan per pertanyaan")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    chunks = build_chunks(kb.KB)
    tests = test_cases(chunks)
    t_groups, t_texts, t_gold = zip(*tests)
    t_texts, t_gold = list(t_texts), list(t_gold)
    log = log_labeled()
    test_text_set = set(t_texts)
    log = [(t, l) for t, l in log if t.lower().strip() not in {x.lower() for x in test_text_set}]
    synth = dedupe_train(synthetic(kb.KB, per_label=args.per_label), t_texts)
    log_texts = [t for t, _ in log]
    log_gold = [l for _, l in log]
    synth_only = dedupe_train(synth, t_texts + log_texts)

    print(f"Data sintetis: {len(synth_only)} contoh  |  log berlabel: {len(log)} "
          f"{dict(Counter(log_gold))}")
    print(f"Set uji buatan: {len(tests)} pertanyaan {dict(Counter(g.split(':')[0] for g in t_groups))}\n")

    results = {}      # (metode, skema) -> {"uji": pred, "log": pred}
    timings = {}

    rule_t = matcher_predict(t_texts)
    rule_l = matcher_predict(log_texts)
    results[("matcher", "-")] = {"uji": rule_t, "log": rule_l}

    for m in args.methods:
        make = (lambda: IndoBERT(epochs=args.epochs)) if m == "indobert" else FACTORIES[m]
        # Skema S: sintetis saja
        print(f"[{m}] latih S (sintetis saja)", flush=True)
        t0 = time.perf_counter()
        clf = make().fit([t for t, _ in synth_only], [l for _, l in synth_only])
        train_s = time.perf_counter() - t0
        results[(m, "S")] = {"uji": clf.predict(t_texts), "log": clf.predict(log_texts)}

        # Latensi satu pertanyaan (seperti di aplikasi)
        clf.predict(["pemanasan"])
        t0 = time.perf_counter()
        for q in t_texts[:30]:
            clf.predict([q])
        timings[m] = {"latih_s": train_s, "latensi_ms": (time.perf_counter() - t0) / 30 * 1000,
                      "rss_mb": rss_mb()}
        del clf

        # Skema S+L: validasi silang pada log
        print(f"[{m}] latih S+L ({FOLDS} lipatan)", flush=True)
        log_pred = [None] * len(log)
        uji_preds = []
        for k, test_idx in enumerate(folds(log)):
            held = set(test_idx)
            train = synth_only + [log[i] for i in range(len(log)) if i not in held]
            clf = make().fit([t for t, _ in train], [l for _, l in train])
            for i, p in zip(test_idx, clf.predict([log_texts[i] for i in test_idx])):
                log_pred[i] = p
            uji_preds.append(clf.predict(t_texts))
            del clf
        # Set uji buatan: suara terbanyak dari 5 model lipatan
        uji_vote = [Counter(col).most_common(1)[0][0] for col in zip(*uji_preds)]
        results[(m, "S+L")] = {"uji": uji_vote, "log": log_pred}
        results[(f"matcher+{m}", "S+L")] = {"uji": combine(rule_t, uji_vote),
                                            "log": combine(rule_l, log_pred)}
        results[(f"veto-{m}", "S+L")] = {"uji": veto(rule_t, uji_vote), "log": veto(rule_l, log_pred)}

    # --- Laporan ---
    hdr = (f"{'Metode':18} {'Data':4} | {'Uji buatan':>10} {'F1':>5} {'salah-jwb':>9} {'tolak':>6}"
           f" | {'Log':>5} {'F1':>5} {'salah-jwb':>9} {'tolak':>6} | topik luar jebakan sapaan")
    print("\n" + hdr + "\n" + "-" * len(hdr))
    for (m, s), r in results.items():
        a = metrics(t_gold, r["uji"])
        b = metrics(log_gold, r["log"])
        g = by_group(t_groups, t_gold, r["uji"])
        print(f"{m:18} {s:4} | {a['acc']:10.0%} {a['macro_f1']:5.2f} {a['salah_jawab_luar']:9.0%} "
              f"{a['tolak_topik']:6.0%} | {b['acc']:5.0%} {b['macro_f1']:5.2f} "
              f"{b['salah_jawab_luar']:9.0%} {b['tolak_topik']:6.0%} | "
              f"{g['topik']:5.0%} {g['luar topik']:5.0%} {g['jebakan']:7.0%} {g['sapaan']:6.0%}")

    print("\nBiaya (skema S):")
    for m, t in timings.items():
        print(f"  {m:9} latih {t['latih_s']:6.1f}s   prediksi {t['latensi_ms']:6.1f} ms/pertanyaan   "
              f"RAM proses {t['rss_mb']:.0f} MB")

    if args.detail:
        names = list(results)
        print("\nKesalahan di set uji buatan (gold | prediksi per metode):")
        print("  " + " | ".join(f"{m}/{s}" for m, s in names))
        for i, (g, q, y) in enumerate(tests):
            preds = [results[n]["uji"][i] for n in names]
            if any(p != y for p in preds):
                cells = " ".join(f"{(p if p != y else '.'):>8.8}" for p in preds)
                print(f"  {g.split(':')[0]:8} {q[:40]:40} [{y:>8.8}] {cells}")
        print("\nKesalahan di log (validasi silang S+L):")
        for i, (q, y) in enumerate(log):
            preds = [results[n]["log"][i] for n in names]
            if any(p != y for p in preds):
                cells = " ".join(f"{(p if p != y else '.'):>8.8}" for p in preds)
                print(f"  {q[:40]:40} [{y:>8.8}] {cells}")


if __name__ == "__main__":
    main()
