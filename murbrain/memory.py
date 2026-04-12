"""MurBrain — Das Hauptinterface.

from murbrain import MurBrain
brain = MurBrain("./brain.db")
brain.observe({"type": "invoice", "amount": 450, "customer": "Müller"})
insight = brain.think("Was steht an?")
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from .brain_sync import BrainSync
from .compression import Compression
from .context import ContextAssembler
from .dna.loader import DNALoader
from .explainability import BrainExplainer
from .extractor import EntityExtractor
from .graph import BrainGraph, _now
from .health import BusinessHealthMonitor
from .intensity import IntensityScorer
from .models import Episode, EpisodicEdge, Neuron
from .natural_booking import NaturalBookingEngine
from .network import NeuralNetwork
from .pattern import PatternDetector, SequencePattern
from .proactive import ProactiveEngine
from .receipt import ReceiptProcessor
from .search import BrainSearch
from .swarm_benchmarks import SwarmIntelligence
from .temporal import TemporalManager


class FederationAPI:
    """Wrapper around SwarmIntelligence for opt-in/opt-out and benchmark sharing.

    Per SDK-07: Multi-brain federation with k-anonymity guarantees.
    Per D-21-23: Federation API structure and anonymization.
    """

    def __init__(self, swarm: SwarmIntelligence):
        """
        Args:
            swarm: SwarmIntelligence instance (owns opt-in state)
        """
        self.swarm = swarm

    def opt_in(self) -> None:
        """Opt into anonymous federation (enables pattern sharing)."""
        self.swarm.opt_in()

    def opt_out(self) -> None:
        """Opt out of federation (stops pattern sharing, keeps local state)."""
        self.swarm.opt_out()

    @property
    def is_opted_in(self) -> bool:
        """True if currently opted in to federation."""
        return self.swarm.is_opted_in

    def get_benchmark(self, branche: str, region: str = None) -> dict | None:
        """
        Get anonymous benchmark for branche (min 20 brains with k-anonymity).

        Per D-22: Current bracket system provides k-anonymity guarantee.

        Args:
            branche: Industry/sector (e.g., 'handwerk', 'gastro', 'it_consulting')
            region: Geographic region (optional, defaults to empty string)

        Returns:
            Benchmark dict with stats or None if <20 brains or not opted in
        """
        if not self.swarm.is_opted_in:
            return None

        return self.swarm.get_benchmark(branche=branche, region=region or "")

    def submit(self, pattern: SequencePattern) -> bool:
        """
        Submit pattern to federation if opted in.

        Per D-22: Bracket anonymization prevents de-anonymization.

        Args:
            pattern: SequencePattern to share

        Returns:
            True if submitted, False if not opted in
        """
        if not self.swarm.is_opted_in:
            return False

        # Convert pattern to anonymized dict for submission
        pattern_dict = {
            'nodes_count': len(pattern.nodes),
            'avg_intervals': pattern.avg_intervals,
            'confidence': round(pattern.confidence, 2),
            'occurrence_count': pattern.occurrence_count,
            'anomaly_threshold': pattern.anomaly_threshold,
        }

        return self.swarm.submit_pattern(pattern_dict)


class MurBrain:
    """Das Hauptinterface für MurBrain."""

    def __init__(self, db_path: str, groq_api_key: str | None = None, group_id: str = "default"):
        self.db_path = db_path
        self.group_id = group_id

        # Module initialisieren
        self.graph = BrainGraph(db_path)
        self.compression = Compression(self.graph)
        self.sync = BrainSync(self.graph)
        self.temporal = TemporalManager(self.graph)
        self.network = NeuralNetwork(self.graph)
        self.extractor = EntityExtractor(groq_api_key)
        self.search = BrainSearch(self.graph)
        self.context = ContextAssembler(self.graph, self.network)
        self.dna_loader = DNALoader(self.graph, self.temporal, group_id)
        self.intensity = IntensityScorer()
        self.pattern = PatternDetector(self.graph)
        self.explainability = BrainExplainer(self.graph, self.network)

        # Federation (opt-in, wraps SwarmIntelligence with k-anonymity)
        self._swarm = SwarmIntelligence(self)
        self.federation = FederationAPI(self._swarm)

        # Lazy-init Module (brauchen pattern/network)
        self._proactive: ProactiveEngine | None = None
        self._health: BusinessHealthMonitor | None = None
        self._receipt: ReceiptProcessor | None = None
        self._natural_booking: NaturalBookingEngine | None = None

        # Core DNA laden falls neue DB
        if self.graph.stats(group_id)["neurons"] == 0:
            self.dna_loader.load_core()

    # ── Properties für Intelligence/Product Module ──

    @property
    def proactive(self) -> ProactiveEngine:
        if self._proactive is None:
            self._proactive = ProactiveEngine(self.graph, self.network, self.pattern)
        return self._proactive

    @property
    def health(self) -> BusinessHealthMonitor:
        if self._health is None:
            self._health = BusinessHealthMonitor(self.graph)
        return self._health

    @property
    def receipt(self) -> ReceiptProcessor:
        if self._receipt is None:
            self._receipt = ReceiptProcessor(self)
        return self._receipt

    @property
    def natural_booking(self) -> NaturalBookingEngine:
        if self._natural_booking is None:
            self._natural_booking = NaturalBookingEngine(self)
        return self._natural_booking

    # ── Beobachten ──

    async def observe(self, event: dict) -> Episode:
        """Event beobachten. Brain lernt daraus."""
        now = _now()
        content = event.get("content") or event.get("text") or json.dumps(event, ensure_ascii=False)
        ep_type = event.get("type", "message")
        source = event.get("source", "manual")
        intensity = event.get("intensity", 0.5)

        # 1. Episode erstellen
        episode = Episode(
            id=str(uuid.uuid4()),
            content=content,
            episode_type=ep_type,
            source=source,
            source_description=event.get("description", ""),
            reference_time=event.get("time", now),
            group_id=self.group_id,
            metadata_json=json.dumps({k: v for k, v in event.items()
                                       if k not in ("content", "text", "type", "source", "time", "description", "intensity")},
                                      ensure_ascii=False),
            intensity=intensity,
            created_at=now,
        )

        # 1b. IntensityScorer — emotionales Gewicht berechnen
        scored_intensity = self.intensity.score(episode)
        episode.intensity = scored_intensity

        self.graph.add_episode(episode)

        # 2. Entity-Extraction
        existing = self.graph.get_all_neurons(self.group_id)
        extraction = self.extractor.extract(content, existing)

        # 3. Neuronen finden/erstellen
        neuron_ids: list[str] = []
        name_to_id: dict[str, str] = {}

        for ent in extraction.entities:
            if "resolved_id" in ent:
                nid = ent["resolved_id"]
            else:
                # Neuen Neuron erstellen
                nid = str(uuid.uuid4())
                neuron = Neuron(
                    id=nid,
                    name=ent["name"],
                    neuron_type=ent.get("type", "entity"),
                    entity_type=ent.get("entity_type", "concept"),
                    aliases_json=json.dumps(ent.get("aliases", [])),
                    group_id=self.group_id,
                    created_at=now,
                    updated_at=now,
                )
                self.graph.upsert_neuron(neuron)
            neuron_ids.append(nid)
            name_to_id[ent["name"]] = nid

        # 4. Hebb'sches Lernen (Ko-Aktivierung)
        if neuron_ids:
            self.network.activate(neuron_ids, initial_activation=0.8)

        # 5. Fakten aktualisieren
        for fact in extraction.facts:
            entity_name = fact.get("entity")
            nid = name_to_id.get(entity_name) if entity_name else None
            if nid:
                self.temporal.add_fact(
                    neuron_id=nid,
                    key=fact["key"],
                    value=fact["value"],
                    reference_time=episode.reference_time,
                    episode_id=episode.id,
                    group_id=self.group_id,
                )

        # 6. Episodische Kanten
        for nid in neuron_ids:
            self.graph.add_episodic_edge(EpisodicEdge(
                episode_id=episode.id,
                neuron_id=nid,
                role="mentioned",
            ))

        self.graph.mark_processed(episode.id)
        return episode

    def observe_sync(self, event: dict) -> Episode:
        """Synchrone Version von observe()."""
        return asyncio.get_event_loop().run_until_complete(self.observe(event))

    # ── Denken ──

    # Generische Queries die ein Briefing auslösen
    _BRIEFING_TRIGGERS = [
        "was steht an", "was gibt es neues", "überblick", "briefing",
        "was muss ich tun", "was ist los", "status", "zusammenfassung",
        "was habe ich verpasst", "update", "was läuft",
    ]

    def think(self, query: str) -> dict:
        """Spreading Activation + Kontext-Assembly. Erkennt Briefing-Queries."""
        query_lower = query.lower().strip().rstrip("?!")

        # Briefing-Trigger erkennen
        if any(trigger in query_lower for trigger in self._BRIEFING_TRIGGERS):
            return self.briefing()

        result = self.network.query(query, self.group_id)
        context_text = self.context.for_query(query, self.group_id)

        # Insights extrahieren
        insights: list[str] = []
        for neuron, activation in result.get("activated", [])[:5]:
            facts = self.graph.get_current_facts(neuron.id)
            if facts:
                for f in facts[:2]:
                    insights.append(f"{neuron.name}: {f.key} = {f.value}")

        # Add confidence verdict for top activated neuron (per D-08)
        verdict = 'unsicher'
        confidence_score = 0.0
        activated_list = result.get("activated", [])
        if activated_list:
            top_item = activated_list[0]
            if isinstance(top_item, tuple) and len(top_item) == 2:
                top_neuron, _ = top_item
                confidence_data = self.explainability.get_confidence_breakdown(
                    top_neuron.id, self.group_id
                )
                verdict = confidence_data.get('verdict', 'unsicher')
                confidence_score = confidence_data.get('total_score', 0.0)

        return {
            "activated": result.get("activated", []),
            "query_neurons": result.get("query_neurons", []),
            "hops": result.get("hops", 0),
            "insights": insights,
            "context": context_text,
            "verdict": verdict,
            "confidence_score": confidence_score,
        }

    def think_now(self, query: str, max_hops: int | None = None, group_id: str | None = None) -> dict:
        """Time-aware thinking: activate query neurons + temporal context neurons.

        Automatically injects temporal seeds (current weekday, month, quarter, deadlines)
        to enable temporal reasoning. Per D-04, this makes the brain "know what day it is"
        and retrieve memories with temporal context.

        Args:
            query: Query string (e.g., "Müller" or "Bestellung")
            max_hops: Max spreading activation hops (None = default)
            group_id: Brain partition (defaults to self.group_id)

        Returns:
            dict with keys:
            - 'activation': Activation strength of best result
            - 'neurons': List of activated neuron IDs (sorted by activation)
            - 'temporal_context': dict of activated temporal neurons (type -> neuron_id)
            - 'query_neuron_ids': List of query neuron IDs
            - 'verdict': Confidence verdict for top neuron (or 'unknown')
            - 'confidence_score': Numeric confidence 0.0-1.0 (or 0.0)
        """
        if group_id is None:
            group_id = self.group_id

        # Multi-seed spreading activation: query neurons + temporal context
        result = self.network.activate_with_temporal_seeds(
            query_seed=query,
            max_hops=max_hops,
            group_id=group_id,
        )

        # Add temporal context to result
        result["temporal_context"] = result.pop("temporal_map", {})

        # Add confidence verdict for the top activated non-temporal neuron
        verdict = "unknown"
        confidence_score = 0.0
        query_neuron_ids = result.get("query_neuron_ids", [])
        if query_neuron_ids:
            top_nid = query_neuron_ids[0]
            confidence_data = self.explainability.get_confidence_breakdown(top_nid)
            verdict = "high" if confidence_data.get("overall_confidence", 0.0) >= 0.7 else (
                "medium" if confidence_data.get("overall_confidence", 0.0) >= 0.4 else "low"
            )
            confidence_score = confidence_data.get("overall_confidence", 0.0)

        result["verdict"] = verdict
        result["confidence_score"] = confidence_score

        return result

    def briefing(self) -> dict:
        """Morgen-Briefing: Health + proaktive Vorschläge + offene Loops."""
        health_score = self.health.get_health_score(self.group_id)
        suggestions = self.proactive.generate_action_suggestions(self.group_id)
        open_loops = self.pattern.find_open_loops(self.group_id)
        predictions = self.pattern.predict_next(self.group_id)

        # Top-Insights zusammenbauen
        insights: list[str] = []
        insights.append(f"Gesundheit: {health_score['overall'].upper()} — {health_score['one_liner']}")

        if health_score.get("top_action") and not health_score["top_action"].startswith("Alles"):
            insights.append(f"Dringend: {health_score['top_action']}")

        for s in suggestions[:3]:
            insights.append(f"[{s['priority'].upper()}] {s['title']}")

        for ol in open_loops[:2]:
            insights.append(f"Offen seit {ol['staleness_days']}d: {ol['neuron_name']}")

        for p in predictions[:2]:
            if p["days_until"] <= 7:
                insights.append(f"Bald fällig ({p['days_until']}d): {p['description'][:60]}")

        return {
            "type": "briefing",
            "health": health_score,
            "suggestions": suggestions,
            "open_loops": open_loops,
            "predictions": [p for p in predictions if p["days_until"] <= 14],
            "insights": insights,
            "activated": [],
            "query_neurons": [],
            "hops": 0,
            "context": "",
        }

    def what_if(self, scenario: str) -> dict:
        """Was-wäre-wenn Simulation: Szenario durch das Netz jagen."""
        # Szenario als temporäres Event durch Spreading Activation
        result = self.network.query(scenario, self.group_id)
        activated = result.get("activated", [])

        # Auswirkungen analysieren
        effects: list[str] = []
        affected_dimensions: list[str] = []

        for neuron, activation in activated[:10]:
            facts = self.graph.get_current_facts(neuron.id)
            for f in facts:
                if f.key in ("ku_grenze_percent", "amount", "payment_overdue_days"):
                    effects.append(f"{neuron.name}: {f.key}={f.value} könnte betroffen sein")
            if neuron.entity_type == "regulatory":
                affected_dimensions.append("compliance")
            elif neuron.entity_type in ("person", "organization"):
                affected_dimensions.append("kunden")

        # Health-Prognose
        current_health = self.health.get_health_score(self.group_id)

        return {
            "type": "what_if",
            "scenario": scenario,
            "activated": activated,
            "effects": effects,
            "affected_dimensions": list(set(affected_dimensions)),
            "current_health": current_health["overall"],
            "insights": effects[:5] if effects else ["Keine direkten Auswirkungen erkannt."],
        }

    def recall(self, query: str, max_results: int = 10) -> list[Neuron]:
        """Einfache Suche nach Neuronen."""
        results = self.search.search_neurons(query, self.group_id, max_results)
        return [n for n, _ in results]

    # ── Wissen abrufen ──

    def get_entity(self, name: str) -> Neuron | None:
        return self.graph.find_neuron(name, self.group_id)

    def get_facts(self, neuron_id: str, current_only: bool = True) -> list:
        if current_only:
            return self.temporal.get_current_facts(neuron_id)
        return self.graph.get_fact_history(neuron_id, "")

    def get_associations(self, neuron_id: str) -> list[tuple]:
        return self.network.find_associations(neuron_id)

    # ── DNA ──

    def load_dna(self, pack_name: str) -> int:
        return self.dna_loader.load_pack(pack_name)

    def update_dna(self, pack_name: str) -> int:
        return self.dna_loader.update_dna(pack_name)

    # ── Korrigieren ──

    def correct(self, neuron_id: str, key: str, new_value: str) -> object:
        """Fakt korrigieren."""
        return self.temporal.add_fact(
            neuron_id=neuron_id,
            key=key,
            value=new_value,
            reference_time=_now(),
            source="correction",
            group_id=self.group_id,
        )

    def feedback(self, insight_id: str, feedback_type: str, group_id: str | None = None) -> None:
        """Provide user feedback on an insight to strengthen/weaken associations.

        Args:
            insight_id: ID of insight/neuron to provide feedback on
            feedback_type: 'wrong' (weaken + increment correction_count),
                           'correct' (strengthen), or 'irrelevant' (raise threshold)
            group_id: Brain partition (defaults to brain's default group_id)

        Returns: None

        Per D-02: Expose learn_from_feedback as first-class API.
        """
        if feedback_type not in ('wrong', 'correct', 'irrelevant'):
            raise ValueError(
                f"feedback_type must be 'wrong', 'correct', or 'irrelevant', got {feedback_type!r}"
            )
        self.explainability.learn_from_feedback(
            insight_id=insight_id,
            feedback=feedback_type,
            group_id=group_id or self.group_id,
        )

    def forget(self, neuron_id: str) -> None:
        """Neuron-Aktivierung auf 0 setzen, Synapsen dormant."""
        self.graph.update_activation(neuron_id, 0.0)
        self.graph.conn.commit()
        for syn in self.graph.get_synapses_from(neuron_id, include_dormant=True):
            self.graph.set_dormant(syn.id, True)
        for syn in self.graph.get_synapses_to(neuron_id, include_dormant=True):
            self.graph.set_dormant(syn.id, True)

    # ── Kontext für Agenten ──

    def assemble_context(self, query: str, max_tokens: int = 2000) -> str:
        return self.context.for_query(query, self.group_id, max_tokens)

    # ── Stats ──

    def stats(self) -> dict:
        return self.graph.stats(self.group_id)

    def export(self, format: str = "json") -> str | dict:
        """Brain exportieren."""
        neurons = self.graph.get_all_neurons(self.group_id)
        data = {
            "stats": self.stats(),
            "neurons": [],
        }
        for n in neurons:
            facts = self.graph.get_current_facts(n.id)
            data["neurons"].append({
                "id": n.id,
                "name": n.name,
                "type": n.entity_type,
                "activation": n.activation,
                "summary": n.summary,
                "facts": {f.key: f.value for f in facts},
            })
        if format == "json":
            return data
        # Markdown
        lines = ["# MurBrain Export\n"]
        s = data["stats"]
        lines.append(f"Neuronen: {s['neurons']} | Synapsen: {s['synapses']} | Episoden: {s['episodes']}\n")
        for nd in data["neurons"]:
            lines.append(f"\n## {nd['name']} ({nd['type']})")
            lines.append(f"Activation: {nd['activation']:.2f}")
            if nd["summary"]:
                lines.append(nd["summary"])
            if nd["facts"]:
                for k, v in nd["facts"].items():
                    lines.append(f"- {k}: {v}")
        return "\n".join(lines)

    def export_diff(self, since_timestamp: str | None = None, group_id: str | None = None) -> str:
        """
        Export brain diff as JSON for offline transfer to another brain.

        Per D-13: Returns JSON bundle of neurons, synapses, episodes, facts modified since timestamp.
        Suitable for saving to file and transferring via email, USB, etc.

        Args:
            since_timestamp: ISO datetime string (e.g., "2026-04-01T00:00:00")
                            If None, exports entire brain
            group_id: Brain partition to export (defaults to self.group_id)

        Returns:
            JSON string with diff bundle
        """
        if group_id is None:
            group_id = self.group_id

        return self.sync.export_diff(since_timestamp=since_timestamp, group_id=group_id)

    def import_diff(self, json_bundle: str, group_id: str | None = None) -> dict:
        """
        Import brain diff from another brain, merging with local state.

        Per D-14: Uses 'newest-wins' conflict resolution based on updated_at timestamp.
        No interactive UI — fully automatic merge.

        Args:
            json_bundle: JSON string from export_diff (another brain)
            group_id: Brain partition to import into (defaults to self.group_id)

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
        if group_id is None:
            group_id = self.group_id

        return self.sync.import_diff(json_bundle, group_id=group_id)

    # ── Graph Compression ──

    def compress(self, group_id: str | None = None) -> dict:
        """
        Compress brain graph: cluster-merge, dead-prune, synapse-thin, VACUUM.

        Reduces brain size by 30-50% without losing recall accuracy.

        Args:
            group_id: Brain partition to compress (defaults to self.group_id)

        Returns:
            {
                'neurons_merged': int,
                'neurons_archived': int,
                'synapses_thinned': int,
                'size_before': int (bytes),
                'size_after': int (bytes),
                'size_reduction_pct': float
            }

        Per D-12: Returns stats dict with before/after sizes and operation counts.
        """
        if group_id is None:
            group_id = self.group_id

        return self.compression.compress(group_id)

    # ── Benchmarks (SDK-08) ──

    def run_benchmarks(self, num_neurons: int = 10000) -> dict:
        """
        Run benchmark suite: latency, memory, cold-start, accuracy.

        Per SDK-08: Provable benchmarks proving <1ms activation, <30MB after 5 years, zero LLM required.

        Args:
            num_neurons: Benchmark scale reference for DB size target (default 10000)

        Returns:
            {
                'timestamp': ISO datetime,
                'neuron_count': int,
                'benchmark_results': {
                    'activation_latency_ms': float,
                    'cold_start_ms': float,
                    'db_size_mb': float,
                    'accuracy_recall_pct': float,
                    'activation_throughput': int
                },
                'passed': bool,
                'summary': str
            }
        """
        from .benchmarks import run_benchmarks as _run_benchmarks
        return _run_benchmarks(self, num_neurons=num_neurons)

    # ── Pattern Language (SDK-06) ──

    def detect_sequences(self, group_id: str | None = None) -> list[SequencePattern]:
        """
        Detect business sequences (Order→Material→Invoice→Payment).

        Per SDK-06: Detect business patterns with confidence and anomaly alerts.
        Per D-17: Returns ordered SequencePattern list with violations pre-populated.

        Args:
            group_id: Brain partition (defaults to self.group_id)

        Returns:
            List of SequencePattern objects, each with violations populated
        """
        if group_id is None:
            group_id = self.group_id

        patterns = self.pattern.detect_business_sequences(group_id)

        # Enrich with anomalies
        for pattern in patterns:
            pattern.violations = self.pattern.get_sequence_anomalies(pattern, group_id)

        return patterns

    def close(self) -> None:
        self.graph.close()
