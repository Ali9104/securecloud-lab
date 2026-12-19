
"""Statistical correctness and visualization tests."""

import math

import pandas as pd
import pytest

from backend.encryption import Algorithm
from src import analysis, benchmark


@pytest.fixture
def measurements():
    rows = []
    run_id = 0

    durations = {
        "NONE": [10, 20, 30],
        "AES-128-GCM": [15, 25, 35],
        "AES-256-GCM": [20, 30, 40],
        "ChaCha20-Poly1305": [12, 22, 32],
    }

    for algorithm, values in durations.items():
        for repetition, total in enumerate(values, 1):
            run_id += 1

            overhead = (
                0 if algorithm == "NONE" else 28
            )

            for operation in ["depot", "recuperation"]:
                rows.append({
                    "campaign_id": "statistical-test",
                    "run_id": run_id,
                    "algorithme": algorithm,
                    "taille_octets": benchmark.MIB,
                    "taille_mo": 1.0,
                    "taille_stockee_octets": (
                        benchmark.MIB + overhead
                    ),
                    "surcout_octets": overhead,
                    "repetition": repetition,
                    "operation": operation,
                    "temps_crypto_ms": total * 0.2,
                    "temps_io_ms": total * 0.8,
                    "temps_total_ms": float(total),
                    "cpu_pct": 40.0,
                    "ram_mo": 128.0,
                    "statut": "ok",
                    "erreur": "",
                    "nettoyage_ok": True,
                })

    return pd.DataFrame(
        rows,
        columns=benchmark.COLUMNS,
    )


@pytest.fixture
def summary(measurements):
    return analysis.summarize(measurements)


def select_row(summary, algorithm="NONE"):
    return summary.loc[
        (summary["algorithme"] == algorithm)
        & (summary["operation"] == "depot")
    ].iloc[0]


def test_valid_dataframe(measurements):
    result = analysis.validate_dataframe(measurements)

    assert len(result) == 24


def test_missing_column(measurements):
    df = measurements.drop(columns=["temps_total_ms"])

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(df)


def test_duplicate_measurement(measurements):
    df = pd.concat([
        measurements,
        measurements.iloc[[0]],
    ])

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(df)


def test_unknown_algorithm(measurements):
    measurements.loc[0, "algorithme"] = "INVALID"

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(measurements)


def test_unknown_operation(measurements):
    measurements.loc[0, "operation"] = "invalid"

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(measurements)


def test_multiple_campaigns_rejected(measurements):
    measurements.loc[0, "campaign_id"] = "other"

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(measurements)


@pytest.mark.parametrize(
    "value",
    [0, -1, float("nan"), float("inf")],
)
def test_invalid_duration(measurements, value):
    measurements.loc[0, "temps_total_ms"] = value

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(measurements)


def test_inconsistent_stored_size(measurements):
    measurements.loc[0, "taille_stockee_octets"] += 1

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(measurements)


def test_inconsistent_duration(measurements):
    measurements.loc[0, "temps_io_ms"] += 5

    with pytest.raises(analysis.AnalysisError):
        analysis.validate_dataframe(measurements)


def test_summary_group_count(summary):
    assert len(summary) == 8


def test_summary_schema(summary):
    assert list(summary.columns) == analysis.SUMMARY_COLUMNS


def test_sample_count(summary):
    assert summary["n"].eq(3).all()


def test_mean(summary):
    assert select_row(summary)["moy_total_ms"] == 20


def test_median(summary):
    assert select_row(summary)["med_total_ms"] == 20


def test_standard_deviation(summary):
    assert select_row(summary)["std_total_ms"] == 10


def test_minimum(summary):
    assert select_row(summary)["min_total_ms"] == 10


def test_maximum(summary):
    assert select_row(summary)["max_total_ms"] == 30


def test_percentile_95(summary):
    assert select_row(summary)["p95_total_ms"] == pytest.approx(29)


def test_coefficient_of_variation(summary):
    assert select_row(summary)["cv_pct"] == pytest.approx(50)


def test_confidence_interval(summary):
    row = select_row(summary)

    margin = 4.3026527299 * 10 / math.sqrt(3)

    assert row["ic95_bas_ms"] == pytest.approx(
        20 - margin
    )

    assert row["ic95_haut_ms"] == pytest.approx(
        20 + margin
    )


def test_constant_confidence_interval():
    lower, upper = analysis._ci95(
        pd.Series([5.0, 5.0, 5.0])
    )

    assert lower == upper == 5.0


def test_single_sample_confidence_interval():
    lower, upper = analysis._ci95(
        pd.Series([5.0])
    )

    assert math.isnan(lower)
    assert math.isnan(upper)


def test_throughput(summary):
    expected = (
        1000 / 10
        + 1000 / 20
        + 1000 / 30
    ) / 3

    assert select_row(summary)[
        "debit_moy_mo_s"
    ] == pytest.approx(expected)


def test_baseline_overhead(summary):
    baseline = summary[
        summary["algorithme"] == "NONE"
    ]

    assert baseline["surcout_pct"].eq(0).all()


def test_aes128_temporal_overhead(summary):
    row = select_row(summary, "AES-128-GCM")

    assert row["surcout_pct"] == pytest.approx(25)


def test_aes256_temporal_overhead(summary):
    row = select_row(summary, "AES-256-GCM")

    assert row["surcout_pct"] == pytest.approx(50)


def test_missing_baseline(measurements):
    df = measurements[
        measurements["algorithme"] != "NONE"
    ]

    result = analysis.summarize(df)

    assert result["surcout_pct"].isna().all()


def test_storage_overhead(summary):
    row = select_row(summary, "AES-256-GCM")

    assert row["surcout_stockage_octets"] == 28

    assert row["surcout_stockage_pct"] == pytest.approx(
        28 / benchmark.MIB * 100
    )


def test_cpu_mean(summary):
    assert select_row(summary)["cpu_moy_pct"] == 40


def test_ram_mean(summary):
    assert select_row(summary)["ram_moy_mo"] == 128


def test_failed_operation_excluded(measurements):
    measurements.loc[0, "statut"] = "erreur"

    cleaned = analysis.clean(measurements)

    assert len(cleaned) == 23


def test_error_report(measurements):
    measurements.loc[0, "statut"] = "erreur"

    errors = analysis.error_report(measurements)

    assert len(errors) == 1


def test_cleanup_error_report(measurements):
    measurements.loc[0, "nettoyage_ok"] = False

    assert len(
        analysis.error_report(measurements)
    ) == 1


def test_all_failed_operations(measurements):
    measurements["statut"] = "erreur"

    result = analysis.summarize(measurements)

    assert result.empty
    assert list(result.columns) == analysis.SUMMARY_COLUMNS


def test_empty_dataframe():
    df = pd.DataFrame(columns=benchmark.COLUMNS)

    assert analysis.summarize(df).empty


def test_original_dataframe_unchanged(measurements):
    original = measurements.copy(deep=True)

    analysis.summarize(measurements)

    pd.testing.assert_frame_equal(
        measurements,
        original,
    )


def test_outliers_preserved(measurements):
    measurements.loc[0, "temps_total_ms"] = 1000
    measurements.loc[0, "temps_crypto_ms"] = 200
    measurements.loc[0, "temps_io_ms"] = 800

    result = analysis.summarize(measurements)

    row = select_row(result)

    assert row["n"] == 3
    assert row["max_total_ms"] == 1000


def test_distribution_figure(measurements):
    figure = analysis.fig_distribution(measurements)

    assert len(figure.data) > 0


@pytest.mark.parametrize(
    "function",
    [
        analysis.fig_debit,
        analysis.fig_surcout,
        analysis.fig_decomposition,
        analysis.fig_cpu,
        analysis.fig_ram,
        analysis.fig_confidence_intervals,
        analysis.fig_storage_overhead,
    ],
)
def test_summary_figures(summary, function):
    figure = function(summary)

    assert len(figure.data) > 0


def test_export_statistics(measurements, tmp_path):
    exported = analysis.save_figures(
        measurements,
        tmp_path,
    )

    assert len(exported) == 10

    for path in exported.values():
        assert path.exists()
        assert path.stat().st_size > 0

    result = pd.read_csv(
        exported["statistics"]
    )

    assert len(result) == 8


def test_export_all_failed(measurements, tmp_path):
    measurements["statut"] = "erreur"

    exported = analysis.save_figures(
        measurements,
        tmp_path,
    )

    assert set(exported) == {
        "statistics",
        "errors",
    }

    errors = pd.read_csv(exported["errors"])

    assert len(errors) == 24
