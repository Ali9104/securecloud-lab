import pandas as pd

from src import analysis, benchmark, crypto


def test_campagne_miniature():
    df = benchmark.run_benchmark(crypto.ALGORITHMS, [0.05, 0.1], repetitions=3, warmup=1, seed=1)
    # 4 algos x 2 tailles x 3 reps x 2 operations
    assert len(df) == 4 * 2 * 3 * 2
    assert set(df["operation"]) == {"depot", "recuperation"}
    assert (df["statut"] == "ok").all()
    assert list(df.columns) == benchmark.COLUMNS
    s = analysis.summarize(df)
    assert set(s["algorithme"]) == set(crypto.ALGORITHMS)
    ref = s[s["algorithme"] == "AUCUN"]
    assert ref["surcout_pct"].abs().max() < 1e-6  # la reference a 0 % de surcout


def test_reproductibilite_fichiers():
    assert benchmark.synthetic_file(0.1, 42) == benchmark.synthetic_file(0.1, 42)
    assert benchmark.synthetic_file(0.1, 42) != benchmark.synthetic_file(0.1, 43)


def test_export_csv(tmp_path):
    df = benchmark.run_benchmark(["AUCUN", "AES-128-GCM"], [0.05], repetitions=2, warmup=0)
    p = benchmark.save_results(df, tmp_path)
    assert p.exists() and len(pd.read_csv(p)) == len(df)
    analysis.save_figures(pd.read_csv(p), str(tmp_path))
    assert (tmp_path / "fig_distribution.html").exists()
