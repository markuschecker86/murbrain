"""PatternDetector — Pattern Detection, Anomaly Detection, Predictions.

Findet wiederkehrende Muster, Anomalien, Vorhersagen, offene Loops
und Widersprüche im neuronalen Netz.
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from .graph import BrainGraph


# ── SequencePattern ──

@dataclass
class SequencePattern:
    """Business sequence pattern: ordered neurons with typical intervals.

    Per D-17: Extend existing pattern detection with sequence analysis.
    Per D-18: SequencePattern tracks nodes, intervals, confidence, occurrences.
    """

    name: str  # e.g., "Müller: Order→Material→Invoice→Payment"
    nodes: List[str]  # Ordered list of neuron names/IDs
    avg_intervals: List[float]  # Avg days between consecutive nodes (len = len(nodes)-1)
    confidence: float  # 0-1, based on occurrence_count (3+ = candidate, 7+ = sicher)
    occurrence_count: int  # How many times pattern observed
    anomaly_threshold: float  # 2σ deviation in days
    last_occurrence: str  # ISO datetime of last observed sequence
    violations: List[dict] = field(default_factory=list)  # Anomalies: when sequence deviated

    def is_reliable(self) -> bool:
        """True if 'sicher' confidence (7+ occurrences)."""
        return self.occurrence_count >= 7

    def get_verdict(self) -> str:
        """Return German verdict: sicher, wahrscheinlich, unsicher."""
        if self.occurrence_count >= 7:
            return 'sicher'
        elif self.occurrence_count >= 3:
            return 'wahrscheinlich'
        else:
            return 'unsicher'


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PatternDetector:
    def __init__(self, graph: "BrainGraph"):
        self.graph = graph

    # ── Wiederkehrende Muster ──

    def detect_recurring(self, group_id: str, min_occurrences: int = 3,
                         time_window_days: int = 90) -> list[dict]:
        """
        Wiederkehrende Muster finden:
        - Gleiche Neuron-Kombis die regelmäßig zusammen aktiviert werden
        - Zeitliche Regelmäßigkeiten (monatlich, quartalsweise, jährlich)
        - Sequenz-Patterns (A passiert immer nach B)
        """
        cutoff = (_now() - timedelta(days=time_window_days)).isoformat()
        episodes = self.graph.get_recent_episodes(group_id, limit=500)
        episodes = [e for e in episodes if e.reference_time >= cutoff]

        if not episodes:
            return []

        # Neuron-Kombis pro Episode sammeln
        combo_episodes: dict[frozenset[str], list[datetime]] = defaultdict(list)
        for ep in episodes:
            neurons = self.graph.get_neurons_for_episode(ep.id)
            nids = frozenset(n.id for n in neurons)
            if len(nids) >= 2:
                dt = _parse_dt(ep.reference_time)
                if dt:
                    combo_episodes[nids].append(dt)

        patterns = []
        for nids, dates in combo_episodes.items():
            if len(dates) < min_occurrences:
                continue
            dates.sort()
            # Durchschnittliches Intervall
            intervals = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]
            if not intervals:
                continue
            avg_interval = sum(intervals) / len(intervals)
            # Frequenz bestimmen
            freq = self._classify_frequency(avg_interval)
            # Nächstes erwartetes Datum
            next_expected = dates[-1] + timedelta(days=avg_interval)
            # Neuron-Namen sammeln
            names = []
            for nid in nids:
                n = self.graph.get_neuron(nid)
                if n:
                    names.append(n.name)

            confidence = min(1.0, len(dates) / (min_occurrences * 2))
            patterns.append({
                "name": f"Muster: {' + '.join(sorted(names)[:3])}",
                "neurons": list(nids),
                "neuron_names": sorted(names),
                "frequency": freq,
                "avg_interval_days": round(avg_interval, 1),
                "occurrence_count": len(dates),
                "confidence": round(confidence, 2),
                "next_expected": next_expected.isoformat(),
                "description": f"{' + '.join(sorted(names)[:3])} alle ~{round(avg_interval)} Tage ({freq})",
            })

        patterns.sort(key=lambda p: p["confidence"], reverse=True)
        return patterns

    # ── Anomalien ──

    def detect_anomalies(self, group_id: str, lookback_days: int = 30) -> list[dict]:
        """
        Was ist anders als sonst?
        - Fehlende erwartete Aktivierungen
        - Ungewöhnliche Kookkurrenzen
        - Plötzliche Änderungen
        """
        anomalies = []
        now = _now()
        cutoff = (now - timedelta(days=lookback_days)).isoformat()

        # 1. Fehlende erwartete Aktivierungen
        recurring = self.detect_recurring(group_id, min_occurrences=3, time_window_days=180)
        for pattern in recurring:
            next_dt = _parse_dt(pattern["next_expected"])
            if next_dt and next_dt < now:
                overdue_days = (now - next_dt).days
                if overdue_days > 3:  # Karenzzeit
                    anomalies.append({
                        "type": "missing_expected",
                        "severity": min(1.0, overdue_days / 30),
                        "description": f"{pattern['name']} überfällig seit {overdue_days} Tagen",
                        "neurons": pattern["neurons"],
                        "overdue_days": overdue_days,
                    })

        # 2. Plötzliche Änderungen — Neuronen mit ungewöhnlicher Aktivität
        all_neurons = self.graph.get_all_neurons(group_id)
        for neuron in all_neurons:
            episodes = self.graph.get_episodes_for_neuron(neuron.id, limit=50)
            recent = [e for e in episodes if e.reference_time >= cutoff]
            older = [e for e in episodes if e.reference_time < cutoff]

            if len(older) < 3:
                continue

            # Vergleiche Frequenz: recent vs. historisch
            older_dates = [_parse_dt(e.reference_time) for e in older]
            older_dates = [d for d in older_dates if d]
            if not older_dates:
                continue

            older_span = max(1, (max(older_dates) - min(older_dates)).days)
            hist_rate = len(older) / older_span  # Episoden pro Tag

            recent_rate = len(recent) / max(1, lookback_days)

            if hist_rate > 0 and recent_rate > hist_rate * 3:
                anomalies.append({
                    "type": "sudden_change",
                    "severity": min(1.0, recent_rate / hist_rate / 5),
                    "description": f"{neuron.name}: {len(recent)} Aktivierungen in {lookback_days} Tagen (normal: ~{round(hist_rate * lookback_days, 1)})",
                    "neurons": [neuron.id],
                })

        anomalies.sort(key=lambda a: a["severity"], reverse=True)
        return anomalies

    # ── Predictions ──

    def predict_next(self, group_id: str, neuron_id: str | None = None) -> list[dict]:
        """
        Was kommt als nächstes?
        - Zeitliche Muster → nächstes Occurrence
        - Sequenz-Muster → wahrscheinlich nächster Schritt
        """
        predictions = []

        # Recurring patterns → Deadlines
        recurring = self.detect_recurring(group_id, min_occurrences=3, time_window_days=365)
        now = _now()
        for pattern in recurring:
            next_dt = _parse_dt(pattern["next_expected"])
            if not next_dt:
                continue
            if neuron_id and neuron_id not in pattern["neurons"]:
                continue
            days_until = (next_dt - now).days
            if days_until < 0:
                ptype = "overdue"
            elif days_until <= 7:
                ptype = "deadline"
            else:
                ptype = "recurring"

            predictions.append({
                "type": ptype,
                "expected_date": next_dt.isoformat(),
                "days_until": days_until,
                "confidence": pattern["confidence"],
                "description": pattern["description"],
                "neurons": pattern["neurons"],
            })

        # Sequenz-Muster: Was folgt typischerweise auf das letzte Event?
        if neuron_id:
            episodes = self.graph.get_episodes_for_neuron(neuron_id, limit=20)
            for ep in episodes[:5]:
                ep_neurons = self.graph.get_neurons_for_episode(ep.id)
                for n in ep_neurons:
                    if n.id == neuron_id:
                        continue
                    # Prüfe ob nach diesem Neuron typischerweise etwas kommt
                    next_eps = self.graph.get_episodes_for_neuron(n.id, limit=10)
                    for nep in next_eps:
                        nep_dt = _parse_dt(nep.reference_time)
                        ep_dt = _parse_dt(ep.reference_time)
                        if nep_dt and ep_dt and nep_dt > ep_dt:
                            delta = (nep_dt - ep_dt).days
                            if 0 < delta <= 30:
                                predictions.append({
                                    "type": "sequence",
                                    "expected_date": (now + timedelta(days=delta)).isoformat(),
                                    "days_until": delta,
                                    "confidence": 0.4,
                                    "description": f"Nach {self.graph.get_neuron(neuron_id).name if self.graph.get_neuron(neuron_id) else neuron_id} folgt typisch {n.name} (~{delta} Tage)",
                                    "neurons": [neuron_id, n.id],
                                })
                                break  # Ein Match reicht

        predictions.sort(key=lambda p: p.get("days_until", 999))
        return predictions

    # ── Open Loops (Zeigarnik-Effekt) ──

    def find_open_loops(self, group_id: str) -> list[dict]:
        """Angefangen aber nicht fertig: status='in_progress' lange nicht aktiviert."""
        open_loops = []
        now = _now()
        all_neurons = self.graph.get_all_neurons(group_id)

        for neuron in all_neurons:
            facts = self.graph.get_current_facts(neuron.id)
            status_facts = [f for f in facts if f.key == "status"]

            for sf in status_facts:
                if sf.value in ("in_progress", "offen", "begonnen", "pending"):
                    last_dt = _parse_dt(neuron.last_activated)
                    if last_dt:
                        staleness = (now - last_dt).days
                        if staleness >= 7:
                            open_loops.append({
                                "neuron_id": neuron.id,
                                "neuron_name": neuron.name,
                                "status": sf.value,
                                "started": sf.valid_from,
                                "last_activity": neuron.last_activated,
                                "staleness_days": staleness,
                            })

        open_loops.sort(key=lambda l: l["staleness_days"], reverse=True)
        return open_loops

    # ── Widersprüche ──

    def find_contradictions(self, group_id: str) -> list[dict]:
        """Gleicher Neuron hat zwei aktuelle Fakten mit gleichem Key aber unterschiedlichem Value."""
        contradictions = []
        all_neurons = self.graph.get_all_neurons(group_id)

        for neuron in all_neurons:
            facts = self.graph.get_current_facts(neuron.id)
            by_key: dict[str, list] = defaultdict(list)
            for f in facts:
                by_key[f.key].append(f)

            for key, fact_list in by_key.items():
                if len(fact_list) < 2:
                    continue
                values = set(f.value for f in fact_list)
                if len(values) > 1:
                    contradictions.append({
                        "neuron_id": neuron.id,
                        "neuron_name": neuron.name,
                        "key": key,
                        "values": list(values),
                        "fact_ids": [f.id for f in fact_list],
                        "description": f"{neuron.name}: '{key}' hat widersprüchliche Werte: {', '.join(values)}",
                    })

        return contradictions

    # ── Business Sequence Detection (SDK-06) ──

    def detect_business_sequences(self, group_id: str, min_occurrences: int = 3) -> List[SequencePattern]:
        """
        Detect business sequences (Order→Material→Invoice→Payment, etc).

        Per D-17: Extend existing pattern detection with sequence analysis.
        Per D-18: SequencePattern tracks nodes, intervals, confidence, occurrences.

        Algorithm:
        1. Query all episodic edges grouped by episode context
        2. For each context, find neurons that follow another (within same or adjacent episodes)
        3. Cluster consecutive activations into potential sequences
        4. Calculate avg intervals and confidence
        5. Return SequencePatterns with 3+ occurrences

        Args:
            group_id: Brain partition
            min_occurrences: Minimum sequence occurrences to report (default 3)

        Returns:
            List of SequencePattern objects with detected business sequences
        """
        # Query episodes with their neuron names, grouped by context
        # Context is stored in episode source_description or metadata
        episodes_query = """
            SELECT e.id, e.source_description, e.created_at, n.name as neuron_name, n.id as neuron_id
            FROM episodes e
            JOIN episodic_edges ee ON ee.episode_id = e.id
            JOIN neurons n ON n.id = ee.neuron_id
            WHERE e.group_id = ?
            ORDER BY e.source_description, e.created_at
        """
        try:
            rows = self.graph.db.execute(episodes_query, (group_id,)).fetchall()
        except Exception:
            return []

        if not rows:
            return []

        # Group by context (source_description = customer/project name)
        context_events: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        for episode_id, context, created_at, neuron_name, neuron_id in rows:
            ctx = context or "default"
            context_events[ctx].append((neuron_name, neuron_id, created_at))

        sequences = []

        for context, event_list in context_events.items():
            if len(event_list) < 2:
                continue

            # Sort by timestamp
            event_list.sort(key=lambda x: x[2])

            # Find frequent node pairs and their intervals
            pair_intervals: dict[tuple[str, str], list[float]] = defaultdict(list)
            pair_last_occurrence: dict[tuple[str, str], str] = {}

            for i in range(len(event_list) - 1):
                name_a, nid_a, ts_a = event_list[i]
                name_b, nid_b, ts_b = event_list[i + 1]

                if name_a == name_b:
                    continue  # Skip self-loops

                try:
                    dt_a = datetime.fromisoformat(ts_a.replace('Z', '+00:00')) if ts_a else None
                    dt_b = datetime.fromisoformat(ts_b.replace('Z', '+00:00')) if ts_b else None
                    if dt_a and dt_b:
                        interval_days = max(0.0, (dt_b - dt_a).total_seconds() / 86400)
                        pair_key = (name_a, name_b)
                        pair_intervals[pair_key].append(interval_days)
                        pair_last_occurrence[pair_key] = ts_b
                except (ValueError, TypeError):
                    continue

            # Build SequencePatterns from frequent pairs
            for (name_a, name_b), intervals in pair_intervals.items():
                if len(intervals) < min_occurrences:
                    continue

                avg_interval = statistics.mean(intervals)
                try:
                    stdev_interval = statistics.stdev(intervals) if len(intervals) > 1 else 0.0
                except statistics.StatisticsError:
                    stdev_interval = 0.0

                # Anomaly threshold: mean + 2σ
                anomaly_threshold = avg_interval + (2 * stdev_interval)

                pattern = SequencePattern(
                    name=f"{context}: {name_a} → {name_b}",
                    nodes=[name_a, name_b],
                    avg_intervals=[round(avg_interval, 1)],
                    confidence=min(len(intervals) / 10.0, 1.0),  # Scale: 10+ = 1.0
                    occurrence_count=len(intervals),
                    anomaly_threshold=round(anomaly_threshold, 1),
                    last_occurrence=pair_last_occurrence.get((name_a, name_b), ""),
                    violations=[],
                )

                sequences.append(pattern)

        sequences.sort(key=lambda p: p.confidence, reverse=True)
        return sequences

    def get_sequence_anomalies(self, pattern: SequencePattern, group_id: str) -> List[dict]:
        """
        Check for anomalies in a sequence pattern (delays beyond 2σ threshold).

        Per D-19: Anomaly alert when step delayed beyond anomaly_threshold.

        Args:
            pattern: SequencePattern to analyze
            group_id: Brain partition

        Returns:
            List of dicts: {'nodes': (a, b), 'expected_days': float, 'actual_days': float, 'alert': str}
        """
        anomalies = []

        if len(pattern.nodes) < 2 or not pattern.avg_intervals:
            return anomalies

        # Query recent episodes for this context
        context = pattern.name.split(':')[0].strip()

        # Get recent events for both nodes in this context
        recent_query = """
            SELECT n.name, e.created_at
            FROM episodes e
            JOIN episodic_edges ee ON ee.episode_id = e.id
            JOIN neurons n ON n.id = ee.neuron_id
            WHERE e.group_id = ? AND e.source_description = ?
              AND n.name IN (?, ?)
            ORDER BY e.created_at DESC
            LIMIT 100
        """
        try:
            rows = self.graph.db.execute(
                recent_query,
                (group_id, context, pattern.nodes[0], pattern.nodes[1])
            ).fetchall()
        except Exception:
            return anomalies

        if not rows:
            return anomalies

        # Build ordered event list
        events = [(name, created_at) for name, created_at in rows]
        events.sort(key=lambda x: x[1])

        for i in range(len(events) - 1):
            name_i, ts_i = events[i]
            name_j, ts_j = events[i + 1]

            if name_i == pattern.nodes[0] and name_j == pattern.nodes[1]:
                try:
                    dt_i = datetime.fromisoformat(ts_i.replace('Z', '+00:00'))
                    dt_j = datetime.fromisoformat(ts_j.replace('Z', '+00:00'))
                    actual_days = (dt_j - dt_i).total_seconds() / 86400
                except (ValueError, TypeError):
                    continue

                expected_days = pattern.avg_intervals[0]
                threshold = pattern.anomaly_threshold

                if actual_days > threshold:
                    overdue = actual_days - expected_days
                    anomaly = {
                        'nodes': (pattern.nodes[0], pattern.nodes[1]),
                        'expected_days': round(expected_days, 1),
                        'actual_days': round(actual_days, 1),
                        'alert': (
                            f"{pattern.nodes[1]} {overdue:.0f} Tage überfällig "
                            f"(normalerweise {expected_days:.0f} Tage)"
                        ),
                    }
                    anomalies.append(anomaly)

        return anomalies

    # ── Helpers ──

    @staticmethod
    def _classify_frequency(avg_interval_days: float) -> str:
        if avg_interval_days <= 2:
            return "täglich"
        if avg_interval_days <= 10:
            return "wöchentlich"
        if avg_interval_days <= 20:
            return "zweiwöchentlich"
        if avg_interval_days <= 45:
            return "monatlich"
        if avg_interval_days <= 100:
            return "quartalsweise"
        if avg_interval_days <= 200:
            return "halbjährlich"
        return "jährlich"
