"""TemporalManager — Fact-Versionierung mit automatischem Supersede."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .graph import BrainGraph, _now
from .models import Fact


class TemporalManager:
    def __init__(self, graph: BrainGraph):
        self.graph = graph

    def add_fact(
        self,
        neuron_id: str,
        key: str,
        value: str,
        reference_time: str,
        episode_id: str = "",
        confidence: float = 1.0,
        source: str = "extracted",
        group_id: str = "default",
    ) -> Fact:
        """Neuen Fakt mit automatischer Versionierung."""
        now = _now()
        # Aktuelle Fakten mit gleichem (neuron_id, key) suchen
        current = self.graph.conn.execute(
            "SELECT * FROM facts WHERE neuron_id=? AND key=? AND valid_until IS NULL",
            (neuron_id, key),
        ).fetchall()

        for row in current:
            existing = self.graph._row_to_fact(row)
            if existing.value == value:
                return existing  # Duplikat
            # Alten Fakt invalidieren
            new_id = str(uuid.uuid4())
            self.graph.invalidate_fact(existing.id, new_id, reference_time)

        fact = Fact(
            id=str(uuid.uuid4()),
            neuron_id=neuron_id,
            fact_type=self._guess_type(key),
            key=key,
            value=value,
            valid_from=reference_time or now,
            confidence=confidence,
            episode_id=episode_id if episode_id else None,
            source=source,
            group_id=group_id,
            created_at=now,
        )
        self.graph.add_fact(fact)
        return fact

    def get_current_facts(self, neuron_id: str) -> list[Fact]:
        return self.graph.get_current_facts(neuron_id)

    def get_facts_at(self, neuron_id: str, timestamp: str) -> list[Fact]:
        """Fakten die zu einem bestimmten Zeitpunkt gültig waren."""
        rows = self.graph.conn.execute(
            """SELECT * FROM facts WHERE neuron_id=?
               AND valid_from <= ?
               AND (valid_until IS NULL OR valid_until > ?)""",
            (neuron_id, timestamp, timestamp),
        ).fetchall()
        return [self.graph._row_to_fact(r) for r in rows]

    def get_fact_history(self, neuron_id: str, key: str) -> list[Fact]:
        return self.graph.get_fact_history(neuron_id, key)

    def invalidate_relationship(self, synapse_id: str, timestamp: str) -> None:
        self.graph.conn.execute(
            "UPDATE synapses SET valid_until=? WHERE id=?", (timestamp, synapse_id)
        )
        self.graph.conn.commit()

    @staticmethod
    def _guess_type(key: str) -> str:
        key_lower = key.lower()
        if any(w in key_lower for w in ("status", "zustand", "phase")):
            return "status"
        if any(w in key_lower for w in ("betrag", "summe", "preis", "grenze", "satz")):
            return "metric"
        if any(w in key_lower for w in ("entscheid", "wahl", "decision")):
            return "decision"
        return "attribute"
