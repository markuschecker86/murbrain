"""BusinessHealthMonitor — Betriebsgesundheits-Barometer.

Ampelsystem: Grün/Gelb/Rot für 6 Dimensionen.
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


class BusinessHealthMonitor:
    """Ampelsystem: Grün/Gelb/Rot für 6 Dimensionen."""

    DIMENSIONS = [
        "umsatz", "liquiditaet", "forderungen",
        "compliance", "kunden", "arbeitsbelastung",
    ]

    def __init__(self, graph: "BrainGraph"):
        self.graph = graph

    def get_health_score(self, group_id: str) -> dict:
        """
        Gesamt-Gesundheitsscore mit 6 Dimensionen.
        """
        dimensions = {}
        for dim in self.DIMENSIONS:
            dimensions[dim] = self._evaluate_dimension(dim, group_id)

        # Gesamt-Status: Schlechteste Dimension bestimmt
        statuses = [d["status"] for d in dimensions.values()]
        if "red" in statuses:
            overall = "red"
        elif "yellow" in statuses:
            overall = "yellow"
        else:
            overall = "green"

        # Top-Aktion: Dringendste rote/gelbe Dimension
        top_action = "Alles im grünen Bereich."
        for dim_name, dim_data in dimensions.items():
            if dim_data["status"] == "red":
                top_action = dim_data["detail"]
                break
            if dim_data["status"] == "yellow" and top_action.startswith("Alles"):
                top_action = dim_data["detail"]

        # One-Liner
        red_count = statuses.count("red")
        yellow_count = statuses.count("yellow")
        if red_count > 0:
            one_liner = f"{red_count} kritische(r) Bereich(e), {yellow_count} Warnungen"
        elif yellow_count > 0:
            one_liner = f"{yellow_count} Warnung(en), Rest OK"
        else:
            one_liner = "Alle Bereiche im grünen Bereich"

        return {
            "overall": overall,
            "dimensions": dimensions,
            "top_action": top_action,
            "one_liner": one_liner,
        }

    def get_trend(self, dimension: str, group_id: str, months: int = 6) -> list[dict]:
        """Trend über Zeit für Sparkline-Charts."""
        now = _now()
        trend = []

        for i in range(months - 1, -1, -1):
            month_start = now.replace(day=1) - timedelta(days=30 * i)
            month_end = month_start + timedelta(days=30)

            episodes = self.graph.get_recent_episodes(group_id, limit=2000)
            month_eps = []
            for ep in episodes:
                dt = _parse_dt(ep.reference_time)
                if dt and month_start <= dt < month_end:
                    month_eps.append(ep)

            value = self._dimension_metric(dimension, month_eps)
            trend.append({
                "month": month_start.strftime("%Y-%m"),
                "value": round(value, 2),
            })

        return trend

    def get_widget_state(self, group_id: str) -> dict:
        """Minimaler State für Desktop-Widget."""
        health = self.get_health_score(group_id)

        # Pulse-Speed: red=schnell, yellow=mittel, green=langsam
        pulse_speed = {"red": "fast", "yellow": "medium", "green": "slow"}[health["overall"]]

        # Badge-Count: Anzahl nicht-grüner Dimensionen
        badge_count = sum(
            1 for d in health["dimensions"].values()
            if d["status"] != "green"
        )

        return {
            "color": health["overall"],
            "pulse_speed": pulse_speed,
            "badge_count": badge_count,
            "one_liner": health["one_liner"],
        }

    # ── Dimension Evaluators ──

    def _evaluate_dimension(self, dimension: str, group_id: str) -> dict:
        """Evaluiert eine einzelne Dimension."""
        evaluators = {
            "umsatz": self._eval_umsatz,
            "liquiditaet": self._eval_liquiditaet,
            "forderungen": self._eval_forderungen,
            "compliance": self._eval_compliance,
            "kunden": self._eval_kunden,
            "arbeitsbelastung": self._eval_arbeitsbelastung,
        }
        evaluator = evaluators.get(dimension, self._eval_default)
        return evaluator(group_id)

    def _eval_umsatz(self, group_id: str) -> dict:
        """Umsatz-Gesundheit: Vergleich mit Vormonat/Vorjahr."""
        now = _now()
        episodes = self.graph.get_recent_episodes(group_id, limit=1000)

        current_month = []
        last_month = []
        for ep in episodes:
            if ep.episode_type not in ("invoice", "transaction", "booking"):
                continue
            dt = _parse_dt(ep.reference_time)
            if not dt:
                continue
            meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
            amt = meta.get("amount")
            if amt is None:
                continue
            amt = float(amt)
            if amt <= 0:
                continue

            if dt.month == now.month and dt.year == now.year:
                current_month.append(amt)
            elif (dt.month == now.month - 1 or (now.month == 1 and dt.month == 12)) and \
                 (dt.year == now.year or (now.month == 1 and dt.year == now.year - 1)):
                last_month.append(amt)

        current_total = sum(current_month)
        last_total = sum(last_month)

        if last_total == 0:
            status = "yellow" if current_total == 0 else "green"
            trend = "stabil"
        else:
            change = (current_total - last_total) / last_total
            if change < -0.3:
                status = "red"
                trend = "fallend"
            elif change < -0.1:
                status = "yellow"
                trend = "leicht fallend"
            elif change > 0.1:
                status = "green"
                trend = "steigend"
            else:
                status = "green"
                trend = "stabil"

        return {
            "status": status,
            "detail": f"Umsatz: €{current_total:,.2f} (Vormonat: €{last_total:,.2f})",
            "trend": trend,
        }

    def _eval_liquiditaet(self, group_id: str) -> dict:
        """Liquidität: Einnahmen vs. Ausgaben."""
        now = _now()
        episodes = self.graph.get_recent_episodes(group_id, limit=1000)

        income = 0.0
        expenses = 0.0
        for ep in episodes:
            dt = _parse_dt(ep.reference_time)
            if not dt or dt.month != now.month or dt.year != now.year:
                continue
            meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
            amt = meta.get("amount")
            if amt is None:
                continue
            amt = float(amt)
            if amt > 0:
                income += amt
            else:
                expenses += abs(amt)

        if income == 0 and expenses == 0:
            return {"status": "yellow", "detail": "Keine Finanzdaten vorhanden", "trend": "unbekannt"}

        ratio = income / max(1, expenses)
        if ratio < 0.8:
            status = "red"
        elif ratio < 1.2:
            status = "yellow"
        else:
            status = "green"

        return {
            "status": status,
            "detail": f"Einnahmen/Ausgaben: {ratio:.1f}x (€{income:,.0f} / €{expenses:,.0f})",
            "trend": "positiv" if ratio > 1.0 else "negativ",
        }

    def _eval_forderungen(self, group_id: str) -> dict:
        """Offene Forderungen: Überfällige Zahlungen."""
        all_neurons = self.graph.get_all_neurons(group_id)
        overdue_total = 0.0
        overdue_count = 0
        max_overdue_days = 0

        for neuron in all_neurons:
            facts = self.graph.get_current_facts(neuron.id)
            overdue_fact = next((f for f in facts if f.key == "payment_overdue_days"), None)
            if overdue_fact:
                try:
                    days = int(overdue_fact.value)
                except (ValueError, TypeError):
                    continue
                if days > 0:
                    overdue_count += 1
                    max_overdue_days = max(max_overdue_days, days)
                    amt_fact = next((f for f in facts if f.key == "amount"), None)
                    if amt_fact:
                        try:
                            overdue_total += float(amt_fact.value)
                        except (ValueError, TypeError):
                            pass

        if overdue_count == 0:
            status = "green"
            detail = "Keine überfälligen Forderungen"
        elif max_overdue_days > 30 or overdue_count > 3:
            status = "red"
            detail = f"{overdue_count} überfällige Forderung(en), max. {max_overdue_days} Tage, €{overdue_total:,.2f}"
        else:
            status = "yellow"
            detail = f"{overdue_count} überfällige Forderung(en), max. {max_overdue_days} Tage"

        return {
            "status": status,
            "detail": detail,
            "trend": "verschlechternd" if overdue_count > 0 else "stabil",
        }

    def _eval_compliance(self, group_id: str) -> dict:
        """Compliance: SVS, UVA, Fristen."""
        all_neurons = self.graph.get_all_neurons(group_id)
        issues = []

        for neuron in all_neurons:
            if neuron.entity_type != "regulatory":
                continue
            facts = self.graph.get_current_facts(neuron.id)
            for f in facts:
                if f.key == "ku_grenze_percent":
                    try:
                        pct = float(f.value)
                        if pct >= 95:
                            issues.append(f"KU-Grenze bei {pct:.0f}% — KRITISCH")
                        elif pct >= 85:
                            issues.append(f"KU-Grenze bei {pct:.0f}% — Warnung")
                    except (ValueError, TypeError):
                        pass
                if f.key == "deadline_missed" and f.value.lower() in ("true", "1", "ja"):
                    issues.append(f"Frist verpasst: {neuron.name}")

        if not issues:
            return {"status": "green", "detail": "Alle Fristen eingehalten", "trend": "stabil"}

        critical = any("KRITISCH" in i or "verpasst" in i for i in issues)
        return {
            "status": "red" if critical else "yellow",
            "detail": "; ".join(issues[:3]),
            "trend": "kritisch" if critical else "beobachten",
        }

    def _eval_kunden(self, group_id: str) -> dict:
        """Kundensituation: Neue vs. verlorene Kunden."""
        now = _now()
        episodes = self.graph.get_recent_episodes(group_id, limit=500)

        new_customers = 0
        lost_customers = 0
        for ep in episodes:
            dt = _parse_dt(ep.reference_time)
            if not dt:
                continue
            age_days = (now - dt).days
            if age_days > 90:
                continue
            if ep.episode_type == "new_customer":
                new_customers += 1
            elif ep.episode_type == "customer_lost":
                lost_customers += 1

        net = new_customers - lost_customers
        if lost_customers > new_customers and lost_customers > 0:
            status = "red"
            trend = "schrumpfend"
        elif lost_customers > 0:
            status = "yellow"
            trend = "leicht rückläufig"
        else:
            status = "green"
            trend = "wachsend" if new_customers > 0 else "stabil"

        return {
            "status": status,
            "detail": f"Kunden (90 Tage): +{new_customers} neu, -{lost_customers} verloren (netto: {net:+d})",
            "trend": trend,
        }

    def _eval_arbeitsbelastung(self, group_id: str) -> dict:
        """Arbeitsbelastung: Episode-Frequenz als Proxy."""
        now = _now()
        episodes = self.graph.get_recent_episodes(group_id, limit=500)

        week_count = 0
        month_count = 0
        for ep in episodes:
            dt = _parse_dt(ep.reference_time)
            if not dt:
                continue
            age_days = (now - dt).days
            if age_days <= 7:
                week_count += 1
            if age_days <= 30:
                month_count += 1

        weekly_avg = month_count / 4 if month_count > 0 else 0

        if weekly_avg > 0 and week_count > weekly_avg * 1.5:
            status = "yellow"
            trend = "hoch"
        elif weekly_avg > 0 and week_count > weekly_avg * 2:
            status = "red"
            trend = "überlastet"
        else:
            status = "green"
            trend = "normal"

        return {
            "status": status,
            "detail": f"Diese Woche: {week_count} Events (Schnitt: {weekly_avg:.0f}/Woche)",
            "trend": trend,
        }

    def _eval_default(self, group_id: str) -> dict:
        return {"status": "green", "detail": "Keine Daten", "trend": "unbekannt"}

    def _dimension_metric(self, dimension: str, episodes: list) -> float:
        """Metrischer Wert einer Dimension für Trend-Charts."""
        if dimension == "umsatz":
            total = 0.0
            for ep in episodes:
                if ep.episode_type in ("invoice", "transaction"):
                    meta = json.loads(ep.metadata_json) if ep.metadata_json else {}
                    amt = meta.get("amount")
                    if amt is not None:
                        total += abs(float(amt))
            return total
        return float(len(episodes))
