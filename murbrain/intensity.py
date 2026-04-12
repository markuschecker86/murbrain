"""IntensityScorer — Emotionales Gewicht für Episoden.

Nicht jede Episode ist gleich wichtig. Stress-Events brennen sich ein.
Regelbasierte Heuristik, kein LLM.
"""

from __future__ import annotations

import json
from .models import Episode


class IntensityScorer:
    """Bewertet Intensität jeder Episode. Höhere Intensität → langsamerer Decay."""

    # (field, operator, threshold, score)
    _RULES: list[tuple[str, str, object, float]] = [
        # Finanziell — relativ zu monthly_avg
        ("amount_ratio", ">=", 1.0, 1.0),
        ("amount_ratio", ">=", 0.5, 0.8),
        # Fristen
        ("deadline_missed", "==", True, 0.9),
        ("deadline_within_days", "<=", 3, 0.7),
        # Kunden
        ("event_type", "==", "new_customer", 0.6),
        ("event_type", "==", "customer_lost", 0.9),
        ("payment_overdue_days", ">=", 30, 0.8),
        # Compliance
        ("ku_grenze_percent", ">=", 90, 1.0),
        ("event_type", "==", "rksv_error", 1.0),
        # Erstmalig
        ("first_occurrence", "==", True, 0.7),
        # Korrekturen
        ("event_type", "==", "correction", 0.8),
    ]

    def score(self, episode: Episode, context: dict | None = None) -> float:
        """0.0–1.0 Intensitäts-Score. Default 0.5 wenn keine Regel matcht."""
        if context is None:
            context = {}

        meta = json.loads(episode.metadata_json) if episode.metadata_json else {}
        merged = {**meta, **context}

        # Berechne amount_ratio wenn amount und monthly_avg vorhanden
        amount = merged.get("amount")
        monthly_avg = merged.get("monthly_avg")
        if amount is not None and monthly_avg and monthly_avg > 0:
            merged["amount_ratio"] = abs(float(amount)) / float(monthly_avg)

        # event_type aus Episode selbst
        if "event_type" not in merged:
            merged["event_type"] = episode.episode_type

        best_score = 0.0
        for field, op, threshold, rule_score in self._RULES:
            value = merged.get(field)
            if value is None:
                continue
            if self._check(value, op, threshold):
                best_score = max(best_score, rule_score)

        return best_score if best_score > 0.0 else 0.5

    def adjust_decay(self, base_decay: float, intensity: float) -> float:
        """intensity=1.0 → Decay um 80% reduziert."""
        return base_decay * (1.0 - intensity * 0.8)

    @staticmethod
    def _check(value: object, op: str, threshold: object) -> bool:
        try:
            if op == "==":
                return value == threshold
            if op == "!=":
                return value != threshold
            # Numerische Vergleiche
            v = float(value)
            t = float(threshold)
            if op == ">=":
                return v >= t
            if op == "<=":
                return v <= t
            if op == ">":
                return v > t
            if op == "<":
                return v < t
        except (TypeError, ValueError):
            pass
        return False
