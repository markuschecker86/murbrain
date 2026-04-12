"""BrainPulse — Nightly Consolidation.

Wie ein Gehirn das im Schlaf konsolidiert:
Decay, Patterns, Anomalien, Predictions, Daily Briefing.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .causal import CausalEngine
    from .graph import BrainGraph
    from .network import NeuralNetwork
    from .pattern import PatternDetector
    from .procedural import ProceduralMemory
    from .seasonal import SeasonalBrain


def _now() -> datetime:
    return datetime.now(timezone.utc)


class BrainPulse:
    """Hintergrund-Prozess. Konsolidiert wie ein Gehirn im Schlaf."""

    def __init__(self, graph: "BrainGraph", network: "NeuralNetwork",
                 pattern: "PatternDetector", seasonal: "SeasonalBrain",
                 causal: "CausalEngine", procedural: "ProceduralMemory"):
        self.graph = graph
        self.network = network
        self.pattern = pattern
        self.seasonal = seasonal
        self.causal = causal
        self.procedural = procedural
        self._last_report: dict | None = None

    async def nightly_consolidation(self, group_id: str) -> dict:
        """
        Voller Consolidation-Pulse:
        1. DECAY
        2. PATTERNS
        3. ANOMALIES
        4. PREDICTIONS
        5. OPEN_LOOPS
        6. CONTRADICTIONS
        7. SEASONAL
        8. PROCEDURES
        9. CAUSAL learning
        """
        report: dict = {"timestamp": _now().isoformat(), "group_id": group_id}

        # 1. Decay — 24h simulieren
        dormant_count = self.network.decay(24.0, group_id)
        report["decay"] = {"newly_dormant_synapses": dormant_count}

        # 2. Patterns
        patterns = self.pattern.detect_recurring(group_id)
        report["patterns"] = patterns[:10]

        # 3. Anomalien
        anomalies = self.pattern.detect_anomalies(group_id)
        report["anomalies"] = anomalies[:10]

        # 4. Predictions
        predictions = self.pattern.predict_next(group_id)
        report["predictions"] = predictions[:10]

        # 5. Open Loops
        open_loops = self.pattern.find_open_loops(group_id)
        report["open_loops"] = open_loops[:10]

        # 6. Contradictions
        contradictions = self.pattern.find_contradictions(group_id)
        report["contradictions"] = contradictions

        # 7. Seasonal
        seasonal_compare = self.seasonal.compare_to_last_year(group_id)
        report["seasonal"] = seasonal_compare

        # 8. Procedures
        procedures = self.procedural.detect_procedures(group_id)
        report["procedures"] = procedures[:5]
        stalled = self.procedural.alert_stalled_procedures(group_id)
        report["stalled_procedures"] = stalled

        # 9. Causal — Neue Links aus beobachteten Sequenzen lernen
        causal_learned = self._learn_causal_from_sequences(group_id)
        report["causal_links_learned"] = causal_learned

        # 10. Graph compression (final optimization step)
        # Per D-10: Integrate compression into nightly consolidation
        from .compression import Compression
        compression = Compression(self.graph)
        compression_result = compression.compress(group_id)
        report["compression"] = compression_result

        self._last_report = report
        return report

    def prepare_daily_briefing(self, group_id: str) -> str:
        """
        "Was steht an?" — vorberechnet, sofort abrufbar.
        Natürlichsprachlicher Text, sortiert nach Dringlichkeit × Synapsenstärke.
        """
        lines = []

        # Dringende Predictions
        predictions = self.pattern.predict_next(group_id)
        urgent = [p for p in predictions if p.get("days_until", 99) <= 7]
        overdue = [p for p in predictions if p.get("type") == "overdue"]

        if overdue:
            lines.append("⚠ ÜBERFÄLLIG:")
            for p in overdue[:3]:
                lines.append(f"  • {p['description']}")

        if urgent:
            lines.append("📅 Diese Woche fällig:")
            for p in urgent[:5]:
                days = p.get("days_until", 0)
                if days == 0:
                    when = "heute"
                elif days == 1:
                    when = "morgen"
                else:
                    when = f"in {days} Tagen"
                lines.append(f"  • {p['description']} ({when})")

        # Open Loops
        open_loops = self.pattern.find_open_loops(group_id)
        if open_loops:
            lines.append(f"🔄 {len(open_loops)} offene Vorgänge:")
            for ol in open_loops[:3]:
                lines.append(f"  • {ol['neuron_name']} (seit {ol['staleness_days']} Tagen offen)")

        # Anomalien
        anomalies = self.pattern.detect_anomalies(group_id)
        critical = [a for a in anomalies if a["severity"] > 0.5]
        if critical:
            lines.append("🔍 Auffälligkeiten:")
            for a in critical[:3]:
                lines.append(f"  • {a['description']}")

        # Seasonal
        seasonal = self.seasonal.compare_to_last_year(group_id)
        if seasonal.get("last_year_count", 0) > 0:
            change = seasonal["change_percent"]
            if abs(change) > 10:
                emoji = "📈" if change > 0 else "📉"
                lines.append(f"{emoji} Vorjahresvergleich: {change:+.0f}% ({seasonal['insight']})")

        # Stalled Procedures
        stalled = self.procedural.alert_stalled_procedures(group_id)
        if stalled:
            lines.append(f"⏸ {len(stalled)} steckengebliebene Workflows:")
            for s in stalled[:2]:
                lines.append(f"  • {s['procedure']} (Schritt {s['completed_steps']}/{s['total_steps']}, seit {s['stalled_hours']:.0f}h)")

        if not lines:
            return "Alles im grünen Bereich. Keine dringenden Aufgaben."

        return "\n".join(lines)

    async def run_periodic(self, interval_hours: float = 6.0, group_id: str = "default") -> None:
        """Endlosschleife: Leichter Pulse alle N Stunden, voller Pulse einmal nachts."""
        cycle = 0
        while True:
            cycle += 1
            now = _now()
            is_night = 2 <= now.hour <= 5

            if is_night or cycle % 4 == 0:
                # Voller Consolidation-Pulse
                await self.nightly_consolidation(group_id)
            else:
                # Leichter Pulse: nur Decay
                self.network.decay(interval_hours, group_id)

            await asyncio.sleep(interval_hours * 3600)

    def _learn_causal_from_sequences(self, group_id: str) -> int:
        """Lernt kausale Links aus beobachteten Episoden-Sequenzen."""
        episodes = self.graph.get_recent_episodes(group_id, limit=200)
        if len(episodes) < 6:
            return 0

        episodes.sort(key=lambda e: e.reference_time)
        learned = 0

        # Paarweise: Wenn Event A oft kurz vor Event B auftritt
        from collections import defaultdict
        pair_counts: dict[tuple[str, str], list[int]] = defaultdict(list)

        for i, ep_a in enumerate(episodes):
            neurons_a = self.graph.get_neurons_for_episode(ep_a.id)
            if not neurons_a:
                continue
            dt_a = ep_a.reference_time

            for j in range(i + 1, min(i + 10, len(episodes))):
                ep_b = episodes[j]
                neurons_b = self.graph.get_neurons_for_episode(ep_b.id)
                if not neurons_b:
                    continue

                try:
                    da = datetime.fromisoformat(dt_a)
                    db = datetime.fromisoformat(ep_b.reference_time)
                    delta_days = (db - da).days
                except (ValueError, TypeError):
                    continue

                if 0 < delta_days <= 14:
                    for na in neurons_a:
                        for nb in neurons_b:
                            if na.id != nb.id:
                                pair_counts[(na.id, nb.id)].append(delta_days)

        # Nur Paare mit genug Evidenz (min 3)
        for (cause_id, effect_id), deltas in pair_counts.items():
            if len(deltas) >= 3:
                avg_delta = sum(deltas) / len(deltas)
                cause_n = self.graph.get_neuron(cause_id)
                effect_n = self.graph.get_neuron(effect_id)
                if cause_n and effect_n:
                    self.causal.learn_causal_link(
                        cause_n.name, effect_n.name,
                        int(avg_delta), group_id,
                    )
                    learned += 1

        return learned
