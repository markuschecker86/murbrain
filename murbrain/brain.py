"""
MurBrain — Neuroscience-inspired memory for AI agents.

No LLM required. No vector DB. No embeddings. Pure Python + SQLite.

Usage:
    from murbrain import Brain

    brain = Brain("agent.db")
    brain.learn("invoice", "customer", weight=1.0)
    result = brain.think("invoice")
"""

import sqlite3
import time
import json
import math
from pathlib import Path
from typing import Optional
from decimal import Decimal

__version__ = "0.1.0"
__all__ = ["Brain"]


class Brain:
    """
    A neuroscience-inspired associative memory system.

    Implements:
    - Spreading Activation (Collins & Loftus, 1975)
    - Hebbian Learning (Hebb, 1949)
    - Temporal Decay (Ebbinghaus, 1885)
    """

    # Spreading Activation parameters
    DECAY_FACTOR = 0.85       # Energy loss per hop
    ACTIVATION_THRESHOLD = 0.1  # Minimum activation to propagate
    MAX_HOPS = 4              # Maximum propagation depth

    # Hebbian Learning parameters
    HEBB_RATE = 0.15          # Learning rate for co-activation
    HEBB_MAX = 1.0            # Maximum synapse weight

    # Temporal Decay parameters
    DECAY_RATE = 0.01         # Daily decay rate for unused synapses
    DECAY_FLOOR = 0.05        # Minimum synapse weight before pruning

    def __init__(self, db_path: str = ":memory:", auto_decay: bool = True):
        """
        Create or connect to a brain.

        Args:
            db_path: Path to SQLite database file, or ":memory:" for in-memory.
            auto_decay: Whether to apply temporal decay on each think() call.
        """
        self.db_path = db_path
        self.auto_decay = auto_decay
        self._conn = sqlite3.connect(db_path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def _init_schema(self):
        """Initialize database tables."""
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS neurons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                activation REAL DEFAULT 0.0,
                last_activated REAL DEFAULT 0.0,
                created_at REAL NOT NULL,
                tags TEXT DEFAULT '[]',
                metadata TEXT DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS synapses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                weight REAL DEFAULT 0.5,
                last_strengthened REAL DEFAULT 0.0,
                fire_count INTEGER DEFAULT 0,
                created_at REAL NOT NULL,
                FOREIGN KEY (source_id) REFERENCES neurons(id),
                FOREIGN KEY (target_id) REFERENCES neurons(id),
                UNIQUE(source_id, target_id)
            );

            CREATE TABLE IF NOT EXISTS dna_facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                source TEXT DEFAULT 'manual',
                created_at REAL NOT NULL,
                UNIQUE(domain, key)
            );

            CREATE INDEX IF NOT EXISTS idx_neurons_name ON neurons(name);
            CREATE INDEX IF NOT EXISTS idx_synapses_source ON synapses(source_id);
            CREATE INDEX IF NOT EXISTS idx_synapses_target ON synapses(target_id);
        """)
        self._conn.commit()

    # ──────────────────────────────────────────────
    # PUBLIC API
    # ──────────────────────────────────────────────

    def learn(self, concept_a: str, concept_b: str, weight: float = 0.5,
              bidirectional: bool = True) -> None:
        """
        Create or strengthen a connection between two concepts.

        Args:
            concept_a: First concept (neuron name).
            concept_b: Second concept (neuron name).
            weight: Initial synapse weight (0.0 to 1.0).
            bidirectional: Create connection in both directions.
        """
        now = time.time()
        id_a = self._ensure_neuron(concept_a, now)
        id_b = self._ensure_neuron(concept_b, now)
        self._ensure_synapse(id_a, id_b, weight, now)
        if bidirectional:
            self._ensure_synapse(id_b, id_a, weight, now)
        self._conn.commit()

    def think(self, concept: str, max_results: int = 20) -> dict[str, float]:
        """
        Activate a concept and find all associated concepts via spreading activation.

        Args:
            concept: The starting concept to activate.
            max_results: Maximum number of results to return.

        Returns:
            Dict of {concept_name: activation_level} sorted by activation.
        """
        if self.auto_decay:
            self._apply_temporal_decay()

        neuron = self._get_neuron(concept)
        if not neuron:
            return {}

        # Spreading activation
        activations = {}
        queue = [(neuron["id"], 1.0, 0)]  # (neuron_id, energy, hop)
        visited = set()

        while queue:
            nid, energy, hop = queue.pop(0)
            if nid in visited or energy < self.ACTIVATION_THRESHOLD or hop > self.MAX_HOPS:
                continue
            visited.add(nid)

            name = self._get_neuron_name(nid)
            if name:
                activations[name] = max(activations.get(name, 0), energy)

            # Propagate to connected neurons
            synapses = self._conn.execute(
                "SELECT target_id, weight FROM synapses WHERE source_id = ? AND weight > ?",
                (nid, self.DECAY_FLOOR)
            ).fetchall()

            for target_id, weight in synapses:
                propagated_energy = energy * weight * self.DECAY_FACTOR
                if propagated_energy >= self.ACTIVATION_THRESHOLD:
                    queue.append((target_id, propagated_energy, hop + 1))

        # Update activation timestamps
        now = time.time()
        self._conn.execute(
            "UPDATE neurons SET last_activated = ?, activation = 1.0 WHERE id = ?",
            (now, neuron["id"])
        )
        self._conn.commit()

        # Sort by activation level, limit results
        sorted_activations = dict(
            sorted(activations.items(), key=lambda x: x[1], reverse=True)[:max_results]
        )
        return sorted_activations

    def observe(self, concept_a: str, concept_b: str) -> float:
        """
        Record that two concepts were used together. Strengthens the synapse
        between them via Hebbian learning.

        Args:
            concept_a: First concept.
            concept_b: Second concept.

        Returns:
            New synapse weight after strengthening.
        """
        now = time.time()
        id_a = self._ensure_neuron(concept_a, now)
        id_b = self._ensure_neuron(concept_b, now)

        # Hebbian strengthening: Δw = η * (w_max - w)
        synapse = self._conn.execute(
            "SELECT id, weight, fire_count FROM synapses WHERE source_id = ? AND target_id = ?",
            (id_a, id_b)
        ).fetchone()

        if synapse:
            sid, old_weight, fire_count = synapse
            delta = self.HEBB_RATE * (self.HEBB_MAX - old_weight)
            new_weight = min(old_weight + delta, self.HEBB_MAX)
            self._conn.execute(
                "UPDATE synapses SET weight = ?, last_strengthened = ?, fire_count = ? WHERE id = ?",
                (new_weight, now, fire_count + 1, sid)
            )
        else:
            new_weight = 0.3  # Initial weight for auto-discovered connections
            self._ensure_synapse(id_a, id_b, new_weight, now)

        self._conn.commit()
        return new_weight

    def forget(self, concept: str) -> bool:
        """
        Remove a concept and all its connections.

        Args:
            concept: The concept to forget.

        Returns:
            True if the concept existed and was removed.
        """
        neuron = self._get_neuron(concept)
        if not neuron:
            return False
        self._conn.execute("DELETE FROM synapses WHERE source_id = ? OR target_id = ?",
                          (neuron["id"], neuron["id"]))
        self._conn.execute("DELETE FROM neurons WHERE id = ?", (neuron["id"],))
        self._conn.commit()
        return True

    def get_confidence(self, concept: str) -> float:
        """
        Get the confidence level for a concept based on its connection strength
        and recent activation history.

        Returns:
            Float 0.0-1.0 representing confidence.
        """
        neuron = self._get_neuron(concept)
        if not neuron:
            return 0.0

        # Confidence = average synapse weight * recency factor
        avg_weight = self._conn.execute(
            "SELECT AVG(weight) FROM synapses WHERE source_id = ?",
            (neuron["id"],)
        ).fetchone()[0] or 0.0

        # Recency: full confidence if activated in last hour, decays over days
        hours_since = (time.time() - neuron["last_activated"]) / 3600
        recency = math.exp(-hours_since / 168)  # 168 hours = 1 week half-life

        return min(avg_weight * (0.5 + 0.5 * recency), 1.0)

    def stats(self) -> dict:
        """Get brain statistics."""
        neurons = self._conn.execute("SELECT COUNT(*) FROM neurons").fetchone()[0]
        synapses = self._conn.execute("SELECT COUNT(*) FROM synapses").fetchone()[0]
        dna_facts = self._conn.execute("SELECT COUNT(*) FROM dna_facts").fetchone()[0]
        avg_weight = self._conn.execute("SELECT AVG(weight) FROM synapses").fetchone()[0] or 0.0
        return {
            "neurons": neurons,
            "synapses": synapses,
            "dna_facts": dna_facts,
            "avg_synapse_weight": round(avg_weight, 3),
            "db_path": self.db_path,
        }

    def export_json(self) -> dict:
        """Export the entire brain as a JSON-serializable dict."""
        neurons = self._conn.execute(
            "SELECT name, activation, last_activated, tags, metadata FROM neurons"
        ).fetchall()
        synapses = self._conn.execute("""
            SELECT n1.name, n2.name, s.weight, s.fire_count
            FROM synapses s
            JOIN neurons n1 ON s.source_id = n1.id
            JOIN neurons n2 ON s.target_id = n2.id
        """).fetchall()
        return {
            "version": __version__,
            "neurons": [
                {"name": n[0], "activation": n[1], "last_activated": n[2],
                 "tags": json.loads(n[3]), "metadata": json.loads(n[4])}
                for n in neurons
            ],
            "synapses": [
                {"source": s[0], "target": s[1], "weight": s[2], "fire_count": s[3]}
                for s in synapses
            ],
        }

    def merge_from(self, other: "Brain", conflict_strategy: str = "strongest") -> int:
        """
        Merge another brain into this one.

        Args:
            other: The brain to merge from.
            conflict_strategy: "strongest" keeps higher weight, "average" averages them.

        Returns:
            Number of new synapses added.
        """
        added = 0
        data = other.export_json()
        now = time.time()

        for n in data["neurons"]:
            self._ensure_neuron(n["name"], now)

        for s in data["synapses"]:
            src_id = self._ensure_neuron(s["source"], now)
            tgt_id = self._ensure_neuron(s["target"], now)
            existing = self._conn.execute(
                "SELECT weight FROM synapses WHERE source_id = ? AND target_id = ?",
                (src_id, tgt_id)
            ).fetchone()

            if existing:
                if conflict_strategy == "strongest":
                    new_weight = max(existing[0], s["weight"])
                else:
                    new_weight = (existing[0] + s["weight"]) / 2
                self._conn.execute(
                    "UPDATE synapses SET weight = ? WHERE source_id = ? AND target_id = ?",
                    (new_weight, src_id, tgt_id)
                )
            else:
                self._ensure_synapse(src_id, tgt_id, s["weight"], now)
                added += 1

        self._conn.commit()
        return added

    # ──────────────────────────────────────────────
    # DNA Pack Support
    # ──────────────────────────────────────────────

    def load_dna(self, pack_data: dict) -> int:
        """
        Load a DNA knowledge pack into the brain.

        Args:
            pack_data: Dict with "concepts" and "relationships" keys.

        Returns:
            Number of relationships loaded.
        """
        now = time.time()
        loaded = 0

        for concept in pack_data.get("concepts", []):
            name = concept["name"]
            tags = json.dumps(concept.get("tags", []))
            meta = json.dumps(concept.get("metadata", {}))
            self._conn.execute(
                "INSERT OR IGNORE INTO neurons (name, created_at, tags, metadata) VALUES (?, ?, ?, ?)",
                (name, now, tags, meta)
            )

        for rel in pack_data.get("relationships", []):
            id_a = self._ensure_neuron(rel["source"], now)
            id_b = self._ensure_neuron(rel["target"], now)
            self._ensure_synapse(id_a, id_b, rel.get("weight", 0.5), now)
            if rel.get("bidirectional", True):
                self._ensure_synapse(id_b, id_a, rel.get("weight", 0.5), now)
            loaded += 1

        # Store DNA facts
        for fact in pack_data.get("facts", []):
            self._conn.execute(
                "INSERT OR REPLACE INTO dna_facts (domain, key, value, source, created_at) VALUES (?, ?, ?, ?, ?)",
                (fact.get("domain", "general"), fact["key"], fact["value"],
                 fact.get("source", "dna_pack"), now)
            )

        self._conn.commit()
        return loaded

    # ──────────────────────────────────────────────
    # INTERNAL METHODS
    # ──────────────────────────────────────────────

    def _ensure_neuron(self, name: str, now: float) -> int:
        """Get or create a neuron, return its ID."""
        row = self._conn.execute("SELECT id FROM neurons WHERE name = ?", (name,)).fetchone()
        if row:
            return row[0]
        cursor = self._conn.execute(
            "INSERT INTO neurons (name, created_at) VALUES (?, ?)", (name, now)
        )
        return cursor.lastrowid

    def _ensure_synapse(self, source_id: int, target_id: int, weight: float, now: float):
        """Get or create a synapse."""
        self._conn.execute(
            "INSERT OR IGNORE INTO synapses (source_id, target_id, weight, created_at) VALUES (?, ?, ?, ?)",
            (source_id, target_id, weight, now)
        )

    def _get_neuron(self, name: str) -> Optional[dict]:
        """Get a neuron by name."""
        row = self._conn.execute(
            "SELECT id, name, activation, last_activated FROM neurons WHERE name = ?",
            (name,)
        ).fetchone()
        if row:
            return {"id": row[0], "name": row[1], "activation": row[2], "last_activated": row[3]}
        return None

    def _get_neuron_name(self, nid: int) -> Optional[str]:
        """Get neuron name by ID."""
        row = self._conn.execute("SELECT name FROM neurons WHERE id = ?", (nid,)).fetchone()
        return row[0] if row else None

    def _apply_temporal_decay(self):
        """Apply time-based decay to all synapses."""
        now = time.time()
        # Decay synapses that haven't been strengthened recently
        self._conn.execute("""
            UPDATE synapses
            SET weight = MAX(weight * (1.0 - ? * ((? - last_strengthened) / 86400.0)), ?)
            WHERE last_strengthened > 0 AND (? - last_strengthened) > 86400
        """, (self.DECAY_RATE, now, self.DECAY_FLOOR, now))

        # Prune dead synapses
        self._conn.execute("DELETE FROM synapses WHERE weight <= ?", (self.DECAY_FLOOR,))
        self._conn.commit()

    def close(self):
        """Close the database connection."""
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def __repr__(self):
        s = self.stats()
        return f"Brain(neurons={s['neurons']}, synapses={s['synapses']}, db='{self.db_path}')"
