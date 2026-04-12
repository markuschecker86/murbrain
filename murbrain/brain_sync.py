"""
Brain-to-brain offline sync module.

Provides git-like diff export/import for syncing knowledge between MurBrain instances
without servers or cloud. Conflict resolution via 'newest-wins' timestamp comparison.

Per SDK-05: Enable local brain-to-brain transfer with automatic conflict resolution.
Separate from sync.py (online queue system).
"""

import json
import uuid
from datetime import datetime
from .graph import BrainGraph


class BrainSync:
    """Offline brain-to-brain synchronization."""

    def __init__(self, graph: BrainGraph):
        """
        Args:
            graph: BrainGraph instance to sync
        """
        self.graph = graph
        self.brain_id = str(uuid.uuid4())  # Unique brain identifier for sync

    def export_diff(self, since_timestamp: str | None = None, group_id: str = 'default') -> str:
        """
        Export brain diff as JSON bundle for transfer to another brain.

        Per D-13: Exports neurons, synapses, episodes, facts modified since timestamp.
        Per D-14: Includes updated_at for conflict resolution (newest-wins).

        Args:
            since_timestamp: ISO datetime (e.g., "2026-01-01T00:00:00")
                            If None, exports entire brain
            group_id: Brain partition to export

        Returns:
            JSON string with diff bundle
        """
        if since_timestamp is None:
            since_timestamp = "1970-01-01T00:00:00"  # Export everything

        # Query all modified entities
        neurons = self.graph.get_entities_since('neurons', since_timestamp, group_id)
        synapses = self.graph.get_entities_since('synapses', since_timestamp, group_id)
        episodes = self.graph.get_entities_since('episodes', since_timestamp, group_id)
        facts = self.graph.get_entities_since('facts', since_timestamp, group_id)

        # Build diff bundle
        bundle = {
            'export_time': datetime.utcnow().isoformat(),
            'source_brain_id': self.brain_id,
            'since_timestamp': since_timestamp,
            'group_id': group_id,
            'neurons': neurons,
            'synapses': synapses,
            'episodes': episodes,
            'facts': facts
        }

        return json.dumps(bundle, indent=2, default=str)  # default=str for non-serializable types

    def import_diff(self, bundle_json: str, group_id: str = 'default', merge_strategy: str = 'newest-wins') -> dict:
        """
        Import brain diff from another brain, applying conflict resolution.

        Per D-14: 'newest-wins' strategy — compare updated_at, keep newer version.
        Per D-13: Applies to neurons, synapses, episodes, facts.

        Args:
            bundle_json: JSON string from export_diff
            group_id: Brain partition to import into
            merge_strategy: 'newest-wins' (only strategy in v1)

        Returns:
            {
                'neurons_imported': int,
                'neurons_skipped_conflict': int,
                'synapses_imported': int,
                'synapses_skipped_conflict': int,
                'episodes_imported': int,
                'facts_imported': int,
                'conflicts': list of {'entity': str, 'id': str, 'winner': str}
            }
        """
        bundle = json.loads(bundle_json)
        stats = {
            'neurons_imported': 0,
            'neurons_skipped_conflict': 0,
            'synapses_imported': 0,
            'synapses_skipped_conflict': 0,
            'episodes_imported': 0,
            'facts_imported': 0,
            'conflicts': []
        }

        # Import neurons
        for neuron_data in bundle.get('neurons', []):
            neuron_id = neuron_data['id']
            new_updated_at = neuron_data.get('updated_at', '')

            # Check if neuron exists locally
            existing = self.graph.conn.execute(
                "SELECT updated_at FROM neurons WHERE id = ? AND group_id = ?",
                (neuron_id, group_id)
            ).fetchone()

            if existing:
                existing_updated_at = existing[0] or ''
                # Conflict: both sides have this neuron
                if new_updated_at > existing_updated_at:
                    # Remote is newer, update locally
                    self._update_neuron(neuron_data, group_id)
                    stats['neurons_imported'] += 1
                    stats['conflicts'].append({
                        'entity': 'neuron',
                        'id': neuron_id,
                        'winner': 'remote (newer)'
                    })
                else:
                    # Local is newer or same, skip import
                    stats['neurons_skipped_conflict'] += 1
                    stats['conflicts'].append({
                        'entity': 'neuron',
                        'id': neuron_id,
                        'winner': 'local (kept)'
                    })
            else:
                # No conflict, insert new neuron
                self._insert_neuron(neuron_data, group_id)
                stats['neurons_imported'] += 1

        # Import synapses (similar logic)
        for synapse_data in bundle.get('synapses', []):
            source_id = synapse_data['source_id']
            target_id = synapse_data['target_id']
            new_updated_at = synapse_data.get('updated_at', '')

            existing = self.graph.conn.execute(
                "SELECT updated_at FROM synapses WHERE source_id = ? AND target_id = ? AND group_id = ?",
                (source_id, target_id, group_id)
            ).fetchone()

            if existing:
                existing_updated_at = existing[0] or ''
                if new_updated_at > existing_updated_at:
                    self._update_synapse(synapse_data, group_id)
                    stats['synapses_imported'] += 1
                else:
                    stats['synapses_skipped_conflict'] += 1
            else:
                self._insert_synapse(synapse_data, group_id)
                stats['synapses_imported'] += 1

        # Import episodes
        for episode_data in bundle.get('episodes', []):
            self._insert_episode(episode_data, group_id)
            stats['episodes_imported'] += 1

        # Import facts
        for fact_data in bundle.get('facts', []):
            self._insert_fact(fact_data, group_id)
            stats['facts_imported'] += 1

        self.graph.conn.commit()
        return stats

    def _insert_neuron(self, neuron_data: dict, group_id: str) -> None:
        """Insert new neuron from diff."""
        cols = ', '.join(neuron_data.keys())
        placeholders = ', '.join(['?' for _ in neuron_data.keys()])
        self.graph.conn.execute(
            f"INSERT OR IGNORE INTO neurons ({cols}) VALUES ({placeholders})",
            tuple(neuron_data.values())
        )

    def _update_neuron(self, neuron_data: dict, group_id: str) -> None:
        """Update existing neuron with newer version."""
        neuron_id = neuron_data['id']
        set_clause = ', '.join([f"{k} = ?" for k in neuron_data.keys() if k != 'id'])
        values = [v for k, v in neuron_data.items() if k != 'id']
        values.append(neuron_id)
        self.graph.conn.execute(
            f"UPDATE neurons SET {set_clause} WHERE id = ?",
            values
        )

    def _insert_synapse(self, synapse_data: dict, group_id: str) -> None:
        """Insert new synapse from diff."""
        cols = ', '.join(synapse_data.keys())
        placeholders = ', '.join(['?' for _ in synapse_data.keys()])
        self.graph.conn.execute(
            f"INSERT OR IGNORE INTO synapses ({cols}) VALUES ({placeholders})",
            tuple(synapse_data.values())
        )

    def _update_synapse(self, synapse_data: dict, group_id: str) -> None:
        """Update existing synapse with newer version."""
        source_id = synapse_data['source_id']
        target_id = synapse_data['target_id']
        set_clause = ', '.join([f"{k} = ?" for k in synapse_data.keys()
                                 if k not in ('source_id', 'target_id')])
        values = [v for k, v in synapse_data.items() if k not in ('source_id', 'target_id')]
        values.extend([source_id, target_id])
        self.graph.conn.execute(
            f"UPDATE synapses SET {set_clause} WHERE source_id = ? AND target_id = ?",
            values
        )

    def _insert_episode(self, episode_data: dict, group_id: str) -> None:
        """Insert episode from diff."""
        cols = ', '.join(episode_data.keys())
        placeholders = ', '.join(['?' for _ in episode_data.keys()])
        self.graph.conn.execute(
            f"INSERT OR IGNORE INTO episodes ({cols}) VALUES ({placeholders})",
            tuple(episode_data.values())
        )

    def _insert_fact(self, fact_data: dict, group_id: str) -> None:
        """Insert fact from diff."""
        cols = ', '.join(fact_data.keys())
        placeholders = ', '.join(['?' for _ in fact_data.keys()])
        self.graph.conn.execute(
            f"INSERT OR IGNORE INTO facts ({cols}) VALUES ({placeholders})",
            tuple(fact_data.values())
        )
