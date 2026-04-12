"""NaturalBookingEngine — Natürlichsprachliche Buchung."""

from __future__ import annotations

import json
import re
import uuid
from decimal import Decimal, InvalidOperation

from .graph import BrainGraph, _now
from .models import Episode, EpisodicEdge, Neuron

BOOKING_PATTERNS: list[dict] = [
    {
        "pattern": r"rechnung\s+(?:an|für)\s+(\S+(?:\s+\S+)?)\s+.*?(\d+[\.,]?\d*)\s*(?:€|euro)",
        "type": "einnahme",
        "extract": ["customer", "amount"],
    },
    {
        "pattern": r"(\S+(?:\s+\S+)?)\s+hat\s+(?:bezahlt|überwiesen|gezahlt).*?(\d+[\.,]?\d*)",
        "type": "zahlungseingang",
        "extract": ["customer", "amount"],
    },
    {
        "pattern": r"(?:dem|der)\s+(\S+(?:\s+\S+)?)\s+.*?(\d+[\.,]?\d*)\s*(?:€|euro).*?(?:geliefert|verkauft|berechnet)",
        "type": "einnahme",
        "extract": ["customer", "amount"],
    },
    {
        "pattern": r"(?:gekauft|bestellt|bezahlt)\s+(?:bei|von)\s+(\S+(?:\s+\S+)?).*?(\d+[\.,]?\d*)",
        "type": "ausgabe",
        "extract": ["supplier", "amount"],
    },
    {
        "pattern": r"tank.*?(\d+[\.,]?\d*)",
        "type": "ausgabe",
        "category": "Kfz-Betriebskosten",
        "extract": ["amount"],
    },
    {
        "pattern": r"(?:büro|miete).*?(\d+[\.,]?\d*)",
        "type": "ausgabe",
        "category": "Raumkosten",
        "extract": ["amount"],
    },
    {
        "pattern": r"(\S+(?:\s+\S+)?)\s+.*?(\d+[\.,]?\d*)\s*(?:€|euro)\s*.*?(?:material|geliefert|verkauft)",
        "type": "einnahme",
        "extract": ["customer", "amount"],
    },
    # Generisches Muster: "Betrag an/von Person"
    {
        "pattern": r"(\d+[\.,]?\d*)\s*(?:€|euro)\s+(?:an|für)\s+(\S+(?:\s+\S+)?)",
        "type": "ausgabe",
        "extract": ["amount", "supplier"],
    },
    {
        "pattern": r"(\d+[\.,]?\d*)\s*(?:€|euro)\s+(?:von|durch)\s+(\S+(?:\s+\S+)?)",
        "type": "einnahme",
        "extract": ["amount", "customer"],
    },
]


class NaturalBookingEngine:
    """Natürlichsprachliche Buchungseingabe."""

    def __init__(self, brain):
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self.group_id: str = brain.group_id

    def parse_natural_input(self, text: str) -> dict | None:
        """Pattern-Match → Entity Resolution → Kategorie-Vorschlag → Buchungssatz."""
        text_lower = text.lower().strip()

        for bp in BOOKING_PATTERNS:
            match = re.search(bp["pattern"], text_lower, re.IGNORECASE)
            if not match:
                continue

            result: dict = {
                "type": bp["type"],
                "raw_input": text,
                "matched_pattern": bp["pattern"],
            }

            # Werte extrahieren
            groups = match.groups()
            extract_fields = bp["extract"]

            for i, field_name in enumerate(extract_fields):
                if i < len(groups):
                    value = groups[i].strip()
                    if field_name == "amount":
                        result["amount"] = self._parse_amount(value)
                    elif field_name in ("customer", "supplier"):
                        result[field_name] = self._resolve_entity(value)

            # Feste Kategorie aus Pattern
            if "category" in bp:
                result["category"] = bp["category"]
            elif "category" not in result:
                result["category"] = self._suggest_category(result)

            # USt-Handling
            if "brutto" in text_lower or "inkl" in text_lower:
                result["tax_mode"] = "brutto"
            elif "netto" in text_lower or "exkl" in text_lower:
                result["tax_mode"] = "netto"
            else:
                result["tax_mode"] = "brutto"  # Default AT

            # Booking-Satz generieren
            result["booking"] = self._generate_booking(result)

            return result

        return None

    def interactive_booking(self, text: str) -> list[str]:
        """Rückfragen wenn unklar."""
        result = self.parse_natural_input(text)
        questions: list[str] = []

        if result is None:
            questions.append("Ich konnte die Buchung nicht verstehen. Bitte formuliere um, z.B.:")
            questions.append("  'Rechnung an Müller über 340 Euro'")
            questions.append("  'Bei OBI Material gekauft um 89,90'")
            return questions

        if not result.get("amount"):
            questions.append("Wie hoch ist der Betrag?")

        if result["type"] == "einnahme" and not result.get("customer"):
            questions.append("Wer ist der Kunde?")
        elif result["type"] == "ausgabe" and not result.get("supplier"):
            questions.append("Bei wem wurde eingekauft?")

        if "tax_mode" not in result or result.get("amount", Decimal("0")) > Decimal("500"):
            questions.append("Brutto oder Netto?")

        if not result.get("category"):
            questions.append("Welche Kategorie? (z.B. Material, Büro, Kfz)")

        if not questions:
            # Alles klar → Bestätigung
            booking = result.get("booking", {})
            questions.append(
                f"Buchung: {booking.get('type', '?')} — "
                f"{booking.get('entity', '?')} — "
                f"{booking.get('amount', '?')}€ — "
                f"{booking.get('category', '?')}"
            )
            questions.append("Soll ich buchen? (ja/nein)")

        return questions

    def book(self, booking_data: dict) -> Episode:
        """Buchung als Episode im Brain speichern."""
        now = _now()
        booking = booking_data.get("booking", booking_data)

        entity_name = booking.get("entity") or booking.get("customer") or booking.get("supplier", "Unbekannt")
        amount = booking.get("amount", Decimal("0"))
        category = booking.get("category", "Sonstige")
        booking_type = booking.get("type", "ausgabe")

        content = f"{booking_type.title()}: {entity_name} — {amount}€ ({category})"

        episode = Episode(
            id=str(uuid.uuid4()),
            content=content,
            episode_type=booking_type,
            source="natural_booking",
            reference_time=now,
            group_id=self.group_id,
            metadata_json=json.dumps({
                "amount": str(amount),
                "entity": entity_name,
                "category": category,
                "tax_mode": booking.get("tax_mode", "brutto"),
                "raw_input": booking_data.get("raw_input", ""),
            }, ensure_ascii=False),
            intensity=min(float(amount) / 1000.0, 1.0),
        )
        self.graph.add_episode(episode)

        # Entity-Neuron verknüpfen
        entity_neuron = self.graph.find_neuron(entity_name, self.group_id)
        if entity_neuron:
            self.graph.add_episodic_edge(EpisodicEdge(
                episode_id=episode.id,
                neuron_id=entity_neuron.id,
                role="subject",
            ))
            # Aktivierung erhöhen
            self.brain.network.activate([entity_neuron.id], initial_activation=0.5)

        return episode

    # ── Hilfsfunktionen ──

    def _parse_amount(self, text: str) -> Decimal:
        """Text → Decimal Betrag."""
        cleaned = text.strip().replace("€", "").replace("euro", "").replace(" ", "")
        cleaned = cleaned.replace(",", ".")
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return Decimal("0")

    def _resolve_entity(self, name: str) -> str:
        """Entity Resolution: Bekannter Name im Brain?"""
        # Bereinigen
        name = name.strip().rstrip(".,;:")

        # Im Brain suchen
        neuron = self.graph.find_neuron(name, self.group_id)
        if neuron:
            return neuron.name  # Kanonischer Name

        # Titel-Case
        return name.title()

    def _suggest_category(self, result: dict) -> str:
        """Kategorie aus Brain-Mustern vorschlagen."""
        entity = result.get("customer") or result.get("supplier", "")

        if entity:
            # Letzte Buchungen für diese Entity prüfen
            neuron = self.graph.find_neuron(entity, self.group_id)
            if neuron:
                episodes = self.graph.get_episodes_for_neuron(neuron.id, limit=5)
                for ep in episodes:
                    meta = json.loads(ep.metadata_json)
                    cat = meta.get("category")
                    if cat:
                        return cat

        if result["type"] == "einnahme":
            return "Erlöse"

        return "Sonstige Betriebsausgaben"

    def _generate_booking(self, result: dict) -> dict:
        """Buchungssatz aus geparsten Daten."""
        entity = result.get("customer") or result.get("supplier", "Unbekannt")
        amount = result.get("amount", Decimal("0"))
        category = result.get("category", "Sonstige")

        booking: dict = {
            "type": result["type"],
            "entity": entity,
            "amount": str(amount),
            "category": category,
            "tax_mode": result.get("tax_mode", "brutto"),
            "timestamp": _now(),
        }

        # USt berechnen (Kleinunternehmerregelung beachten)
        if result.get("tax_mode") == "brutto" and amount > 0:
            # Standard 20% USt in AT
            netto = amount / Decimal("1.20")
            ust = amount - netto
            booking["netto"] = str(netto.quantize(Decimal("0.01")))
            booking["ust"] = str(ust.quantize(Decimal("0.01")))
            booking["ust_rate"] = "20"

        return booking
