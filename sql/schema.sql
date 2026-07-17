PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dim_marque (
    id_marque INTEGER PRIMARY KEY AUTOINCREMENT,
    nom_marque TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_modele (
    id_modele INTEGER PRIMARY KEY AUTOINCREMENT,
    id_marque INTEGER NOT NULL,
    nom_modele TEXT NOT NULL,
    UNIQUE (id_marque, nom_modele),
    FOREIGN KEY (id_marque) REFERENCES dim_marque(id_marque)
);

CREATE TABLE IF NOT EXISTS dim_generation (
    id_generation INTEGER PRIMARY KEY AUTOINCREMENT,
    id_modele INTEGER NOT NULL,
    nom_generation TEXT NOT NULL,
    annee_debut INTEGER,
    annee_fin INTEGER,
    UNIQUE (id_modele, nom_generation),
    FOREIGN KEY (id_modele) REFERENCES dim_modele(id_modele)
);

CREATE TABLE IF NOT EXISTS dim_motorisation (
    id_motorisation INTEGER PRIMARY KEY AUTOINCREMENT,
    nom_moteur TEXT NOT NULL,
    carburant TEXT NOT NULL DEFAULT '',
    puissance_ch INTEGER,
    UNIQUE (nom_moteur, carburant, puissance_ch)
);

CREATE TABLE IF NOT EXISTS dim_version (
    id_version INTEGER PRIMARY KEY AUTOINCREMENT,
    id_generation INTEGER NOT NULL,
    id_motorisation INTEGER NOT NULL,
    finition TEXT NOT NULL DEFAULT '',
    boite TEXT NOT NULL DEFAULT '',
    UNIQUE (id_generation, id_motorisation, finition, boite),
    FOREIGN KEY (id_generation) REFERENCES dim_generation(id_generation),
    FOREIGN KEY (id_motorisation) REFERENCES dim_motorisation(id_motorisation)
);

CREATE TABLE IF NOT EXISTS fact_annonce (
    id_annonce INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    id_annonce_source TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN ('real', 'demo')),
    id_version INTEGER,
    date_collecte TEXT NOT NULL,
    date_publication TEXT,
    data_kind TEXT NOT NULL DEFAULT 'manual',
    source_dataset TEXT,
    source_date TEXT,
    raw_json TEXT,
    marque TEXT NOT NULL,
    modele TEXT NOT NULL,
    generation TEXT,
    annee INTEGER NOT NULL,
    motorisation TEXT,
    carburant TEXT,
    puissance_ch INTEGER,
    boite TEXT,
    finition TEXT,
    kilometrage INTEGER NOT NULL,
    prix REAL NOT NULL,
    ville TEXT,
    departement TEXT,
    type_vendeur TEXT,
    url TEXT,
    garantie_mois INTEGER,
    nombre_proprietaires INTEGER,
    historique_entretien INTEGER,
    controle_technique INTEGER,
    version_brute TEXT,
    motorisation_normalisee TEXT,
    finition_normalisee TEXT,
    boite_detail TEXT,
    parsing_confidence REAL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(source, id_annonce_source),
    FOREIGN KEY (id_version) REFERENCES dim_version(id_version)
);

CREATE INDEX IF NOT EXISTS idx_annonce_scope
ON fact_annonce(source_type, data_kind, source);

CREATE INDEX IF NOT EXISTS idx_annonce_vehicle
ON fact_annonce(marque, modele, generation, annee, puissance_ch);

CREATE INDEX IF NOT EXISTS idx_annonce_price_km
ON fact_annonce(prix, kilometrage);

CREATE TABLE IF NOT EXISTS fact_historique_prix (
    id_historique INTEGER PRIMARY KEY AUTOINCREMENT,
    id_annonce INTEGER NOT NULL,
    date_observation TEXT NOT NULL,
    prix_observe REAL NOT NULL,
    UNIQUE (id_annonce, date_observation),
    FOREIGN KEY (id_annonce) REFERENCES fact_annonce(id_annonce)
);

CREATE TABLE IF NOT EXISTS source_registry (
    id_source INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL,
    data_kind TEXT NOT NULL,
    dataset_or_endpoint TEXT,
    access_mode TEXT,
    source_url TEXT,
    license_or_terms TEXT,
    retrieved_at TEXT,
    records_imported INTEGER DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS import_log (
    id_import INTEGER PRIMARY KEY AUTOINCREMENT,
    imported_at TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_file TEXT,
    source_type TEXT NOT NULL,
    data_kind TEXT NOT NULL,
    rows_read INTEGER DEFAULT 0,
    rows_normalized INTEGER DEFAULT 0,
    rows_imported INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    message TEXT
);

CREATE TABLE IF NOT EXISTS ademe_vehicle_reference (
    id_reference INTEGER PRIMARY KEY AUTOINCREMENT,
    imported_at TEXT NOT NULL,
    source_url TEXT NOT NULL,
    raw_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vehicle_technical_reference (
    id_spec INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    marque TEXT NOT NULL,
    libelle_modele TEXT,
    modele TEXT,
    groupe TEXT,
    description_commerciale TEXT,
    energie TEXT,
    carrosserie TEXT,
    cylindree_cm3 REAL,
    gamme TEXT,
    puissance_fiscale REAL,
    puissance_kw REAL,
    puissance_electrique_kw REAL,
    poids_vide_kg REAL,
    type_boite TEXT,
    nombre_rapports INTEGER,
    conso_mixte_min REAL,
    conso_mixte_max REAL,
    conso_electrique_min REAL,
    conso_electrique_max REAL,
    autonomie_electrique_min REAL,
    autonomie_electrique_max REAL,
    co2_mixte_min REAL,
    co2_mixte_max REAL,
    bonus_malus TEXT,
    bareme_bonus_malus REAL,
    prix_neuf_eur REAL,
    imported_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_tech_brand_model
ON vehicle_technical_reference(marque, modele);

CREATE TABLE IF NOT EXISTS fact_recall (
    id_recall INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    recall_id TEXT,
    date_publication TEXT,
    marque TEXT,
    modele TEXT,
    produit TEXT,
    motif TEXT,
    risques TEXT,
    description TEXT,
    url TEXT,
    raw_json TEXT,
    UNIQUE(source, recall_id)
);

CREATE INDEX IF NOT EXISTS idx_recall_brand_model
ON fact_recall(marque, modele);

CREATE TABLE IF NOT EXISTS fact_safety_rating (
    id_rating INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    marque TEXT NOT NULL,
    modele TEXT NOT NULL,
    annee_test INTEGER,
    etoiles REAL,
    adulte_pct REAL,
    enfant_pct REAL,
    usagers_vulnerables_pct REAL,
    aides_securite_pct REAL,
    url TEXT,
    UNIQUE(source, marque, modele, annee_test)
);

CREATE TABLE IF NOT EXISTS data_source_catalog (
    id_source_catalog INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL UNIQUE,
    categorie TEXT NOT NULL,
    organisme TEXT,
    couverture TEXT,
    champs_utiles TEXT,
    acces TEXT,
    cout TEXT,
    licence_conditions TEXT,
    url TEXT NOT NULL,
    priorite INTEGER DEFAULT 3,
    integration_status TEXT DEFAULT 'documented',
    notes TEXT
);

CREATE TABLE IF NOT EXISTS fact_market_summary (
    source_type TEXT NOT NULL,
    data_kind TEXT NOT NULL,
    source TEXT NOT NULL,
    marque TEXT NOT NULL,
    modele TEXT NOT NULL,
    annee INTEGER NOT NULL,
    carburant TEXT,
    boite TEXT,
    annonces INTEGER NOT NULL,
    prix_moyen REAL,
    prix_median REAL,
    prix_p25 REAL,
    prix_p75 REAL,
    kilometrage_median REAL,
    PRIMARY KEY (
        source_type, data_kind, source, marque, modele, annee,
        carburant, boite
    )
);

CREATE TABLE IF NOT EXISTS fact_analyse_achat (
    id_analyse INTEGER PRIMARY KEY AUTOINCREMENT,
    date_analyse TEXT NOT NULL,
    marque TEXT NOT NULL,
    modele TEXT NOT NULL,
    generation TEXT,
    annee INTEGER,
    motorisation TEXT,
    puissance_ch INTEGER,
    boite TEXT,
    finition TEXT,
    kilometrage INTEGER,
    prix_demande REAL,
    prix_estime REAL,
    prix_p25 REAL,
    prix_median REAL,
    prix_p75 REAL,
    nb_comparables INTEGER,
    ecart_euros REAL,
    ecart_pct REAL,
    score_prix REAL,
    score_confiance REAL,
    score_opportunite REAL,
    verdict TEXT,
    source_type TEXT,
    data_kind TEXT,
    source_name TEXT
);
