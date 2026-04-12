"""
Graph compression module for MurBrain.

Three operations reduce brain size by 30-50%:
1. Cluster-merge: neurons firing together >90% -> super-neuron
2. Dead-pruning: orphan neurons (no synapses, no activation in 90 days) -> archived
3. Synapse-thinning: weak synapses (weight <0.01, unused >90d) -> dormant

Per SDK-04: expose via brain.compress() -> dict with stats.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .graph import BrainGraph


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Compression:
    """Graph compression engine."""

    def __init__(self, graph: "BrainGraph"):
        """
        Args:
            graph: BrainGraph instance to compress
        """
        self.graph = graph
        self.conn = graph.conn

    def compress(self, group_id: str) -> dict:
        """
        Run full compression pipeline: cluster-merge, dead-prune, synapse-thin, VACUUM.

        Args:
            group_id: Brain partition to compress

        Returns:
            {
                'neurons_merged': int,
                'neurons_archived': int,
                'synapses_thinned': int,
                'size_before': int (bytes),
                'size_after': int (bytes),
                'size_reduction_pct': float
            }
        """
        # Measure size before
        size_before = self._get_db_size()

        # Run compression steps
        neurons_merged = self._cluster_merge(group_id)
        neurons_archived = self._dead_prune(group_id)
        synapses_thinned = self._synapse_thin(group_id)

        # Optimize SQLite
        self._vacuum_and_analyze()

        # Measure size after
        size_after = self._get_db_size()

        return {
            'neurons_merged': neurons_merged,
            'neurons_archived': neurons_archived,
            'synapses_thinned': synapses_thinned,
            'size_before': size_before,
            'size_after': size_after,
            'size_reduction_pct': round(100 * (size_before - size_after) / max(size_before, 1), 1),
        }

    def _cluster_merge(self, group_id: str) -> int:
        """
        Merge neurons that always fire together (co-activation >90% over 50+ activations).

        Algorithm:
        1. For each neuron pair that co-appeared in episodic_edges (same episode)
        2. If co-activation ratio >0.9 and total co-activations >50:
           - Merge into super-neuron with strongest name
           - Preserve aliases
           - Rewire all incoming/outgoing synapses

        Per D-10: Strongest name survives, aliases preserved, synapses rewired.
        """
        merged_count = 0

        # Find neuron pairs that co-appear in episodes with high frequency
        # Co-activation = both neurons mentioned in the same episode
        co_fired = self.conn.execute("""
            SELECT
                ee1.neuron_id AS n1_id,
                ee2.neuron_id AS n2_id,
                COUNT(*) AS co_count,
                n1.activation_count AS n1_acts,
                n1.name AS n1_name,
                n2.activation_count AS n2_acts,
                n2.name AS n2_name
            FROM episodic_edges ee1
            JOIN episodic_edges ee2
                ON ee1.episode_id = ee2.episode_id
                AND ee1.neuron_id < ee2.neuron_id
            JOIN neurons n1 ON n1.id = ee1.neuron_id AND n1.group_id = ?
            JOIN neurons n2 ON n2.id = ee2.neuron_id AND n2.group_id = ?
            GROUP BY ee1.neuron_id, ee2.neuron_id
            HAVING
                COUNT(*) >= 50
                AND (CAST(COUNT(*) AS REAL) / MAX(n1.activation_count, 1)) > 0.9
                AND (CAST(COUNT(*) AS REAL) / MAX(n2.activation_count, 1)) > 0.9
        """, (group_id, group_id)).fetchall()

        # Track merged IDs to avoid double-merging
        already_merged: set[str] = set()

        for n1_id, n2_id, co_count, n1_acts, n1_name, n2_acts, n2_name in co_fired:
            if n1_id in already_merged or n2_id in already_merged:
                continue

            # Strongest = most activations; keep that one, merge the other into it
            if n1_acts >= n2_acts:
                keep_id, keep_name = n1_id, n1_name
                merge_id, merge_name = n2_id, n2_name
            else:
                keep_id, keep_name = n2_id, n2_name
                merge_id, merge_name = n1_id, n1_name

            result = self._merge_neurons(keep_id, keep_name, merge_id, merge_name, group_id)
            if result:
                merged_count += 1
                already_merged.add(merge_id)

        return merged_count

    def _merge_neurons(
        self, keep_id: str, keep_name: str, merge_id: str, merge_name: str, group_id: str
    ) -> int:
        """
        Merge merge_id into keep_id. Strongest name survives, synapses rewired.

        Returns:
            1 if merge happened, 0 if skipped
        """
        # Verify both neurons still exist
        merge_neuron = self.conn.execute(
            "SELECT name, activation_count, neuron_type, entity_type, aliases_json, "
            "attributes_json, created_at, updated_at FROM neurons WHERE id = ?",
            (merge_id,)
        ).fetchone()
        if not merge_neuron:
            return 0

        keep_neuron = self.conn.execute(
            "SELECT name, activation_count FROM neurons WHERE id = ?", (keep_id,)
        ).fetchone()
        if not keep_neuron:
            return 0

        now = _now()

        # Archive the merged neuron before deletion
        self.conn.execute("""
            INSERT OR IGNORE INTO archived_neurons
            (id, name, neuron_type, entity_type, aliases_json, attributes_json,
             group_id, archived_reason, archived_at, merged_into_id, original_data_json,
             created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'merged_into', ?, ?, '{}', ?, ?)
        """, (
            merge_id,
            merge_neuron[0],   # name
            merge_neuron[2],   # neuron_type
            merge_neuron[3],   # entity_type
            merge_neuron[4],   # aliases_json
            merge_neuron[5],   # attributes_json
            group_id,
            now,               # archived_at
            keep_id,           # merged_into_id
            merge_neuron[6],   # created_at
            now,               # updated_at
        ))

        # Rewire synapses: all synapses to/from merge_id -> keep_id
        # Skip self-loops that would result from rewiring
        self.conn.execute("""
            UPDATE synapses SET target_id = ?
            WHERE target_id = ? AND source_id != ? AND group_id = ?
        """, (keep_id, merge_id, keep_id, group_id))

        self.conn.execute("""
            UPDATE synapses SET source_id = ?
            WHERE source_id = ? AND target_id != ? AND group_id = ?
        """, (keep_id, merge_id, keep_id, group_id))

        # Remove any remaining self-loops
        self.conn.execute("""
            DELETE FROM synapses WHERE source_id = target_id AND group_id = ?
        """, (group_id,))

        # Add merge_name as alias on the kept neuron
        self.conn.execute("""
            UPDATE neurons
            SET aliases_json = json_insert(aliases_json, '$[#]', ?)
            WHERE id = ?
        """, (merge_name, keep_id))

        # Delete merged neuron's episodic edges (keep_id already has them from episodic joins)
        self.conn.execute("DELETE FROM episodic_edges WHERE neuron_id = ?", (merge_id,))

        # Delete merged neuron
        self.conn.execute("DELETE FROM neurons WHERE id = ?", (merge_id,))

        self.conn.commit()
        return 1

    def _dead_prune(self, group_id: str) -> int:
        """
        Archive orphan neurons (zero synapses, zero activations in 90 days).

        Per D-10: Move to archived_neurons, don't delete. Reason='dead_prune'.
        """
        cutoff_date = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
        archived_count = 0

        # Find orphan neurons: no synapses AND last_activated older than 90 days (or never)
        # neurons table uses 'last_activated' (not last_activated_at)
        orphans = self.conn.execute("""
            SELECT n.id, n.name, n.neuron_type, n.entity_type, n.aliases_json,
                   n.attributes_json, n.created_at, n.updated_at
            FROM neurons n
            WHERE n.group_id = ?
            AND (
                SELECT COUNT(*)
                FROM synapses s
                WHERE (s.source_id = n.id OR s.target_id = n.id)
                AND s.dormant = 0
            ) = 0
            AND (n.last_activated IS NULL OR n.last_activated < ?)
        """, (group_id, cutoff_date)).fetchall()

        now = _now()
        for row in orphans:
            nid, name, neuron_type, entity_type, aliases_json, attributes_json, created_at, updated_at = row

            # Archive to archived_neurons table
            self.conn.execute("""
                INSERT OR IGNORE INTO archived_neurons
                (id, name, neuron_type, entity_type, aliases_json, attributes_json,
                 group_id, archived_reason, archived_at, original_data_json,
                 created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'dead_prune', ?, '{}', ?, ?)
            """, (nid, name, neuron_type, entity_type, aliases_json, attributes_json,
                  group_id, now, created_at, now))

            # Delete from active neurons
            self.conn.execute("DELETE FROM neurons WHERE id = ?", (nid,))
            archived_count += 1

        if archived_count > 0:
            self.conn.commit()

        return archived_count

    def _synapse_thin(self, group_id: str) -> int:
        """
        Mark synapses dormant if weight <0.01 and unused >90 days.

        Per D-10: Synapses with weight <0.01 AND last_strengthened >90d ago -> mark dormant.
        Dormant synapses are kept but not used in activation (optimization for recall).

        Note: synapses table uses 'dormant' column (INTEGER 0/1).
        """
        cutoff_date = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()

        cursor = self.conn.execute("""
            UPDATE synapses
            SET dormant = 1
            WHERE group_id = ?
            AND weight < 0.01
            AND (last_strengthened IS NULL OR last_strengthened < ?)
            AND dormant = 0
        """, (group_id, cutoff_date))

        thinned_count = cursor.rowcount

        if thinned_count > 0:
            self.conn.commit()

        return thinned_count

    def _vacuum_and_analyze(self) -> None:
        """Run SQLite VACUUM and ANALYZE for index optimization."""
        try:
            # VACUUM cannot run inside a transaction — close any pending transactions first
            self.conn.commit()
            self.conn.execute("VACUUM")
            self.conn.execute("ANALYZE")
        except sqlite3.Error:
            pass

    def _get_db_size(self) -> int:
        """Get current database file size in bytes."""
        import os
        db_path = self.graph.db_path
        if os.path.exists(db_path):
            return os.path.getsize(db_path)
        return 0
