"""CausalEngine — Kausales Gedächtnis + What-If Simulation.

Traversiert kausale Kanten, lernt Kausalzusammenhänge,
und simuliert What-If-Szenarien im Arbeitsspeicher.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .graph import BrainGraph
    from .network import NeuralNetwork

from .models import Synapse

CAUSAL_RELATION_TYPES = [
    "verursacht", "fuehrt_zu", "verhindert", "beeinflusst", "korreliert_mit",
]


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CausalEngine:
    def __init__(self, graph: "BrainGraph", network: "NeuralNetwork"):
        self.graph = graph
        self.network = network

    def trace_cause(self, effect_neuron_id: str, group_id: str) -> list[dict]:
        """
        Traversiert kausale Kanten RÜCKWÄRTS.
        "Warum ist Gewinn gesunken?" → Kausale Ketten.
        """
        chains = []
        visited: set[str] = set()

        def _trace(nid: str, chain: list[str], depth: int) -> None:
            if depth > 5 or nid in visited:
                return
            visited.add(nid)
            chain = chain + [nid]

            # Eingehende kausale Synapsen
            synapses = self.graph.get_synapses_to(nid)
            causal_syns = [s for s in synapses if s.relation_type in CAUSAL_RELATION_TYPES]

            if not causal_syns and len(chain) > 1:
                # Ende der Kette — Ursache gefunden
                confidence = 1.0
                for i in range(len(chain) - 1):
                    s = self.graph.get_synapse(chain[i + 1], chain[i], "verursacht")
                    if not s:
                        s = self.graph.get_synapse(chain[i + 1], chain[i], "fuehrt_zu")
                    if s:
                        confidence *= s.weight

                names = []
                for cid in chain:
                    n = self.graph.get_neuron(cid)
                    names.append(n.name if n else cid)

                chains.append({
                    "chain": chain,
                    "chain_names": names,
                    "confidence": round(confidence, 3),
                    "explanation": " → ".join(reversed(names)),
                })
                return

            for syn in causal_syns:
                _trace(syn.source_id, chain, depth + 1)

        _trace(effect_neuron_id, [], 0)
        chains.sort(key=lambda c: c["confidence"], reverse=True)
        return chains

    def predict_effect(self, cause_neuron_id: str, change: str, group_id: str) -> list[dict]:
        """
        Traversiert kausale Ketten VORWÄRTS.
        "Was wenn Preise +10%?" → Erwartete Effekte.
        """
        effects = []
        visited: set[str] = set()

        def _predict(nid: str, accumulated_weight: float, depth: int) -> None:
            if depth > 5 or nid in visited:
                return
            visited.add(nid)

            synapses = self.graph.get_synapses_from(nid)
            causal_syns = [s for s in synapses if s.relation_type in CAUSAL_RELATION_TYPES]

            for syn in causal_syns:
                effect_weight = accumulated_weight * syn.weight
                if effect_weight < 0.05:
                    continue

                target = self.graph.get_neuron(syn.target_id)
                target_name = target.name if target else syn.target_id

                direction = "positiv" if syn.relation_type in ("fuehrt_zu", "verursacht") else "negativ"
                if syn.relation_type == "verhindert":
                    direction = "negativ"

                effects.append({
                    "neuron_id": syn.target_id,
                    "neuron_name": target_name,
                    "relation": syn.relation_type,
                    "impact_weight": round(effect_weight, 3),
                    "direction": direction,
                    "depth": depth + 1,
                    "description": f"{change} → {syn.relation_type} → {target_name} (Stärke: {effect_weight:.0%})",
                })
                _predict(syn.target_id, effect_weight, depth + 1)

        _predict(cause_neuron_id, 1.0, 0)
        effects.sort(key=lambda e: e["impact_weight"], reverse=True)
        return effects

    def what_if(self, scenario: dict, group_id: str) -> dict:
        """
        Mini-Simulation im Brain.

        scenario: {"deactivate": ["Müller"], "modify": {"Preise": "+10%"}}

        1. Relevanten Subgraph in Memory kopieren (nicht DB ändern!)
        2. Änderungen anwenden
        3. Spreading Activation auf modifiziertem Graph
        4. Vergleich Original vs. Modifiziert
        5. Differenz = Impact
        """
        # 1. Original-Aktivierungen erfassen
        all_neurons = self.graph.get_all_neurons(group_id)
        original_state: dict[str, float] = {n.id: n.activation for n in all_neurons}
        neuron_names: dict[str, str] = {n.id: n.name for n in all_neurons}
        name_to_id: dict[str, str] = {n.name.lower(): n.id for n in all_neurons}

        # 2. Simulierter State (Kopie)
        sim_state = dict(original_state)

        # Deactivate
        deactivated_ids = []
        for name in scenario.get("deactivate", []):
            nid = name_to_id.get(name.lower())
            if nid:
                sim_state[nid] = 0.0
                deactivated_ids.append(nid)

        # Modify — suche betroffene Neuronen per Name
        modifications = scenario.get("modify", {})
        modified_ids = []
        for name, change_str in modifications.items():
            nid = name_to_id.get(name.lower())
            if nid:
                modified_ids.append(nid)

        # 3. Simulated Spreading Activation
        # Starte von den nicht-deaktivierten Neuronen die aktiv sind
        seed_neurons = [nid for nid, act in sim_state.items()
                        if act > 0.3 and nid not in deactivated_ids]

        if not seed_neurons:
            seed_neurons = [nid for nid, act in sim_state.items() if act > 0]

        # Manuelle Spreading ohne DB-Writes
        sim_activations = dict(sim_state)
        synapses = self.graph.get_all_active_synapses()

        for _ in range(3):  # 3 Hops
            new_acts: dict[str, float] = {}
            for syn in synapses:
                if syn.source_id in deactivated_ids:
                    continue
                src_act = sim_activations.get(syn.source_id, 0.0)
                if src_act < 0.3:
                    continue
                spread = src_act * syn.weight * self.network.DECAY_FACTOR
                if spread > 0.01:
                    old = new_acts.get(syn.target_id, sim_activations.get(syn.target_id, 0.0))
                    new_acts[syn.target_id] = min(1.0, old + spread)
            sim_activations.update(new_acts)

        # Zero out deactivated
        for nid in deactivated_ids:
            sim_activations[nid] = 0.0

        # 4+5. Differenz berechnen
        impacts = []
        for nid in sim_activations:
            orig = original_state.get(nid, 0.0)
            sim = sim_activations.get(nid, 0.0)
            diff = sim - orig
            if abs(diff) > 0.01:
                name = neuron_names.get(nid, nid)
                impacts.append({
                    "neuron_id": nid,
                    "neuron_name": name,
                    "original": round(orig, 3),
                    "simulated": round(sim, 3),
                    "change": round(diff, 3),
                    "direction": "gestiegen" if diff > 0 else "gesunken",
                })

        impacts.sort(key=lambda i: abs(i["change"]), reverse=True)

        # Netto-Effekt
        total_orig = sum(original_state.get(nid, 0.0) for nid in sim_activations)
        total_sim = sum(sim_activations.values())
        net = total_sim - total_orig

        # Betroffene Episoden für Kontext
        affected_amounts = []
        for nid in deactivated_ids:
            episodes = self.graph.get_episodes_for_neuron(nid, limit=50)
            for ep in episodes:
                meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
                amt = meta.get("amount")
                if amt is not None:
                    affected_amounts.append(float(amt))

        recommendation = "Keine signifikanten Auswirkungen."
        if impacts:
            top = impacts[0]
            if top["change"] < -0.1:
                recommendation = f"Achtung: {top['neuron_name']} stark betroffen (Aktivierung {top['change']:+.0%})"
            elif top["change"] > 0.1:
                recommendation = f"Positiver Effekt auf {top['neuron_name']} ({top['change']:+.0%})"

        if affected_amounts:
            total_loss = sum(a for a in affected_amounts if a > 0)
            if total_loss > 0:
                recommendation += f". Geschätzter Umsatzverlust: €{total_loss:,.2f} ({len(affected_amounts)} Transaktionen)"

        return {
            "impacts": impacts[:20],
            "net_effect": round(net, 3),
            "affected_neurons": len(impacts),
            "deactivated": [neuron_names.get(nid, nid) for nid in deactivated_ids],
            "recommendation": recommendation,
        }

    def learn_causal_link(self, cause_event: str, effect_event: str,
                          time_delta_days: int, group_id: str) -> None:
        """
        Lernt kausale Zusammenhänge aus beobachteten Sequenzen.
        NUR wenn: zeitliche Nähe + gemeinsame Neuronen + min 3x beobachtet.
        """
        # Finde Neuronen für cause und effect Events
        cause_neuron = self.graph.find_neuron(cause_event, group_id)
        effect_neuron = self.graph.find_neuron(effect_event, group_id)

        if not cause_neuron or not effect_neuron:
            return
        if cause_neuron.id == effect_neuron.id:
            return

        # Prüfe ob Synapse schon existiert
        existing = self.graph.get_synapse(cause_neuron.id, effect_neuron.id, "verursacht")
        if existing:
            # Verstärken
            new_weight = min(self.network.MAX_WEIGHT, existing.weight + 0.1)
            self.graph.update_synapse_weight(existing.id, new_weight)
            return

        # Prüfe ob genug Evidenz vorhanden (min 3 Ko-Auftreten)
        cause_episodes = self.graph.get_episodes_for_neuron(cause_neuron.id, limit=50)
        effect_episodes = self.graph.get_episodes_for_neuron(effect_neuron.id, limit=50)

        co_occurrences = 0
        for ce in cause_episodes:
            ce_dt = _parse_dt(ce.reference_time)
            if not ce_dt:
                continue
            for ee in effect_episodes:
                ee_dt = _parse_dt(ee.reference_time)
                if not ee_dt:
                    continue
                delta = (ee_dt - ce_dt).days
                if 0 < delta <= time_delta_days * 2:
                    co_occurrences += 1

        if co_occurrences < 3:
            return

        # Neue kausale Synapse
        confidence = min(1.0, co_occurrences / 10)
        new_syn = Synapse(
            id=str(uuid.uuid4()),
            source_id=cause_neuron.id,
            target_id=effect_neuron.id,
            weight=round(confidence * 0.5, 2),
            relation_type="verursacht",
            bidirectional=False,
            group_id=group_id,
        )
        self.graph.add_synapse(new_syn)
