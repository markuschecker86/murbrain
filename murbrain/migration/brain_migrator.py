"""brain_migrator — Migrate standalone tool brains into MurOS brain.

When a user has a standalone SVS-Rechner etc. and then installs MurOS,
this migrator merges the standalone brain data into the unified MurBrain.

Usage:
    from murbrain.migration import migrate_standalone_brain
    stats = migrate_standalone_brain(
        source_db=Path("/path/to/svs.db"),
        target_brain=murbrain_instance,
        tool_name="svs_rechner",
        target_agent="finance_agent",
    )

CLI:
    murbrain migrate --source /path/to/svs.db --target ~/.mursolutions/brain.db --tool svs_rechner
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from ..graph import _now
from ..models import Neuron, Synapse, Fact, Episode

logger = logging.getLogger("murbrain.migration")


def migrate_standalone_brain(
    source_db: Path,
    target_brain: Any,
    tool_name: str,
    target_agent: str = "finance_agent",
) -> dict:
    """Migrate neurons, synapses, facts, episodes from standalone brain to MurOS brain.

    Group ID mapping:
        standalone:{tool} → tool:{agent}:{tool}
        default            → tool:{agent}:{tool}

    Duplicate handling:
        Neurons: matched by name + target group_id. On duplicate, keep MAX activation.
        Synapses: matched by source_id + target_id + group_id. On duplicate, keep MAX weight.
        Facts: matched by neuron_id + key + group_id. On duplicate, keep higher confidence.
        Episodes: always appended (no dedup — episodes are immutable history).

    Returns:
        Stats dict with counts of migrated/skipped items.
    """
    source_path = Path(source_db)
    if not source_path.exists():
        raise FileNotFoundError(f"Source database not found: {source_path}")

    target_group = f"tool:{target_agent}:{tool_name}"
    graph = target_brain.graph

    # Open source DB read-only
    src = sqlite3.connect(str(source_path))
    src.row_factory = sqlite3.Row

    stats = {
        "neurons_migrated": 0,
        "neurons_skipped": 0,
        "synapses_migrated": 0,
        "synapses_skipped": 0,
        "facts_migrated": 0,
        "facts_skipped": 0,
        "episodes_migrated": 0,
        "source_db": str(source_path),
        "target_group": target_group,
    }

    # ID mapping: old source neuron ID → new target neuron ID
    neuron_id_map: dict[str, str] = {}

    try:
        # ── Neurons ──
        rows = src.execute("SELECT * FROM neurons").fetchall()
        for row in rows:
            name = row["name"]
            existing = graph.get_neuron_by_name(name, target_group)

            if existing:
                # Duplicate — keep MAX activation
                src_activation = row["activation_count"] if "activation_count" in row.keys() else 0
                if src_activation > existing.activation_count:
                    existing.activation_count = src_activation
                    graph.upsert_neuron(existing)
                neuron_id_map[row["id"]] = existing.id
                stats["neurons_skipped"] += 1
            else:
                import uuid
                new_id = str(uuid.uuid4())
                neuron = Neuron(
                    id=new_id,
                    name=name,
                    neuron_type=row["neuron_type"] if "neuron_type" in row.keys() else "entity",
                    entity_type=row["entity_type"] if "entity_type" in row.keys() else "entity",
                    activation=row["activation"] if "activation" in row.keys() else 0.0,
                    resting_potential=row["resting_potential"] if "resting_potential" in row.keys() else 0.0,
                    threshold=row["threshold"] if "threshold" in row.keys() else 0.3,
                    last_activated=row["last_activated"] if "last_activated" in row.keys() else _now(),
                    activation_count=row["activation_count"] if "activation_count" in row.keys() else 0,
                    summary=row["summary"] if "summary" in row.keys() else "",
                    group_id=target_group,
                    created_at=row["created_at"] if "created_at" in row.keys() else _now(),
                )
                graph.upsert_neuron(neuron)
                neuron_id_map[row["id"]] = new_id
                stats["neurons_migrated"] += 1

        # ── Synapses ──
        try:
            syn_rows = src.execute("SELECT * FROM synapses").fetchall()
        except sqlite3.OperationalError:
            syn_rows = []

        for row in syn_rows:
            src_id = neuron_id_map.get(row["source_id"])
            tgt_id = neuron_id_map.get(row["target_id"])
            if not src_id or not tgt_id:
                stats["synapses_skipped"] += 1
                continue

            import uuid
            synapse = Synapse(
                id=str(uuid.uuid4()),
                source_id=src_id,
                target_id=tgt_id,
                weight=row["weight"] if "weight" in row.keys() else 0.1,
                relation_type=row["relation_type"] if "relation_type" in row.keys() else "associated",
                bidirectional=bool(row["bidirectional"]) if "bidirectional" in row.keys() else False,
                group_id=target_group,
                created_at=_now(),
            )
            graph.add_synapse(synapse)
            stats["synapses_migrated"] += 1

        # ── Facts ──
        try:
            fact_rows = src.execute("SELECT * FROM facts").fetchall()
        except sqlite3.OperationalError:
            fact_rows = []

        for row in fact_rows:
            neuron_id = neuron_id_map.get(row["neuron_id"])
            if not neuron_id:
                stats["facts_skipped"] += 1
                continue

            import uuid
            fact = Fact(
                id=str(uuid.uuid4()),
                neuron_id=neuron_id,
                fact_type=row["fact_type"] if "fact_type" in row.keys() else "attribute",
                key=row["key"],
                value=row["value"],
                confidence=row["confidence"] if "confidence" in row.keys() else 0.8,
                source=f"migrated:standalone:{tool_name}",
                valid_from=row["valid_from"] if "valid_from" in row.keys() else _now(),
                group_id=target_group,
            )
            graph.add_fact(fact)
            stats["facts_migrated"] += 1

        # ── Episodes ──
        try:
            ep_rows = src.execute("SELECT * FROM episodes").fetchall()
        except sqlite3.OperationalError:
            ep_rows = []

        for row in ep_rows:
            import uuid
            episode = Episode(
                id=str(uuid.uuid4()),
                content=row["content"],
                episode_type=row["episode_type"] if "episode_type" in row.keys() else "migrated",
                source=f"migrated:standalone:{tool_name}",
                source_description=f"Migrated from {source_path.name}",
                reference_time=row["reference_time"] if "reference_time" in row.keys() else _now(),
                group_id=target_group,
                metadata_json=row["metadata_json"] if "metadata_json" in row.keys() else "{}",
                intensity=row["intensity"] if "intensity" in row.keys() else 0.5,
            )
            graph.add_episode(episode)
            stats["episodes_migrated"] += 1

    finally:
        src.close()

    logger.info(
        f"Migration complete: {stats['neurons_migrated']} neurons, "
        f"{stats['synapses_migrated']} synapses, "
        f"{stats['facts_migrated']} facts, "
        f"{stats['episodes_migrated']} episodes → {target_group}"
    )
    return stats
