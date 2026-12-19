
"""Statistical analysis and visualization of experimental campaigns."""

import argparse
import math

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px

from scipy import stats

from backend.encryption import Algorithm
from src.benchmark import COLUMNS, MIB


REF = Algorithm.NONE.value

ALGORITHM_ORDER = [
    algorithm.value
    for algorithm in Algorithm
]

OPERATION_ORDER = [
    "depot",
    "recuperation",
]

COLORS = {
    "NONE": "#64748b",
    "AES-128-GCM": "#2563eb",
    "AES-256-GCM": "#16a34a",
    "ChaCha20-Poly1305": "#9333ea",
}

NUMERIC_COLUMNS = [
    "taille_octets",
    "taille_mo",
    "taille_stockee_octets",
    "surcout_octets",
    "temps_crypto_ms",
    "temps_io_ms",
    "temps_total_ms",
    "cpu_pct",
    "ram_mo",
]

SUMMARY_COLUMNS = [
    "algorithme",
    "taille_mo",
    "operation",
    "n",
    "moy_total_ms",
    "med_total_ms",
    "std_total_ms",
    "min_total_ms",
    "max_total_ms",
    "p95_total_ms",
    "ic95_bas_ms",
    "ic95_haut_ms",
    "cv_pct",
    "moy_crypto_ms",
    "moy_io_ms",
    "debit_moy_mo_s",
    "cpu_moy_pct",
    "ram_moy_mo",
    "surcout_stockage_octets",
    "surcout_stockage_pct",
    "surcout_pct",
]


class AnalysisError(Exception):
    """Invalid or inconsistent experimental data."""


def validate_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Validate the benchmark schema and successful measurements."""

    if not isinstance(df, pd.DataFrame):
        raise AnalysisError(
            "Expected a pandas DataFrame"
        )

    missing = set(COLUMNS) - set(df.columns)

    if missing:
        raise AnalysisError(
            "Missing columns: "
            + ", ".join(sorted(missing))
        )

    data = df.copy()

    if data.empty:
        return data

    if not data["algorithme"].isin(
        ALGORITHM_ORDER
    ).all():
        raise AnalysisError(
            "Unknown encryption algorithm"
        )

    if not data["operation"].isin(
        OPERATION_ORDER
    ).all():
        raise AnalysisError(
            "Unknown benchmark operation"
        )

    if data["statut"].isna().any():
        raise AnalysisError(
            "Missing operation status"
        )

    if data.duplicated(
        subset=[
            "campaign_id",
            "run_id",
            "operation",
        ]
    ).any():
        raise AnalysisError(
            "Duplicate experimental measurements"
        )

    if data["campaign_id"].nunique() != 1:
        raise AnalysisError(
            "Analyze one campaign at a time"
        )

    for column in NUMERIC_COLUMNS:
        data[column] = pd.to_numeric(
            data[column],
            errors="coerce",
        )

    successful = data[
        data["statut"] == "ok"
    ]

    if not successful.empty:
        values = successful[
            NUMERIC_COLUMNS
        ].to_numpy(dtype=float)

        if not np.isfinite(values).all():
            raise AnalysisError(
                "Invalid numeric measurement"
            )

        if (values < 0).any():
            raise AnalysisError(
                "Negative experimental measurement"
            )

        if (
            successful["temps_total_ms"] <= 0
        ).any():
            raise AnalysisError(
                "Total duration must be positive"
            )

        if (
            successful["taille_octets"] <= 0
        ).any():
            raise AnalysisError(
                "File size must be positive"
            )

        expected_size = (
            successful["taille_octets"]
            + successful["surcout_octets"]
        )

        if not np.allclose(
            successful["taille_stockee_octets"],
            expected_size,
            rtol=0,
            atol=0,
        ):
            raise AnalysisError(
                "Inconsistent stored file size"
            )

        expected_duration = (
            successful["temps_crypto_ms"]
            + successful["temps_io_ms"]
        )

        if not np.allclose(
            successful["temps_total_ms"],
            expected_duration,
            rtol=1e-6,
            atol=1e-6,
        ):
            raise AnalysisError(
                "Inconsistent operation duration"
            )

    return data


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Keep valid measurements without removing outliers."""

    data = validate_dataframe(df)

    successful = data[
        data["statut"] == "ok"
    ].copy()

    successful["debit_mo_s"] = (
        successful["taille_octets"] / MIB
    ) / (
        successful["temps_total_ms"] / 1000
    )

    successful["surcout_stockage_pct"] = (
        successful["surcout_octets"]
        / successful["taille_octets"]
        * 100
    )

    return successful


def error_report(df: pd.DataFrame) -> pd.DataFrame:
    """Return failed operations and incomplete cleanups."""

    data = validate_dataframe(df)

    cleanup_ok = (
        data["nettoyage_ok"]
        .astype(str)
        .str.lower()
        .eq("true")
    )

    return data.loc[
        data["statut"].ne("ok")
        | ~cleanup_ok
    ].copy()


def _ci95(series: pd.Series) -> tuple[float, float]:
    """Compute a Student-t confidence interval."""

    values = series.dropna().astype(float)

    n = len(values)

    if n < 2:
        return math.nan, math.nan

    mean = float(values.mean())
    standard_error = float(stats.sem(values))

    if standard_error == 0:
        return mean, mean

    margin = float(
        stats.t.ppf(0.975, df=n - 1)
        * standard_error
    )

    return mean - margin, mean + margin


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    """Compute descriptive statistics by configuration."""

    successful = clean(df)

    if successful.empty:
        return pd.DataFrame(
            columns=SUMMARY_COLUMNS
        )

    rows = []

    groups = successful.groupby(
        [
            "algorithme",
            "taille_mo",
            "operation",
        ],
        sort=True,
    )

    for (algorithm, size, operation), group in groups:

        durations = group["temps_total_ms"]

        mean = float(durations.mean())
        std = float(durations.std(ddof=1))

        lower, upper = _ci95(durations)

        rows.append({
            "algorithme": algorithm,
            "taille_mo": size,
            "operation": operation,

            "n": len(group),

            "moy_total_ms": mean,
            "med_total_ms": durations.median(),
            "std_total_ms": std,

            "min_total_ms": durations.min(),
            "max_total_ms": durations.max(),

            "p95_total_ms": durations.quantile(0.95),

            "ic95_bas_ms": lower,
            "ic95_haut_ms": upper,

            "cv_pct": (
                std / mean * 100
                if mean > 0 else math.nan
            ),

            "moy_crypto_ms": group[
                "temps_crypto_ms"
            ].mean(),

            "moy_io_ms": group[
                "temps_io_ms"
            ].mean(),

            "debit_moy_mo_s": group[
                "debit_mo_s"
            ].mean(),

            "cpu_moy_pct": group[
                "cpu_pct"
            ].mean(),

            "ram_moy_mo": group[
                "ram_mo"
            ].mean(),

            "surcout_stockage_octets": group[
                "surcout_octets"
            ].mean(),

            "surcout_stockage_pct": group[
                "surcout_stockage_pct"
            ].mean(),
        })

    summary = pd.DataFrame(rows)

    reference = (
        summary.loc[
            summary["algorithme"] == REF,
            [
                "taille_mo",
                "operation",
                "moy_total_ms",
            ],
        ]
        .rename(columns={
            "moy_total_ms": "reference_ms"
        })
    )

    summary = summary.merge(
        reference,
        on=["taille_mo", "operation"],
        how="left",
        validate="many_to_one",
    )

    summary["surcout_pct"] = (
        summary["moy_total_ms"]
        / summary["reference_ms"]
        - 1
    ) * 100

    summary = summary.drop(
        columns=["reference_ms"]
    )

    summary["algorithme"] = pd.Categorical(
        summary["algorithme"],
        categories=ALGORITHM_ORDER,
        ordered=True,
    )

    summary["operation"] = pd.Categorical(
        summary["operation"],
        categories=OPERATION_ORDER,
        ordered=True,
    )

    summary = summary.sort_values(
        [
            "taille_mo",
            "operation",
            "algorithme",
        ]
    ).reset_index(drop=True)

    return summary[SUMMARY_COLUMNS]


def _prepare_plot(data: pd.DataFrame) -> pd.DataFrame:
    """Prepare readable file-size labels."""

    result = data.copy()

    result["taille_label"] = result[
        "taille_mo"
    ].map(
        lambda size: f"{size:g} Mio"
    )

    return result


def _plot_options(data: pd.DataFrame) -> dict:

    sizes = sorted(
        data["taille_mo"].unique()
    )

    return {
        "template": "plotly_white",

        "color_discrete_map": COLORS,

        "category_orders": {
            "algorithme": ALGORITHM_ORDER,
            "operation": OPERATION_ORDER,
            "taille_label": [
                f"{size:g} Mio"
                for size in sizes
            ],
        },
    }


def _style_figure(fig):
    """Apply a consistent scientific presentation."""

    fig.update_layout(
        font=dict(size=13),
        legend_title_text="Algorithme",
        margin=dict(
            l=50,
            r=25,
            t=75,
            b=50,
        ),
    )

    fig.for_each_annotation(
        lambda annotation: annotation.update(
            text=annotation.text.replace(
                "operation=", ""
            )
        )
    )

    return fig


def fig_distribution(df: pd.DataFrame):

    data = _prepare_plot(clean(df))

    fig = px.box(
        data,
        x="taille_label",
        y="temps_total_ms",
        color="algorithme",
        facet_col="operation",
        log_y=True,
        points="outliers",

        labels={
            "taille_label": "Taille du fichier",
            "temps_total_ms": "Temps total (ms)",
        },

        title="Distribution des temps (echelle logarithmique)",

        **_plot_options(data),
    )

    return _style_figure(fig)


def fig_debit(summary: pd.DataFrame):

    data = _prepare_plot(summary)

    fig = px.bar(
        data,
        x="taille_label",
        y="debit_moy_mo_s",
        color="algorithme",
        barmode="group",
        facet_col="operation",

        labels={
            "taille_label": "Taille du fichier",
            "debit_moy_mo_s": "Debit moyen (Mio/s)",
        },

        title="Debit moyen : chiffrement et transfert",

        **_plot_options(data),
    )

    return _style_figure(fig)


def fig_surcout(summary: pd.DataFrame):

    data = _prepare_plot(
        summary.loc[
            summary["algorithme"] != REF
        ]
    )

    fig = px.bar(
        data,
        x="taille_label",
        y="surcout_pct",
        color="algorithme",
        barmode="group",
        facet_col="operation",

        labels={
            "taille_label": "Taille du fichier",
            "surcout_pct": "Surcout temporel (%)",
        },

        title="Surcout temporel relatif a NONE",

        **_plot_options(data),
    )

    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="#64748b",
    )

    return _style_figure(fig)


def fig_decomposition(summary: pd.DataFrame):

    data = summary.melt(
        id_vars=[
            "algorithme",
            "taille_mo",
            "operation",
        ],

        value_vars=[
            "moy_crypto_ms",
            "moy_io_ms",
        ],

        var_name="composante",
        value_name="temps_ms",
    )

    data["composante"] = data[
        "composante"
    ].map({
        "moy_crypto_ms": "Cryptographie",
        "moy_io_ms": "Transfert MinIO",
    })

    data["configuration"] = (
        data["algorithme"].astype(str)
        + " | "
        + data["taille_mo"].map(
            lambda size: f"{size:g} Mio"
        )
    )

    fig = px.bar(
        data,
        x="configuration",
        y="temps_ms",
        color="composante",
        facet_row="operation",
        barmode="stack",
        template="plotly_white",

        color_discrete_map={
            "Cryptographie": "#2563eb",
            "Transfert MinIO": "#16a34a",
        },

        labels={
            "configuration": "Configuration",
            "temps_ms": "Temps moyen (ms)",
        },

        title="Decomposition du temps total",
    )

    fig.update_xaxes(tickangle=-35)

    fig = _style_figure(fig)

    fig.update_layout(
        legend_title_text="Composante"
    )

    return fig


def fig_cpu(summary: pd.DataFrame):

    data = _prepare_plot(summary)

    fig = px.bar(
        data,
        x="taille_label",
        y="cpu_moy_pct",
        color="algorithme",
        barmode="group",
        facet_col="operation",

        labels={
            "taille_label": "Taille du fichier",
            "cpu_moy_pct": "CPU moyen (%)",
        },

        title="Utilisation CPU du processus Python",

        **_plot_options(data),
    )

    return _style_figure(fig)


def fig_ram(summary: pd.DataFrame):

    data = _prepare_plot(summary)

    fig = px.bar(
        data,
        x="taille_label",
        y="ram_moy_mo",
        color="algorithme",
        barmode="group",
        facet_col="operation",

        labels={
            "taille_label": "Taille du fichier",
            "ram_moy_mo": "RSS moyenne (Mio)",
        },

        title="Memoire residente observee apres chaque operation",

        **_plot_options(data),
    )

    return _style_figure(fig)


def fig_confidence_intervals(summary: pd.DataFrame):

    data = _prepare_plot(summary)

    data["error_upper"] = (
        data["ic95_haut_ms"]
        - data["moy_total_ms"]
    ).clip(lower=0)

    data["error_lower"] = (
        data["moy_total_ms"]
        - data["ic95_bas_ms"]
    ).clip(lower=0)

    fig = px.bar(
        data,
        x="taille_label",
        y="moy_total_ms",
        color="algorithme",
        barmode="group",
        facet_col="operation",

        error_y="error_upper",
        error_y_minus="error_lower",

        labels={
            "taille_label": "Taille du fichier",
            "moy_total_ms": "Temps moyen (ms)",
        },

        title="Temps moyen et intervalles de confiance a 95 %",

        **_plot_options(data),
    )

    return _style_figure(fig)


def fig_storage_overhead(summary: pd.DataFrame):

    data = _prepare_plot(
        summary.loc[
            summary["operation"] == "depot"
        ]
    )

    fig = px.bar(
        data,
        x="taille_label",
        y="surcout_stockage_octets",
        color="algorithme",
        barmode="group",

        labels={
            "taille_label": "Taille du fichier",
            "surcout_stockage_octets": "Octets supplementaires",
        },

        title="Surcout de stockage cryptographique",

        **_plot_options(data),
    )

    return _style_figure(fig)


def save_figures(
    df: pd.DataFrame,
    out_dir="results",
) -> dict[str, Path]:
    """Export reproducible statistics and interactive figures."""

    output = Path(out_dir)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary = summarize(df)
    errors = error_report(df)

    statistics_path = output / "statistiques.csv"
    errors_path = output / "erreurs.csv"

    summary.to_csv(
        statistics_path,
        index=False,
        encoding="utf-8",
    )

    errors.to_csv(
        errors_path,
        index=False,
        encoding="utf-8",
    )

    exported = {
        "statistics": statistics_path,
        "errors": errors_path,
    }

    if summary.empty:
        return exported

    figures = {
        "distribution": fig_distribution(df),
        "debit": fig_debit(summary),
        "surcout": fig_surcout(summary),
        "decomposition": fig_decomposition(summary),
        "cpu": fig_cpu(summary),
        "ram": fig_ram(summary),
        "confidence_intervals": fig_confidence_intervals(summary),
        "storage_overhead": fig_storage_overhead(summary),
    }

    for name, figure in figures.items():

        path = output / f"fig_{name}.html"

        figure.write_html(
            str(path),
            include_plotlyjs=True,
            full_html=True,
        )

        exported[name] = path

    return exported


def main():

    parser = argparse.ArgumentParser(
        description="SecureCloud Lab statistical analysis"
    )

    parser.add_argument(
        "csv",
        type=Path,
    )

    parser.add_argument(
        "out",
        nargs="?",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    output = args.out or (
        args.csv.parent
        / f"{args.csv.stem}_analysis"
    )

    try:
        data = pd.read_csv(args.csv)

        exported = save_figures(
            data,
            output,
        )

        summary = summarize(data)

    except (
        AnalysisError,
        OSError,
        ValueError,
    ) as exc:

        parser.exit(
            1,
            f"Analysis failed: {exc}\n",
        )

    print(summary.round(4).to_string(index=False))

    print(
        f"\nFailed operations or cleanups: "
        f"{len(error_report(data))}"
    )

    print("\nExported files:")

    for name, path in exported.items():
        print(f"  {name}: {path}")


if __name__ == "__main__":
    main()
