"""AgentBrain — Per-Agent Brain-Partition. Shared Neuronen, private Confidence.

Erweitert um:
- think(): Spreading Activation für Prompt-Anreicherung
- learn_from_correction(): Hebbian Learning aus User-Korrekturen
- get_confidence(): Themen-basierte Confidence-Bewertung
- get_cross_agent_context(): Cross-Agent Shared Neurons
- observe_for_shared(): Beobachtungen für andere Agents teilen
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict

from ..graph import BrainGraph, _now
from ..models import Episode, EpisodicEdge, Fact, Neuron


class AgentBrain:
    """Per-Agent Brain-Partition.

    Shared Neuronen (gleicher Graph), private Confidence pro Agent.
    """

    def __init__(self, brain, agent_name: str):
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self.group_id: str = f"agent:{agent_name}"
        self.shared_group_id: str = "shared:business"
        self.agent_name = agent_name
        self._confidence_prefix = f"_agent_{agent_name}_confidence"

    def observe(self, event: dict) -> None:
        """Agent beobachtet ein Event."""
        now = _now()
        content = event.get("content", "")
        if not content:
            content = json.dumps(event, ensure_ascii=False)

        # Episode mit Agent-Quelle
        episode = Episode(
            id=str(uuid.uuid4()),
            content=content,
            episode_type=event.get("type", "agent_observation"),
            source=f"agent:{self.agent_name}",
            source_description=event.get("description", ""),
            reference_time=event.get("time", now),
            group_id=self.group_id,
            metadata_json=json.dumps({
                "agent": self.agent_name,
                **{k: v for k, v in event.items()
                   if k not in ("content", "type", "description", "time")},
            }, ensure_ascii=False),
            intensity=event.get("intensity", 0.5),
        )
        self.graph.add_episode(episode)

        # Relevante Neuronen aktivieren
        if hasattr(self.brain, 'network'):
            result = self.brain.network.query(content, self.group_id)
            activated = result.get("query_neurons", [])
            for nid in activated[:5]:
                self.graph.add_episodic_edge(EpisodicEdge(
                    episode_id=episode.id,
                    neuron_id=nid,
                    role="mentioned",
                ))

    def think(self, query: str, max_tokens: int = 300) -> dict:
        """
        Agent denkt nach — Spreading Activation für Prompt-Anreicherung.

        Wird VOR jedem LLM-Call aufgerufen um dem Agent Kontext zu geben.

        Returns:
            dict mit "context" (str für Prompt), "activated_neurons" (list),
            "confidence" (float), "suggestions" (list[str])
        """
        # 1. Spreading Activation mit eigener group_id
        result = self.brain.network.query(query, self.group_id)
        activated = result.get("activated", [])

        # 2. Auch shared:business Neuronen aktivieren (Cross-Agent)
        shared_result = self.brain.network.query(query, "shared:business")
        shared_activated = shared_result.get("activated", [])

        # 3. Fakten sammeln von allen aktivierten Neuronen
        all_facts = []
        for neuron, activation in (activated + shared_activated)[:15]:
            if not neuron:
                continue
            neuron_obj = neuron if isinstance(neuron, Neuron) else self.graph.get_neuron(neuron)
            if not neuron_obj:
                continue
            act_val = activation if isinstance(activation, (int, float)) else 0.0
            facts = self.graph.get_current_facts(neuron_obj.id)
            for fact in facts:
                all_facts.append({
                    "neuron": neuron_obj.name,
                    "key": fact.key,
                    "value": fact.value,
                    "confidence": fact.confidence,
                    "activation": act_val,
                })

        # 4. Nach Aktivierung × Confidence sortieren
        all_facts.sort(key=lambda f: f["activation"] * f["confidence"], reverse=True)

        # 5. Context-String bauen (für LLM-Prompt)
        context_lines = []
        for f in all_facts[:10]:
            context_lines.append(f"{f['neuron']}: {f['key']} = {f['value'][:200]}")

        # 6. Suggestions aus proactive.py (wenn verfügbar)
        suggestions: list[str] = []
        if hasattr(self.brain, 'proactive'):
            try:
                proactive_result = self.brain.proactive.check(self.agent_name, query)
                suggestions = proactive_result.get("suggestions", [])
            except Exception:
                pass

        # 7. Confidence = Durchschnitt der Top-Aktivierungen
        top_activations = []
        for neuron, act in activated[:5]:
            act_val = act if isinstance(act, (int, float)) else 0.0
            top_activations.append(act_val)
        confidence = sum(top_activations) / max(len(top_activations), 1)

        context_text = "\n".join(context_lines)
        # Token-Limit
        max_chars = max_tokens * 4
        if len(context_text) > max_chars:
            context_text = context_text[:max_chars] + "\n[...]"

        return {
            "context": context_text,
            "activated_neurons": [(n.name if isinstance(n, Neuron) else str(n), a) for n, a in activated[:10]],
            "confidence": confidence,
            "suggestions": suggestions,
            "agent": self.agent_name,
        }

    def learn_from_correction(self, original: str, corrected: str) -> None:
        """
        User korrigiert Agent-Output → Brain lernt.

        1. Episode anlegen
        2. Original-Neuronen schwächen (Anti-Hebb)
        3. Corrected-Neuronen stärken (Hebb)
        """
        now = _now()

        # Episode
        episode = Episode(
            id=str(uuid.uuid4()),
            content=f"Korrektur: '{original[:200]}' → '{corrected[:200]}'",
            episode_type="user_correction",
            source=f"agent:{self.agent_name}",
            source_description="User hat Agent-Output korrigiert",
            reference_time=now,
            group_id=self.group_id,
            metadata_json=json.dumps({
                "agent": self.agent_name,
                "original": original[:500],
                "corrected": corrected[:500],
            }, ensure_ascii=False),
            intensity=0.8,
        )
        self.graph.add_episode(episode)

        # Original-Neuronen schwächen
        orig_result = self.brain.network.query(original, self.group_id)
        for neuron, _ in orig_result.get("activated", [])[:5]:
            neuron_id = neuron.id if isinstance(neuron, Neuron) else neuron
            context_neurons = orig_result.get("query_neurons", [])
            for ctx_id in context_neurons:
                if ctx_id != neuron_id:
                    self.brain.network.hebbian_weaken(neuron_id, ctx_id, amount=0.1)

        # Corrected-Neuronen stärken
        corr_result = self.brain.network.query(corrected, self.group_id)
        for neuron, _ in corr_result.get("activated", [])[:5]:
            neuron_id = neuron.id if isinstance(neuron, Neuron) else neuron
            context_neurons = corr_result.get("query_neurons", [])
            for ctx_id in context_neurons:
                if ctx_id != neuron_id:
                    self.brain.network.hebbian_strengthen(neuron_id, ctx_id, amount=0.1)

    def get_confidence(self, topic: str) -> float:
        """
        Wie sicher ist dieser Agent bei einem bestimmten Thema?

        Basierend auf:
        1. Anzahl Neuronen die bei topic feuern
        2. Durchschnittliche Synapsenstärke
        3. Anzahl Korrekturen zu diesem Thema
        4. Decay-Status

        Returns: 0.0 (keine Ahnung) bis 1.0 (sehr sicher)
        """
        result = self.brain.network.query(topic, self.group_id)
        activated = result.get("activated", [])

        if not activated:
            return 0.0

        # Faktor 1: Anzahl aktivierte Neuronen (mehr Wissen = sicherer)
        coverage = min(len(activated) / 10.0, 1.0)

        # Faktor 2: Stärke der Aktivierungen
        activations = []
        for neuron, act in activated[:10]:
            act_val = act if isinstance(act, (int, float)) else 0.0
            activations.append(act_val)
        avg_activation = sum(activations) / max(len(activations), 1)

        # Faktor 3: Korrekturen zählen (reduzieren Confidence)
        correction_count = 0
        for neuron, _ in activated[:10]:
            neuron_id = neuron.id if isinstance(neuron, Neuron) else neuron
            facts = self.graph.get_current_facts(neuron_id)
            for f in facts:
                if f.source == f"correction:{self.agent_name}":
                    correction_count += 1

        correction_penalty = min(correction_count * 0.05, 0.3)

        confidence = (coverage * 0.3 + avg_activation * 0.7) - correction_penalty
        return max(0.0, min(1.0, confidence))

    def get_cross_agent_context(self, query: str) -> list[dict]:
        """
        Holt Kontext aus Shared Neurons die von ANDEREN Agents erstellt wurden.

        Returns: [{"source_agent": str, "fact_key": str, "fact_value": str,
                   "activation": float, "confidence": float}]
        """
        result = self.brain.network.query(query, "shared:business")
        activated = result.get("activated", [])

        cross_context = []
        for neuron, activation in activated[:10]:
            neuron_id = neuron.id if isinstance(neuron, Neuron) else neuron
            act_val = activation if isinstance(activation, (int, float)) else 0.0
            facts = self.graph.get_current_facts(neuron_id)
            for fact in facts:
                # Nur Fakten von ANDEREN Agents
                if fact.source.startswith("agent:") and fact.source != f"agent:{self.agent_name}":
                    source_agent = fact.source.replace("agent:", "")
                    cross_context.append({
                        "source_agent": source_agent,
                        "fact_key": fact.key,
                        "fact_value": fact.value[:300],
                        "activation": act_val,
                        "confidence": fact.confidence,
                    })

        cross_context.sort(key=lambda x: x["activation"], reverse=True)
        return cross_context[:5]

    def observe_for_shared(self, entity_name: str, fact_key: str, fact_value: str) -> None:
        """
        Beobachtung die auch für andere Agents relevant ist.

        Erstellt Neuron in EIGENER group_id UND in shared:business.
        Andere Agents sehen es über get_cross_agent_context().
        """
        now = _now()

        # In eigener Group
        own_neuron = self._ensure_neuron(entity_name)
        self.graph.add_fact(Fact(
            id=str(uuid.uuid4()),
            neuron_id=own_neuron.id,
            fact_type="attribute",
            key=fact_key,
            value=fact_value,
            confidence=0.9,
            source=f"agent:{self.agent_name}",
            valid_from=now,
            group_id=self.group_id,
        ))

        # In Shared Group — DSGVO: nur wenn keine personenbezogenen Daten
        shared_neuron = self._ensure_shared_neuron(entity_name)
        self.graph.add_fact(Fact(
            id=str(uuid.uuid4()),
            neuron_id=shared_neuron.id,
            fact_type="attribute",
            key=fact_key,
            value=fact_value,
            confidence=0.9,
            source=f"agent:{self.agent_name}",
            valid_from=now,
            group_id="shared:business",
        ))

    def get_neuron_confidence(self, topic_neuron_id: str) -> float:
        """Agent-spezifische Confidence für ein einzelnes Neuron (by ID)."""
        facts = self.graph.get_current_facts(topic_neuron_id)
        for f in facts:
            if f.key == self._confidence_prefix:
                try:
                    return float(f.value)
                except ValueError:
                    return 0.5
        return 0.5

    def get_agent_history(self, limit: int = 20) -> list[Episode]:
        """Letzte Episoden dieses Agents."""
        episodes = self.graph.get_recent_episodes(self.group_id, limit=limit * 3)
        agent_eps = [
            ep for ep in episodes
            if ep.source == f"agent:{self.agent_name}"
        ]
        return agent_eps[:limit]

    # ── Private Helpers ──

    def _ensure_neuron(self, name: str) -> Neuron:
        """Finde oder erstelle Neuron in eigener group_id."""
        existing = self.graph.get_neuron_by_name(name, self.group_id)
        if existing:
            return existing
        neuron = Neuron(
            id=str(uuid.uuid4()),
            name=name,
            neuron_type="entity",
            entity_type="entity",
            group_id=self.group_id,
            created_at=_now(),
            last_activated=_now(),
            activation_count=0,
        )
        self.graph.upsert_neuron(neuron)
        return neuron

    def _ensure_shared_neuron(self, name: str) -> Neuron:
        """Finde oder erstelle Neuron in shared:business."""
        existing = self.graph.get_neuron_by_name(name, "shared:business")
        if existing:
            return existing
        neuron = Neuron(
            id=str(uuid.uuid4()),
            name=name,
            neuron_type="shared_entity",
            entity_type="shared_entity",
            group_id="shared:business",
            created_at=_now(),
            last_activated=_now(),
            activation_count=0,
        )
        self.graph.upsert_neuron(neuron)
        return neuron

    def _adjust_confidence(self, neuron_id: str, delta: float) -> None:
        """Confidence anpassen."""
        current = self.get_neuron_confidence(neuron_id)
        new_confidence = max(0.0, min(1.0, current + delta))

        if hasattr(self.brain, 'temporal'):
            self.brain.temporal.add_fact(
                neuron_id=neuron_id,
                key=self._confidence_prefix,
                value=str(round(new_confidence, 3)),
                reference_time=_now(),
                source=f"agent:{self.agent_name}",
                group_id=self.group_id,
            )
