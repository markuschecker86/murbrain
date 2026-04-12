"""SeasonalBrain — Saison-Gehirn.

Lernt monatliche/quartalsweise Muster, vergleicht mit Vorjahr,
erstellt saisonale Prognosen und Erinnerungen.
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


_MONTH_NAMES = [
    "", "Jänner", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]


class SeasonalBrain:
    def __init__(self, graph: "BrainGraph"):
        self.graph = graph

    def learn_seasonal_pattern(self, group_id: str) -> list[dict]:
        """
        Monatliche/quartalsweise Muster aus Episoden.
        Vergleicht gleiche Monate über Jahre.
        """
        episodes = self.graph.get_recent_episodes(group_id, limit=2000)
        if not episodes:
            return []

        # Episoden nach (Monat, episode_type) gruppieren
        monthly: dict[tuple[int, str], list[dict]] = defaultdict(list)
        for ep in episodes:
            dt = _parse_dt(ep.reference_time)
            if not dt:
                continue
            meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
            amount = meta.get("amount")
            monthly[(dt.month, ep.episode_type)].append({
                "year": dt.year,
                "month": dt.month,
                "amount": float(amount) if amount is not None else None,
                "dt": dt,
            })

        patterns = []
        for (month, etype), entries in monthly.items():
            years = set(e["year"] for e in entries)
            if len(years) < 2:
                continue  # Brauchen min. 2 Jahre für saisonales Muster

            # Durchschnittliche Anzahl pro Auftreten
            yearly_counts = defaultdict(int)
            yearly_amounts = defaultdict(float)
            for e in entries:
                yearly_counts[e["year"]] += 1
                if e["amount"] is not None:
                    yearly_amounts[e["year"]] += e["amount"]

            avg_count = sum(yearly_counts.values()) / len(yearly_counts)
            amounts_available = [v for v in yearly_amounts.values() if v != 0]
            avg_amount = sum(amounts_available) / len(amounts_available) if amounts_available else None

            # Faktor gegenüber Gesamtdurchschnitt
            total_monthly = defaultdict(int)
            for ep in episodes:
                dt2 = _parse_dt(ep.reference_time)
                if dt2 and ep.episode_type == etype:
                    total_monthly[dt2.month] += 1
            overall_avg = sum(total_monthly.values()) / max(1, len(total_monthly))
            factor = avg_count / overall_avg if overall_avg > 0 else 1.0

            confidence = min(1.0, len(years) / 3)
            patterns.append({
                "name": f"{etype} im {_MONTH_NAMES[month]}",
                "months": [month],
                "episode_type": etype,
                "metric": "count",
                "avg_count": round(avg_count, 1),
                "avg_amount": round(avg_amount, 2) if avg_amount is not None else None,
                "factor": round(factor, 2),
                "confidence": round(confidence, 2),
                "years_observed": sorted(years),
            })

        patterns.sort(key=lambda p: abs(p["factor"] - 1.0), reverse=True)
        return patterns

    def compare_to_last_year(self, group_id: str, metric: str | None = None) -> dict:
        """
        Aktueller Monat vs. gleicher Monat Vorjahr.
        """
        now = _now()
        current_month = now.month
        current_year = now.year
        last_year = current_year - 1

        episodes = self.graph.get_recent_episodes(group_id, limit=2000)

        def _filter_month(eps: list, year: int, month: int):
            result = []
            for ep in eps:
                dt = _parse_dt(ep.reference_time)
                if dt and dt.year == year and dt.month == month:
                    if metric is None or ep.episode_type == metric:
                        result.append(ep)
            return result

        current_eps = _filter_month(episodes, current_year, current_month)
        last_year_eps = _filter_month(episodes, last_year, current_month)

        def _sum_amounts(eps):
            total = 0.0
            for ep in eps:
                meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
                amt = meta.get("amount")
                if amt is not None:
                    total += float(amt)
            return total

        current_amount = _sum_amounts(current_eps)
        last_year_amount = _sum_amounts(last_year_eps)

        if last_year_amount != 0:
            change_pct = ((current_amount - last_year_amount) / abs(last_year_amount)) * 100
        else:
            change_pct = 0.0 if current_amount == 0 else 100.0

        # Status bestimmen
        if abs(change_pct) < 10:
            status = "stabil"
        elif change_pct > 0:
            status = "wachsend"
        else:
            status = "rückläufig"

        month_name = _MONTH_NAMES[current_month]
        insight = f"{month_name} {current_year}: {len(current_eps)} Events"
        if last_year_eps:
            insight += f" vs. {len(last_year_eps)} im Vorjahr ({change_pct:+.1f}%)"
        else:
            insight += " (keine Vorjahresdaten)"

        return {
            "month": current_month,
            "month_name": month_name,
            "current_year": current_year,
            "current_count": len(current_eps),
            "current_amount": round(current_amount, 2),
            "last_year_count": len(last_year_eps),
            "last_year_amount": round(last_year_amount, 2),
            "change_percent": round(change_pct, 1),
            "status": status,
            "insight": insight,
        }

    def predict_next_months(self, group_id: str, months_ahead: int = 3) -> list[dict]:
        """Saisonale Prognose basierend auf Vorjahres-Daten."""
        now = _now()
        episodes = self.graph.get_recent_episodes(group_id, limit=2000)

        predictions = []
        for i in range(1, months_ahead + 1):
            target_month = ((now.month - 1 + i) % 12) + 1
            target_year = now.year + ((now.month - 1 + i) // 12)

            # Gleicher Monat in vergangenen Jahren
            month_data = []
            for ep in episodes:
                dt = _parse_dt(ep.reference_time)
                if dt and dt.month == target_month and dt.year < target_year:
                    meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
                    amt = meta.get("amount")
                    if amt is not None:
                        month_data.append({"year": dt.year, "amount": float(amt)})

            if not month_data:
                predictions.append({
                    "month": target_month,
                    "month_name": _MONTH_NAMES[target_month],
                    "year": target_year,
                    "predicted_amount": None,
                    "confidence": 0.0,
                    "note": "Keine historischen Daten",
                })
                continue

            # Gruppiere nach Jahr, summiere
            yearly = defaultdict(float)
            for d in month_data:
                yearly[d["year"]] += d["amount"]

            amounts = list(yearly.values())
            avg = sum(amounts) / len(amounts)
            confidence = min(1.0, len(yearly) / 3)

            # Trend: steigend/fallend?
            years_sorted = sorted(yearly.keys())
            note = f"Basierend auf {len(yearly)} Vorjahre(n)"
            if len(years_sorted) >= 2:
                last = yearly[years_sorted[-1]]
                prev = yearly[years_sorted[-2]]
                if last > prev * 1.1:
                    note += ", Trend steigend"
                elif last < prev * 0.9:
                    note += ", Trend fallend"

            predictions.append({
                "month": target_month,
                "month_name": _MONTH_NAMES[target_month],
                "year": target_year,
                "predicted_amount": round(avg, 2),
                "confidence": round(confidence, 2),
                "note": note,
            })

        return predictions

    def get_seasonal_reminders(self, group_id: str) -> list[dict]:
        """Erinnerungen basierend auf Vorjahres-Patterns."""
        now = _now()
        reminders = []

        # Nächste 30 Tage durchsuchen
        episodes = self.graph.get_recent_episodes(group_id, limit=2000)

        for days_ahead in range(1, 31):
            check_date = now + timedelta(days=days_ahead)
            check_month = check_date.month
            check_day = check_date.day

            # Events vom gleichen Tag/Monat letztes Jahr
            for ep in episodes:
                dt = _parse_dt(ep.reference_time)
                if not dt:
                    continue
                if dt.month == check_month and dt.day == check_day and dt.year < check_date.year:
                    meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
                    reminder_text = f"Vorjahr {dt.year}: {ep.episode_type}"
                    if meta.get("description"):
                        reminder_text += f" — {meta['description']}"
                    elif ep.content:
                        reminder_text += f" — {ep.content[:80]}"

                    reminders.append({
                        "date": check_date.strftime("%Y-%m-%d"),
                        "days_until": days_ahead,
                        "reminder": reminder_text,
                        "episode_type": ep.episode_type,
                        "source_episode_id": ep.id,
                    })

        # Deduplizieren nach Datum+Typ
        seen = set()
        unique = []
        for r in reminders:
            key = (r["date"], r["episode_type"])
            if key not in seen:
                seen.add(key)
                unique.append(r)

        unique.sort(key=lambda r: r["days_until"])
        return unique
