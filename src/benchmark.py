
"""Reproducible cryptographic and cloud-storage benchmarks."""

import argparse
import hashlib
import json
import math
import platform
import random
import time

from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

import pandas as pd
import psutil

from backend.config import settings
from backend.encryption import (
    Algorithm,
    EncryptionError,
    DecryptionError,
    generate_key,
    encrypt,
    decrypt,
)
from backend.storage import CloudStorage, StorageError


MIB = 1024 * 1024
BASE_DIR = Path(__file__).resolve().parent.parent

ALGORITHMS = tuple(a.value for a in Algorithm)

COLUMNS = [
    "campaign_id",
    "run_id",
    "algorithme",
    "taille_octets",
    "taille_mo",
    "taille_stockee_octets",
    "surcout_octets",
    "repetition",
    "operation",
    "temps_crypto_ms",
    "temps_io_ms",
    "temps_total_ms",
    "cpu_pct",
    "ram_mo",
    "statut",
    "erreur",
    "nettoyage_ok",
]


class BenchmarkError(Exception):
    """Base exception for experimental campaigns."""


class BenchmarkValidationError(BenchmarkError):
    """Invalid experimental configuration."""


def synthetic_file(size_mb: float, seed: int) -> bytes:
    """Generate reproducible, non-confidential experimental data."""

    if (
        isinstance(size_mb, bool)
        or not isinstance(size_mb, (int, float))
        or not math.isfinite(size_mb)
        or size_mb <= 0
    ):
        raise BenchmarkValidationError(
            "Invalid synthetic file size"
        )

    size_bytes = int(size_mb * MIB)

    if not 1 <= size_bytes <= settings.max_file_size_bytes:
        raise BenchmarkValidationError(
            "Synthetic file size exceeds allowed limits"
        )

    generator = random.Random(
        f"{seed}:{size_bytes}"
    )

    return generator.randbytes(size_bytes)


class BenchmarkRunner:
    """Execute sequential experiments against real MinIO storage."""

    def __init__(
        self,
        storage: CloudStorage | None = None,
    ) -> None:

        self.storage = (
            storage if storage is not None
            else CloudStorage(settings)
        )

        self.process = psutil.Process()

    @staticmethod
    def _validate_parameters(
        algos,
        sizes_mb,
        repetitions,
        warmup,
        seed,
    ):
        try:
            algorithms = [
                Algorithm(algo)
                for algo in algos
            ]

            sizes = [
                float(size)
                for size in sizes_mb
            ]

        except (TypeError, ValueError) as exc:
            raise BenchmarkValidationError(
                "Invalid algorithms or file sizes"
            ) from exc

        if not algorithms or not sizes:
            raise BenchmarkValidationError(
                "At least one algorithm and size are required"
            )

        if len(set(algorithms)) != len(algorithms):
            raise BenchmarkValidationError(
                "Duplicate algorithms"
            )

        if len(set(sizes)) != len(sizes):
            raise BenchmarkValidationError(
                "Duplicate file sizes"
            )

        for size in sizes:
            if (
                not math.isfinite(size)
                or size < 1 / MIB
                or size > settings.max_file_size_mb
            ):
                raise BenchmarkValidationError(
                    "Invalid file size"
                )

        if type(repetitions) is not int or not 1 <= repetitions <= 100:
            raise BenchmarkValidationError(
                "Repetitions must be between 1 and 100"
            )

        if type(warmup) is not int or not 0 <= warmup <= 10:
            raise BenchmarkValidationError(
                "Warmup must be between 0 and 10"
            )

        if type(seed) is not int:
            raise BenchmarkValidationError(
                "Seed must be an integer"
            )

        return algorithms, sizes

    @staticmethod
    def _metrics(
        crypto_seconds: float,
        io_seconds: float,
        total_seconds: float,
        cpu_seconds: float,
        rss_bytes: int,
    ) -> dict:

        return {
            "temps_crypto_ms": crypto_seconds * 1000,
            "temps_io_ms": io_seconds * 1000,
            "temps_total_ms": total_seconds * 1000,
            "cpu_pct": (
                cpu_seconds / total_seconds * 100
                if total_seconds > 0 else 0.0
            ),
            "ram_mo": rss_bytes / MIB,
        }

    def _one_run(
        self,
        campaign_id: str,
        run_id: int,
        algorithm: Algorithm,
        data: bytes,
        expected_sha: str,
        size_mb: float,
        repetition: int,
        object_name: str,
    ) -> list[dict]:

        base = {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "algorithme": algorithm.value,
            "taille_octets": len(data),
            "taille_mo": size_mb,
            "repetition": repetition,
        }

        upload_row = {
            **base,
            "operation": "depot",
            "statut": "non_execute",
            "erreur": "",
        }

        download_row = {
            **base,
            "operation": "recuperation",
            "statut": "non_execute",
            "erreur": "",
        }

        rows = [upload_row, download_row]

        key = generate_key(algorithm)

        aad = (
            f"securecloud:benchmark:v1:{object_name}:"
            f"{algorithm.value}"
        ).encode("utf-8")

        upload_attempted = False
        cleanup_ok = True

        try:
            # Upload: encryption followed by MinIO transfer.
            try:
                cpu_start = time.process_time_ns()
                start = time.perf_counter_ns()

                blob = encrypt(
                    data,
                    key,
                    algorithm,
                    aad=aad,
                )

                crypto_end = time.perf_counter_ns()

                upload_attempted = True

                self.storage.upload(
                    object_name,
                    blob,
                )

                end = time.perf_counter_ns()
                cpu_end = time.process_time_ns()

                rss = self.process.memory_info().rss
                stored_size = len(blob)

                for row in rows:
                    row["taille_stockee_octets"] = stored_size
                    row["surcout_octets"] = (
                        stored_size - len(data)
                    )

                upload_row.update(
                    self._metrics(
                        (crypto_end - start) / 1e9,
                        (end - crypto_end) / 1e9,
                        (end - start) / 1e9,
                        (cpu_end - cpu_start) / 1e9,
                        rss,
                    )
                )

                upload_row["statut"] = "ok"

                del blob

            except (EncryptionError, StorageError) as exc:
                upload_row["statut"] = "erreur"
                upload_row["erreur"] = type(exc).__name__

                download_row["erreur"] = (
                    "Upload failed"
                )

                return rows

            # Download: MinIO transfer followed by decryption.
            try:
                cpu_start = time.process_time_ns()
                start = time.perf_counter_ns()

                blob = self.storage.download(
                    object_name
                )

                io_end = time.perf_counter_ns()

                restored = decrypt(
                    blob,
                    key,
                    algorithm,
                    aad=aad,
                )

                end = time.perf_counter_ns()
                cpu_end = time.process_time_ns()

                rss = self.process.memory_info().rss

                download_row.update(
                    self._metrics(
                        (end - io_end) / 1e9,
                        (io_end - start) / 1e9,
                        (end - start) / 1e9,
                        (cpu_end - cpu_start) / 1e9,
                        rss,
                    )
                )

                # Integrity verification outside timed operations.
                integrity_ok = (
                    len(restored) == len(data)
                    and hashlib.sha256(
                        restored
                    ).hexdigest() == expected_sha
                )

                download_row["statut"] = (
                    "ok" if integrity_ok
                    else "integrite_ko"
                )

                if not integrity_ok:
                    download_row["erreur"] = (
                        "SHA-256 or size mismatch"
                    )

                del blob, restored

            except DecryptionError as exc:
                download_row["statut"] = "integrite_ko"
                download_row["erreur"] = type(exc).__name__

            except StorageError as exc:
                download_row["statut"] = "erreur"
                download_row["erreur"] = type(exc).__name__

        finally:
            if upload_attempted:
                try:
                    self.storage.delete(object_name)

                except StorageError:
                    cleanup_ok = False

            for row in rows:
                row["nettoyage_ok"] = cleanup_ok

        return rows

    def run(
        self,
        algos,
        sizes_mb,
        repetitions=30,
        warmup=3,
        seed=42,
        progress=None,
    ) -> pd.DataFrame:

        algorithms, sizes = self._validate_parameters(
            algos,
            sizes_mb,
            repetitions,
            warmup,
            seed,
        )

        campaign_id = uuid4().hex

        # Dataset preparation outside measurements.
        files = {
            size: synthetic_file(size, seed)
            for size in sizes
        }

        fingerprints = {
            size: hashlib.sha256(data).hexdigest()
            for size, data in files.items()
        }

        # Warmup for every algorithm/size configuration.
        for algorithm in algorithms:
            for size in sizes:
                for _ in range(warmup):
                    rows = self._one_run(
                        campaign_id=campaign_id,
                        run_id=-1,
                        algorithm=algorithm,
                        data=files[size],
                        expected_sha=fingerprints[size],
                        size_mb=size,
                        repetition=-1,
                        object_name=(
                            f"bench/{campaign_id}/"
                            f"warmup/{uuid4().hex}"
                        ),
                    )

                    if any(
                        row["statut"] != "ok"
                        or not row["nettoyage_ok"]
                        for row in rows
                    ):
                        raise BenchmarkError(
                            "Warmup failed for "
                            f"{algorithm.value}, {size} MiB"
                        )

        plan = [
            (algorithm, size, repetition)
            for algorithm in algorithms
            for size in sizes
            for repetition in range(1, repetitions + 1)
        ]

        random.Random(seed).shuffle(plan)

        results = []

        for index, (algorithm, size, repetition) in enumerate(
            plan,
            start=1,
        ):
            rows = self._one_run(
                campaign_id=campaign_id,
                run_id=index,
                algorithm=algorithm,
                data=files[size],
                expected_sha=fingerprints[size],
                size_mb=size,
                repetition=repetition,
                object_name=(
                    f"bench/{campaign_id}/{index}"
                ),
            )

            results.extend(rows)

            if progress is not None:
                progress(
                    index,
                    len(plan),
                    f"{algorithm.value} | "
                    f"{size:g} Mio | "
                    f"repetition {repetition}",
                )

        df = pd.DataFrame(
            results,
            columns=COLUMNS,
        )

        df.attrs["environment"] = environment_info()

        df.attrs["parameters"] = {
            "algos": [a.value for a in algorithms],
            "sizes_mb": sizes,
            "repetitions": repetitions,
            "warmup_per_configuration": warmup,
            "seed": seed,
            "campaign_id": campaign_id,
        }

        return df


def run_benchmark(
    algos,
    sizes_mb,
    repetitions=30,
    warmup=3,
    seed=42,
    progress=None,
    *,
    storage=None,
) -> pd.DataFrame:

    runner = BenchmarkRunner(storage=storage)

    return runner.run(
        algos,
        sizes_mb,
        repetitions,
        warmup,
        seed,
        progress,
    )


def environment_info() -> dict:
    """Record the experimental client environment."""

    cpu_model = (
        platform.processor()
        or platform.machine()
        or "unknown"
    )

    aes_ni = "unknown"

    if platform.system() == "Linux":
        try:
            cpu_info = Path(
                "/proc/cpuinfo"
            ).read_text(encoding="utf-8")

            for line in cpu_info.splitlines():
                if line.startswith("model name"):
                    cpu_model = line.split(
                        ":", 1
                    )[1].strip()
                    break

            flags = [
                line.split(":", 1)[1].split()
                for line in cpu_info.splitlines()
                if line.startswith("flags")
            ]

            if flags:
                aes_ni = (
                    "yes" if "aes" in flags[0]
                    else "no"
                )

        except OSError:
            pass

    return {
        "date_utc": datetime.now(
            timezone.utc
        ).isoformat(),

        "os": platform.platform(),
        "architecture": platform.machine(),
        "cpu": cpu_model,

        "coeurs_physiques": psutil.cpu_count(
            logical=False
        ),

        "coeurs_logiques": psutil.cpu_count(
            logical=True
        ),

        "acceleration_aes_ni": aes_ni,

        "ram_totale_gio": round(
            psutil.virtual_memory().total / 1024**3,
            2,
        ),

        "python": platform.python_version(),
        "cryptography": version("cryptography"),
        "numpy": version("numpy"),
        "pandas": version("pandas"),
        "psutil": version("psutil"),
        "minio_sdk": version("minio"),

        "stockage": "MinIO",

        "methode_temps": (
            "perf_counter_ns; crypto and object transfer"
        ),

        "methode_cpu": (
            "Process CPU time / elapsed time * 100; "
            "100 percent represents one logical CPU"
        ),

        "methode_ram": (
            "Instantaneous process RSS after each operation; "
            "not peak memory; MinIO excluded"
        ),

        "methode_integrite": (
            "SHA-256 and original size, outside timing"
        ),

        "methode_chauffe": (
            "Warmup per algorithm and file size"
        ),

        "gestion_cles": (
            "Fresh key per encrypted trial; "
            "key generation outside timing"
        ),
    }


def save_results(
    df: pd.DataFrame,
    out_dir="results",
    params: dict | None = None,
) -> Path:

    if df.empty:
        raise BenchmarkError(
            "Cannot export an empty campaign"
        )

    out = Path(out_dir)

    if not out.is_absolute():
        out = BASE_DIR / out

    out.mkdir(
        parents=True,
        exist_ok=True,
    )

    stamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    identifier = uuid4().hex[:8]

    stem = f"benchmark_{stamp}_{identifier}"

    csv_path = out / f"{stem}.csv"
    json_path = out / f"{stem}_env.json"

    df.to_csv(
        csv_path,
        index=False,
        encoding="utf-8",
    )

    metadata = {
        "parametres": (
            df.attrs.get("parameters", {})
        ),

        "parametres_interface": params or {},

        "environnement": df.attrs.get(
            "environment",
            environment_info(),
        ),

        "nombre_lignes": len(df),

        "nombre_essais": int(
            df["run_id"].nunique()
        ),

        "statuts": {
            str(status): int(count)
            for status, count in
            df["statut"].value_counts().items()
        },

        "nettoyage_complet": bool(
            df["nettoyage_ok"].all()
        ),

        "csv_sha256": hashlib.sha256(
            csv_path.read_bytes()
        ).hexdigest(),
    }

    json_path.write_text(
        json.dumps(
            metadata,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return csv_path


def main():
    parser = argparse.ArgumentParser(
        description="SecureCloud Lab benchmark"
    )

    parser.add_argument(
        "--algos",
        nargs="+",
        choices=ALGORITHMS,
        default=list(ALGORITHMS),
    )

    parser.add_argument(
        "--sizes",
        nargs="+",
        type=float,
        default=[1, 10, 100],
    )

    parser.add_argument(
        "--reps",
        type=int,
        default=30,
    )

    parser.add_argument(
        "--warmup",
        type=int,
        default=3,
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=42,
    )

    parser.add_argument(
        "--out",
        default="results",
    )

    args = parser.parse_args()

    try:
        df = run_benchmark(
            args.algos,
            args.sizes,
            args.reps,
            args.warmup,
            args.seed,
            progress=lambda i, n, message: print(
                f"[{i}/{n}] {message}"
            ),
        )

        path = save_results(
            df,
            args.out,
        )

    except (BenchmarkError, StorageError) as exc:
        parser.exit(
            1,
            f"Benchmark failed: {exc}\n",
        )

    print(f"\nResults: {path}")

    print(
        df["statut"].value_counts().to_string()
    )

    if (
        not df["statut"].eq("ok").all()
        or not df["nettoyage_ok"].all()
    ):
        parser.exit(
            1,
            "Campaign completed with errors.\n",
        )


if __name__ == "__main__":
    main()
