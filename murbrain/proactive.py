"""ProactiveEngine — Proaktive Aktionen.

Brain denkt → schlägt Aktion vor → User bestätigt → Agent führt aus.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .graph import BrainGraph
    from .network import NeuralNetwork
    from .pattern import PatternDetector

from .models import Episode


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ProactiveEngine:
    """Brain denkt → schlägt Aktion vor → User bestätigt → Agent führt aus."""

    def __init__(self, graph: "BrainGraph", network: "NeuralNetwork",
                 pattern: "PatternDetector"):
        self.graph = graph
        self.network = network
        self.pattern = pattern
        self._suggestions: dict[str, dict] = {}
        self._dismissed: set[str] = set()

    def generate_action_suggestions(self, group_id: str) -> list[dict]:
        """Generiert Aktionsvorschläge basierend auf Brain-Analyse."""
        suggestions = []
        now = _now()

        # 1. Offene Loops → "Weiterarbeit"-Vorschläge
        open_loops = self.pattern.find_open_loops(group_id)
        for ol in open_loops:
            sid = f"resume_{ol['neuron_id']}"
            if sid in self._dismissed:
                continue
            priority = "high" if ol["staleness_days"] > 14 else "medium"
            suggestions.append({
                "id": sid,
                "priority": priority,
                "title": f"{ol['neuron_name']} weiterbearbeiten",
                "description": f"Seit {ol['staleness_days']} Tagen offen (Status: {ol['status']})",
                "action_type": "resume_task",
                "agent": None,
                "prepared_payload": {"neuron_id": ol["neuron_id"], "status": ol["status"]},
                "explanation": f"Zeigarnik-Effekt: {ol['neuron_name']} wurde begonnen aber nicht abgeschlossen.",
                "one_click": False,
            })

        # 2. Anomalien → Warnungen / Aktionen
        anomalies = self.pattern.detect_anomalies(group_id)
        for a in anomalies:
            if a["severity"] < 0.3:
                continue
            sid = f"anomaly_{hash(a['description'])}"
            if sid in self._dismissed:
                continue

            if a["type"] == "missing_expected":
                suggestions.append({
                    "id": sid,
                    "priority": "high",
                    "title": f"Überfällig: {a['description'][:50]}",
                    "description": a["description"],
                    "action_type": "reminder",
                    "agent": None,
                    "prepared_payload": {"neurons": a.get("neurons", [])},
                    "explanation": f"Basierend auf wiederkehrendem Muster: {a['description']}",
                    "one_click": False,
                })
            elif a["type"] == "sudden_change":
                suggestions.append({
                    "id": sid,
                    "priority": "medium",
                    "title": f"Auffälligkeit: {a['description'][:50]}",
                    "description": a["description"],
                    "action_type": "investigate",
                    "agent": None,
                    "prepared_payload": {"neurons": a.get("neurons", [])},
                    "explanation": "Ungewöhnliche Aktivität erkannt.",
                    "one_click": False,
                })

        # 3. Predictions → Vorbereitungs-Vorschläge
        predictions = self.pattern.predict_next(group_id)
        for p in predictions:
            days = p.get("days_until", 99)
            if days < 0:
                # Überfällig
                sid = f"overdue_{hash(p['description'])}"
                if sid in self._dismissed:
                    continue
                suggestions.append({
                    "id": sid,
                    "priority": "high",
                    "title": f"Überfällig: {p['description'][:50]}",
                    "description": p["description"],
                    "action_type": "urgent_action",
                    "agent": None,
                    "prepared_payload": {"neurons": p.get("neurons", [])},
                    "explanation": f"Basierend auf Muster-Erkennung, {abs(days)} Tage überfällig.",
                    "one_click": False,
                })
            elif days <= 7:
                sid = f"upcoming_{hash(p['description'])}"
                if sid in self._dismissed:
                    continue
                suggestions.append({
                    "id": sid,
                    "priority": "medium" if days > 3 else "high",
                    "title": f"Bald fällig: {p['description'][:50]}",
                    "description": f"{p['description']} (in {days} Tagen)",
                    "action_type": "prepare",
                    "agent": None,
                    "prepared_payload": {"neurons": p.get("neurons", [])},
                    "explanation": f"Saisonales/wiederkehrendes Muster. Confidence: {p.get('confidence', 0):.0%}",
                    "one_click": False,
                })

        # 4. Überfällige Zahlungen → Mahnung
        all_neurons = self.graph.get_all_neurons(group_id)
        for neuron in all_neurons:
            facts = self.graph.get_current_facts(neuron.id)
            for f in facts:
                if f.key == "payment_overdue_days":
                    try:
                        overdue_days = int(f.value)
                    except (ValueError, TypeError):
                        continue
                    if overdue_days >= 14:
                        sid = f"mahnung_{neuron.id}"
                        if sid in self._dismissed:
                            continue
                        # Betrag suchen
                        amount_fact = next((ff for ff in facts if ff.key == "amount"), None)
                        amount_str = f" (€{amount_fact.value})" if amount_fact else ""
                        suggestions.append({
                            "id": sid,
                            "priority": "high",
                            "title": f"Mahnung an {neuron.name} senden",
                            "description": f"{neuron.name}: Zahlung {overdue_days} Tage überfällig{amount_str}",
                            "action_type": "send_reminder",
                            "agent": "FinanceAgent",
                            "prepared_payload": {
                                "customer": neuron.name,
                                "overdue_days": overdue_days,
                                "neuron_id": neuron.id,
                            },
                            "explanation": f"Basierend auf Faktenlage: {neuron.name} hat offene Zahlung seit {overdue_days} Tagen.",
                            "one_click": True,
                        })

        # Sortieren: high > medium > low
        priority_order = {"high": 0, "medium": 1, "low": 2}
        suggestions.sort(key=lambda s: priority_order.get(s["priority"], 3))

        # Cache für execute_action
        for s in suggestions:
            self._suggestions[s["id"]] = s

        return suggestions

    def execute_action(self, suggestion_id: str, user_confirmed: bool = True) -> dict:
        """ERST nach User-Bestätigung. Speichert Ergebnis als Episode."""
        if not user_confirmed:
            return {"status": "cancelled", "reason": "User hat nicht bestätigt"}

        suggestion = self._suggestions.get(suggestion_id)
        if not suggestion:
            return {"status": "error", "reason": "Vorschlag nicht gefunden"}

        # Episode erstellen
        episode = Episode(
            id=str(uuid.uuid4()),
            content=f"Proaktive Aktion ausgeführt: {suggestion['title']}",
            episode_type="proactive_action",
            source="brain_proactive",
            source_description=suggestion["description"],
            reference_time=_now().isoformat(),
            group_id="default",
            metadata_json=json.dumps(suggestion["prepared_payload"], ensure_ascii=False),
        )
        self.graph.add_episode(episode)

        # Cleanup
        del self._suggestions[suggestion_id]

        return {
            "status": "executed",
            "suggestion": suggestion["title"],
            "episode_id": episode.id,
        }

    def dismiss_action(self, suggestion_id: str, reason: str | None = None) -> None:
        """User lehnt ab → Brain lernt daraus."""
        self._dismissed.add(suggestion_id)

        suggestion = self._suggestions.get(suggestion_id)
        if suggestion:
            # Anti-Hebb: Neuronen die zu diesem Vorschlag geführt haben abschwächen
            payload = suggestion.get("prepared_payload", {})
            neurons = payload.get("neurons", [])
            if len(neurons) >= 2:
                self.network.hebbian_weaken(neurons[0], neurons[1], 0.02)

            del self._suggestions[suggestion_id]
