"""BrainExplainer — Brain erklärt sich selbst.

Erklärungspfade für Insights, Debugging (why_not),
Confidence-Aufschlüsselung, Feedback-Learning.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .graph import BrainGraph
    from .network import NeuralNetwork


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


class BrainExplainer:
    def __init__(self, graph: "BrainGraph", network: "NeuralNetwork"):
        self.graph = graph
        self.network = network

    def explain_insight(self, insight: str, activation_trace: dict) -> dict:
        """
        Erklärungspfad für jeden Insight.
        activation_trace: Output von network.query() oder network.activate()
        """
        activated = activation_trace.get("activated", [])
        query_neurons = activation_trace.get("query_neurons", [])

        # Reasoning Chain bauen
        steps = []

        # Schritt 1: Query-Neuronen
        query_names = []
        for nid in query_neurons:
            n = self.graph.get_neuron(nid)
            if n:
                query_names.append(n.name)
        if query_names:
            steps.append(f"Direkt erkannte Konzepte: {', '.join(query_names)}")

        # Schritt 2: Spreading Activation Pfade
        neurons_involved = []
        synapses_used = []
        for item in activated:
            if isinstance(item, tuple):
                neuron, level = item
            else:
                continue
            neurons_involved.append({"id": neuron.id, "name": neuron.name, "activation": round(level, 3)})

            # Finde Synapsen die zu dieser Aktivierung geführt haben
            incoming = self.graph.get_synapses_to(neuron.id)
            for syn in incoming:
                if syn.source_id in [nid for nid in query_neurons]:
                    source = self.graph.get_neuron(syn.source_id)
                    source_name = source.name if source else syn.source_id
                    synapses_used.append({
                        "from": source_name,
                        "to": neuron.name,
                        "weight": syn.weight,
                        "type": syn.relation_type,
                    })
                    steps.append(f"{source_name} →[{syn.relation_type}, {syn.weight:.2f}]→ {neuron.name}")

        # Datenquellen: Episoden die zu den aktivierten Neuronen gehören
        data_sources = []
        for ni in neurons_involved[:5]:
            episodes = self.graph.get_episodes_for_neuron(ni["id"], limit=3)
            for ep in episodes:
                data_sources.append({
                    "episode_id": ep.id,
                    "source": ep.source,
                    "type": ep.episode_type,
                    "time": ep.reference_time,
                })

        # Confidence
        if neurons_involved:
            avg_activation = sum(n["activation"] for n in neurons_involved) / len(neurons_involved)
        else:
            avg_activation = 0.0

        return {
            "conclusion": insight,
            "reasoning_chain": steps,
            "neurons_involved": neurons_involved[:20],
            "synapses_used": synapses_used[:20],
            "confidence": round(avg_activation, 3),
            "data_sources": data_sources[:10],
        }

    def explain_activation(self, query: str, activation_result: dict) -> str:
        """Natürlichsprachliche Erklärung warum Neuronen aktiviert wurden."""
        activated = activation_result.get("activated", [])
        query_neurons = activation_result.get("query_neurons", [])

        if not activated:
            return f'Keine Neuronen für "{query}" aktiviert. Möglicherweise noch kein Wissen zu diesem Thema.'

        lines = [f'Anfrage: "{query}"']
        lines.append("")

        # Direkte Matches
        direct_names = []
        for nid in query_neurons:
            n = self.graph.get_neuron(nid)
            if n:
                direct_names.append(n.name)
        if direct_names:
            lines.append(f"Direkt erkannt: {', '.join(direct_names)}")

        # Top aktivierte Neuronen
        lines.append("")
        lines.append("Aktivierte Assoziationen:")
        for item in activated[:10]:
            if isinstance(item, tuple):
                neuron, level = item
                marker = "★" if neuron.id in query_neurons else "→"
                lines.append(f"  {marker} {neuron.name} ({level:.0%})")

        # Warum diese Aktivierungen?
        for item in activated[:5]:
            if isinstance(item, tuple):
                neuron, level = item
                if neuron.id in query_neurons:
                    continue
                incoming = self.graph.get_synapses_to(neuron.id)
                active_sources = []
                for syn in incoming:
                    if syn.source_id in query_neurons:
                        source = self.graph.get_neuron(syn.source_id)
                        if source:
                            active_sources.append(f"{source.name} ({syn.relation_type}, Stärke {syn.weight:.0%})")
                if active_sources:
                    lines.append(f"  ↳ {neuron.name} weil: {', '.join(active_sources)}")

        return "\n".join(lines)

    def why_not(self, query: str, expected_neuron: str, group_id: str) -> str:
        """Debugging: Warum wurde X NICHT aktiviert?"""
        # Finde den erwarteten Neuron
        neuron = self.graph.find_neuron(expected_neuron, group_id)
        if not neuron:
            return f'Neuron "{expected_neuron}" existiert nicht im Brain.'

        # Führe Query aus
        result = self.network.query(query, group_id)
        activated_ids = set()
        for item in result.get("activated", []):
            if isinstance(item, tuple):
                activated_ids.add(item[0].id)

        if neuron.id in activated_ids:
            level = 0.0
            for item in result.get("activated", []):
                if isinstance(item, tuple) and item[0].id == neuron.id:
                    level = item[1]
            return f'"{expected_neuron}" WURDE aktiviert (Level: {level:.0%}). Kein Problem.'

        # Diagnose
        reasons = []

        # 1. Kein Pfad?
        query_neurons = result.get("query_neurons", [])
        if not query_neurons:
            reasons.append(f'Keine Neuronen für "{query}" gefunden. Brain kennt die Begriffe nicht.')
        else:
            for qn in query_neurons:
                path = self.network.find_path(qn, neuron.id)
                if path is None:
                    qn_name = self.graph.get_neuron(qn)
                    reasons.append(f"Kein Pfad von {qn_name.name if qn_name else qn} zu {expected_neuron}")
                else:
                    # Pfad existiert — prüfe warum die Aktivierung nicht durchkam
                    for i in range(len(path) - 1):
                        syn = self.graph.get_synapse(path[i], path[i+1], "associated")
                        if not syn:
                            # Suche andere Relation-Types
                            syns_from = self.graph.get_synapses_from(path[i])
                            syn = next((s for s in syns_from if s.target_id == path[i+1]), None)
                        if syn:
                            if syn.weight < 0.1:
                                n_name = self.graph.get_neuron(path[i])
                                reasons.append(f"Schwache Synapse: {n_name.name if n_name else path[i]} → {expected_neuron} (Gewicht: {syn.weight:.3f})")
                            if syn.dormant:
                                reasons.append(f"Dormante Synapse auf dem Pfad (vergessen)")
                        else:
                            reasons.append(f"Fehlende Synapse zwischen Pfad-Schritten")

        # 2. Threshold zu hoch?
        if neuron.threshold > 0.3:
            reasons.append(f"Hoher Threshold: {neuron.threshold} (Standard: 0.3)")

        # 3. Keine eingehenden Synapsen?
        incoming = self.graph.get_synapses_to(neuron.id)
        if not incoming:
            reasons.append(f"Keine eingehenden Synapsen — {expected_neuron} ist isoliert")

        if not reasons:
            reasons.append("Aktivierung hat sich über zu viele Hops verteilt (unter Threshold gefallen)")

        lines = [f'Warum "{expected_neuron}" nicht aktiviert wurde:']
        for r in reasons:
            lines.append(f"  • {r}")
        return "\n".join(lines)

    def get_confidence_verdict(self, total_score: float) -> str:
        """Get German verdict for confidence score.

        Thresholds per D-08: sicher (>0.7), wahrscheinlich (0.4-0.7), unsicher (<0.4)
        """
        if total_score > 0.7:
            return 'sicher'
        elif total_score >= 0.4:
            return 'wahrscheinlich'
        else:
            return 'unsicher'

    def get_confidence_breakdown(self, insight_id: str, group_id: str | None = None) -> dict:
        """Confidence scoring: weight (40%) + frequency (30%) + recency (20%) - corrections (-10%)
        Returns breakdown dict and verdict.

        Per D-07: New formula replaces old data_score/freshness/consistency/pattern_strength.

        Args:
            insight_id: Neuron ID to score
            group_id: Brain partition (optional, for future multi-group support)

        Returns:
            {
                'weight': float (0-1),
                'frequency': float (0-1),
                'recency': float (0-1),
                'corrections': int (count),
                'total_score': float (0.0 to 1.0),
                'verdict': str ('sicher'|'wahrscheinlich'|'unsicher')
            }
        """
        neuron = self.graph.get_neuron(insight_id)
        if not neuron:
            return {
                'weight': 0.0, 'frequency': 0.0, 'recency': 0.0, 'corrections': 0,
                'total_score': 0.0, 'verdict': 'unsicher'
            }

        # Weight: use activation as normalized weight (0-1, already bounded)
        weight_norm = min(max(neuron.activation, 0.0), 1.0)

        # Frequency: activation count normalized (100+ activations = 1.0)
        activation_count = neuron.activation_count or 0
        frequency_norm = min(activation_count / 100.0, 1.0)

        # Recency: days since last activation (newer = higher, 1 year decay to 0)
        last_activated_str = neuron.last_activated
        if last_activated_str:
            last_dt = _parse_dt(last_activated_str)
            if last_dt:
                now = _now()
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                days_ago = (now - last_dt).days
                recency_norm = max(0.0, 1.0 - (days_ago / 365.0))
            else:
                recency_norm = 0.0
        else:
            recency_norm = 0.0

        # Corrections: read correction_count directly from DB (safe if column doesn't exist yet)
        try:
            row = self.graph.conn.execute(
                "SELECT correction_count FROM neurons WHERE id=?", (insight_id,)
            ).fetchone()
            correction_count = row[0] if row and row[0] is not None else 0
        except Exception:
            correction_count = 0

        # Correction penalty: -0.10 per correction (each correction reduces confidence by 10%)
        correction_penalty = -0.10 * correction_count

        # Calculate total score: weight 40% + frequency 30% + recency 20% - corrections penalty
        total_score = (
            weight_norm * 0.40 +
            frequency_norm * 0.30 +
            recency_norm * 0.20 +
            correction_penalty
        )

        # Clamp to valid range [0.0, 1.0]
        total_score = max(0.0, min(total_score, 1.0))

        verdict = self.get_confidence_verdict(total_score)

        return {
            'weight': round(weight_norm, 3),
            'frequency': round(frequency_norm, 3),
            'recency': round(recency_norm, 3),
            'corrections': correction_count,
            'total_score': round(total_score, 3),
            'verdict': verdict,
        }

    def learn_from_feedback(
        self,
        insight_id: str,
        feedback: str,
        group_id: str | None = None,
        learning_rate: float | None = None,
    ) -> None:
        """User korrigiert → Synapsen anpassen (anti-Hebb) + correction_count tracking.

        Args:
            insight_id: Neuron ID to apply feedback to
            feedback: 'wrong'/'falsch' (weaken), 'correct'/'richtig' (strengthen), 'irrelevant'
            group_id: Brain partition (optional, for future use)
            learning_rate: Custom learning rate (None = plasticity-scaled default)
        """
        neuron = self.graph.get_neuron(insight_id)
        if not neuron:
            return

        if feedback in ("wrong", "falsch", "incorrect"):
            # Anti-Hebb: Alle eingehenden Synapsen abschwächen
            rate = learning_rate if learning_rate is not None else 0.1
            incoming = self.graph.get_synapses_to(insight_id)
            for syn in incoming:
                self.network.hebbian_weaken(syn.source_id, syn.target_id, rate)
            # Track correction count — this weakens confidence in confidence scoring
            self.graph.increment_correction_count(insight_id)

        elif feedback in ("correct", "richtig", "good"):
            # Verstärken
            rate = learning_rate if learning_rate is not None else 0.05
            incoming = self.graph.get_synapses_to(insight_id)
            for syn in incoming:
                self.network.hebbian_strengthen(syn.source_id, syn.target_id, rate)

        elif feedback in ("irrelevant", "unwichtig"):
            # Neuron-Threshold erhöhen → schwerer zu aktivieren
            new_threshold = min(0.9, neuron.threshold + 0.1)
            self.graph.conn.execute(
                "UPDATE neurons SET threshold=?, updated_at=? WHERE id=?",
                (new_threshold, _now().isoformat(), insight_id),
            )
            self.graph.conn.commit()
