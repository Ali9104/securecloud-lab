"""Statistiques et graphiques (Bilal) : moyenne, mediane, ecart-type, IC 95 %,
debit (Mo/s) et surcout relatif par rapport a la reference AUCUN de meme taille."""
import sys

import pandas as pd
import plotly.express as px
from scipy import stats

REF = "AUCUN"
MIB = 1024 * 1024


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Garde les essais reussis. Les erreurs ne sont PAS cachees : voir error_report()."""
    ok = df[df["statut"] == "ok"].copy()
    ok["debit_mo_s"] = (ok["taille_octets"] / MIB) / (ok["temps_total_ms"] / 1000)
    return ok


def error_report(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["statut"] != "ok"]


def _ci95(s: pd.Series):
    n = len(s)
    if n < 2:
        return (float("nan"), float("nan"))
    m, se = s.mean(), stats.sem(s)
    lo, hi = stats.t.interval(0.95, n - 1, loc=m, scale=se)
    return (lo, hi)


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    ok = clean(df)
    rows = []
    for (algo, taille, op), g in ok.groupby(["algorithme", "taille_mo", "operation"]):
        lo, hi = _ci95(g["temps_total_ms"])
        rows.append({
            "algorithme": algo, "taille_mo": taille, "operation": op, "n": len(g),
            "moy_total_ms": g["temps_total_ms"].mean(),
            "med_total_ms": g["temps_total_ms"].median(),
            "std_total_ms": g["temps_total_ms"].std(),
            "ic95_bas_ms": lo, "ic95_haut_ms": hi,
            "moy_crypto_ms": g["temps_crypto_ms"].mean(),
            "moy_io_ms": g["temps_io_ms"].mean(),
            "debit_moy_mo_s": g["debit_mo_s"].mean(),
            "cpu_moy_pct": g["cpu_pct"].mean(),
            "ram_moy_mo": g["ram_mo"].mean(),
        })
    s = pd.DataFrame(rows)
    if s.empty:
        return s
    ref = s[s["algorithme"] == REF].set_index(["taille_mo", "operation"])["moy_total_ms"]

    def surcout(r):
        try:
            base = ref.loc[(r["taille_mo"], r["operation"])]
            return (r["moy_total_ms"] / base - 1) * 100
        except KeyError:
            return float("nan")

    s["surcout_pct"] = s.apply(surcout, axis=1)
    return s.round(3)


def fig_distribution(df: pd.DataFrame):
    ok = clean(df)
    ok["taille_mo"] = ok["taille_mo"].astype(str) + " Mo"
    return px.box(ok, x="taille_mo", y="temps_total_ms", color="algorithme", facet_col="operation",
                  log_y=True, points="outliers",
                  labels={"temps_total_ms": "Temps total (ms, echelle log)", "taille_mo": "Taille"},
                  title="Distribution du temps total (valeurs atypiques conservees)")


def fig_debit(summary: pd.DataFrame):
    s = summary.copy()
    s["taille_mo"] = s["taille_mo"].astype(str) + " Mo"
    return px.bar(s, x="taille_mo", y="debit_moy_mo_s", color="algorithme", barmode="group",
                  facet_col="operation", labels={"debit_moy_mo_s": "Debit moyen (Mo/s)", "taille_mo": "Taille"},
                  title="Debit moyen de bout en bout")


def fig_surcout(summary: pd.DataFrame):
    s = summary[summary["algorithme"] != REF].copy()
    s["taille_mo"] = s["taille_mo"].astype(str) + " Mo"
    return px.bar(s, x="taille_mo", y="surcout_pct", color="algorithme", barmode="group",
                  facet_col="operation", labels={"surcout_pct": "Surcout relatif (%)", "taille_mo": "Taille"},
                  title="Surcout relatif par rapport a la reference sans chiffrement")


def fig_decomposition(summary: pd.DataFrame):
    s = summary.melt(id_vars=["algorithme", "taille_mo", "operation"],
                     value_vars=["moy_crypto_ms", "moy_io_ms"], var_name="part", value_name="ms")
    s["config"] = s["algorithme"] + " | " + s["taille_mo"].astype(str) + " Mo"
    return px.bar(s, x="config", y="ms", color="part", facet_row="operation",
                  title="Decomposition : temps cryptographique vs temps d'E/S")


def save_figures(df: pd.DataFrame, out_dir="results"):
    """Exporte les graphiques en HTML (reproductibles a partir du CSV)."""
    s = summarize(df)
    for name, fig in [("distribution", fig_distribution(df)), ("debit", fig_debit(s)),
                      ("surcout", fig_surcout(s)), ("decomposition", fig_decomposition(s))]:
        fig.write_html(f"{out_dir}/fig_{name}.html")
    s.to_csv(f"{out_dir}/statistiques.csv", index=False)


if __name__ == "__main__":
    # python -m src.analysis results/benchmark_XXXX.csv
    d = pd.read_csv(sys.argv[1])
    save_figures(d, sys.argv[2] if len(sys.argv) > 2 else "results")
    print(summarize(d).to_string())
    print(f"\nErreurs : {len(error_report(d))}")
