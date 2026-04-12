"""BrainVisualizer — JSON-State für React-Frontend."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from .graph import BrainGraph, _now
from .models import Neuron

NEURON_COLORS: dict[str, str] = {
    "project": "#00D9FF",
    "product": "#00E676",
    "tool": "#7C4DFF",
    "person": "#FFB300",
    "organization": "#FF5252",
    "regulatory": "#FF6E40",
    "concept": "#448AFF",
    "event": "#E040FB",
    "pattern": "#69F0AE",
    "infrastructure": "#90A4AE",
    "competitor": "#FF1744",
}

# Puls-Geschwindigkeit nach Activation
_PULSE_SPEEDS = [
    (0.8, "fast"),
    (0.5, "medium"),
    (0.2, "slow"),
    (0.0, "idle"),
]


class BrainVisualizer:
    """Generiert JSON-State für React-Frontend-Visualisierung."""

    def __init__(self, brain):
        self.brain = brain
        self.graph: BrainGraph = brain.graph

    def get_full_state(self, group_id: str) -> dict:
        """Kompletter JSON-State für React-Frontend."""
        neurons = self.graph.get_all_neurons(group_id)
        all_synapses = self.graph.get_all_active_synapses()

        # Neuronen → Nodes
        nodes: list[dict] = []
        neuron_ids: set[str] = {n.id for n in neurons}

        for n in neurons:
            if n.sensitive:
                continue  # Sensible Neuronen nicht anzeigen

            nodes.append({
                "id": n.id,
                "label": n.name,
                "type": n.entity_type,
                "color": NEURON_COLORS.get(n.entity_type, "#78909C"),
                "activation": round(n.activation, 3),
                "size": self._node_size(n),
                "pulse": self._pulse_speed(n.activation),
                "activation_count": n.activation_count,
                "summary": n.summary[:100] if n.summary else "",
            })

        # Synapsen → Edges (nur die mit Neuronen in dieser Gruppe)
        edges: list[dict] = []
        for syn in all_synapses:
            if syn.source_id in neuron_ids and syn.target_id in neuron_ids:
                if syn.group_id == group_id:
                    edges.append({
                        "source": syn.source_id,
                        "target": syn.target_id,
                        "weight": round(syn.weight, 3),
                        "relation": syn.relation_type,
                        "bidirectional": syn.bidirectional,
                        "opacity": min(syn.weight, 1.0),
                    })

        # Cluster berechnen (einfach: nach entity_type)
        clusters: dict[str, list[str]] = {}
        for n in neurons:
            if not n.sensitive:
                clusters.setdefault(n.entity_type, []).append(n.id)

        stats = self.graph.stats(group_id)

        return {
            "nodes": nodes,
            "edges": edges,
            "clusters": clusters,
            "stats": stats,
            "colors": NEURON_COLORS,
            "timestamp": _now(),
        }

    def get_activation_animation(self, query: str, group_id: str) -> list[dict]:
        """Frame-by-Frame der Spreading Activation."""
        frames: list[dict] = []

        # Anfangs-Neuronen finden
        result = self.brain.network.query(query, group_id)
        query_neurons = result.get("query_neurons", [])

        if not query_neurons:
            return frames

        # Frame 0: Seed-Neuronen
        frame0: dict = {"frame": 0, "type": "seed", "activated": {}}
        for nid in query_neurons:
            frame0["activated"][nid] = 1.0
        frames.append(frame0)

        # Spreading simulieren (vereinfacht)
        current_ids = set(query_neurons)
        all_activated: dict[str, float] = {nid: 1.0 for nid in query_neurons}

        for hop in range(1, self.brain.network.MAX_HOPS + 1):
            frame: dict = {"frame": hop, "type": "spread", "activated": {}}
            next_ids: set[str] = set()

            for nid in current_ids:
                synapses = self.graph.get_synapses_from(nid)
                for syn in synapses:
                    spread = all_activated.get(nid, 0) * syn.weight * 0.85
                    if spread > 0.01:
                        target = syn.target_id
                        current = all_activated.get(target, 0)
                        new_val = min(current + spread, 1.0)
                        all_activated[target] = new_val
                        frame["activated"][target] = round(new_val, 3)
                        next_ids.add(target)

            if frame["activated"]:
                frames.append(frame)
            current_ids = next_ids

        return frames

    def get_experience_view(self, experience_id: str) -> dict:
        """Erlebnis-Visualisierung."""
        exp = self.graph.conn.execute(
            "SELECT * FROM experiences WHERE id=?", (experience_id,)
        ).fetchone()

        if not exp:
            return {}

        # Episoden des Erlebnisses
        episodes = self.graph.conn.execute(
            "SELECT * FROM episodes WHERE experience_id=? ORDER BY reference_time",
            (experience_id,),
        ).fetchall()

        timeline: list[dict] = []
        for row in episodes:
            ep = self.graph._row_to_episode(row)
            neurons = self.graph.get_neurons_for_episode(ep.id)
            timeline.append({
                "time": ep.reference_time,
                "content": ep.content[:200],
                "type": ep.episode_type,
                "neurons": [n.name for n in neurons if not n.sensitive],
            })

        dominant = json.loads(exp[6]) if exp[6] else []

        return {
            "id": experience_id,
            "title": exp[1],
            "summary": exp[2] or "",
            "start": exp[3],
            "end": exp[4],
            "episode_count": exp[5],
            "dominant_neurons": dominant,
            "timeline": timeline,
        }

    def get_time_travel(self, timestamp: str, group_id: str) -> dict:
        """Zeitreise: Brain-State zu einem bestimmten Zeitpunkt."""
        neurons = self.graph.get_all_neurons(group_id)
        nodes: list[dict] = []

        for n in neurons:
            if n.sensitive:
                continue

            # Nur Neuronen die vor dem Zeitpunkt existierten
            if n.created_at and n.created_at > timestamp:
                continue

            # Fakten zu dem Zeitpunkt
            if hasattr(self.brain, 'temporal'):
                facts = self.brain.temporal.get_facts_at(n.id, timestamp)
            else:
                facts = []

            nodes.append({
                "id": n.id,
                "label": n.name,
                "type": n.entity_type,
                "color": NEURON_COLORS.get(n.entity_type, "#78909C"),
                "facts": {f.key: f.value for f in facts},
            })

        return {
            "timestamp": timestamp,
            "nodes": nodes,
            "total": len(nodes),
        }

    def get_brain_widget_state(self, group_id: str) -> dict:
        """Minimaler State für Brain-Widget."""
        stats = self.graph.stats(group_id)
        neurons = self.graph.get_all_neurons(group_id)

        # Durchschnittliche Activation
        activations = [n.activation for n in neurons if n.activation > 0]
        avg_activation = sum(activations) / len(activations) if activations else 0

        # Widget-Farbe nach Aktivität
        if avg_activation > 0.5:
            color = "#00E676"  # Grün — aktiv
        elif avg_activation > 0.2:
            color = "#00D9FF"  # Blau — normal
        elif avg_activation > 0:
            color = "#FFB300"  # Gelb — ruhig
        else:
            color = "#78909C"  # Grau — idle

        # Ungelesene Insights
        recent = self.graph.get_recent_episodes(group_id, limit=5)
        badge_count = sum(1 for ep in recent if not ep.processed)

        # One-Liner
        one_liner = ""
        if recent:
            latest = recent[0]
            one_liner = latest.content[:60]
            if len(latest.content) > 60:
                one_liner += "…"

        return {
            "color": color,
            "pulse_speed": self._pulse_speed(avg_activation),
            "badge_count": badge_count,
            "one_liner": one_liner,
            "neurons": stats["neurons"],
            "synapses": stats["synapses"],
        }

    # ── Hilfsfunktionen ──

    def _node_size(self, neuron: Neuron) -> int:
        """Knoten-Größe nach Wichtigkeit."""
        base = 10
        if neuron.activation_count > 100:
            return base + 20
        elif neuron.activation_count > 50:
            return base + 15
        elif neuron.activation_count > 10:
            return base + 10
        elif neuron.activation_count > 0:
            return base + 5
        return base

    def _pulse_speed(self, activation: float) -> str:
        """Puls-Geschwindigkeit nach Activation."""
        for threshold, speed in _PULSE_SPEEDS:
            if activation >= threshold:
                return speed
        return "idle"
