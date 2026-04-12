"""BrainGraph — SQLite CRUD für das neuronale Netz."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import (
    Episode, EpisodicEdge, Experience, Fact, Neuron, Synapse,
)

_SCHEMA_PATH = Path(__file__).parent / "db" / "schema.sql"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _levenshtein(a: str, b: str) -> int:
    """Minimale Levenshtein-Distanz (stdlib only)."""
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j] + 1, prev[j + 1] + 1, prev[j] + cost))
        prev = curr
    return prev[-1]


class BrainGraph:
    """SQLite CRUD für das neuronale Netz."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self._apply_schema()

    def _apply_schema(self) -> None:
        schema = _SCHEMA_PATH.read_text(encoding="utf-8")
        self.conn.executescript(schema)
        # Safe migration: add correction_count column if not present
        try:
            self.conn.execute("ALTER TABLE neurons ADD COLUMN correction_count INTEGER DEFAULT 0")
            self.conn.commit()
        except sqlite3.OperationalError:
            # Column already exists — silently ignore
            pass

        # Safe migrations: ensure updated_at exists on all sync-relevant tables
        # neurons already has updated_at in schema; synapses/episodes/facts may not
        for table in ("synapses", "episodes", "facts"):
            try:
                self.conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN updated_at TEXT DEFAULT CURRENT_TIMESTAMP"
                )
                self.conn.commit()
            except sqlite3.OperationalError:
                # Column already exists — silently ignore
                pass

        # Safe migration: archived_neurons table for compression archival (SDK-04)
        try:
            self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS archived_neurons (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                neuron_type TEXT NOT NULL DEFAULT 'entity',
                entity_type TEXT NOT NULL DEFAULT 'concept',
                aliases_json TEXT DEFAULT '[]',
                attributes_json TEXT DEFAULT '{}',
                group_id TEXT NOT NULL,
                archived_reason TEXT NOT NULL,
                archived_at TEXT NOT NULL,
                merged_into_id TEXT,
                original_data_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_archived_group ON archived_neurons(group_id);
            CREATE INDEX IF NOT EXISTS idx_archived_merged_into ON archived_neurons(merged_into_id);
            """)
            self.conn.commit()
        except sqlite3.OperationalError:
            pass

    # ── Neuronen ──

    def upsert_neuron(self, neuron: Neuron) -> None:
        now = _now()
        if not neuron.created_at:
            neuron.created_at = now
        if not neuron.updated_at:
            neuron.updated_at = now
        self.conn.execute(
            """INSERT INTO neurons (id, name, neuron_type, entity_type, activation,
               resting_potential, threshold, last_activated, activation_count,
               summary, aliases_json, attributes_json, sensitive, group_id,
               created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
               name=excluded.name, neuron_type=excluded.neuron_type,
               entity_type=excluded.entity_type, activation=excluded.activation,
               resting_potential=excluded.resting_potential, threshold=excluded.threshold,
               last_activated=excluded.last_activated, activation_count=excluded.activation_count,
               summary=excluded.summary, aliases_json=excluded.aliases_json,
               attributes_json=excluded.attributes_json, sensitive=excluded.sensitive,
               updated_at=excluded.updated_at""",
            (neuron.id, neuron.name, neuron.neuron_type, neuron.entity_type,
             neuron.activation, neuron.resting_potential, neuron.threshold,
             neuron.last_activated, neuron.activation_count, neuron.summary,
             neuron.aliases_json, neuron.attributes_json, int(neuron.sensitive),
             neuron.group_id, neuron.created_at, neuron.updated_at),
        )
        self.conn.commit()

    def _row_to_neuron(self, row: tuple) -> Neuron:
        return Neuron(
            id=row[0], name=row[1], neuron_type=row[2], entity_type=row[3],
            activation=row[4], resting_potential=row[5], threshold=row[6],
            last_activated=row[7] or "", activation_count=row[8],
            summary=row[9] or "", aliases_json=row[10] or "[]",
            attributes_json=row[11] or "{}", sensitive=bool(row[12]),
            group_id=row[13], created_at=row[14], updated_at=row[15],
        )

    def get_neuron(self, neuron_id: str) -> Neuron | None:
        row = self.conn.execute("SELECT * FROM neurons WHERE id=?", (neuron_id,)).fetchone()
        return self._row_to_neuron(row) if row else None

    def get_neuron_by_name(self, name: str, group_id: str) -> Neuron | None:
        row = self.conn.execute(
            "SELECT * FROM neurons WHERE LOWER(name)=LOWER(?) AND group_id=?",
            (name, group_id),
        ).fetchone()
        return self._row_to_neuron(row) if row else None

    def get_or_create_neuron(self, name: str, neuron_type: str = "entity", group_id: str = "default") -> str:
        """Find a neuron by name in group_id, or create it if it doesn't exist.

        Returns the neuron ID (str).
        Idempotent — safe to call multiple times with the same args.
        """
        import uuid
        existing = self.get_neuron_by_name(name, group_id)
        if existing:
            return existing.id
        now = _now()
        nid = str(uuid.uuid4())
        neuron = Neuron(
            id=nid,
            name=name,
            neuron_type=neuron_type,
            entity_type=neuron_type,
            group_id=group_id,
            created_at=now,
            updated_at=now,
        )
        self.upsert_neuron(neuron)
        return nid

    def get_facts_by_key(self, group_id: str, key: str) -> list[Fact]:
        """Query all current (non-expired) facts for a group filtered by key."""
        rows = self.conn.execute(
            "SELECT * FROM facts WHERE group_id=? AND key=? AND valid_until IS NULL",
            (group_id, key),
        ).fetchall()
        return [self._row_to_fact(r) for r in rows]

    def find_neuron(self, name: str, group_id: str) -> Neuron | None:
        """Findet Neuron by Name, Alias, oder Levenshtein < 2."""
        # Exakter Match
        n = self.get_neuron_by_name(name, group_id)
        if n:
            return n
        # Alias-Match
        rows = self.conn.execute(
            "SELECT * FROM neurons WHERE group_id=?", (group_id,)
        ).fetchall()
        name_lower = name.lower()
        for row in rows:
            neuron = self._row_to_neuron(row)
            aliases = json.loads(neuron.aliases_json)
            for alias in aliases:
                if alias.lower() == name_lower:
                    return neuron
        # Levenshtein
        threshold = 2 if len(name) <= 6 else 3
        best, best_dist = None, threshold + 1
        for row in rows:
            neuron = self._row_to_neuron(row)
            dist = _levenshtein(name_lower, neuron.name.lower())
            if dist < best_dist:
                best, best_dist = neuron, dist
        if best_dist <= threshold:
            return best
        return None

    def get_neurons_by_type(self, entity_type: str, group_id: str) -> list[Neuron]:
        rows = self.conn.execute(
            "SELECT * FROM neurons WHERE entity_type=? AND group_id=?",
            (entity_type, group_id),
        ).fetchall()
        return [self._row_to_neuron(r) for r in rows]

    def get_all_neurons(self, group_id: str) -> list[Neuron]:
        rows = self.conn.execute(
            "SELECT * FROM neurons WHERE group_id=?", (group_id,)
        ).fetchall()
        return [self._row_to_neuron(r) for r in rows]

    def update_activation(self, neuron_id: str, activation: float) -> None:
        self.conn.execute(
            "UPDATE neurons SET activation=?, last_activated=?, updated_at=? WHERE id=?",
            (activation, _now(), _now(), neuron_id),
        )

    def update_activations_batch(self, updates: list[tuple[str, float]]) -> None:
        """Batch-Update für Performance."""
        now = _now()
        self.conn.executemany(
            "UPDATE neurons SET activation=?, last_activated=?, updated_at=? WHERE id=?",
            [(act, now, now, nid) for nid, act in updates],
        )
        self.conn.commit()

    def increment_activation_count(self, neuron_id: str) -> None:
        self.conn.execute(
            "UPDATE neurons SET activation_count=activation_count+1, updated_at=? WHERE id=?",
            (_now(), neuron_id),
        )

    def increment_correction_count(self, neuron_id: str) -> None:
        """Increment correction_count for a neuron (used by feedback API)."""
        self.conn.execute(
            "UPDATE neurons SET correction_count=correction_count+1, updated_at=? WHERE id=?",
            (_now(), neuron_id),
        )
        self.conn.commit()

    # ── Synapsen ──

    def add_synapse(self, synapse: Synapse) -> None:
        if not synapse.created_at:
            synapse.created_at = _now()
        if not synapse.valid_from:
            synapse.valid_from = synapse.created_at
        self.conn.execute(
            """INSERT INTO synapses (id, source_id, target_id, weight, relation_type,
               bidirectional, formation_count, last_strengthened, decay_rate,
               valid_from, valid_until, episode_ids_json, dormant, group_id, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(source_id, target_id, relation_type) DO UPDATE SET
               weight=MAX(synapses.weight, excluded.weight),
               formation_count=synapses.formation_count+1,
               last_strengthened=excluded.last_strengthened,
               dormant=0""",
            (synapse.id, synapse.source_id, synapse.target_id, synapse.weight,
             synapse.relation_type, int(synapse.bidirectional), synapse.formation_count,
             synapse.last_strengthened or _now(), synapse.decay_rate,
             synapse.valid_from, synapse.valid_until, synapse.episode_ids_json,
             int(synapse.dormant), synapse.group_id, synapse.created_at),
        )
        self.conn.commit()

    def _row_to_synapse(self, row: tuple) -> Synapse:
        return Synapse(
            id=row[0], source_id=row[1], target_id=row[2], weight=row[3],
            relation_type=row[4], bidirectional=bool(row[5]),
            formation_count=row[6], last_strengthened=row[7] or "",
            decay_rate=row[8], valid_from=row[9] or "", valid_until=row[10],
            episode_ids_json=row[11] or "[]", dormant=bool(row[12]),
            group_id=row[13], created_at=row[14],
        )

    def get_synapse(self, source_id: str, target_id: str, relation_type: str) -> Synapse | None:
        row = self.conn.execute(
            "SELECT * FROM synapses WHERE source_id=? AND target_id=? AND relation_type=?",
            (source_id, target_id, relation_type),
        ).fetchone()
        return self._row_to_synapse(row) if row else None

    def get_synapses_from(self, neuron_id: str, include_dormant: bool = False) -> list[Synapse]:
        q = "SELECT * FROM synapses WHERE source_id=?"
        if not include_dormant:
            q += " AND dormant=0"
        return [self._row_to_synapse(r) for r in self.conn.execute(q, (neuron_id,)).fetchall()]

    def get_synapses_to(self, neuron_id: str, include_dormant: bool = False) -> list[Synapse]:
        q = "SELECT * FROM synapses WHERE target_id=?"
        if not include_dormant:
            q += " AND dormant=0"
        return [self._row_to_synapse(r) for r in self.conn.execute(q, (neuron_id,)).fetchall()]

    def get_all_active_synapses(self) -> list[Synapse]:
        """Alle nicht-dormanten Synapsen (für Batch-Operationen)."""
        rows = self.conn.execute("SELECT * FROM synapses WHERE dormant=0").fetchall()
        return [self._row_to_synapse(r) for r in rows]

    def get_connected_synapses_batch(self, neuron_ids: set[str], include_dormant: bool = False) -> list[Synapse]:
        """Batch-Load: Alle Synapsen die von/zu einem Set von Neuronen gehen."""
        if not neuron_ids:
            return []
        placeholders = ",".join("?" * len(neuron_ids))
        ids = list(neuron_ids)
        q = f"""SELECT * FROM synapses
                WHERE (source_id IN ({placeholders}) OR target_id IN ({placeholders}))"""
        if not include_dormant:
            q += " AND dormant=0"
        rows = self.conn.execute(q, ids + ids).fetchall()
        return [self._row_to_synapse(r) for r in rows]

    def update_synapse_weight(self, synapse_id: str, new_weight: float) -> None:
        self.conn.execute(
            "UPDATE synapses SET weight=?, last_strengthened=? WHERE id=?",
            (new_weight, _now(), synapse_id),
        )
        self.conn.commit()

    def set_dormant(self, synapse_id: str, dormant: bool) -> None:
        self.conn.execute(
            "UPDATE synapses SET dormant=? WHERE id=?", (int(dormant), synapse_id)
        )
        self.conn.commit()

    def update_synapses_batch(self, updates: list[tuple[float, bool, str]]) -> None:
        """Batch: (weight, dormant, synapse_id)."""
        now = _now()
        self.conn.executemany(
            "UPDATE synapses SET weight=?, dormant=?, last_strengthened=? WHERE id=?",
            [(w, int(d), now, sid) for w, d, sid in updates],
        )
        self.conn.commit()

    # ── Episoden ──

    def add_episode(self, episode: Episode) -> None:
        if not episode.created_at:
            episode.created_at = _now()
        self.conn.execute(
            """INSERT INTO episodes (id, content, episode_type, source, source_description,
               reference_time, created_at, group_id, metadata_json, processed,
               experience_id, intensity)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (episode.id, episode.content, episode.episode_type, episode.source,
             episode.source_description, episode.reference_time, episode.created_at,
             episode.group_id, episode.metadata_json, int(episode.processed),
             episode.experience_id, episode.intensity),
        )
        self.conn.commit()

    def _row_to_episode(self, row: tuple) -> Episode:
        return Episode(
            id=row[0], content=row[1], episode_type=row[2], source=row[3],
            source_description=row[4] or "", reference_time=row[5],
            created_at=row[6], group_id=row[7], metadata_json=row[8] or "{}",
            processed=bool(row[9]), experience_id=row[10], intensity=row[11],
        )

    def get_episode(self, episode_id: str) -> Episode | None:
        row = self.conn.execute("SELECT * FROM episodes WHERE id=?", (episode_id,)).fetchone()
        return self._row_to_episode(row) if row else None

    def get_recent_episodes(self, group_id: str, limit: int = 20) -> list[Episode]:
        rows = self.conn.execute(
            "SELECT * FROM episodes WHERE group_id=? ORDER BY reference_time DESC LIMIT ?",
            (group_id, limit),
        ).fetchall()
        return [self._row_to_episode(r) for r in rows]

    def mark_processed(self, episode_id: str) -> None:
        self.conn.execute("UPDATE episodes SET processed=1 WHERE id=?", (episode_id,))
        self.conn.commit()

    # ── Erlebnisse ──

    def add_experience(self, experience: Experience) -> None:
        if not experience.created_at:
            experience.created_at = _now()
        self.conn.execute(
            """INSERT INTO experiences (id, title, summary, start_time, end_time,
               episode_count, dominant_neurons_json, group_id, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (experience.id, experience.title, experience.summary,
             experience.start_time, experience.end_time, experience.episode_count,
             experience.dominant_neurons_json, experience.group_id, experience.created_at),
        )
        self.conn.commit()

    def get_current_experience(self, group_id: str) -> Experience | None:
        row = self.conn.execute(
            "SELECT * FROM experiences WHERE group_id=? AND end_time IS NULL ORDER BY start_time DESC LIMIT 1",
            (group_id,),
        ).fetchone()
        if not row:
            return None
        return Experience(
            id=row[0], title=row[1], summary=row[2] or "", start_time=row[3],
            end_time=row[4], episode_count=row[5],
            dominant_neurons_json=row[6] or "[]", group_id=row[7], created_at=row[8],
        )

    # ── Fakten ──

    def add_fact(self, fact: Fact) -> None:
        if not fact.created_at:
            fact.created_at = _now()
        self.conn.execute(
            """INSERT INTO facts (id, neuron_id, fact_type, key, value, valid_from,
               valid_until, confidence, episode_id, superseded_by, source, group_id, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (fact.id, fact.neuron_id, fact.fact_type, fact.key, fact.value,
             fact.valid_from, fact.valid_until, fact.confidence,
             fact.episode_id if fact.episode_id else None,
             fact.superseded_by, fact.source, fact.group_id, fact.created_at),
        )
        self.conn.commit()

    def _row_to_fact(self, row: tuple) -> Fact:
        return Fact(
            id=row[0], neuron_id=row[1], fact_type=row[2], key=row[3], value=row[4],
            valid_from=row[5], valid_until=row[6], confidence=row[7],
            episode_id=row[8] or "", superseded_by=row[9],
            source=row[10] or "extracted", group_id=row[11], created_at=row[12],
        )

    def get_current_facts(self, neuron_id: str) -> list[Fact]:
        rows = self.conn.execute(
            "SELECT * FROM facts WHERE neuron_id=? AND valid_until IS NULL",
            (neuron_id,),
        ).fetchall()
        return [self._row_to_fact(r) for r in rows]

    def get_fact_history(self, neuron_id: str, key: str) -> list[Fact]:
        rows = self.conn.execute(
            "SELECT * FROM facts WHERE neuron_id=? AND key=? ORDER BY valid_from DESC",
            (neuron_id, key),
        ).fetchall()
        return [self._row_to_fact(r) for r in rows]

    def invalidate_fact(self, fact_id: str, superseded_by: str, timestamp: str) -> None:
        self.conn.execute(
            "UPDATE facts SET valid_until=?, superseded_by=? WHERE id=?",
            (timestamp, superseded_by, fact_id),
        )
        self.conn.commit()

    # ── Episodische Kanten ──

    def add_episodic_edge(self, edge: EpisodicEdge) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO episodic_edges (episode_id, neuron_id, role) VALUES (?,?,?)",
            (edge.episode_id, edge.neuron_id, edge.role),
        )
        self.conn.commit()

    def get_episodes_for_neuron(self, neuron_id: str, limit: int = 10) -> list[Episode]:
        rows = self.conn.execute(
            """SELECT e.* FROM episodes e
               JOIN episodic_edges ee ON e.id=ee.episode_id
               WHERE ee.neuron_id=?
               ORDER BY e.reference_time DESC LIMIT ?""",
            (neuron_id, limit),
        ).fetchall()
        return [self._row_to_episode(r) for r in rows]

    def get_neurons_for_episode(self, episode_id: str) -> list[Neuron]:
        rows = self.conn.execute(
            """SELECT n.* FROM neurons n
               JOIN episodic_edges ee ON n.id=ee.neuron_id
               WHERE ee.episode_id=?""",
            (episode_id,),
        ).fetchall()
        return [self._row_to_neuron(r) for r in rows]

    # ── FTS ──

    def search_neurons(self, query: str, group_id: str, limit: int = 10) -> list[Neuron]:
        try:
            rows = self.conn.execute(
                """SELECT n.* FROM neurons n
                   JOIN neurons_fts f ON n.rowid=f.rowid
                   WHERE neurons_fts MATCH ? AND n.group_id=?
                   LIMIT ?""",
                (query, group_id, limit),
            ).fetchall()
            return [self._row_to_neuron(r) for r in rows]
        except sqlite3.OperationalError:
            return []

    def search_episodes(self, query: str, group_id: str, limit: int = 10) -> list[Episode]:
        try:
            rows = self.conn.execute(
                """SELECT e.* FROM episodes e
                   JOIN episodes_fts f ON e.rowid=f.rowid
                   WHERE episodes_fts MATCH ? AND e.group_id=?
                   ORDER BY e.reference_time DESC LIMIT ?""",
                (query, group_id, limit),
            ).fetchall()
            return [self._row_to_episode(r) for r in rows]
        except sqlite3.OperationalError:
            return []

    # ── DNA Versions ──

    def get_dna_version(self, pack_name: str) -> str | None:
        row = self.conn.execute(
            "SELECT version FROM dna_versions WHERE pack_name=?", (pack_name,)
        ).fetchone()
        return row[0] if row else None

    def set_dna_version(self, pack_name: str, version: str, neuron_count: int, synapse_count: int) -> None:
        self.conn.execute(
            """INSERT INTO dna_versions (pack_name, version, loaded_at, neuron_count, synapse_count)
               VALUES (?,?,?,?,?)
               ON CONFLICT(pack_name) DO UPDATE SET version=excluded.version,
               loaded_at=excluded.loaded_at, neuron_count=excluded.neuron_count,
               synapse_count=excluded.synapse_count""",
            (pack_name, version, _now(), neuron_count, synapse_count),
        )
        self.conn.commit()

    # ── Stats ──

    def stats(self, group_id: str) -> dict:
        def count(table: str) -> int:
            r = self.conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE group_id=?", (group_id,)
            ).fetchone()
            return r[0] if r else 0

        dormant = self.conn.execute(
            "SELECT COUNT(*) FROM synapses WHERE group_id=? AND dormant=1", (group_id,)
        ).fetchone()[0]

        return {
            "neurons": count("neurons"),
            "synapses": count("synapses"),
            "synapses_dormant": dormant,
            "episodes": count("episodes"),
            "facts": count("facts"),
        }

    def get_entities_since(self, table_name: str, since_timestamp: str, group_id: str) -> list[dict]:
        """
        Get all entities from a table modified since timestamp.

        Args:
            table_name: 'neurons', 'synapses', 'episodes', or 'facts'
            since_timestamp: ISO datetime string (e.g., "2026-04-01T00:00:00")
            group_id: Brain partition

        Returns:
            List of dict rows from table where updated_at > since_timestamp
        """
        valid_tables = {"neurons", "synapses", "episodes", "facts"}
        if table_name not in valid_tables:
            raise ValueError(f"table_name must be one of {valid_tables}, got {table_name!r}")

        query = f"""
            SELECT * FROM {table_name}
            WHERE group_id = ? AND updated_at > ?
            ORDER BY updated_at ASC
        """
        self.conn.row_factory = sqlite3.Row
        rows = self.conn.execute(query, (group_id, since_timestamp)).fetchall()
        result = [dict(row) for row in rows]
        self.conn.row_factory = None
        return result

    def close(self) -> None:
        self.conn.close()
