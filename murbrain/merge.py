"""
MurBrain Multi-Brain Merge — Combine knowledge from multiple brains.

Use cases:
  - Merge standalone tool brains when upgrading to a larger system
  - Combine team member brains into a shared knowledge base
  - Transfer domain expertise from one agent brain to another

MIT License — MurSolutions, Graz, Austria
"""

import sqlite3
import json
import os
from datetime import datetime, timezone
from typing import Optional


class BrainMerger:
    """Merge multiple MurBrain SQLite databases into one."""

    def __init__(self, target_db: str):
        self.target_db = target_db
        self._ensure_schema()

    def _ensure_schema(self):
        """Ensure target DB has the required MurBrain schema."""
        conn = sqlite3.connect(self.target_db)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS neurons (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                type TEXT DEFAULT 'concept',
                activation REAL DEFAULT 0.0,
                access_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                last_accessed TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                metadata TEXT DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS synapses (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL REFERENCES neurons(id),
                target_id TEXT NOT NULL REFERENCES neurons(id),
                weight REAL DEFAULT 0.5,
                relation TEXT DEFAULT 'related',
                access_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                last_accessed TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                UNIQUE(source_id, target_id, relation)
            );
            CREATE TABLE IF NOT EXISTS merge_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_db TEXT NOT NULL,
                merged_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                neurons_added INTEGER DEFAULT 0,
                neurons_strengthened INTEGER DEFAULT 0,
                synapses_added INTEGER DEFAULT 0,
                synapses_strengthened INTEGER DEFAULT 0,
                strategy TEXT DEFAULT 'union',
                metadata TEXT DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_neurons_label ON neurons(label);
            CREATE INDEX IF NOT EXISTS idx_synapses_source ON synapses(source_id);
            CREATE INDEX IF NOT EXISTS idx_synapses_target ON synapses(target_id);
        """)
        conn.close()

    def merge(
        self,
        source_db: str,
        strategy: str = "union",
        weight_boost: float = 0.0,
        prefix: Optional[str] = None,
        dry_run: bool = False,
    ) -> dict:
        """
        Merge a source brain into the target brain.

        Args:
            source_db: Path to source SQLite brain database.
            strategy: Merge strategy.
                - "union": Add missing neurons/synapses, strengthen existing ones.
                - "absorb": Like union, but source weights dominate on conflict.
                - "blend": Average weights for duplicates.
            weight_boost: Flat boost to add to all merged synapse weights (0.0-1.0).
            prefix: Optional prefix for neuron labels from source (e.g. "finance:").
            dry_run: If True, compute stats without writing.

        Returns:
            dict with merge statistics.
        """
        if not os.path.exists(source_db):
            raise FileNotFoundError(f"Source brain not found: {source_db}")

        stats = {
            "source": source_db,
            "target": self.target_db,
            "strategy": strategy,
            "neurons_added": 0,
            "neurons_strengthened": 0,
            "synapses_added": 0,
            "synapses_strengthened": 0,
            "conflicts": 0,
        }

        src = sqlite3.connect(source_db)
        src.row_factory = sqlite3.Row
        tgt = sqlite3.connect(self.target_db)
        tgt.row_factory = sqlite3.Row
        tgt.execute("PRAGMA journal_mode=WAL")

        try:
            # ── Phase 1: Merge neurons ───────────────────────────
            src_neurons = src.execute("SELECT * FROM neurons").fetchall()

            for n in src_neurons:
                label = f"{prefix}{n['label']}" if prefix else n["label"]
                existing = tgt.execute(
                    "SELECT id, activation, access_count FROM neurons WHERE label = ?",
                    (label,),
                ).fetchone()

                if existing:
                    # Neuron exists — strengthen
                    if not dry_run:
                        new_activation = self._merge_value(
                            existing["activation"],
                            n["activation"],
                            strategy,
                        )
                        new_count = existing["access_count"] + n["access_count"]
                        tgt.execute(
                            """UPDATE neurons 
                               SET activation = ?, access_count = ?,
                                   last_accessed = strftime('%Y-%m-%dT%H:%M:%SZ','now')
                               WHERE id = ?""",
                            (new_activation, new_count, existing["id"]),
                        )
                    stats["neurons_strengthened"] += 1
                else:
                    # New neuron — insert
                    if not dry_run:
                        neuron_id = n["id"]
                        # Avoid ID collision
                        if tgt.execute(
                            "SELECT 1 FROM neurons WHERE id = ?", (neuron_id,)
                        ).fetchone():
                            neuron_id = f"{neuron_id}_{os.urandom(4).hex()}"

                        meta = n["metadata"] if n["metadata"] else "{}"
                        if prefix:
                            try:
                                m = json.loads(meta)
                                m["merged_from"] = os.path.basename(source_db)
                                m["original_label"] = n["label"]
                                meta = json.dumps(m)
                            except json.JSONDecodeError:
                                pass

                        tgt.execute(
                            """INSERT INTO neurons 
                               (id, label, type, activation, access_count, created_at, last_accessed, metadata)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                            (
                                neuron_id,
                                label,
                                n["type"],
                                n["activation"],
                                n["access_count"],
                                n["created_at"],
                                n["last_accessed"],
                                meta,
                            ),
                        )
                    stats["neurons_added"] += 1

            # ── Phase 2: Merge synapses ──────────────────────────
            src_synapses = src.execute("SELECT * FROM synapses").fetchall()

            # Build label→id map for target
            tgt_label_map = {}
            for row in tgt.execute("SELECT id, label FROM neurons"):
                tgt_label_map[row["label"]] = row["id"]

            # Build label→id map for source (to resolve references)
            src_label_map = {}
            for row in src.execute("SELECT id, label FROM neurons"):
                lbl = f"{prefix}{row['label']}" if prefix else row["label"]
                src_label_map[row["id"]] = lbl

            for s in src_synapses:
                # Resolve source/target by label
                src_label = src_label_map.get(s["source_id"])
                tgt_label = src_label_map.get(s["target_id"])
                if not src_label or not tgt_label:
                    stats["conflicts"] += 1
                    continue

                new_src_id = tgt_label_map.get(src_label)
                new_tgt_id = tgt_label_map.get(tgt_label)
                if not new_src_id or not new_tgt_id:
                    stats["conflicts"] += 1
                    continue

                existing_syn = tgt.execute(
                    """SELECT id, weight, access_count FROM synapses 
                       WHERE source_id = ? AND target_id = ? AND relation = ?""",
                    (new_src_id, new_tgt_id, s["relation"]),
                ).fetchone()

                new_weight = min(1.0, s["weight"] + weight_boost)

                if existing_syn:
                    if not dry_run:
                        merged_weight = self._merge_value(
                            existing_syn["weight"], new_weight, strategy
                        )
                        tgt.execute(
                            """UPDATE synapses 
                               SET weight = ?, access_count = access_count + ?,
                                   last_accessed = strftime('%Y-%m-%dT%H:%M:%SZ','now')
                               WHERE id = ?""",
                            (
                                min(1.0, merged_weight),
                                s["access_count"],
                                existing_syn["id"],
                            ),
                        )
                    stats["synapses_strengthened"] += 1
                else:
                    if not dry_run:
                        syn_id = s["id"]
                        if tgt.execute(
                            "SELECT 1 FROM synapses WHERE id = ?", (syn_id,)
                        ).fetchone():
                            syn_id = f"{syn_id}_{os.urandom(4).hex()}"

                        tgt.execute(
                            """INSERT INTO synapses 
                               (id, source_id, target_id, weight, relation, access_count, created_at, last_accessed)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                            (
                                syn_id,
                                new_src_id,
                                new_tgt_id,
                                new_weight,
                                s["relation"],
                                s["access_count"],
                                s["created_at"],
                                s["last_accessed"],
                            ),
                        )
                    stats["synapses_added"] += 1

            # ── Phase 3: Log the merge ───────────────────────────
            if not dry_run:
                tgt.execute(
                    """INSERT INTO merge_log 
                       (source_db, neurons_added, neurons_strengthened, 
                        synapses_added, synapses_strengthened, strategy, metadata)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        source_db,
                        stats["neurons_added"],
                        stats["neurons_strengthened"],
                        stats["synapses_added"],
                        stats["synapses_strengthened"],
                        strategy,
                        json.dumps({"weight_boost": weight_boost, "prefix": prefix}),
                    ),
                )
                tgt.commit()

        finally:
            src.close()
            tgt.close()

        return stats

    def merge_many(
        self,
        source_dbs: list[str],
        strategy: str = "union",
        weight_boost: float = 0.0,
    ) -> list[dict]:
        """Merge multiple source brains into the target sequentially."""
        results = []
        for db in source_dbs:
            result = self.merge(db, strategy=strategy, weight_boost=weight_boost)
            results.append(result)
        return results

    def get_merge_history(self) -> list[dict]:
        """Return the merge log for this brain."""
        conn = sqlite3.connect(self.target_db)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM merge_log ORDER BY merged_at DESC"
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def _merge_value(existing: float, incoming: float, strategy: str) -> float:
        if strategy == "absorb":
            return incoming
        elif strategy == "blend":
            return (existing + incoming) / 2.0
        else:  # union — take the stronger
            return max(existing, incoming)


# ── Convenience functions ────────────────────────────────

def merge_brains(target: str, source: str, **kwargs) -> dict:
    """One-liner to merge two brains."""
    return BrainMerger(target).merge(source, **kwargs)


def merge_on_upgrade(muros_brain: str, standalone_dbs: list[str]) -> list[dict]:
    """
    MurOS upgrade: merge standalone tool brains into the main MurOS brain.
    
    Example:
        merge_on_upgrade(
            "~/.muros/brain.db",
            ["~/.handwerkerpro/brain.db", "~/.meinverein/brain.db"]
        )
    """
    merger = BrainMerger(os.path.expanduser(muros_brain))
    results = []
    for db in standalone_dbs:
        path = os.path.expanduser(db)
        if os.path.exists(path):
            r = merger.merge(path, strategy="union", weight_boost=0.1)
            results.append(r)
    return results


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage: python merge.py <target.db> <source.db> [strategy]")
        print("Strategies: union (default), absorb, blend")
        sys.exit(1)

    target, source = sys.argv[1], sys.argv[2]
    strat = sys.argv[3] if len(sys.argv) > 3 else "union"

    result = merge_brains(target, source, strategy=strat)
    print(f"\n🧠 Merge complete: {source} → {target}")
    print(f"   Strategy: {strat}")
    print(f"   Neurons added: {result['neurons_added']}")
    print(f"   Neurons strengthened: {result['neurons_strengthened']}")
    print(f"   Synapses added: {result['synapses_added']}")
    print(f"   Synapses strengthened: {result['synapses_strengthened']}")
    if result["conflicts"]:
        print(f"   ⚠️  Conflicts (skipped): {result['conflicts']}")
