"""RelationshipIntelligence — Beziehungs-Intelligenz.

DSGVO-CONSTRAINT: NUR aus expliziten User-Daten.
KEINE Inferenz über personenbezogene Daten.
KEINE automatisierte Profilbildung.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from .graph import BrainGraph, _now
from .models import Neuron


class RelationshipIntelligence:
    """Beziehungs-Analyse basierend NUR auf expliziten User-Daten."""

    def __init__(self, graph: BrainGraph):
        self.graph = graph

    def get_customer_network(self, group_id: str) -> dict:
        """Netzwerk aus: Rechnungen, manuelle Notizen, Geschäftsadressen.

        NICHT aus Inferenz. Nur explizite Daten.
        """
        customers = self.graph.get_neurons_by_type("person", group_id)
        customers += self.graph.get_neurons_by_type("organization", group_id)

        nodes: list[dict] = []
        edges: list[dict] = []
        seen_edges: set[tuple[str, str]] = set()

        for customer in customers:
            if customer.sensitive:
                continue

            node: dict = {
                "id": customer.id,
                "name": customer.name,
                "type": customer.entity_type,
                "activation": customer.activation,
            }

            # Fakten (nur nicht-sensible)
            facts = self.graph.get_current_facts(customer.id)
            node["facts"] = {f.key: f.value for f in facts if not f.key.startswith("_")}

            nodes.append(node)

            # Synapsen als Kanten
            for syn in self.graph.get_synapses_from(customer.id):
                target = self.graph.get_neuron(syn.target_id)
                if target and not target.sensitive:
                    pair = (min(customer.id, target.id), max(customer.id, target.id))
                    if pair not in seen_edges:
                        seen_edges.add(pair)
                        edges.append({
                            "source": customer.id,
                            "target": target.id,
                            "weight": syn.weight,
                            "relation": syn.relation_type,
                        })

        return {
            "nodes": nodes,
            "edges": edges,
            "total_customers": len(nodes),
            "data_source": "explicit_only",
            "gdpr_note": "Netzwerk basiert ausschließlich auf expliziten Nutzerdaten",
        }

    def get_customer_value_ranking(self, group_id: str) -> list[dict]:
        """Umsatz + Empfehlungen (NUR wenn notiert) + Zahlungsmoral + Regelmäßigkeit."""
        customers = self.graph.get_neurons_by_type("person", group_id)
        customers += self.graph.get_neurons_by_type("organization", group_id)

        rankings: list[dict] = []

        for customer in customers:
            if customer.sensitive:
                continue

            score = Decimal("0")
            details: dict = {"name": customer.name, "id": customer.id, "factors": {}}

            # 1. Umsatz aus Episoden
            episodes = self.graph.get_episodes_for_neuron(customer.id, limit=100)
            total_revenue = Decimal("0")
            payment_count = 0
            last_activity = ""

            for ep in episodes:
                meta = json.loads(ep.metadata_json)
                amount_str = meta.get("amount", "0")
                try:
                    amount = Decimal(amount_str)
                except Exception:
                    amount = Decimal("0")

                if ep.episode_type in ("einnahme", "zahlungseingang"):
                    total_revenue += abs(amount)
                    payment_count += 1

                if ep.reference_time > last_activity:
                    last_activity = ep.reference_time

            details["factors"]["revenue"] = str(total_revenue)
            details["factors"]["payment_count"] = payment_count
            details["factors"]["last_activity"] = last_activity

            # Score: Umsatz normalisiert
            if total_revenue > 0:
                score += min(total_revenue / Decimal("1000"), Decimal("50"))

            # 2. Empfehlungen (NUR wenn als Fakt notiert)
            facts = self.graph.get_current_facts(customer.id)
            for f in facts:
                if f.key in ("empfehlung", "referral", "empfohlen_von"):
                    score += Decimal("10")
                    details["factors"]["referral"] = f.value

            # 3. Zahlungsmoral (NUR wenn notiert)
            for f in facts:
                if f.key in ("zahlungsmoral", "payment_rating"):
                    try:
                        rating = Decimal(f.value)
                        score += rating * Decimal("5")
                        details["factors"]["payment_rating"] = f.value
                    except Exception:
                        pass

            # 4. Regelmäßigkeit
            if payment_count >= 3:
                score += Decimal("15")
                details["factors"]["regular"] = True

            details["score"] = str(score)
            details["activation_count"] = customer.activation_count
            rankings.append(details)

        # Sortieren nach Score
        rankings.sort(key=lambda x: Decimal(x["score"]), reverse=True)
        return rankings

    def detect_churn_risk(self, group_id: str) -> list[dict]:
        """Kunden die weniger bestellen als gewöhnlich."""
        customers = self.graph.get_neurons_by_type("person", group_id)
        customers += self.graph.get_neurons_by_type("organization", group_id)

        at_risk: list[dict] = []
        now = datetime.now(timezone.utc)

        for customer in customers:
            if customer.sensitive:
                continue

            episodes = self.graph.get_episodes_for_neuron(customer.id, limit=50)
            if len(episodes) < 2:
                continue

            # Zeitliche Verteilung analysieren
            revenue_episodes = [
                ep for ep in episodes
                if ep.episode_type in ("einnahme", "zahlungseingang")
            ]

            if len(revenue_episodes) < 2:
                continue

            # Durchschnittlicher Abstand
            dates: list[datetime] = []
            for ep in revenue_episodes:
                try:
                    dt = datetime.fromisoformat(ep.reference_time.replace("Z", "+00:00"))
                    dates.append(dt)
                except ValueError:
                    continue

            if len(dates) < 2:
                continue

            dates.sort()
            intervals = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]
            avg_interval = sum(intervals) / len(intervals) if intervals else 0

            # Letzter Kontakt
            last_date = dates[-1]
            days_since_last = (now - last_date).days

            # Risiko: > 2x durchschnittliches Intervall
            if avg_interval > 0 and days_since_last > avg_interval * 2:
                at_risk.append({
                    "customer": customer.name,
                    "customer_id": customer.id,
                    "avg_interval_days": round(avg_interval),
                    "days_since_last": days_since_last,
                    "risk_level": "high" if days_since_last > avg_interval * 3 else "medium",
                    "last_activity": last_date.isoformat(),
                    "total_transactions": len(revenue_episodes),
                })

        # Nach Risiko sortieren
        at_risk.sort(key=lambda x: x["days_since_last"], reverse=True)
        return at_risk

    def suggest_cross_sell(self, group_id: str) -> list[dict]:
        """Basierend auf eigenen Auftragsdaten, keine externen Daten."""
        suggestions: list[dict] = []

        # Kategorien pro Kunde sammeln
        customers = self.graph.get_neurons_by_type("person", group_id)
        customers += self.graph.get_neurons_by_type("organization", group_id)

        category_customers: dict[str, set[str]] = defaultdict(set)
        customer_categories: dict[str, set[str]] = defaultdict(set)

        for customer in customers:
            if customer.sensitive:
                continue
            episodes = self.graph.get_episodes_for_neuron(customer.id, limit=50)
            for ep in episodes:
                meta = json.loads(ep.metadata_json)
                cat = meta.get("category")
                if cat:
                    category_customers[cat].add(customer.name)
                    customer_categories[customer.name].add(cat)

        # Cross-Sell: Kunden mit ähnlichem Profil kaufen auch X
        for customer in customers:
            if customer.sensitive or customer.name not in customer_categories:
                continue

            my_cats = customer_categories[customer.name]
            potential_cats: dict[str, int] = defaultdict(int)

            for cat in my_cats:
                for other_customer in category_customers[cat]:
                    if other_customer == customer.name:
                        continue
                    for other_cat in customer_categories[other_customer]:
                        if other_cat not in my_cats:
                            potential_cats[other_cat] += 1

            for cat, count in sorted(potential_cats.items(), key=lambda x: x[1], reverse=True)[:3]:
                if count >= 2:  # Mindestens 2 ähnliche Kunden
                    suggestions.append({
                        "customer": customer.name,
                        "suggested_category": cat,
                        "confidence": min(count / 5.0, 1.0),
                        "reason": f"{count} ähnliche Kunden kaufen auch in '{cat}'",
                        "data_source": "own_sales_data_only",
                    })

        return suggestions
