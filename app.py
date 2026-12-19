"""SecureCloud Lab -- interface Streamlit (Bilal).
Lancer : streamlit run app.py
"""
import pandas as pd
import streamlit as st

from src import analysis, benchmark, crypto, service, storage

st.set_page_config(page_title="SecureCloud Lab", page_icon="🔐", layout="wide")
st.sidebar.title("🔐 SecureCloud Lab")
page = st.sidebar.radio("Navigation", ["Mes fichiers", "Importer", "Laboratoire"])
st.sidebar.caption(f"Stockage : {storage.backend_name()}")
st.sidebar.info("Prototype de recherche : n'importez aucun fichier confidentiel réel.")


def fmt_taille(n: int) -> str:
    return f"{n / 1024 / 1024:.2f} Mo"


# ------------------------------------------------------------------ Mes fichiers
if page == "Mes fichiers":
    st.header("Mes fichiers")
    fichiers = service.list_files()
    if not fichiers:
        st.info("Aucun fichier pour le moment. Allez dans « Importer ».")
    else:
        df = pd.DataFrame(fichiers)
        df["taille"] = df["taille_octets"].map(fmt_taille)
        st.dataframe(
            df[["nom", "taille", "date_creation", "algorithme", "statut"]].rename(columns={
                "nom": "Nom", "taille": "Taille", "date_creation": "Date",
                "algorithme": "Algorithme", "statut": "Statut"}),
            width="stretch", hide_index=True)

        choix = st.selectbox("Choisir un fichier", options=[f["id"] for f in fichiers],
                             format_func=lambda i: next(f["nom"] for f in fichiers if f["id"] == i))
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Télécharger")
            if st.button("Récupérer, authentifier et déchiffrer"):
                try:
                    with st.spinner("Récupération et vérification..."):
                        nom, data = service.download(choix)
                    st.session_state["dl"] = (choix, nom, data)
                    st.success("Intégrité vérifiée (tag d'authentification + SHA-256).")
                except service.ServiceError as e:
                    st.session_state.pop("dl", None)
                    st.error(str(e))
            dl = st.session_state.get("dl")
            if dl and dl[0] == choix:
                st.download_button("⬇️ Télécharger le fichier original", data=dl[2], file_name=dl[1])
        with c2:
            st.subheader("Supprimer")
            ok = st.checkbox("Je confirme la suppression (fichier, clé et métadonnées)")
            if st.button("Supprimer", disabled=not ok):
                try:
                    service.remove(choix)
                    st.session_state.pop("dl", None)
                    st.success("Fichier supprimé.")
                    st.rerun()
                except service.ServiceError as e:
                    st.error(str(e))

# ------------------------------------------------------------------ Importer
elif page == "Importer":
    st.header("Importer un fichier")
    algo = st.selectbox("Algorithme de chiffrement", crypto.ALGORITHMS_CHIFFRES, index=1)
    up = st.file_uploader("Fichier (1 à 100 Mo)")
    if up is not None and st.button("Chiffrer et stocker"):
        data = up.getvalue()
        try:
            service.validate_size(len(data))
            with st.spinner("Chiffrement et envoi au stockage objet..."):
                meta = service.upload(up.name, data, algo)
            st.success(f"Fichier stocké avec {algo}. Identifiant : {meta['id']}")
        except service.ServiceError as e:
            st.error(str(e))

# ------------------------------------------------------------------ Laboratoire
else:
    st.header("Laboratoire de mesures")
    with st.expander("Paramètres de la campagne", expanded=True):
        c1, c2 = st.columns(2)
        algos = c1.multiselect("Algorithmes (AUCUN = référence)", crypto.ALGORITHMS, default=crypto.ALGORITHMS)
        tailles = c2.multiselect("Tailles (Mo)", [1, 10, 100], default=[1, 10])
        c3, c4, c5 = st.columns(3)
        reps = c3.number_input("Répétitions par configuration", 1, 100, 30)
        chauffe = c4.number_input("Essais de chauffe (exclus)", 0, 10, 3)
        graine = c5.number_input("Graine aléatoire", 0, 10_000, 42)
        n = len(algos) * len(tailles) * int(reps)
        st.caption(f"{n} essais prévus (dépôt + récupération chacun). Essais séquentiels, ordre mélangé.")
        if 100 in tailles and n > 100:
            st.warning("La taille 100 Mo avec beaucoup de répétitions peut être longue : testez d'abord en pilote.")

    if st.button("▶️ Lancer la campagne", disabled=not (algos and tailles)):
        bar = st.progress(0.0, text="Démarrage (chauffe)...")

        def cb(i, total, msg):
            bar.progress(i / total, text=f"Essai {i}/{total} — {msg}")

        df = benchmark.run_benchmark(algos, [float(t) for t in tailles], int(reps), int(chauffe), int(graine), cb)
        path = benchmark.save_results(df, "results", {"algos": algos, "tailles": tailles, "reps": int(reps),
                                                      "chauffe": int(chauffe), "graine": int(graine)})
        st.session_state["bench"] = df
        st.success(f"Campagne terminée. Données brutes enregistrées : {path}")

    st.markdown("**Ou recharger un CSV existant :**")
    csv = st.file_uploader("CSV de résultats", type="csv", key="csvup")
    if csv is not None:
        st.session_state["bench"] = pd.read_csv(csv)

    df = st.session_state.get("bench")
    if df is not None and len(df):
        st.subheader("Résultats")
        erreurs = analysis.error_report(df)
        if len(erreurs):
            st.warning(f"{len(erreurs)} ligne(s) en erreur (conservées dans le CSV, exclues des statistiques).")
            st.dataframe(erreurs, width="stretch")
        s = analysis.summarize(df)
        if len(s):
            st.dataframe(s, width="stretch", hide_index=True)
            st.plotly_chart(analysis.fig_distribution(df), width="stretch")
            st.plotly_chart(analysis.fig_debit(s), width="stretch")
            st.plotly_chart(analysis.fig_surcout(s), width="stretch")
            st.plotly_chart(analysis.fig_decomposition(s), width="stretch")
        st.download_button("⬇️ Exporter les données brutes (CSV)", df.to_csv(index=False).encode("utf-8"),
                           file_name="resultats_bruts.csv", mime="text/csv")
        with st.expander("Environnement à documenter dans le rapport"):
            st.json(benchmark.environment_info())

    st.subheader("Tests de sécurité (F08)")
    algo_t = st.selectbox("Algorithme à tester", crypto.ALGORITHMS_CHIFFRES, key="algo_t")
    if st.button("Lancer les tests de sécurité"):
        res = pd.DataFrame(service.security_tests(algo_t))
        st.dataframe(res, width="stretch", hide_index=True)
        if res["reussi"].all():
            st.success("Mauvaise clé et altération rejetées comme attendu.")
        else:
            st.error("Au moins un test a échoué !")
        st.caption("Ces tests fonctionnels ne prouvent pas la résistance cryptographique.")
