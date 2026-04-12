-- MurBrain Schema

-- Neuronen
CREATE TABLE IF NOT EXISTS neurons (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    neuron_type TEXT NOT NULL DEFAULT 'entity',
    entity_type TEXT NOT NULL DEFAULT 'concept',
    activation REAL DEFAULT 0.0,
    resting_potential REAL DEFAULT 0.0,
    threshold REAL DEFAULT 0.3,
    last_activated TEXT,
    activation_count INTEGER DEFAULT 0,
    summary TEXT DEFAULT '',
    aliases_json TEXT DEFAULT '[]',
    attributes_json TEXT DEFAULT '{}',
    sensitive INTEGER DEFAULT 0,
    group_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Synapsen
CREATE TABLE IF NOT EXISTS synapses (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES neurons(id),
    target_id TEXT NOT NULL REFERENCES neurons(id),
    weight REAL DEFAULT 0.1,
    relation_type TEXT DEFAULT 'associated',
    bidirectional INTEGER DEFAULT 0,
    formation_count INTEGER DEFAULT 1,
    last_strengthened TEXT,
    decay_rate REAL DEFAULT 0.01,
    valid_from TEXT NOT NULL,
    valid_until TEXT,
    episode_ids_json TEXT DEFAULT '[]',
    dormant INTEGER DEFAULT 0,
    group_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(source_id, target_id, relation_type)
);

-- Erlebnisse (vor Episoden wegen FK)
CREATE TABLE IF NOT EXISTS experiences (
    id TEXT PRIMARY KEY,
    title TEXT,
    summary TEXT,
    start_time TEXT NOT NULL,
    end_time TEXT,
    episode_count INTEGER DEFAULT 0,
    dominant_neurons_json TEXT DEFAULT '[]',
    group_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Episoden
CREATE TABLE IF NOT EXISTS episodes (
    id TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    episode_type TEXT NOT NULL,
    source TEXT NOT NULL,
    source_description TEXT,
    reference_time TEXT NOT NULL,
    created_at TEXT NOT NULL,
    group_id TEXT NOT NULL,
    metadata_json TEXT DEFAULT '{}',
    processed INTEGER DEFAULT 0,
    experience_id TEXT REFERENCES experiences(id),
    intensity REAL DEFAULT 0.5
);

-- Fakten
CREATE TABLE IF NOT EXISTS facts (
    id TEXT PRIMARY KEY,
    neuron_id TEXT NOT NULL REFERENCES neurons(id),
    fact_type TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_until TEXT,
    confidence REAL DEFAULT 1.0,
    episode_id TEXT REFERENCES episodes(id),
    superseded_by TEXT,
    source TEXT DEFAULT 'extracted',
    group_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Episodische Kanten
CREATE TABLE IF NOT EXISTS episodic_edges (
    episode_id TEXT NOT NULL REFERENCES episodes(id),
    neuron_id TEXT NOT NULL REFERENCES neurons(id),
    role TEXT NOT NULL DEFAULT 'mentioned',
    PRIMARY KEY (episode_id, neuron_id, role)
);

-- Agent Learnings
CREATE TABLE IF NOT EXISTS agent_learnings (
    id TEXT PRIMARY KEY,
    agent_name TEXT NOT NULL,
    neuron_id TEXT NOT NULL REFERENCES neurons(id),
    confidence REAL DEFAULT 0.5,
    success_count INTEGER DEFAULT 0,
    error_count INTEGER DEFAULT 0,
    last_correction TEXT,
    notes TEXT DEFAULT '',
    group_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(agent_name, neuron_id, group_id)
);

-- DNA Versionen
CREATE TABLE IF NOT EXISTS dna_versions (
    pack_name TEXT PRIMARY KEY,
    version TEXT NOT NULL,
    loaded_at TEXT NOT NULL,
    neuron_count INTEGER,
    synapse_count INTEGER
);

-- Ingest State
CREATE TABLE IF NOT EXISTS ingest_state (
    source TEXT PRIMARY KEY,
    last_processed TEXT,
    metadata_json TEXT DEFAULT '{}'
);

-- Update History
CREATE TABLE IF NOT EXISTS update_history (
    id TEXT PRIMARY KEY,
    pack_name TEXT NOT NULL,
    old_version TEXT,
    new_version TEXT NOT NULL,
    facts_updated INTEGER DEFAULT 0,
    facts_added INTEGER DEFAULT 0,
    neurons_updated INTEGER DEFAULT 0,
    neurons_added INTEGER DEFAULT 0,
    changelog TEXT,
    applied_at TEXT NOT NULL,
    source TEXT DEFAULT 'auto_update'
);

-- Merge History
CREATE TABLE IF NOT EXISTS merge_history (
    id TEXT PRIMARY KEY,
    source_tool TEXT NOT NULL,
    source_path TEXT NOT NULL,
    merged_at TEXT NOT NULL,
    neurons_merged INTEGER,
    neurons_new INTEGER,
    synapses_merged INTEGER,
    synapses_new INTEGER,
    episodes_imported INTEGER,
    backup_path TEXT
);

-- LoRA Training Queue
CREATE TABLE IF NOT EXISTS lora_training_queue (
    id TEXT PRIMARY KEY,
    agent_name TEXT NOT NULL,
    category TEXT,
    instruction TEXT NOT NULL,
    input_text TEXT DEFAULT '',
    output_text TEXT NOT NULL,
    cot_format TEXT,
    source_tool TEXT NOT NULL,
    source_file TEXT,
    verified INTEGER DEFAULT 0,
    verification_method TEXT,
    difficulty TEXT DEFAULT 'mittel',
    used_for_training INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);

-- Full-Text Search
CREATE VIRTUAL TABLE IF NOT EXISTS neurons_fts USING fts5(
    name, summary, content='neurons', content_rowid='rowid'
);
CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(
    content, source_description, content='episodes', content_rowid='rowid'
);

-- FTS Trigger: Sync neurons
CREATE TRIGGER IF NOT EXISTS neurons_ai AFTER INSERT ON neurons BEGIN
    INSERT INTO neurons_fts(rowid, name, summary) VALUES (new.rowid, new.name, new.summary);
END;
CREATE TRIGGER IF NOT EXISTS neurons_ad AFTER DELETE ON neurons BEGIN
    INSERT INTO neurons_fts(neurons_fts, rowid, name, summary) VALUES ('delete', old.rowid, old.name, old.summary);
END;
CREATE TRIGGER IF NOT EXISTS neurons_au AFTER UPDATE ON neurons BEGIN
    INSERT INTO neurons_fts(neurons_fts, rowid, name, summary) VALUES ('delete', old.rowid, old.name, old.summary);
    INSERT INTO neurons_fts(rowid, name, summary) VALUES (new.rowid, new.name, new.summary);
END;

-- FTS Trigger: Sync episodes
CREATE TRIGGER IF NOT EXISTS episodes_ai AFTER INSERT ON episodes BEGIN
    INSERT INTO episodes_fts(rowid, content, source_description) VALUES (new.rowid, new.content, new.source_description);
END;
CREATE TRIGGER IF NOT EXISTS episodes_ad AFTER DELETE ON episodes BEGIN
    INSERT INTO episodes_fts(episodes_fts, rowid, content, source_description) VALUES ('delete', old.rowid, old.content, old.source_description);
END;
CREATE TRIGGER IF NOT EXISTS episodes_au AFTER UPDATE ON episodes BEGIN
    INSERT INTO episodes_fts(episodes_fts, rowid, content, source_description) VALUES ('delete', old.rowid, old.content, old.source_description);
    INSERT INTO episodes_fts(rowid, content, source_description) VALUES (new.rowid, new.content, new.source_description);
END;

-- Indices
CREATE INDEX IF NOT EXISTS idx_neurons_name ON neurons(name);
CREATE INDEX IF NOT EXISTS idx_neurons_type ON neurons(entity_type);
CREATE INDEX IF NOT EXISTS idx_neurons_activation ON neurons(activation);
CREATE INDEX IF NOT EXISTS idx_neurons_group ON neurons(group_id);
CREATE INDEX IF NOT EXISTS idx_synapses_source ON synapses(source_id);
CREATE INDEX IF NOT EXISTS idx_synapses_target ON synapses(target_id);
CREATE INDEX IF NOT EXISTS idx_synapses_weight ON synapses(weight);
CREATE INDEX IF NOT EXISTS idx_synapses_dormant ON synapses(dormant);
CREATE INDEX IF NOT EXISTS idx_episodes_time ON episodes(reference_time);
CREATE INDEX IF NOT EXISTS idx_episodes_type ON episodes(episode_type);
CREATE INDEX IF NOT EXISTS idx_episodes_experience ON episodes(experience_id);
CREATE INDEX IF NOT EXISTS idx_facts_neuron ON facts(neuron_id);
CREATE INDEX IF NOT EXISTS idx_facts_key ON facts(key);
CREATE INDEX IF NOT EXISTS idx_facts_valid ON facts(valid_from, valid_until);
CREATE INDEX IF NOT EXISTS idx_agent_learnings_agent ON agent_learnings(agent_name);
CREATE INDEX IF NOT EXISTS idx_lora_agent ON lora_training_queue(agent_name);
