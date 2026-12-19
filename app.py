
"""SecureCloud Lab - Streamlit application."""

import logging

import pandas as pd
import streamlit as st

from backend.config import settings
from backend.storage import StorageError
from backend.key_manager import KeyManagerError
from src import analysis, benchmark, service


LOGGER = logging.getLogger(__name__)

st.set_page_config(
    page_title="SecureCloud Lab",
    page_icon="🔐",
    layout="wide",
)

ALGORITHMS = service.ENCRYPTED_ALGORITHMS

STATUS_LABELS = {
    "stocke": "Stocké",
    "integrite_ko": "Intégrité compromise",
}


def format_size(size: int) -> str:
    return f"{size / 1024**2:.2f} Mio"


def show_error(exc: Exception) -> None:
    LOGGER.warning(
        "Application operation failed: %s",
        type(exc).__name__,
    )
    st.error(str(exc))


def get_files():
    try:
        return service.list_files()

    except (
        service.ServiceError,
        StorageError,
        KeyManagerError,
        OSError,
        ValueError,
    ) as exc:
        show_error(exc)
        st.stop()


def file_table(files):
    df = pd.DataFrame(files)

    df["taille"] = df["taille_octets"].map(
        format_size
    )

    df["statut"] = df["statut"].map(
        STATUS_LABELS
    )

    df["date_creation"] = pd.to_datetime(
        df["date_creation"],
        utc=True,
    ).dt.strftime("%d/%m/%Y %H:%M UTC")

    return df[[
        "nom",
        "taille",
        "algorithme",
        "date_creation",
        "statut",
    ]].rename(columns={
        "nom": "Nom du fichier",
        "taille": "Taille",
        "algorithme": "Chiffrement",
        "date_creation": "Date de création",
        "statut": "Statut",
    })


def dashboard():
    st.title("Tableau de bord")

    st.markdown(
        "Bienvenue dans **SecureCloud Lab**, "
        "une plateforme expérimentale de stockage "
        "chiffré et d'analyse des performances."
    )

    files = get_files()

    total_size = sum(
        f["taille_octets"] for f in files
    )

    total_stored = sum(
        f["taille_stockee"] for f in files
    )

    compromised = sum(
        f["statut"] == "integrite_ko"
        for f in files
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Fichiers", len(files))
    c2.metric("Volume original", format_size(total_size))
    c3.metric("Volume stocké", format_size(total_stored))
    c4.metric("Alertes d'intégrité", compromised)

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Architecture technique")

        st.markdown("""
- **Interface :** Streamlit
- **Backend :** Python
- **Stockage objet :** MinIO
- **Métadonnées :** SQLite
- **Cryptographie :** Cryptography
- **Analyse :** Pandas, SciPy et Plotly
        """)

    with right:
        st.subheader("Protection des données")

        st.markdown("""
- Chiffrement authentifié AEAD
- Clé distincte par fichier
- Nonce aléatoire
- Vérification SHA-256
- Rejet des contenus altérés
- Séparation des clés et des objets
        """)

    st.divider()

    st.subheader("Objectif scientifique")

    st.info(
        "Étudier expérimentalement l'impact du "
        "chiffrement sur la sécurité et les "
        "performances du stockage Cloud."
    )

    st.subheader("Derniers fichiers")

    if files:
        st.dataframe(
            file_table(files[:5]),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("Aucun fichier importé.")


def import_file():
    st.title("Importer un fichier")

    st.caption(
        "Le fichier est chiffré avant son transfert "
        "vers le stockage objet MinIO."
    )

    maximum = settings.max_file_size_mb

    algorithm = st.selectbox(
        "Algorithme de chiffrement",
        ALGORITHMS,
        index=1,
    )

    descriptions = {
        "AES-128-GCM": (
            "AES avec une clé de 128 bits "
            "et authentification GCM."
        ),
        "AES-256-GCM": (
            "AES avec une clé de 256 bits "
            "et authentification GCM."
        ),
        "ChaCha20-Poly1305": (
            "Chiffrement ChaCha20 avec une clé "
            "de 256 bits et authentification Poly1305."
        ),
    }

    st.info(descriptions[algorithm])

    uploaded = st.file_uploader(
        f"Sélectionner un fichier (1 à {maximum} Mio)"
    )

    if uploaded is None:
        return

    c1, c2 = st.columns(2)

    c1.metric(
        "Taille originale",
        format_size(uploaded.size),
    )

    c2.metric(
        "Surcoût cryptographique prévu",
        "28 octets",
    )

    try:
        service.validate_size(uploaded.size)

    except service.ServiceError as exc:
        st.error(str(exc))
        return

    if st.button(
        "Chiffrer et stocker",
        type="primary",
    ):
        try:
            with st.spinner(
                "Chiffrement et transfert vers MinIO..."
            ):
                metadata = service.upload(
                    uploaded.name,
                    uploaded.getvalue(),
                    algorithm,
                    content_type=(
                        uploaded.type
                        or "application/octet-stream"
                    ),
                )

            st.success(
                "Le fichier a été chiffré et stocké."
            )

            c1, c2, c3 = st.columns(3)

            c1.metric(
                "Taille originale",
                format_size(metadata["taille_octets"]),
            )

            c2.metric(
                "Taille stockée",
                format_size(metadata["taille_stockee"]),
            )

            c3.metric(
                "Surcoût",
                f"{metadata['surcout_octets']} octets",
            )

            with st.expander("Métadonnées du fichier"):
                st.json(metadata)

        except (
            service.ServiceError,
            StorageError,
            KeyManagerError,
            OSError,
            ValueError,
        ) as exc:
            show_error(exc)


def manage_files():
    st.title("Mes fichiers")

    message = st.session_state.pop(
        "file_message", None
    )

    if message:
        st.success(message)

    files = get_files()

    if not files:
        st.info(
            "Aucun fichier disponible. "
            "Utilisez la page Importer."
        )
        return

    c1, c2 = st.columns(2)

    search = c1.text_input(
        "Rechercher un fichier",
        placeholder="Nom du fichier...",
    )

    algorithm = c2.selectbox(
        "Filtrer par algorithme",
        ["Tous", *ALGORITHMS],
    )

    filtered = [
        f for f in files
        if search.casefold() in f["nom"].casefold()
        and (
            algorithm == "Tous"
            or f["algorithme"] == algorithm
        )
    ]

    if not filtered:
        st.session_state.pop("download", None)
        st.info("Aucun fichier correspondant.")
        return

    st.dataframe(
        file_table(filtered),
        width="stretch",
        hide_index=True,
    )

    indexed = {
        f["id"]: f
        for f in filtered
    }

    selected_id = st.selectbox(
        "Sélectionner un fichier",
        options=list(indexed),
        format_func=lambda file_id: (
            f"{indexed[file_id]['nom']} "
            f"— {file_id[:8]}"
        ),
    )

    selected = indexed[selected_id]

    cached = st.session_state.get("download")

    if cached and cached["id"] != selected_id:
        st.session_state.pop("download", None)

    st.divider()

    st.subheader(selected["nom"])

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Taille",
        format_size(selected["taille_octets"]),
    )

    c2.metric(
        "Chiffrement",
        selected["algorithme"],
    )

    c3.metric(
        "Surcoût",
        f"{selected['surcout_octets']} octets",
    )

    with st.expander("Informations techniques"):
        st.write("Identifiant :", selected_id)
        st.write("Objet MinIO :", selected["objet"])
        st.write("Type MIME :", selected["content_type"])
        st.write("Empreinte SHA-256 :")
        st.code(selected["sha256"], language=None)

    left, right = st.columns(2)

    with left:
        st.subheader("Récupération")

        if st.button(
            "Vérifier et déchiffrer",
            type="primary",
        ):
            st.session_state.pop("download", None)

            try:
                with st.spinner(
                    "Vérification de l'intégrité..."
                ):
                    name, data = service.download(
                        selected_id
                    )

                st.session_state["download"] = {
                    "id": selected_id,
                    "name": name,
                    "data": data,
                }

                st.success(
                    "Authentification et intégrité vérifiées."
                )

            except service.ServiceError as exc:
                show_error(exc)

        cached = st.session_state.get("download")

        if cached and cached["id"] == selected_id:
            st.download_button(
                "Télécharger le fichier original",
                data=cached["data"],
                file_name=cached["name"],
                mime="application/octet-stream",
                on_click="ignore",
            )

            if st.button("Libérer le fichier de la mémoire"):
                st.session_state.pop("download", None)
                st.rerun()

    with right:
        st.subheader("Suppression")

        confirmed = st.checkbox(
            "Confirmer la suppression définitive",
            key=f"delete_{selected_id}",
        )

        if st.button(
            "Supprimer le fichier",
            disabled=not confirmed,
        ):
            st.session_state.pop("download", None)

            try:
                service.remove(selected_id)

                st.session_state["file_message"] = (
                    "Fichier, clé et métadonnées supprimés."
                )

                st.rerun()

            except service.ServiceError as exc:
                show_error(exc)


def render_results(data):
    try:
        errors = analysis.error_report(data)
        summary = analysis.summarize(data)

    except analysis.AnalysisError as exc:
        show_error(exc)
        return

    st.subheader("Résultats expérimentaux")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Essais",
        data["run_id"].nunique(),
    )

    c2.metric(
        "Opérations",
        len(data),
    )

    c3.metric(
        "Opérations réussies",
        int(data["statut"].eq("ok").sum()),
    )

    c4.metric(
        "Lignes avec incident",
        len(errors),
    )

    if not errors.empty:
        st.warning(
            "Des échecs ou incidents de nettoyage "
            "ont été détectés."
        )

        with st.expander("Consulter les incidents"):
            st.dataframe(
                errors,
                width="stretch",
                hide_index=True,
            )

    if not summary.empty:

        tabs = st.tabs([
            "Statistiques",
            "Performances",
            "Ressources",
            "Surcoûts",
        ])

        with tabs[0]:
            st.dataframe(
                summary.round(4),
                width="stretch",
                hide_index=True,
            )

            st.plotly_chart(
                analysis.fig_confidence_intervals(summary),
                width="stretch",
            )

            st.download_button(
                "Exporter les statistiques",
                summary.to_csv(index=False).encode("utf-8"),
                file_name="statistiques.csv",
                mime="text/csv",
            )

        with tabs[1]:
            st.plotly_chart(
                analysis.fig_distribution(data),
                width="stretch",
            )

            st.plotly_chart(
                analysis.fig_debit(summary),
                width="stretch",
            )

            st.plotly_chart(
                analysis.fig_decomposition(summary),
                width="stretch",
            )

        with tabs[2]:
            st.plotly_chart(
                analysis.fig_cpu(summary),
                width="stretch",
            )

            st.plotly_chart(
                analysis.fig_ram(summary),
                width="stretch",
            )

            st.caption(
                "CPU du processus Python uniquement. "
                "RAM : RSS instantanée après opération, "
                "et non pic maximal. MinIO exclu."
            )

        with tabs[3]:
            if summary["surcout_pct"].notna().any():
                st.plotly_chart(
                    analysis.fig_surcout(summary),
                    width="stretch",
                )
            else:
                st.info(
                    "Référence NONE indisponible."
                )

            st.plotly_chart(
                analysis.fig_storage_overhead(summary),
                width="stretch",
            )

    st.download_button(
        "Exporter les mesures brutes",
        data.to_csv(index=False).encode("utf-8"),
        file_name="resultats_bruts.csv",
        mime="text/csv",
    )

    environment = data.attrs.get("environment")

    if environment:
        with st.expander("Environnement expérimental"):
            st.json(environment)

    if st.button("Exporter les graphiques et statistiques"):
        try:
            output = (
                benchmark.BASE_DIR
                / "results"
                / f"analysis_{data['campaign_id'].iloc[0]}"
            )

            exported = analysis.save_figures(
                data,
                output,
            )

            st.success(
                f"{len(exported)} fichiers exportés "
                f"dans {output}"
            )

        except (
            analysis.AnalysisError,
            OSError,
            ValueError,
        ) as exc:
            show_error(exc)


def campaign_page():
    st.subheader("Campagne expérimentale")

    st.caption(
        "Mesure du chiffrement, du déchiffrement "
        "et des transferts vers MinIO."
    )

    with st.expander(
        "Configuration de la campagne",
        expanded=True,
    ):
        c1, c2 = st.columns(2)

        algorithms = c1.multiselect(
            "Algorithmes",
            benchmark.ALGORITHMS,
            default=benchmark.ALGORITHMS,
        )

        available_sizes = [
            size for size in [1, 10, 100]
            if size <= settings.max_file_size_mb
        ]

        sizes = c2.multiselect(
            "Tailles (Mio)",
            available_sizes,
            default=available_sizes,
        )

        c1, c2, c3 = st.columns(3)

        repetitions = c1.number_input(
            "Répétitions",
            min_value=1,
            max_value=100,
            value=30,
        )

        warmup = c2.number_input(
            "Chauffe par configuration",
            min_value=0,
            max_value=10,
            value=3,
        )

        seed = c3.number_input(
            "Graine aléatoire",
            min_value=0,
            max_value=10000,
            value=42,
        )

        configurations = len(algorithms) * len(sizes)

        trials = configurations * repetitions

        c1, c2, c3 = st.columns(3)

        c1.metric("Configurations", configurations)
        c2.metric("Essais mesurés", trials)
        c3.metric("Opérations mesurées", trials * 2)

        st.caption(
            f"{configurations * warmup} essais de chauffe "
            "exclus des résultats."
        )

    if st.button(
        "Lancer la campagne",
        type="primary",
        disabled=not (algorithms and sizes),
    ):
        progress_bar = st.progress(
            0.0,
            text="Préparation et chauffe...",
        )

        def update_progress(done, total, message):
            progress_bar.progress(
                done / total,
                text=f"{done}/{total} — {message}",
            )

        try:
            data = benchmark.run_benchmark(
                algorithms,
                sizes,
                int(repetitions),
                int(warmup),
                int(seed),
                update_progress,
            )

            path = benchmark.save_results(data)

            st.session_state["campaign"] = data

            if analysis.error_report(data).empty:
                st.success("Campagne terminée avec succès.")
            else:
                st.warning("Campagne terminée avec incidents.")

            st.caption(f"Résultats enregistrés : {path}")

        except (
            benchmark.BenchmarkError,
            StorageError,
            OSError,
            ValueError,
        ) as exc:
            show_error(exc)

        finally:
            progress_bar.empty()

    st.divider()

    uploaded = st.file_uploader(
        "Recharger une campagne existante",
        type=["csv"],
        key="campaign_csv",
    )

    if uploaded is not None:
        if st.button("Charger les résultats CSV"):
            try:
                data = pd.read_csv(uploaded)

                data = analysis.validate_dataframe(data)

                if data.empty:
                    st.warning("Le fichier CSV est vide.")
                else:
                    st.session_state["campaign"] = data
                    st.success("Résultats chargés.")

            except (
                analysis.AnalysisError,
                ValueError,
                OSError,
            ) as exc:
                show_error(exc)

    data = st.session_state.get("campaign")

    if data is not None and not data.empty:
        render_results(data)


def security_page():
    st.subheader("Vérifications de sécurité")

    st.markdown(
        "Vérification fonctionnelle de la confidentialité, "
        "de l'authentification et de l'intégrité."
    )

    algorithm = st.selectbox(
        "Algorithme à vérifier",
        ALGORITHMS,
        key="security_algorithm",
    )

    if st.button(
        "Exécuter les vérifications",
        type="primary",
    ):
        try:
            results = pd.DataFrame(
                service.security_tests(algorithm)
            )

            st.session_state["security_results"] = (
                algorithm,
                results,
            )

        except service.ServiceError as exc:
            show_error(exc)

    cached = st.session_state.get("security_results")

    if cached and cached[0] == algorithm:

        results = cached[1]

        successful = int(
            results["reussi"].sum()
        )

        c1, c2, c3 = st.columns(3)

        c1.metric("Vérifications", len(results))
        c2.metric("Réussies", successful)
        c3.metric("Échecs", len(results) - successful)

        display = results.copy()

        display["reussi"] = display["reussi"].map({
            True: "Réussi",
            False: "Échec",
        })

        st.dataframe(
            display.rename(columns={
                "test": "Vérification",
                "attendu": "Résultat attendu",
                "obtenu": "Résultat obtenu",
                "reussi": "Statut",
            }),
            width="stretch",
            hide_index=True,
        )

        if results["reussi"].all():
            st.success(
                "Toutes les vérifications ont réussi."
            )
        else:
            st.error(
                "Au moins une vérification a échoué."
            )

    st.caption(
        "Ces vérifications ne constituent pas une "
        "preuve formelle de sécurité cryptographique."
    )


def laboratory():
    st.title("Laboratoire scientifique")

    tab1, tab2 = st.tabs([
        "Mesures de performances",
        "Tests de sécurité",
    ])

    with tab1:
        campaign_page()

    with tab2:
        security_page()


def main():
    st.sidebar.title("🔐 SecureCloud Lab")

    st.sidebar.caption(
        "Cloud Computing & Sécurité de l'information"
    )

    st.sidebar.divider()

    pages = {
        "Tableau de bord": dashboard,
        "Mes fichiers": manage_files,
        "Importer": import_file,
        "Laboratoire": laboratory,
    }

    if "selected_page" not in st.session_state:
        st.session_state["selected_page"] = "Tableau de bord"

    st.sidebar.markdown("**Navigation**")

    icons = {
        "Tableau de bord": "📊",
        "Mes fichiers": "📁",
        "Importer": "📤",
        "Laboratoire": "🧪",
    }

    for page in pages:
        active = st.session_state["selected_page"] == page

        if st.sidebar.button(
            f"{icons[page]}  {page}",
            key=f"nav_{page}",
            width="stretch",
            type="primary" if active else "secondary",
        ):
            st.session_state["selected_page"] = page
            st.rerun()

    selected_page = st.session_state["selected_page"]

    if selected_page != "Mes fichiers":
        st.session_state.pop("download", None)

    st.sidebar.divider()

    st.sidebar.markdown("**Infrastructure**")
    st.sidebar.write("Stockage : MinIO")
    st.sidebar.write("Métadonnées : SQLite")

    st.sidebar.info(
        "Environnement de recherche local. "
        "Ne pas importer de données confidentielles réelles."
    )

    st.sidebar.divider()

    st.sidebar.caption(
        "Ali Nouar & Bilal Jellaoui"
    )

    st.sidebar.caption(
        "Master Big Data, Intelligence Artificielle "
        "et Applications Avancées"
    )

    pages[selected_page]()


if __name__ == "__main__":
    main()
