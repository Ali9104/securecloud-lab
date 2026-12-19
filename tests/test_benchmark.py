
"""Automated tests for the experimental benchmark."""

import hashlib
import json

from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pandas as pd
import pytest

from backend.config import settings
from backend.storage import CloudStorage, StorageError

from src import benchmark


@pytest.fixture(scope="module")
def storage():
    config = replace(
        settings,
        minio_bucket=f"securecloud-bench-{uuid4().hex[:12]}",
    )

    instance = CloudStorage(config)

    try:
        yield instance

    finally:
        for obj in instance.list_files():
            instance.delete(obj["object_name"])

        instance.client.remove_bucket(instance.bucket)


@pytest.fixture
def runner(storage):
    instance = benchmark.BenchmarkRunner(storage)

    try:
        yield instance

    finally:
        for obj in storage.list_files():
            storage.delete(obj["object_name"])


@pytest.fixture(scope="module")
def campaign(storage):
    return benchmark.run_benchmark(
        benchmark.ALGORITHMS,
        [0.05, 0.1],
        repetitions=3,
        warmup=1,
        seed=42,
        storage=storage,
    )


def test_campaign_row_count(campaign):
    assert len(campaign) == 48


def test_campaign_schema(campaign):
    assert list(campaign.columns) == benchmark.COLUMNS


def test_all_operations_successful(campaign):
    assert campaign["statut"].eq("ok").all()


def test_all_algorithms_present(campaign):
    assert set(campaign["algorithme"]) == set(
        benchmark.ALGORITHMS
    )


def test_both_operations_present(campaign):
    assert set(campaign["operation"]) == {
        "depot",
        "recuperation",
    }


def test_two_rows_per_trial(campaign):
    counts = campaign.groupby("run_id").size()

    assert counts.eq(2).all()


def test_balanced_experimental_design(campaign):
    counts = campaign.groupby([
        "algorithme",
        "taille_mo",
        "operation",
    ]).size()

    assert len(counts) == 16
    assert counts.eq(3).all()


def test_warmup_excluded(campaign):
    assert campaign["run_id"].gt(0).all()
    assert campaign["repetition"].gt(0).all()


def test_unique_measurements(campaign):
    assert not campaign.duplicated([
        "campaign_id",
        "run_id",
        "operation",
    ]).any()


def test_single_campaign_identifier(campaign):
    assert campaign["campaign_id"].nunique() == 1


def test_positive_total_duration(campaign):
    assert campaign["temps_total_ms"].gt(0).all()


def test_non_negative_metrics(campaign):
    columns = [
        "temps_crypto_ms",
        "temps_io_ms",
        "cpu_pct",
        "ram_mo",
    ]

    assert campaign[columns].ge(0).all().all()


def test_duration_decomposition(campaign):
    expected = (
        campaign["temps_crypto_ms"]
        + campaign["temps_io_ms"]
    )

    assert (
        campaign["temps_total_ms"] - expected
    ).abs().max() < 1e-6


def test_baseline_storage_overhead(campaign):
    baseline = campaign[
        campaign["algorithme"] == "NONE"
    ]

    assert baseline["surcout_octets"].eq(0).all()


@pytest.mark.parametrize(
    "algorithm",
    ["AES-128-GCM", "AES-256-GCM", "ChaCha20-Poly1305"],
)
def test_encrypted_storage_overhead(campaign, algorithm):
    rows = campaign[
        campaign["algorithme"] == algorithm
    ]

    assert rows["surcout_octets"].eq(28).all()


def test_stored_size_consistency(campaign):
    expected = (
        campaign["taille_octets"]
        + campaign["surcout_octets"]
    )

    assert campaign["taille_stockee_octets"].eq(
        expected
    ).all()


def test_cleanup_successful(campaign, storage):
    assert campaign["nettoyage_ok"].all()
    assert storage.list_files() == []


def test_reproducible_data():
    first = benchmark.synthetic_file(0.1, 42)
    second = benchmark.synthetic_file(0.1, 42)

    assert first == second


def test_different_seeds():
    assert (
        benchmark.synthetic_file(0.1, 42)
        != benchmark.synthetic_file(0.1, 43)
    )


def test_exact_synthetic_file_size():
    data = benchmark.synthetic_file(1, 42)

    assert len(data) == benchmark.MIB


@pytest.mark.parametrize(
    "size",
    [0, -1, float("nan"), float("inf"), 101, True],
)
def test_invalid_synthetic_size(size):
    with pytest.raises(benchmark.BenchmarkValidationError):
        benchmark.synthetic_file(size, 42)


@pytest.mark.parametrize(
    "algorithms,sizes,reps,warmup,seed",
    [
        ([], [1], 3, 0, 42),
        (["INVALID"], [1], 3, 0, 42),
        (["NONE", "NONE"], [1], 3, 0, 42),
        (["NONE"], [], 3, 0, 42),
        (["NONE"], [1, 1], 3, 0, 42),
        (["NONE"], [-1], 3, 0, 42),
        (["NONE"], [1], 0, 0, 42),
        (["NONE"], [1], 101, 0, 42),
        (["NONE"], [1], 3, -1, 42),
        (["NONE"], [1], 3, 11, 42),
        (["NONE"], [1], 3, 0, "42"),
    ],
)
def test_invalid_campaign_parameters(
    algorithms,
    sizes,
    reps,
    warmup,
    seed,
):
    with pytest.raises(benchmark.BenchmarkValidationError):
        benchmark.BenchmarkRunner._validate_parameters(
            algorithms,
            sizes,
            reps,
            warmup,
            seed,
        )


def test_reproducible_experimental_order(runner):
    args = (
        ["NONE", "AES-256-GCM"],
        [0.01, 0.02],
    )

    first = runner.run(
        *args,
        repetitions=2,
        warmup=0,
        seed=42,
    )

    second = runner.run(
        *args,
        repetitions=2,
        warmup=0,
        seed=42,
    )

    columns = [
        "run_id",
        "algorithme",
        "taille_mo",
        "repetition",
        "operation",
    ]

    pd.testing.assert_frame_equal(
        first[columns],
        second[columns],
    )

    assert (
        first["campaign_id"].iloc[0]
        != second["campaign_id"].iloc[0]
    )


def test_progress_callback(runner):
    callback = Mock()

    runner.run(
        ["NONE"],
        [0.01],
        repetitions=3,
        warmup=0,
        progress=callback,
    )

    assert callback.call_count == 3

    assert callback.call_args.args[:2] == (3, 3)


def test_upload_failure_preserves_two_rows(
    runner,
    monkeypatch,
):
    monkeypatch.setattr(
        runner.storage,
        "upload",
        Mock(side_effect=StorageError("Injected failure")),
    )

    df = runner.run(
        ["AES-256-GCM"],
        [0.01],
        repetitions=1,
        warmup=0,
    )

    assert len(df) == 2

    assert df["statut"].tolist() == [
        "erreur",
        "non_execute",
    ]


def test_download_failure_reported(runner, monkeypatch):
    monkeypatch.setattr(
        runner.storage,
        "download",
        Mock(side_effect=StorageError("Injected failure")),
    )

    df = runner.run(
        ["AES-256-GCM"],
        [0.01],
        repetitions=1,
        warmup=0,
    )

    assert df["statut"].tolist() == [
        "ok",
        "erreur",
    ]

    assert df["nettoyage_ok"].all()
    assert runner.storage.list_files() == []


def test_warmup_failure_aborts_campaign(
    runner,
    monkeypatch,
):
    monkeypatch.setattr(
        runner.storage,
        "upload",
        Mock(side_effect=StorageError("Injected failure")),
    )

    with pytest.raises(benchmark.BenchmarkError):
        runner.run(
            ["NONE"],
            [0.01],
            repetitions=1,
            warmup=1,
        )


def test_cleanup_failure_reported(runner, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(
            runner.storage,
            "delete",
            Mock(side_effect=StorageError("Injected failure")),
        )

        df = runner.run(
            ["AES-256-GCM"],
            [0.01],
            repetitions=1,
            warmup=0,
        )

        assert not df["nettoyage_ok"].any()


def test_environment_information():
    info = benchmark.environment_info()

    required = {
        "os",
        "cpu",
        "python",
        "cryptography",
        "ram_totale_gio",
        "stockage",
        "methode_cpu",
        "methode_ram",
    }

    assert required.issubset(info)
    assert info["stockage"] == "MinIO"


def test_campaign_metadata(campaign):
    params = campaign.attrs["parameters"]

    assert params["seed"] == 42
    assert params["repetitions"] == 3
    assert params["warmup_per_configuration"] == 1


def test_csv_export(campaign, tmp_path):
    path = benchmark.save_results(campaign, tmp_path)

    assert path.exists()

    loaded = pd.read_csv(path)

    assert len(loaded) == len(campaign)
    assert list(loaded.columns) == benchmark.COLUMNS


def test_json_export(campaign, tmp_path):
    path = benchmark.save_results(campaign, tmp_path)

    metadata_path = path.with_name(
        f"{path.stem}_env.json"
    )

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    assert metadata["nombre_lignes"] == 48
    assert metadata["nombre_essais"] == 24
    assert metadata["nettoyage_complet"] is True

    assert metadata["csv_sha256"] == hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def test_unique_export_paths(campaign, tmp_path):
    first = benchmark.save_results(campaign, tmp_path)
    second = benchmark.save_results(campaign, tmp_path)

    assert first != second
    assert first.exists()
    assert second.exists()


def test_empty_export_rejected(tmp_path):
    with pytest.raises(benchmark.BenchmarkError):
        benchmark.save_results(
            pd.DataFrame(columns=benchmark.COLUMNS),
            tmp_path,
        )
