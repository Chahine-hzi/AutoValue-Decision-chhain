from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from autovalue.config import DB_PATH, PROJECT_ROOT
from autovalue.database import database_info, initialize_database
from autovalue.estimator import VehicleQuery, estimate_vehicle
from autovalue import repository


st.set_page_config(
    page_title="AutoValue Decision",
    page_icon="🚘",
    layout="wide",
    initial_sidebar_state="expanded",
)

initialize_database(DB_PATH)


def _secret(name: str, default: str = "") -> str:
    value = os.getenv(name, "")
    if value:
        return value
    try:
        return str(st.secrets.get(name, default))
    except Exception:
        return default


def require_password() -> None:
    expected = _secret("AUTOVALUE_APP_PASSWORD")
    if not expected:
        return

    if st.session_state.get("autovalue_authenticated"):
        return

    st.title("🔐 AutoValue Decision")
    st.caption("Ce dashboard est protégé par un mot de passe.")
    supplied = st.text_input("Mot de passe", type="password")
    if st.button("Se connecter", type="primary"):
        if supplied == expected:
            st.session_state["autovalue_authenticated"] = True
            st.rerun()
        else:
            st.error("Mot de passe incorrect.")
    st.stop()


require_password()

st.markdown(
    """
    <style>
    :root {
        --av-bg: #0b1020;
        --av-panel: #121a2d;
        --av-panel-2: #18233a;
        --av-text: #f4f7fb;
        --av-muted: #a9b4c7;
        --av-accent: #ff5d5d;
        --av-green: #33d69f;
        --av-gold: #f5c451;
    }
    .stApp {
        background:
            radial-gradient(circle at 15% 0%, rgba(64, 91, 155, .20), transparent 34rem),
            linear-gradient(180deg, var(--av-bg) 0%, #090d18 100%);
    }
    .av-hero {
        padding: 1.35rem 1.5rem;
        border: 1px solid rgba(255,255,255,.08);
        border-radius: 22px;
        background: linear-gradient(135deg, rgba(255,93,93,.16), rgba(31,49,84,.72));
        box-shadow: 0 16px 42px rgba(0,0,0,.25);
        margin-bottom: 1rem;
    }
    .av-title {
        font-size: 2.25rem;
        font-weight: 850;
        letter-spacing: -.04em;
        margin: 0;
    }
    .av-subtitle {
        color: var(--av-muted);
        margin-top: .35rem;
        max-width: 72rem;
    }
    .av-pill {
        display: inline-block;
        border: 1px solid rgba(255,255,255,.12);
        background: rgba(255,255,255,.06);
        border-radius: 999px;
        padding: .24rem .65rem;
        margin-right: .35rem;
        color: var(--av-muted);
        font-size: .82rem;
    }
    div[data-testid="stMetric"] {
        background: linear-gradient(180deg, rgba(26,35,58,.96), rgba(17,24,42,.96));
        border: 1px solid rgba(255,255,255,.08);
        padding: 1rem;
        border-radius: 16px;
    }
    div[data-testid="stDataFrame"] {
        border: 1px solid rgba(255,255,255,.08);
        border-radius: 14px;
        overflow: hidden;
    }
    .av-note {
        padding: .9rem 1rem;
        border-radius: 14px;
        border-left: 4px solid var(--av-gold);
        background: rgba(245,196,81,.09);
        color: #f8e9b8;
    }
    .av-good {
        padding: .9rem 1rem;
        border-radius: 14px;
        border-left: 4px solid var(--av-green);
        background: rgba(51,214,159,.09);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=900, show_spinner=False)
def cached_scope_options():
    return repository.get_scope_options()


@st.cache_data(ttl=900, show_spinner=False)
def cached_sources(source_type: str, data_kind: str):
    return repository.get_sources_for_scope(source_type, data_kind)


@st.cache_data(ttl=900, show_spinner=False)
def cached_brands(source_type: str, data_kind: str, source: str):
    return repository.get_brands(source_type, data_kind, source)


@st.cache_data(ttl=900, show_spinner=False)
def cached_models(source_type: str, data_kind: str, source: str, marque: str):
    return repository.get_models(source_type, data_kind, source, marque)


@st.cache_data(ttl=900, show_spinner=False)
def cached_choices(source_type: str, data_kind: str, source: str, marque: str, modele: str):
    return repository.get_vehicle_choices(
        source_type, data_kind, source, marque, modele
    )


@st.cache_data(ttl=900, show_spinner=False)
def cached_summary(source_type: str, data_kind: str, source: str):
    return repository.get_scope_summary(source_type, data_kind, source)


@st.cache_data(ttl=900, show_spinner=False)
def cached_top_models(source_type: str, data_kind: str, source: str, limit: int = 20):
    return repository.get_top_models(source_type, data_kind, source, limit)


@st.cache_data(ttl=900, show_spinner=False)
def cached_market_sample(
    source_type: str,
    data_kind: str,
    source: str,
    marque: str = "",
    modele: str = "",
    limit: int = 5000,
):
    return repository.get_market_sample(
        source_type, data_kind, source,
        marque=marque, modele=modele, limit=limit,
    )


@st.cache_data(ttl=900, show_spinner=False)
def cached_model_years(source_type: str, data_kind: str, source: str, marque: str, modele: str):
    return repository.get_model_year_summary(
        source_type, data_kind, source, marque, modele
    )


@st.cache_data(ttl=3600, show_spinner=False)
def cached_technical(marque: str, modele: str):
    return repository.get_technical_specs(marque, modele)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_recalls(marque: str, modele: str):
    return repository.get_recalls(marque, modele)


@st.cache_data(ttl=900, show_spinner=False)
def cached_quality(source_type: str, data_kind: str, source: str):
    return repository.get_data_quality(source_type, data_kind, source)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_registry():
    return repository.get_source_registry()


@st.cache_data(ttl=3600, show_spinner=False)
def cached_catalog():
    return repository.get_source_catalog()


@st.cache_data(ttl=900, show_spinner=False)
def cached_import_log():
    return repository.get_import_log()


def euro(value: float | int) -> str:
    return f"{value:,.0f} €".replace(",", " ")


def integer(value: float | int) -> str:
    return f"{value:,.0f}".replace(",", " ")


def hero(title: str, subtitle: str, pills: list[str] | None = None) -> None:
    pill_html = ""
    if pills:
        pill_html = "".join(
            f'<span class="av-pill">{pill}</span>' for pill in pills
        )
    st.markdown(
        f"""
        <div class="av-hero">
            <div class="av-title">{title}</div>
            <div class="av-subtitle">{subtitle}</div>
            <div style="margin-top:.75rem">{pill_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


scope_options = cached_scope_options()

st.sidebar.markdown("## 🚘 AutoValue")
page = st.sidebar.radio(
    "Navigation",
    [
        "Vue d'ensemble",
        "Estimer un véhicule",
        "Explorer le marché",
        "Fiche modèle",
        "Données & qualité",
        "Power BI",
    ],
    label_visibility="collapsed",
)

st.sidebar.markdown("---")
st.sidebar.markdown("### Périmètre")

source_types = scope_options["source_types"] or ["real"]
source_type = st.sidebar.selectbox(
    "Type de données",
    source_types,
    index=source_types.index("real") if "real" in source_types else 0,
)

available_kinds = scope_options["data_kinds"] or ["historical"]
preferred_kind = (
    "live" if "live" in available_kinds
    else "historical" if "historical" in available_kinds
    else available_kinds[0]
)
data_kind = st.sidebar.selectbox(
    "Nature",
    available_kinds,
    index=available_kinds.index(preferred_kind),
)

sources = cached_sources(source_type, data_kind)
source_label = st.sidebar.selectbox(
    "Source",
    ["Toutes les sources"] + sources,
)
source = "" if source_label == "Toutes les sources" else source_label

if data_kind == "historical":
    st.sidebar.warning(
        "Historique : idéal pour tendances et ML, pas équivalent au marché actuel."
    )
elif data_kind == "live":
    st.sidebar.success("Live : priorité pour la valorisation actuelle.")

db_info = database_info(DB_PATH)
st.sidebar.caption(
    f"Base : {Path(str(db_info['path'])).name} · {db_info['size_mb']} Mo"
)


if page == "Vue d'ensemble":
    hero(
        "AutoValue Decision",
        "Un cockpit décisionnel pour estimer, comparer et documenter les véhicules d'occasion.",
        [source_type, data_kind, source_label],
    )
    summary = cached_summary(source_type, data_kind, source)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Annonces", integer(summary["annonces"]))
    c2.metric("Marques", integer(summary["marques"]))
    c3.metric("Modèles", integer(summary["modeles"]))
    c4.metric("Prix médian", euro(summary["prix_median"]))
    c5.metric("Km médian", f"{integer(summary['km_median'])} km")

    if data_kind == "historical":
        st.markdown(
            """
            <div class="av-note">
            Les données sélectionnées sont réelles mais historiques. Elles servent à
            analyser la décote, entraîner les modèles et comparer les segments.
            Pour une décision d'achat actuelle, ajoute aussi des annonces <b>live</b>.
            </div>
            """,
            unsafe_allow_html=True,
        )

    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("Modèles les plus représentés")
        top = cached_top_models(source_type, data_kind, source, 18)
        if not top.empty:
            top["vehicule"] = top["marque"] + " " + top["modele"]
            fig = px.bar(
                top.sort_values("annonces"),
                x="annonces",
                y="vehicule",
                orientation="h",
                hover_data=["prix_moyen", "km_moyen", "annee_min", "annee_max"],
            )
            fig.update_layout(
                height=590,
                margin=dict(l=0, r=10, t=15, b=0),
                xaxis_title="Nombre d'annonces",
                yaxis_title="",
            )
            st.plotly_chart(fig, width="stretch")

    with right:
        st.subheader("Dispersion prix / kilométrage")
        sample = cached_market_sample(
            source_type, data_kind, source, limit=3500
        )
        if not sample.empty:
            fig = px.scatter(
                sample,
                x="kilometrage",
                y="prix",
                color="annee",
                opacity=0.55,
                hover_data=["marque", "modele", "carburant", "boite"],
            )
            fig.update_layout(
                height=590,
                margin=dict(l=0, r=0, t=15, b=0),
                xaxis_title="Kilométrage",
                yaxis_title="Prix affiché (€)",
            )
            st.plotly_chart(fig, width="stretch")


elif page == "Estimer un véhicule":
    hero(
        "Estimer un véhicule",
        "Sélectionne une version, indique son kilométrage et son prix demandé. Le moteur recherche les comparables les plus proches et écarte les prix aberrants.",
        [source_type, data_kind, source_label],
    )

    brands = cached_brands(source_type, data_kind, source)
    if not brands:
        st.error("Aucune marque dans le périmètre sélectionné.")
        st.stop()

    row1 = st.columns(3)
    marque = row1[0].selectbox("Marque", brands)
    models = cached_models(source_type, data_kind, source, marque)
    modele = row1[1].selectbox("Modèle", models)
    choices = cached_choices(
        source_type, data_kind, source, marque, modele
    )
    generation = row1[2].selectbox(
        "Génération",
        ["Non précisée"] + choices["generations"],
    )
    generation_value = "" if generation == "Non précisée" else generation

    row2 = st.columns(4)
    annee = row2[0].selectbox(
        "Année",
        choices["annees"] or [2020],
    )
    motorisation = row2[1].selectbox(
        "Motorisation",
        ["Non précisée"] + choices["motorisations"],
    )
    motorisation_value = "" if motorisation == "Non précisée" else motorisation

    puissance = row2[2].selectbox(
        "Puissance (ch)",
        ["Non précisée"] + choices["puissances"],
    )
    puissance_value = None if puissance == "Non précisée" else int(puissance)

    boite = row2[3].selectbox(
        "Boîte",
        ["Non précisée"] + choices["boites"],
    )
    boite_value = "" if boite == "Non précisée" else boite

    row3 = st.columns(4)
    finition = row3[0].selectbox(
        "Finition",
        ["Non précisée"] + choices["finitions"],
    )
    finition_value = "" if finition == "Non précisée" else finition

    model_sample = cached_market_sample(
        source_type, data_kind, source,
        marque=marque, modele=modele, limit=3000,
    )
    default_km = (
        int(model_sample["kilometrage"].median())
        if not model_sample.empty else 100_000
    )
    default_price = (
        int(model_sample["prix"].median())
        if not model_sample.empty else 10_000
    )

    kilometrage = row3[1].number_input(
        "Kilométrage",
        min_value=0,
        max_value=1_500_000,
        value=max(default_km, 0),
        step=5_000,
    )
    prix_demande = row3[2].number_input(
        "Prix demandé (€)",
        min_value=300,
        max_value=1_500_000,
        value=max(default_price, 300),
        step=500,
    )
    departement = row3[3].text_input(
        "Département (facultatif)",
        placeholder="59",
        max_chars=3,
    )

    if st.button(
        "Analyser l'opportunité",
        type="primary",
        width="stretch",
    ):
        try:
            with st.spinner("Recherche des véhicules comparables…"):
                result = estimate_vehicle(
                    VehicleQuery(
                        marque=marque,
                        modele=modele,
                        generation=generation_value,
                        annee=int(annee),
                        motorisation=motorisation_value,
                        puissance_ch=puissance_value,
                        boite=boite_value,
                        finition=finition_value,
                        kilometrage=int(kilometrage),
                        prix_demande=float(prix_demande),
                        departement=departement.strip(),
                        source_type=source_type,
                        data_kind=data_kind,
                        source_name=source,
                    )
                )

            st.markdown("---")
            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("Prix demandé", euro(prix_demande))
            k2.metric("Valeur estimée", euro(result["prix_estime"]))
            k3.metric(
                "Écart au marché",
                euro(result["ecart_euros"]),
                f"{result['ecart_pourcentage']:.1f} %",
            )
            k4.metric(
                "Opportunité",
                f"{result['score_opportunite']:.0f}/100",
            )
            k5.metric(
                "Confiance",
                f"{result['score_confiance']:.0f}/100",
            )

            st.markdown(
                f"""
                <div class="av-good">
                <b>{result['verdict']}</b><br>
                Fourchette centrale : {euro(result['prix_p25'])} à
                {euro(result['prix_p75'])} ·
                {result['nombre_comparables']} comparables ·
                {result['outliers_ecartes']} prix aberrants écartés.
                </div>
                """,
                unsafe_allow_html=True,
            )

            comparable = pd.DataFrame(result["comparables"])
            chart1, chart2 = st.columns([1, 1.25])

            with chart1:
                gauge = go.Figure(
                    go.Indicator(
                        mode="gauge+number",
                        value=result["score_opportunite"],
                        title={"text": "Score d'opportunité"},
                        gauge={
                            "axis": {"range": [0, 100]},
                            "steps": [
                                {"range": [0, 40], "color": "#5b2530"},
                                {"range": [40, 60], "color": "#665625"},
                                {"range": [60, 80], "color": "#244f55"},
                                {"range": [80, 100], "color": "#1e5b49"},
                            ],
                            "threshold": {
                                "line": {"color": "#ff5d5d", "width": 4},
                                "value": result["score_opportunite"],
                            },
                        },
                    )
                )
                gauge.update_layout(height=380, margin=dict(l=30, r=30, t=60, b=20))
                st.plotly_chart(gauge, width="stretch")

            with chart2:
                fig = px.scatter(
                    comparable,
                    x="kilometrage",
                    y="prix",
                    color="annee",
                    size="similarity",
                    hover_data=[
                        "motorisation", "finition", "boite",
                        "ville", "source", "similarity",
                    ],
                    title="Position du véhicule parmi les comparables",
                )
                fig.add_hline(
                    y=result["prix_estime"],
                    line_dash="dash",
                    annotation_text="Valeur estimée",
                )
                fig.add_scatter(
                    x=[kilometrage],
                    y=[prix_demande],
                    mode="markers",
                    marker=dict(size=18, symbol="star", color="#ff5d5d"),
                    name="Véhicule analysé",
                )
                fig.update_layout(height=430)
                st.plotly_chart(fig, width="stretch")

            hist = px.histogram(
                comparable,
                x="prix",
                nbins=min(30, max(8, len(comparable) // 3)),
                title="Distribution des prix comparables",
            )
            hist.add_vline(
                x=result["prix_estime"],
                line_dash="dash",
                annotation_text="Estimation",
            )
            hist.add_vline(
                x=prix_demande,
                line_dash="dot",
                annotation_text="Prix demandé",
            )
            st.plotly_chart(hist, width="stretch")

            st.subheader("Comparables retenus")
            display_columns = [
                "marque", "modele", "generation", "annee",
                "motorisation", "puissance_ch", "boite", "finition",
                "kilometrage", "prix", "ville", "departement",
                "source", "similarity", "url",
            ]
            st.dataframe(
                comparable[
                    [column for column in display_columns if column in comparable]
                ],
                width="stretch",
                hide_index=True,
            )

        except Exception as exc:
            st.error(str(exc))


elif page == "Explorer le marché":
    hero(
        "Explorer le marché",
        "Analyse les prix, le kilométrage et la décote observée par marque, modèle et année.",
        [source_type, data_kind, source_label],
    )

    brands = cached_brands(source_type, data_kind, source)
    filters = st.columns(2)
    marque = filters[0].selectbox("Marque", ["Toutes"] + brands)
    if marque == "Toutes":
        modele = ""
        models = []
    else:
        models = cached_models(source_type, data_kind, source, marque)
        modele = filters[1].selectbox("Modèle", ["Tous"] + models)
        if modele == "Tous":
            modele = ""

    sample = cached_market_sample(
        source_type, data_kind, source,
        marque="" if marque == "Toutes" else marque,
        modele=modele,
        limit=7500,
    )

    if sample.empty:
        st.info("Aucune donnée pour ces filtres.")
    else:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Observations affichées", integer(len(sample)))
        k2.metric("Prix médian", euro(sample["prix"].median()))
        k3.metric("Kilométrage médian", f"{integer(sample['kilometrage'].median())} km")
        k4.metric("Année médiane", f"{sample['annee'].median():.0f}")

        if marque != "Toutes" and modele:
            trend = cached_model_years(
                source_type, data_kind, source, marque, modele
            )
            if not trend.empty:
                fig = px.line(
                    trend,
                    x="annee",
                    y="prix_median",
                    markers=True,
                    title=f"Prix médian observé — {marque} {modele}",
                    hover_data=["annonces", "km_median"],
                )
                st.plotly_chart(fig, width="stretch")

        c1, c2 = st.columns(2)
        with c1:
            fig = px.box(
                sample,
                x="annee",
                y="prix",
                points=False,
                title="Distribution du prix par année",
            )
            st.plotly_chart(fig, width="stretch")
        with c2:
            fig = px.scatter(
                sample,
                x="kilometrage",
                y="prix",
                color="annee",
                hover_data=["marque", "modele", "motorisation", "boite"],
                opacity=0.65,
                title="Prix et kilométrage",
            )
            st.plotly_chart(fig, width="stretch")


elif page == "Fiche modèle":
    hero(
        "Fiche modèle",
        "Regroupe le marché observé, les caractéristiques ADEME, les rappels disponibles et les sources utiles pour documenter la version.",
        [source_type, data_kind, source_label],
    )

    brands = cached_brands(source_type, data_kind, source)
    c1, c2 = st.columns(2)
    marque = c1.selectbox("Marque", brands)
    models = cached_models(source_type, data_kind, source, marque)
    modele = c2.selectbox("Modèle", models)

    summary = cached_model_years(
        source_type, data_kind, source, marque, modele
    )
    sample = cached_market_sample(
        source_type, data_kind, source,
        marque=marque, modele=modele, limit=5000,
    )

    if not sample.empty:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Annonces", integer(len(sample)))
        k2.metric("Prix médian", euro(sample["prix"].median()))
        k3.metric("Km médian", f"{integer(sample['kilometrage'].median())} km")
        k4.metric(
            "Versions observées",
            integer(sample["motorisation"].replace("", pd.NA).nunique()),
        )

    tab_market, tab_specs, tab_recalls, tab_sources = st.tabs(
        ["Marché", "Caractéristiques", "Rappels", "Sources à connecter"]
    )

    with tab_market:
        if not summary.empty:
            fig = px.line(
                summary,
                x="annee",
                y="prix_median",
                markers=True,
                title=f"Évolution du prix médian — {marque} {modele}",
                hover_data=["annonces", "km_median"],
            )
            st.plotly_chart(fig, width="stretch")
            st.dataframe(summary, width="stretch", hide_index=True)

    with tab_specs:
        specs = cached_technical(marque, modele)
        if specs.empty:
            st.info(
                "Aucune correspondance ADEME directe. Le catalogue ADEME couvre "
                "surtout les véhicules neufs récents et les libellés peuvent différer."
            )
        else:
            columns = [
                "description_commerciale", "energie", "carrosserie",
                "cylindree_cm3", "puissance_fiscale", "puissance_kw",
                "type_boite", "nombre_rapports", "conso_mixte_min",
                "conso_mixte_max", "autonomie_electrique_min",
                "autonomie_electrique_max", "co2_mixte_min",
                "co2_mixte_max", "prix_neuf_eur",
            ]
            st.dataframe(
                specs[[c for c in columns if c in specs]],
                width="stretch",
                hide_index=True,
            )

    with tab_recalls:
        recalls = cached_recalls(marque, modele)
        if recalls.empty:
            st.info(
                "Aucun rappel correspondant n'est chargé dans la base. "
                "Lance `python migrate_v3.py --with-recalls` pour tenter "
                "l'import RappelConso."
            )
        else:
            st.dataframe(
                recalls[
                    [
                        column for column in [
                            "date_publication", "produit", "motif",
                            "risques", "url",
                        ] if column in recalls
                    ]
                ],
                width="stretch",
                hide_index=True,
            )

    with tab_sources:
        catalog = cached_catalog()
        if catalog.empty:
            st.info("Le catalogue des sources n'est pas chargé.")
        else:
            preferred = catalog[
                catalog["categorie"].str.contains(
                    "Spécifications|Options|VIN|Rappels|Sécurité",
                    case=False,
                    regex=True,
                    na=False,
                )
            ].copy()
            st.dataframe(
                preferred[
                    [
                        "nom", "categorie", "couverture", "champs_utiles",
                        "acces", "cout", "integration_status", "url",
                    ]
                ],
                width="stretch",
                hide_index=True,
                column_config={
                    "url": st.column_config.LinkColumn("Lien"),
                },
            )


elif page == "Données & qualité":
    hero(
        "Données & qualité",
        "Contrôle la complétude des champs, la provenance, les imports et la feuille de route des sources.",
        [source_type, data_kind, source_label],
    )

    quality = cached_quality(source_type, data_kind, source)
    if not quality.empty:
        fig = px.bar(
            quality.sort_values("completude_pct"),
            x="completude_pct",
            y="champ",
            orientation="h",
            text="completude_pct",
            title="Complétude des champs du périmètre sélectionné",
        )
        fig.update_xaxes(range=[0, 100], title="Complétude (%)")
        fig.update_yaxes(title="")
        st.plotly_chart(fig, width="stretch")

    tab1, tab2, tab3 = st.tabs(
        ["Sources importées", "Catalogue de sources", "Journal d'import"]
    )

    with tab1:
        registry = cached_registry()
        st.dataframe(
            registry,
            width="stretch",
            hide_index=True,
            column_config={
                "source_url": st.column_config.LinkColumn("URL source"),
            },
        )

    with tab2:
        catalog = cached_catalog()
        if not catalog.empty:
            categories = ["Toutes"] + sorted(catalog["categorie"].unique().tolist())
            category = st.selectbox("Catégorie", categories)
            displayed = (
                catalog
                if category == "Toutes"
                else catalog[catalog["categorie"] == category]
            )
            st.dataframe(
                displayed,
                width="stretch",
                hide_index=True,
                column_config={
                    "url": st.column_config.LinkColumn("Lien"),
                },
            )

    with tab3:
        st.dataframe(
            cached_import_log(),
            width="stretch",
            hide_index=True,
        )


elif page == "Power BI":
    hero(
        "Power BI",
        "La V3 fournit un jeu en étoile, un thème visuel, des mesures DAX et un script d'export reproductible.",
        ["CSV", "DAX", "Thème JSON", "Modèle en étoile"],
    )

    st.markdown(
        """
        ### Procédure recommandée

        1. Lance `python export_powerbi_v3.py`.
        2. Dans Power BI Desktop, importe les fichiers du dossier
           `powerbi/data/`.
        3. Applique le thème `powerbi/theme_autovalue.json`.
        4. Crée les relations décrites dans `powerbi/MODELE_DONNEES.md`.
        5. Copie les mesures de `powerbi/MESURES_DAX.md`.

        L'export retire le JSON brut des annonces pour rendre le modèle plus
        léger. Le fichier PBIX n'est pas générable de façon fiable sans
        Power BI Desktop, mais tout le nécessaire pour le construire est fourni.
        """
    )

    downloads = [
        ("Thème Power BI", PROJECT_ROOT / "powerbi" / "theme_autovalue.json"),
        ("Mesures DAX", PROJECT_ROOT / "powerbi" / "MESURES_DAX.md"),
        ("Guide du modèle", PROJECT_ROOT / "powerbi" / "MODELE_DONNEES.md"),
        ("Guide de création", PROJECT_ROOT / "powerbi" / "README.md"),
    ]
    columns = st.columns(len(downloads))
    for column, (label, path) in zip(columns, downloads):
        if path.exists():
            column.download_button(
                label,
                path.read_bytes(),
                file_name=path.name,
                width="stretch",
            )

    exports_dir = PROJECT_ROOT / "powerbi" / "data"
    if exports_dir.exists():
        files = [
            {
                "fichier": path.name,
                "taille_Mo": round(path.stat().st_size / 1024 / 1024, 2),
            }
            for path in sorted(exports_dir.glob("*.csv"))
        ]
        if files:
            st.subheader("Exports présents")
            st.dataframe(pd.DataFrame(files), hide_index=True, width="stretch")
