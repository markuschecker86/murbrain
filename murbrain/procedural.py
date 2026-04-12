"""ProceduralMemory — Prozedurales Gedächtnis.

Findet wiederkehrende Abläufe (Workflows) in Episoden.
Simplified Sequential Pattern Mining.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .graph import BrainGraph


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ProceduralMemory:
    def __init__(self, graph: "BrainGraph"):
        self.graph = graph

    def detect_procedures(self, group_id: str, min_occurrences: int = 3) -> list[dict]:
        """
        Findet wiederkehrende Abläufe (Workflows) in Episoden.
        Sucht nach Sequenzen von episode_types die wiederholt auftreten.
        """
        episodes = self.graph.get_recent_episodes(group_id, limit=1000)
        if len(episodes) < min_occurrences:
            return []

        # Sortiere chronologisch
        episodes.sort(key=lambda e: e.reference_time)

        # Erstelle Sequenzen basierend auf zeitlicher Nähe (innerhalb 24h = gleicher Workflow)
        sequences: list[list[dict]] = []
        current_seq: list[dict] = []

        for i, ep in enumerate(episodes):
            dt = _parse_dt(ep.reference_time)
            if not dt:
                continue

            step = {
                "episode_type": ep.episode_type,
                "dt": dt,
                "neuron_ids": [n.id for n in self.graph.get_neurons_for_episode(ep.id)],
                "episode_id": ep.id,
            }

            if current_seq:
                last_dt = current_seq[-1]["dt"]
                gap_hours = (dt - last_dt).total_seconds() / 3600
                if gap_hours > 48:
                    # Neuer Workflow
                    if len(current_seq) >= 2:
                        sequences.append(current_seq)
                    current_seq = [step]
                else:
                    current_seq.append(step)
            else:
                current_seq = [step]

        if len(current_seq) >= 2:
            sequences.append(current_seq)

        # Suche nach wiederkehrenden Subsequenzen (Länge 2-5)
        pattern_counts: dict[tuple[str, ...], list[list[dict]]] = defaultdict(list)

        for seq in sequences:
            types = [s["episode_type"] for s in seq]
            for length in range(2, min(6, len(types) + 1)):
                for start in range(len(types) - length + 1):
                    subseq = tuple(types[start:start + length])
                    steps_data = seq[start:start + length]
                    pattern_counts[subseq].append(steps_data)

        procedures = []
        seen_supersets: set[tuple[str, ...]] = set()

        # Sortiere nach Länge (längere Patterns zuerst)
        for pattern, occurrences in sorted(pattern_counts.items(), key=lambda x: len(x[0]), reverse=True):
            if len(occurrences) < min_occurrences:
                continue

            # Prüfe ob kürzere Version eines schon gefundenen Patterns
            is_subset = False
            for seen in seen_supersets:
                if len(pattern) < len(seen):
                    for i in range(len(seen) - len(pattern) + 1):
                        if seen[i:i + len(pattern)] == pattern:
                            is_subset = True
                            break
                if is_subset:
                    break
            if is_subset:
                continue

            seen_supersets.add(pattern)

            # Durchschnittliche Dauer pro Schritt
            steps = []
            for step_idx in range(len(pattern)):
                durations = []
                for occ in occurrences:
                    if step_idx < len(occ) - 1:
                        d1 = occ[step_idx]["dt"]
                        d2 = occ[step_idx + 1]["dt"]
                        durations.append((d2 - d1).total_seconds() / 3600)

                avg_duration = sum(durations) / len(durations) if durations else 0
                steps.append({
                    "action": pattern[step_idx],
                    "step_number": step_idx + 1,
                    "avg_duration_hours": round(avg_duration, 1),
                })

            # Erfolgsrate: wie oft wurde die Sequenz komplett durchlaufen?
            complete = sum(1 for occ in occurrences if len(occ) == len(pattern))
            success_rate = complete / len(occurrences)

            procedures.append({
                "name": f"Workflow: {' → '.join(pattern)}",
                "pattern": list(pattern),
                "steps": steps,
                "occurrence_count": len(occurrences),
                "success_rate": round(success_rate, 2),
                "total_avg_hours": round(sum(s["avg_duration_hours"] for s in steps), 1),
            })

        procedures.sort(key=lambda p: p["occurrence_count"], reverse=True)
        return procedures

    def suggest_next_step(self, current_context: list[str], group_id: str) -> dict | None:
        """
        Matcht aktuelle Aktionen gegen bekannte Procedures.
        current_context: Liste der letzten episode_types
        """
        if not current_context:
            return None

        procedures = self.detect_procedures(group_id, min_occurrences=2)
        if not procedures:
            return None

        best_match = None
        best_match_len = 0

        for proc in procedures:
            pattern = proc["pattern"]
            # Suche ob current_context ein Prefix eines Patterns ist
            context_len = len(current_context)
            if context_len >= len(pattern):
                continue

            # Prüfe ob die letzten N Schritte matchen
            for start in range(len(pattern) - context_len):
                if pattern[start:start + context_len] == current_context:
                    match_len = context_len
                    if match_len > best_match_len:
                        next_idx = start + context_len
                        if next_idx < len(pattern):
                            best_match = {
                                "procedure": proc["name"],
                                "pattern": pattern,
                                "current_step": context_len,
                                "total_steps": len(pattern),
                                "next_step": pattern[next_idx],
                                "expected_in_hours": proc["steps"][next_idx - 1]["avg_duration_hours"] if next_idx - 1 < len(proc["steps"]) else None,
                                "confidence": min(1.0, proc["occurrence_count"] / 5) * proc["success_rate"],
                            }
                            best_match_len = match_len

        return best_match

    def alert_stalled_procedures(self, group_id: str) -> list[dict]:
        """Workflows die stecken geblieben sind."""
        stalled = []
        now = _now()
        procedures = self.detect_procedures(group_id, min_occurrences=2)

        # Letzte Episoden laden
        recent = self.graph.get_recent_episodes(group_id, limit=50)
        if not recent:
            return []

        recent_types = []
        for ep in sorted(recent, key=lambda e: e.reference_time):
            dt = _parse_dt(ep.reference_time)
            if dt:
                recent_types.append((ep.episode_type, dt, ep.id))

        for proc in procedures:
            pattern = proc["pattern"]
            # Suche ob ein Teilmuster gestartet aber nicht beendet wurde
            for i in range(len(recent_types)):
                etype, dt, eid = recent_types[i]
                if etype != pattern[0]:
                    continue

                # Wie viele Schritte des Patterns wurden durchlaufen?
                matched = 1
                last_dt = dt
                for j in range(1, len(pattern)):
                    found = False
                    for k in range(i + 1, len(recent_types)):
                        if recent_types[k][0] == pattern[j] and recent_types[k][1] > last_dt:
                            matched += 1
                            last_dt = recent_types[k][1]
                            found = True
                            break
                    if not found:
                        break

                if 1 < matched < len(pattern):
                    # Teilweise durchlaufen
                    stalled_hours = (now - last_dt).total_seconds() / 3600
                    expected_hours = proc["steps"][matched - 1]["avg_duration_hours"] if matched - 1 < len(proc["steps"]) else 24

                    if stalled_hours > expected_hours * 2:
                        stalled.append({
                            "procedure": proc["name"],
                            "completed_steps": matched,
                            "total_steps": len(pattern),
                            "next_expected": pattern[matched] if matched < len(pattern) else None,
                            "stalled_since": last_dt.isoformat(),
                            "stalled_hours": round(stalled_hours, 1),
                            "expected_hours": round(expected_hours, 1),
                        })

        stalled.sort(key=lambda s: s["stalled_hours"], reverse=True)
        return stalled
