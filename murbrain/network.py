"""NeuralNetwork — Spreading Activation + Hebb'sches Lernen + Decay.

DAS HERZSTÜCK von MurBrain.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict, deque
from datetime import datetime, timezone

from .graph import BrainGraph, _now
from .models import Neuron, Synapse

# Deutsche Stoppwörter
_STOP_WORDS = frozenset(
    "der die das ein eine einer eines einem den dem und oder aber "
    "ist sind war waren hat hatte haben wird werden kann können "
    "ich du er sie es wir ihr was wer wie wo wann warum "
    "in auf an bei mit von zu für über unter nach vor "
    "nicht kein keine keiner keinem keinen auch nur noch "
    "sich als ob so da dann wenn schon sehr viel mehr "
    "mein dein sein unser euer ihr alle alles dieser diese "
    "jeder jede jedes welcher welche welches "
    "um aus durch gegen ohne bis seit während "
    "was weiß ich über zum zur".split()
)


class NeuralNetwork:
    """Spreading Activation + Hebb'sches Lernen + Decay."""

    DECAY_FACTOR: float = 0.85
    FIRING_THRESHOLD: float = 0.3
    MAX_HOPS: int = 4
    HEBBIAN_RATE: float = 0.05
    MAX_WEIGHT: float = 1.0

    def __init__(self, graph: BrainGraph, created_at: datetime | None = None):
        self.graph = graph
        self._created_at = created_at  # Brain creation time for plasticity scaling

    def activate(self, neuron_ids: list[str], initial_activation: float = 1.0) -> dict[str, float]:
        """Spreading Activation — BFS über Synapsen.

        Performance-optimiert: Batch-Read der Synapsen pro Hop.
        """
        activations: dict[str, float] = {}
        for nid in neuron_ids:
            activations[nid] = initial_activation

        queue = deque(neuron_ids)
        visited: set[str] = set()
        hop = 0

        while queue and hop < self.MAX_HOPS:
            hop += 1
            current_batch = set()
            while queue:
                current_batch.add(queue.popleft())

            # Batch-Load aller Synapsen für diesen Hop
            synapses = self.graph.get_connected_synapses_batch(current_batch)

            # Synapse-Lookup bauen
            outgoing: dict[str, list[Synapse]] = defaultdict(list)
            for syn in synapses:
                if syn.source_id in current_batch:
                    outgoing[syn.source_id].append(syn)
                if syn.bidirectional and syn.target_id in current_batch:
                    # Bidirektional: auch rückwärts
                    rev = Synapse(
                        id=syn.id, source_id=syn.target_id, target_id=syn.source_id,
                        weight=syn.weight, relation_type=syn.relation_type,
                        bidirectional=syn.bidirectional,
                    )
                    outgoing[syn.target_id].append(rev)

            next_queue: set[str] = set()
            for src_id in current_batch:
                src_act = activations.get(src_id, 0.0)
                if src_act < self.FIRING_THRESHOLD:
                    continue
                visited.add(src_id)
                for syn in outgoing.get(src_id, []):
                    target = syn.target_id
                    spread = src_act * syn.weight * self.DECAY_FACTOR
                    if spread < 0.01:
                        continue
                    new_act = activations.get(target, 0.0) + spread
                    activations[target] = min(new_act, 1.0)
                    if target not in visited:
                        next_queue.add(target)

            for nid in next_queue:
                queue.append(nid)

        # Update DB batch
        updates = [(nid, act) for nid, act in activations.items() if act > 0]
        if updates:
            self.graph.update_activations_batch(updates)
            # Increment activation counts
            for nid in neuron_ids:
                self.graph.increment_activation_count(nid)

        # Hebb'sches Lernen: Ko-aktivierte Start-Neuronen verstärken
        activated_ids = [nid for nid, act in activations.items() if act >= self.FIRING_THRESHOLD]
        if len(neuron_ids) > 1:
            for i, a in enumerate(neuron_ids):
                for b in neuron_ids[i + 1:]:
                    self.hebbian_strengthen(a, b)

        return dict(sorted(activations.items(), key=lambda x: x[1], reverse=True))

    def _create_temporal_neurons(self, group_id: str) -> dict[str, str]:
        """Create temporal neuron set for current time if they don't exist.

        Returns dict mapping temporal type -> neuron_id.

        Per D-05: Creates weekday, month, quarter, and optional boundary neurons.

        Args:
            group_id: Brain partition

        Returns:
            {'weekday': neuron_id, 'month': neuron_id, 'quarter': neuron_id, ...}
        """
        now = datetime.now(timezone.utc)
        temporal_map: dict[str, str] = {}

        # Weekday: montag-sonntag (German names, Monday=0 -> "montag")
        weekday_names = ["montag", "dienstag", "mittwoch", "donnerstag",
                         "freitag", "samstag", "sonntag"]
        weekday_name = weekday_names[now.weekday()]
        temporal_map["weekday"] = self.graph.get_or_create_neuron(
            weekday_name, neuron_type="temporal", group_id=group_id
        )

        # Month: januar-dezember
        month_names = ["januar", "februar", "märz", "april", "mai", "juni",
                       "juli", "august", "september", "oktober", "november", "dezember"]
        month_name = month_names[now.month - 1]
        temporal_map["month"] = self.graph.get_or_create_neuron(
            month_name, neuron_type="temporal", group_id=group_id
        )

        # Quarter: q1-q4
        quarter = (now.month - 1) // 3 + 1
        quarter_name = f"q{quarter}"
        temporal_map["quarter"] = self.graph.get_or_create_neuron(
            quarter_name, neuron_type="temporal", group_id=group_id
        )

        # Quarter boundary neurons (within 14 days of Q transition)
        quarter_starts = [
            datetime(now.year, 1, 1, tzinfo=timezone.utc),   # Q1 Jan 1
            datetime(now.year, 4, 1, tzinfo=timezone.utc),   # Q2 Apr 1
            datetime(now.year, 7, 1, tzinfo=timezone.utc),   # Q3 Jul 1
            datetime(now.year, 10, 1, tzinfo=timezone.utc),  # Q4 Oct 1
        ]
        quarter_starts.append(datetime(now.year + 1, 1, 1, tzinfo=timezone.utc))

        for q_start in quarter_starts:
            days_until = (q_start - now).days
            if -14 <= days_until <= 14:
                if days_until <= 0:
                    temporal_map["q_start"] = self.graph.get_or_create_neuron(
                        "quartal_start", neuron_type="temporal", group_id=group_id
                    )
                else:
                    temporal_map["q_end"] = self.graph.get_or_create_neuron(
                        "quartal_ende", neuron_type="temporal", group_id=group_id
                    )

        return temporal_map

    def _inject_deadline_neurons(self, group_id: str) -> list[str]:
        """Find and return neurons for known deadlines within 7 days.

        Per D-04: Query facts with key='deadline' or key='frist'.

        Args:
            group_id: Brain partition

        Returns:
            List of deadline neuron IDs to activate
        """
        now = datetime.now(timezone.utc)
        deadline_neurons: list[str] = []

        # Query deadline facts (key='deadline' or 'frist')
        deadline_facts = self.graph.get_facts_by_key(group_id, key="deadline")
        if not deadline_facts:
            deadline_facts = self.graph.get_facts_by_key(group_id, key="frist")

        for fact in deadline_facts:
            try:
                # fact.value should be a date/datetime string
                deadline_date = datetime.fromisoformat(fact.value)
                if deadline_date.tzinfo is None:
                    deadline_date = deadline_date.replace(tzinfo=timezone.utc)
                days_until = (deadline_date - now).days

                # Include if within 7 days (past or future)
                if -7 <= days_until <= 7:
                    # Create or get deadline neuron named after source neuron
                    source_neuron = self.graph.get_neuron(fact.neuron_id)
                    source_name = source_neuron.name if source_neuron else fact.neuron_id
                    deadline_name = f"deadline:{source_name}"
                    deadline_nid = self.graph.get_or_create_neuron(
                        deadline_name, neuron_type="temporal", group_id=group_id
                    )
                    deadline_neurons.append(deadline_nid)
            except (ValueError, AttributeError):
                # Invalid date format, skip
                pass

        return deadline_neurons

    def activate_with_temporal_seeds(
        self,
        query_seed: "str | list[str]",
        max_hops: "int | None" = None,
        group_id: str = "default",
    ) -> dict:
        """Activate query neurons plus temporal context neurons.

        Multi-seed spreading activation per D-06.

        Args:
            query_seed: Query neuron name or list of names
            max_hops: Max hops for spreading (None = default)
            group_id: Brain partition

        Returns:
            Activation result dict with combined pathways
        """
        # Ensure query_seed is a list
        if isinstance(query_seed, str):
            query_seeds_list = [query_seed]
        else:
            query_seeds_list = list(query_seed)

        # Resolve or create query neurons by name
        query_neuron_ids: list[str] = []
        for name in query_seeds_list:
            nid = self.graph.get_or_create_neuron(name, group_id=group_id)
            query_neuron_ids.append(nid)

        # Create and add temporal seeds
        temporal_map = self._create_temporal_neurons(group_id)
        deadline_neurons = self._inject_deadline_neurons(group_id)

        all_seed_ids = query_neuron_ids + list(temporal_map.values()) + deadline_neurons

        # Save and temporarily override MAX_HOPS if specified
        orig_max_hops = self.MAX_HOPS
        if max_hops is not None:
            self.MAX_HOPS = max_hops

        try:
            activations = self.activate(all_seed_ids)
        finally:
            self.MAX_HOPS = orig_max_hops

        # Include deadline neurons in temporal_map under indexed keys
        for i, dnid in enumerate(deadline_neurons):
            temporal_map[f"deadline_{i}"] = dnid

        return {
            "activations": activations,
            "query_neuron_ids": query_neuron_ids,
            "temporal_map": temporal_map,
            "neurons": list(activations.keys()),
            "activation": max(activations.values()) if activations else 0.0,
        }

    def query(self, text: str, group_id: str) -> dict:
        """Natürlichsprachliche Anfrage → Spreading Activation."""
        # 1. Keywords extrahieren
        keywords = self._extract_keywords(text)

        # 2+3. Neuronen finden (FTS + Name/Alias)
        query_neurons: list[str] = []
        seen: set[str] = set()

        for kw in keywords:
            # FTS
            for n in self.graph.search_neurons(kw, group_id, limit=3):
                if n.id not in seen:
                    query_neurons.append(n.id)
                    seen.add(n.id)
            # Name/Alias Match
            n = self.graph.find_neuron(kw, group_id)
            if n and n.id not in seen:
                query_neurons.append(n.id)
                seen.add(n.id)

        if not query_neurons:
            return {"activated": [], "query_neurons": [], "hops": 0}

        # 4. Spreading Activation
        activations = self.activate(query_neurons)

        # 5. Neuronen-Daten laden
        activated = []
        for nid, act_level in activations.items():
            neuron = self.graph.get_neuron(nid)
            if neuron and not neuron.sensitive:
                activated.append((neuron, act_level))

        return {
            "activated": activated,
            "query_neurons": query_neurons,
            "hops": min(self.MAX_HOPS, len(activations)),
        }

    def _get_brain_age_days(self) -> float:
        """Get brain age in days from creation timestamp or first neuron's created_at."""
        if self._created_at is not None:
            age = (datetime.now(timezone.utc) - self._created_at).total_seconds() / 86400.0
            return max(0.0, age)
        # Fallback: query DB for earliest neuron
        row = self.graph.conn.execute(
            "SELECT MIN(created_at) FROM neurons"
        ).fetchone()
        if row and row[0]:
            try:
                earliest = datetime.fromisoformat(row[0])
                if earliest.tzinfo is None:
                    earliest = earliest.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - earliest).total_seconds() / 86400.0
                return max(0.0, age)
            except (ValueError, TypeError):
                pass
        return 0.0  # Brand new brain — fast learning

    def _get_plasticity_rate(self, brain_age_days: float) -> float:
        """
        Plasticity window from spec: brain age determines learning speed.
        Young brains (0-7 days) learn fast, old brains (>1 year) stabilize.

        Args:
            brain_age_days: Brain age in days (float)

        Returns:
            Plasticity multiplier (0.03 to 0.15)
        """
        if brain_age_days < 7:
            return 0.15  # Fast learning phase
        elif brain_age_days < 30:
            return 0.12  # Intermediate learning
        elif brain_age_days < 90:
            return 0.08  # Consolidation phase
        elif brain_age_days < 365:
            return 0.05  # Stabilization phase
        else:
            return 0.03  # Mature brain, slow learning

    def hebbian_strengthen(self, neuron_a: str, neuron_b: str, amount: float | None = None) -> None:
        """Hebb's Rule: Neurons that fire together, wire together."""
        if amount is None:
            brain_age_days = self._get_brain_age_days()
            amount = self.HEBBIAN_RATE * self._get_plasticity_rate(brain_age_days)

        # Suche existierende Synapse (a→b oder b→a)
        syn = self._find_synapse_pair(neuron_a, neuron_b)
        if syn:
            new_weight = min(syn.weight + amount, self.MAX_WEIGHT)
            self.graph.conn.execute(
                "UPDATE synapses SET weight=?, formation_count=formation_count+1, last_strengthened=? WHERE id=?",
                (new_weight, _now(), syn.id),
            )
            self.graph.conn.commit()
        else:
            # Neue bidirektionale Synapse
            import uuid
            new_syn = Synapse(
                id=str(uuid.uuid4()),
                source_id=neuron_a,
                target_id=neuron_b,
                weight=amount,
                relation_type="associated",
                bidirectional=True,
                group_id=self.graph.get_neuron(neuron_a).group_id if self.graph.get_neuron(neuron_a) else "default",
            )
            self.graph.add_synapse(new_syn)

    def hebbian_weaken(self, neuron_a: str, neuron_b: str, amount: float | None = None) -> None:
        """Anti-Hebb: Synapse abschwächen."""
        if amount is None:
            brain_age_days = self._get_brain_age_days()
            amount = self.HEBBIAN_RATE * self._get_plasticity_rate(brain_age_days)
        syn = self._find_synapse_pair(neuron_a, neuron_b)
        if syn:
            new_weight = max(syn.weight - amount, 0.0)
            if new_weight < 0.01:
                self.graph.set_dormant(syn.id, True)
            else:
                self.graph.update_synapse_weight(syn.id, new_weight)

    def decay(self, hours_elapsed: float = 24.0, group_id: str | None = None) -> int:
        """Zeitlicher Verfall aller Aktivierungen und Synapsen."""
        dormant_count = 0
        time_factor = hours_elapsed / 24.0

        # Synapsen-Decay
        synapses = self.graph.get_all_active_synapses()
        syn_updates: list[tuple[float, bool, str]] = []
        for syn in synapses:
            if group_id and syn.group_id != group_id:
                continue
            effective_decay = syn.decay_rate
            new_weight = syn.weight * (1.0 - effective_decay * time_factor)
            is_dormant = new_weight < 0.01
            if is_dormant:
                dormant_count += 1
                new_weight = 0.0
            syn_updates.append((new_weight, is_dormant, syn.id))

        if syn_updates:
            self.graph.update_synapses_batch(syn_updates)

        # Neuron Activation Decay
        decay_power = self.DECAY_FACTOR ** time_factor
        if group_id:
            neurons = self.graph.get_all_neurons(group_id)
        else:
            neurons = self.graph.get_all_neurons("default")
        neuron_updates: list[tuple[str, float]] = []
        for n in neurons:
            if n.activation > 0:
                new_act = max(n.activation * decay_power, n.resting_potential)
                neuron_updates.append((n.id, new_act))
        if neuron_updates:
            self.graph.update_activations_batch(neuron_updates)

        return dormant_count

    def get_activation_map(self, group_id: str) -> dict[str, float]:
        """Alle Neuronen mit activation > 0."""
        neurons = self.graph.get_all_neurons(group_id)
        return {n.id: n.activation for n in neurons if n.activation > 0}

    def find_associations(self, neuron_id: str, min_weight: float = 0.1) -> list[tuple]:
        """Alle assoziierten Neuronen nach Synapsenstärke sortiert."""
        result: list[tuple] = []
        for syn in self.graph.get_synapses_from(neuron_id):
            if syn.weight >= min_weight:
                target = self.graph.get_neuron(syn.target_id)
                if target:
                    result.append((target, syn.weight, syn.relation_type))
        for syn in self.graph.get_synapses_to(neuron_id):
            if syn.weight >= min_weight and (syn.bidirectional or True):
                source = self.graph.get_neuron(syn.source_id)
                if source:
                    result.append((source, syn.weight, syn.relation_type))
        # Deduplizieren
        seen: set[str] = set()
        unique: list[tuple] = []
        for item in sorted(result, key=lambda x: x[1], reverse=True):
            if item[0].id not in seen:
                seen.add(item[0].id)
                unique.append(item)
        return unique

    def find_path(self, from_id: str, to_id: str) -> list[str] | None:
        """Kürzester Pfad (BFS über Synapsen)."""
        if from_id == to_id:
            return [from_id]
        queue = deque([(from_id, [from_id])])
        visited: set[str] = {from_id}
        while queue:
            current, path = queue.popleft()
            if len(path) > self.MAX_HOPS + 1:
                break
            for syn in self.graph.get_synapses_from(current):
                if syn.target_id == to_id:
                    return path + [to_id]
                if syn.target_id not in visited:
                    visited.add(syn.target_id)
                    queue.append((syn.target_id, path + [syn.target_id]))
            # Bidirektionale
            for syn in self.graph.get_synapses_to(current):
                if syn.bidirectional:
                    if syn.source_id == to_id:
                        return path + [to_id]
                    if syn.source_id not in visited:
                        visited.add(syn.source_id)
                        queue.append((syn.source_id, path + [syn.source_id]))
        return None

    def _find_synapse_pair(self, a: str, b: str) -> Synapse | None:
        """Finde Synapse zwischen a und b (beide Richtungen)."""
        for rel in ("associated", "nutzt", "teil_von", "konkurriert_mit", "verursacht", "fuehrt_zu"):
            syn = self.graph.get_synapse(a, b, rel)
            if syn:
                return syn
            syn = self.graph.get_synapse(b, a, rel)
            if syn:
                return syn
        # Fallback: jede Synapse
        syns = self.graph.get_synapses_from(a)
        for s in syns:
            if s.target_id == b:
                return s
        syns = self.graph.get_synapses_to(a)
        for s in syns:
            if s.source_id == b:
                return s
        return None

    def _extract_keywords(self, text: str) -> list[str]:
        """Einfaches Tokenizing + Stoppwort-Filter."""
        tokens = re.findall(r"[a-zA-ZäöüÄÖÜß][a-zA-ZäöüÄÖÜß0-9_-]*", text)
        keywords = []
        for t in tokens:
            if t.lower() not in _STOP_WORDS and len(t) > 1:
                keywords.append(t)
        return keywords
