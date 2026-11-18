"""
Uji beban: berapa pengguna yang sanggup dilayani satu worker uvicorn?
Dokumentasi & hasil: docs/pengujian/12-uji-beban.md

Skrip menyalakan server di proses terpisah (seperti production: 1 worker) dan menjalankan:
  A. Jenuh     : N klien mengirim tanpa jeda -> kapasitas maksimum (permintaan/detik)
  B. Realistis : N pengguna bertanya tiap 3-7 detik -> latensi yang dirasakan pengguna
  C. Rate limit: batas 30/menit per IP tetap bekerja di balik proxy (X-Forwarded-For)
  D. Memori    : pertumbuhan RAM saat banyak sesi baru masuk (riwayat chat disimpan di memori)

Jalankan dari folder proyek (JANGAN diarahkan ke server production):
    pip install -r requirements-experiment.txt
    python scripts/load_test.py --mode bm25
    python scripts/load_test.py --mode hybrid
"""
import argparse, asyncio, json, os, random, statistics, subprocess, sys, tempfile, time, uuid
from collections import Counter
from pathlib import Path

import httpx
import psutil

PORT = 8133
BASE = f"http://127.0.0.1:{PORT}"

# Campuran pertanyaan: sebagian besar dikenali rule-based, sisanya masuk retrieval
RULE = ["jadwal hari senin", "jadwal lab multimedia", "spesifikasi lab iot", "software lab data science",
        "aturan pakaian wanita", "berapa toleransi keterlambatan?", "kontak lab", "siapa kepala lab",
        "modul sistem operasi", "daftar lab", "jadwal praktikum hari ini", "sanksi kalau melanggar",
        "berapa jumlah asisten?", "halo", "sop laboratorium", "asisten yang ahli python"]
RETRIEVAL = ["boleh ngemil di dalam ruangan praktikum?", "praktikum berlangsung berapa lama?",
             "minimal pertemuan supaya bisa ikut uas", "lab buat belajar arduino",
             "lab mana yang cocok buat edit video?", "ruangan untuk penelitian dosen"]
OFF_TOPIC = ["resep kue", "siapa presiden indonesia", "rekomendasi film bagus", "asdfgh"]


def question(rng: random.Random) -> str:
    r = rng.random()
    return rng.choice(RULE if r < 0.7 else RETRIEVAL if r < 0.9 else OFF_TOPIC)


def start_server(mode: str, rate_limit: bool, logdir: str) -> subprocess.Popen:
    env = os.environ | {
        "RETRIEVAL_EMBEDDING_ENABLED": "true" if mode == "hybrid" else "false",
        "RATE_LIMIT": "true" if rate_limit else "false",
        "ICLABS_SYNC_ENABLED": "false", "QUESTION_LOG_ENABLED": "true", "QUESTION_LOG_DIR": logdir,
        "QUESTION_LOG_SALT": "load-test", "LOG_DIR": logdir, "LOG_LEVEL": "WARNING", "HF_HUB_OFFLINE": "1",
    }
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT),
         "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1", "--log-level", "warning"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_ready(timeout=300) -> float:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        try:
            state = httpx.get(f"{BASE}/api/health", timeout=3).json()["retrieval"]["embedding"].get("state")
            if state in ("ready", "failed", "disabled"):
                return time.perf_counter() - t0
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    raise RuntimeError("server tidak siap")


def server_process(pid: int) -> psutil.Process:
    """Di Windows, python.exe milik venv hanya peluncur; server sebenarnya adalah proses anaknya"""
    proc = psutil.Process(pid)
    children = proc.children(recursive=True)
    return max(children, key=lambda p: p.memory_info().rss) if children else proc


async def session_growth(sessions: int, proc: psutil.Process) -> dict:
    """Setiap pengunjung baru menambah riwayat di memori; berapa besar pertumbuhannya?"""
    before = proc.memory_info().rss / 2**20
    rng = random.Random(7)
    limits = httpx.Limits(max_connections=8, max_keepalive_connections=8)
    queue = iter(range(sessions))

    async def worker(client):
        for _ in queue:
            await client.post("/api/chat", json={"message": question(rng)}, headers={"X-Session-ID": str(uuid.uuid4())})

    async with httpx.AsyncClient(base_url=BASE, timeout=30, limits=limits) as client:
        await asyncio.gather(*(worker(client) for _ in range(8)))
    after = proc.memory_info().rss / 2**20
    return {"sesi": sessions, "rss_sebelum_mb": before, "rss_sesudah_mb": after,
            "mb_per_1000_sesi": (after - before) / sessions * 1000}


def pct(values, p):
    return sorted(values)[min(len(values) - 1, int(len(values) * p))] if values else float("nan")


async def stage(users: int, seconds: float, think: tuple[float, float] | None, proc: psutil.Process) -> dict:
    latencies, errors = [], Counter()
    stop_at = time.perf_counter() + seconds
    limits = httpx.Limits(max_connections=users + 5, max_keepalive_connections=users + 5)

    async def user(i: int, client: httpx.AsyncClient):
        rng = random.Random(i)
        session = str(uuid.uuid4())
        if think:
            await asyncio.sleep(rng.uniform(0, think[1]))  # pengguna tidak mulai bersamaan
        while time.perf_counter() < stop_at:
            t0 = time.perf_counter()
            try:
                r = await client.post("/api/chat", json={"message": question(rng)},
                                      headers={"X-Session-ID": session})
                latencies.append((time.perf_counter() - t0) * 1000)
                if r.status_code != 200:
                    errors[f"http {r.status_code}"] += 1
            except httpx.HTTPError as e:
                errors[type(e).__name__] += 1
            if think:
                await asyncio.sleep(rng.uniform(*think))

    samples = []

    async def sampler():
        proc.cpu_percent(None)
        while time.perf_counter() < stop_at:
            await asyncio.sleep(1)
            samples.append((proc.cpu_percent(None), proc.memory_info().rss / 2**20))

    t0 = time.perf_counter()
    async with httpx.AsyncClient(base_url=BASE, timeout=30, limits=limits) as client:
        await asyncio.gather(sampler(), *(user(i, client) for i in range(users)))
    elapsed = time.perf_counter() - t0
    n = len(latencies)
    return {
        "pengguna": users, "permintaan": n, "rps": n / elapsed, "p50": pct(latencies, .5), "p95": pct(latencies, .95),
        "p99": pct(latencies, .99), "maks": max(latencies, default=float("nan")),
        "error": sum(errors.values()), "jenis_error": dict(errors),
        "cpu": statistics.mean(s[0] for s in samples) if samples else 0,
        "rss_mb": max((s[1] for s in samples), default=0),
    }


def show(title: str, rows: list[dict]):
    print(f"\n{title}")
    print(f"{'pengguna':>8} {'permintaan':>10} {'req/dtk':>8} {'p50 ms':>8} {'p95 ms':>8} {'p99 ms':>8} {'maks ms':>8} "
          f"{'error':>6} {'CPU %':>6} {'RAM MB':>7}")
    for r in rows:
        print(f"{r['pengguna']:8d} {r['permintaan']:10d} {r['rps']:8.1f} {r['p50']:8.0f} {r['p95']:8.0f} {r['p99']:8.0f} "
              f"{r['maks']:8.0f} {r['error']:6d} {r['cpu']:6.0f} {r['rss_mb']:7.0f}")


def rate_limit_check() -> dict:
    """Satu IP dibatasi 30/menit; IP lain di balik proxy yang sama tidak ikut terblokir"""
    with httpx.Client(base_url=BASE, timeout=30) as c:
        send = lambda ip: c.post("/api/chat", json={"message": "halo"}, headers={"X-Forwarded-For": ip}).status_code
        first = [send("10.0.0.1") for _ in range(35)]
        other = send("10.0.0.2")
    return {"ip_a_lolos": first.count(200), "ip_a_ditolak_429": first.count(429), "ip_b_status": other}


async def run(args) -> dict:
    logdir = tempfile.mkdtemp(prefix="load-test-")
    server = start_server(args.mode, False, logdir)
    out = {"mode": args.mode}
    try:
        out["siap_detik"] = wait_ready()
        proc = server_process(server.pid)
        out["rss_awal_mb"] = proc.memory_info().rss / 2**20
        print(f"Mode {args.mode}: siap dalam {out['siap_detik']:.1f} dtk, RAM awal {out['rss_awal_mb']:.0f} MB", flush=True)

        out["jenuh"] = []
        for n in args.saturate:
            out["jenuh"].append(await stage(n, args.seconds, None, proc))
            print(f"  jenuh {n}: {out['jenuh'][-1]['rps']:.0f} req/dtk", flush=True)
        show("A. Jenuh (tanpa jeda)", out["jenuh"])

        out["realistis"] = []
        for n in args.users:
            out["realistis"].append(await stage(n, args.seconds * 2, (3, 7), proc))
            print(f"  realistis {n}: p95 {out['realistis'][-1]['p95']:.0f} ms", flush=True)
        show("B. Realistis (bertanya tiap 3-7 detik)", out["realistis"])
        out["rss_akhir_mb"] = proc.memory_info().rss / 2**20
        out["sesi"] = await session_growth(args.sessions, proc)
        print(f"\nD. Pertumbuhan memori: {out['sesi']}")
    finally:
        server.terminate()
        server.wait(30)

    server = start_server(args.mode, True, logdir)
    try:
        wait_ready()
        out["rate_limit"] = rate_limit_check()
        print(f"\nC. Rate limit: {out['rate_limit']}")
    finally:
        server.terminate()
        server.wait(30)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["bm25", "hybrid"], default="bm25")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--saturate", type=int, nargs="*", default=[1, 5, 10, 20, 50])
    ap.add_argument("--users", type=int, nargs="*", default=[25, 50, 100, 200])
    ap.add_argument("--sessions", type=int, default=20000, help="jumlah sesi baru untuk uji pertumbuhan memori")
    ap.add_argument("--out", help="simpan hasil ke file JSON")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    result = asyncio.run(run(args))
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
