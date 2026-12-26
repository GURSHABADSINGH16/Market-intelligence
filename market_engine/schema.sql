PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    source_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    organisation TEXT,
    source_type TEXT NOT NULL CHECK (source_type IN ('api','csv','manual','website','model')),
    base_url TEXT,
    reliability_tier TEXT NOT NULL DEFAULT 'unrated' CHECK (reliability_tier IN ('primary','industry','secondary','unrated')),
    access_status TEXT NOT NULL DEFAULT 'not_configured' CHECK (access_status IN ('available','registration_required','manual_download','not_configured','unavailable')),
    notes TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS commodities (
    id INTEGER PRIMARY KEY,
    commodity_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    commodity_type TEXT NOT NULL CHECK (commodity_type IN ('raw_crop','oilseed','oil','meal_cake','grain','milling_byproduct','compound_feed','other')),
    standard_unit TEXT NOT NULL DEFAULT 'quintal',
    is_crop INTEGER NOT NULL DEFAULT 0,
    is_market_tracked INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS commodity_aliases (
    id INTEGER PRIMARY KEY,
    commodity_id INTEGER NOT NULL REFERENCES commodities(id),
    alias TEXT NOT NULL COLLATE NOCASE UNIQUE
);

CREATE TABLE IF NOT EXISTS commodity_relationships (
    id INTEGER PRIMARY KEY,
    input_commodity_id INTEGER NOT NULL REFERENCES commodities(id),
    output_commodity_id INTEGER NOT NULL REFERENCES commodities(id),
    relationship_type TEXT NOT NULL,
    conversion_factor REAL,
    conversion_unit TEXT,
    notes TEXT,
    UNIQUE(input_commodity_id, output_commodity_id, relationship_type)
);

CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY,
    country TEXT NOT NULL DEFAULT 'India',
    state TEXT NOT NULL,
    district TEXT,
    market_name TEXT,
    latitude REAL,
    longitude REAL,
    location_type TEXT NOT NULL DEFAULT 'district' CHECK (location_type IN ('state','district','mandi','weather_point','other')),
    crop_focus TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    UNIQUE(state, district, market_name)
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY,
    dataset_type TEXT NOT NULL CHECK (dataset_type IN ('crop_area','crop_production','crop_yield','weather','mandi_price','mandi_arrival','stock','trade','crushing','consumption','shop_quote','market_event','manual_note')),
    commodity_id INTEGER REFERENCES commodities(id),
    location_id INTEGER REFERENCES locations(id),
    observed_on TEXT NOT NULL,
    period_start TEXT,
    period_end TEXT,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    grade TEXT,
    variety TEXT,
    market_name TEXT,
    currency TEXT NOT NULL DEFAULT 'INR',
    source_id INTEGER REFERENCES sources(id),
    source_record_key TEXT,
    retrieved_at TEXT NOT NULL DEFAULT (datetime('now')),
    quality_status TEXT NOT NULL DEFAULT 'unreviewed' CHECK (quality_status IN ('valid','unreviewed','suspect','rejected')),
    notes TEXT,
    UNIQUE(dataset_type, commodity_id, location_id, observed_on, metric, unit, market_name, grade, variety, source_id, source_record_key)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_observations_source_key
ON observations(source_id, source_record_key) WHERE source_record_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_observations_lookup ON observations(dataset_type, commodity_id, observed_on);
CREATE INDEX IF NOT EXISTS idx_observations_location ON observations(location_id, observed_on);

CREATE TABLE IF NOT EXISTS collection_runs (
    id INTEGER PRIMARY KEY,
    source_id INTEGER REFERENCES sources(id),
    collector_name TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('running','success','partial','failed')),
    records_seen INTEGER NOT NULL DEFAULT 0,
    records_inserted INTEGER NOT NULL DEFAULT 0,
    records_skipped INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    request_summary TEXT
);

CREATE TABLE IF NOT EXISTS crop_seasons (
    id INTEGER PRIMARY KEY,
    season_key TEXT NOT NULL,
    crop_commodity_id INTEGER NOT NULL REFERENCES commodities(id),
    state TEXT NOT NULL,
    district TEXT,
    sowing_year INTEGER NOT NULL,
    season_name TEXT NOT NULL DEFAULT 'rabi',
    area_sown_ha REAL,
    area_harvested_ha REAL,
    production_tonnes REAL,
    yield_kg_ha REAL,
    estimate_stage TEXT NOT NULL DEFAULT 'unverified',
    source_id INTEGER REFERENCES sources(id),
    source_published_on TEXT,
    retrieved_at TEXT NOT NULL DEFAULT (datetime('now')),
    notes TEXT,
    UNIQUE(season_key, crop_commodity_id, state, district, estimate_stage)
);

CREATE TABLE IF NOT EXISTS weather_points (
    id INTEGER PRIMARY KEY,
    location_id INTEGER NOT NULL UNIQUE REFERENCES locations(id),
    provider TEXT NOT NULL DEFAULT 'NASA_POWER',
    enabled INTEGER NOT NULL DEFAULT 1,
    last_synced_on TEXT
);

CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    commodity_id INTEGER REFERENCES commodities(id),
    location_id INTEGER REFERENCES locations(id),
    target_metric TEXT NOT NULL,
    horizon_days INTEGER NOT NULL,
    target_date TEXT,
    predicted_value REAL,
    lower_bound REAL,
    upper_bound REAL,
    unit TEXT,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    forecast_status TEXT NOT NULL CHECK (forecast_status IN ('ready','insufficient_data','experimental','superseded')),
    confidence_label TEXT,
    explanation TEXT,
    feature_snapshot_json TEXT,
    source_cutoff_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_forecasts_target ON forecasts(commodity_id, target_metric, target_date);

CREATE TABLE IF NOT EXISTS forecast_evaluations (
    id INTEGER PRIMARY KEY,
    forecast_id INTEGER NOT NULL REFERENCES forecasts(id),
    evaluated_at TEXT NOT NULL DEFAULT (datetime('now')),
    actual_value REAL NOT NULL,
    absolute_error REAL,
    percentage_error REAL,
    directional_hit INTEGER,
    evaluation_source_id INTEGER REFERENCES sources(id),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS market_feedback (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    commodity_id INTEGER REFERENCES commodities(id),
    location_id INTEGER REFERENCES locations(id),
    author_label TEXT,
    observation_text TEXT NOT NULL,
    expected_direction TEXT CHECK (expected_direction IN ('up','down','stable','uncertain')),
    expected_horizon_days INTEGER,
    confidence_label TEXT,
    linked_forecast_id INTEGER REFERENCES forecasts(id),
    outcome_notes TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    setting_key TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE VIEW IF NOT EXISTS v_latest_observations AS
SELECT o.*, c.name AS commodity_name, l.state, l.district, s.name AS source_name
FROM observations o
LEFT JOIN commodities c ON c.id = o.commodity_id
LEFT JOIN locations l ON l.id = o.location_id
LEFT JOIN sources s ON s.id = o.source_id;
