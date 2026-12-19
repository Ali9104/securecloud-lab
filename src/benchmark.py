"""Laboratoire de mesures (Bilal).

Protocole (cahier des charges, section 6) :
  configurations x tailles x repetitions, ordre melange, essais de chauffe exclus,
  fichiers synthetiques reproductibles (graine), verification SHA-256 apres recuperation.
Chaque essai produit 2 lignes CSV : operation = 'depot' puis 'recuperation'.

Execution en ligne de commande :
  python -m src.benchmark --algos AUCUN AES-128-GCM AES-256-GCM ChaCha20-Poly1305 \
         --sizes 1 10 100 --reps 30 --warmup 3 --seed 42
"""
import argparse
import hashlib
import json
import platform
import random
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import psutil

from src import crypto, storage

MIB = 1024 * 1024
COLUMNS = [
    "run_id", "algorithme", "taille_octets", "taille_mo", "repetition", "operation",
    "temps_crypto_ms", "temps_io_ms", "temps_total_ms", "cpu_pct", "ram_mo", "statut",
]


def synthetic_file(size_mb: float, seed: int) -> bytes:
    """Fichier pseudo-aleatoire reproductible (non chronometre)."""
    n = int(size_mb * MIB)
    return random.Random(f"{seed}-{size_mb}").randbytes(n)


def _one_run(proc, algo, key, data, expected_sha, run_id, size_mb, rep, obj):
    """Un essai complet : depot puis recuperation. Renvoie 2 lignes."""
    base = {"run_id": run_id, "algorithme": algo, "taille_octets": len(data),
            "taille_mo": size_mb, "repetition": rep}
    rows = []
    # --- depot : chiffrement puis envoi ---
    try:
        c0 = time.process_time()
        t0 = time.perf_counter()
        blob = crypto.encrypt(data, algo, key)
        t1 = time.perf_counter()
        storage.put(obj, blob)
        t2 = time.perf_counter()
        c1 = time.process_time()
        total = t2 - t0
        cpu = (c1 - c0) / total * 100 if total > 0 else 0.0
        rows.append({**base, "operation": "depot",
                     "temps_crypto_ms": (t1 - t0) * 1000, "temps_io_ms": (t2 - t1) * 1000,
                     "temps_total_ms": total * 1000, "cpu_pct": cpu,
                     "ram_mo": proc.memory_info().rss / MIB, "statut": "ok"})
        del blob
    except Exception as exc:
        rows.append({**base, "operation": "depot", "statut": f"erreur: {str(exc)[:80]}"})
        return rows
    # --- recuperation : lecture puis dechiffrement ---
    try:
        c0 = time.process_time()
        t0 = time.perf_counter()
        blob = storage.get(obj)
        t1 = time.perf_counter()
        clair = crypto.decrypt(blob, algo, key)
        t2 = time.perf_counter()
        c1 = time.process_time()
        total = t2 - t0
        cpu = (c1 - c0) / total * 100 if total > 0 else 0.0
        ram = proc.memory_info().rss / MIB
        statut = "ok" if hashlib.sha256(clair).hexdigest() == expected_sha else "integrite_ko"  # hors chrono
        rows.append({**base, "operation": "recuperation",
                     "temps_crypto_ms": (t2 - t1) * 1000, "temps_io_ms": (t1 - t0) * 1000,
                     "temps_total_ms": total * 1000, "cpu_pct": cpu, "ram_mo": ram, "statut": statut})
    except Exception as exc:
        rows.append({**base, "operation": "recuperation", "statut": f"erreur: {str(exc)[:80]}"})
    finally:
        try:
            storage.delete(obj)  # nettoyage hors chrono
        except Exception:
            pass
    return rows


def run_benchmark(algos, sizes_mb, repetitions=30, warmup=3, seed=42, progress=None) -> pd.DataFrame:
    """Lance la campagne. progress(done, total, message) est appele apres chaque essai."""
    proc = psutil.Process()
    keys = {a: crypto.generate_key(a) for a in algos}
    files = {s: synthetic_file(s, seed) for s in sizes_mb}
    shas = {s: hashlib.sha256(d).hexdigest() for s, d in files.items()}

    # chauffe (exclue des resultats) : sur la plus petite taille, pour chaque algo
    smallest = min(sizes_mb)
    for a in algos:
        for w in range(warmup):
            _one_run(proc, a, keys[a], files[smallest], shas[smallest], -1, smallest, -1, f"bench/warmup_{a}_{w}")

    # plan d'essais, ordre melange (reproductible grace a la graine)
    plan = [(a, s, r) for s in sizes_mb for a in algos for r in range(1, repetitions + 1)]
    random.Random(seed).shuffle(plan)

    rows = []
    for i, (a, s, r) in enumerate(plan, start=1):
        rows += _one_run(proc, a, keys[a], files[s], shas[s], i, s, r, f"bench/{i}_{a}")
        if progress:
            progress(i, len(plan), f"{a} | {s} Mo | repetition {r}")
    df = pd.DataFrame(rows)
    for c in COLUMNS:
        if c not in df.columns:
            df[c] = None
    return df[COLUMNS]


def environment_info() -> dict:
    """Informations a documenter dans le rapport (CPU, AES-NI, RAM, OS, versions)."""
    import cryptography
    import numpy
    cpu_model, aes = platform.processor() or "inconnu", "inconnu"
    try:
        txt = Path("/proc/cpuinfo").read_text()
        for line in txt.splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
        aes = "oui" if " aes" in txt else "non"
    except Exception:
        pass
    return {
        "date": datetime.now().isoformat(timespec="seconds"),
        "os": f"{platform.system()} {platform.release()}",
        "cpu": cpu_model,
        "coeurs_physiques": psutil.cpu_count(logical=False),
        "coeurs_logiques": psutil.cpu_count(logical=True),
        "acceleration_aes_ni": aes,
        "ram_totale_go": round(psutil.virtual_memory().total / 1024**3, 2),
        "python": platform.python_version(),
        "cryptography": cryptography.__version__,
        "numpy": numpy.__version__,
        "pandas": pd.__version__,
        "stockage": storage.backend_name(),
        "methode_cpu_ram": "CPU = time.process_time (user+system du processus, haute resolution) / duree ; RAM = RSS du processus via psutil (MinIO exclu)",
    }


def save_results(df: pd.DataFrame, out_dir="results", params: dict | None = None) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = out / f"benchmark_{stamp}.csv"
    df.to_csv(csv_path, index=False)
    meta = {"parametres": params or {}, "environnement": environment_info()}
    (out / f"benchmark_{stamp}_env.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return csv_path


def main():
    ap = argparse.ArgumentParser(description="Campagne de mesures SecureCloud Lab")
    ap.add_argument("--algos", nargs="+", default=crypto.ALGORITHMS)
    ap.add_argument("--sizes", nargs="+", type=float, default=[1, 10, 100])
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--warmup", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    total = len(a.algos) * len(a.sizes) * a.reps
    print(f"{total} essais prevus (+ chauffe) ...")
    df = run_benchmark(a.algos, a.sizes, a.reps, a.warmup, a.seed,
                       progress=lambda i, n, m: print(f"[{i}/{n}] {m}", end="\r"))
    path = save_results(df, a.out, vars(a))
    print(f"\nTermine -> {path}")


if __name__ == "__main__":
    main()
