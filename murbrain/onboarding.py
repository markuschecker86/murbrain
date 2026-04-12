"""OnboardingWizard — Self-Service, komplett lokal. Kein DSGVO-Risiko."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .graph import BrainGraph, _now
from .models import Episode, EpisodicEdge, Neuron

BANK_FORMATS: dict[str, dict | None] = {
    "erste_bank": {
        "encoding": "utf-8", "delimiter": ";", "date_col": "Buchungsdatum",
        "date_format": "%d.%m.%Y", "amount_col": "Betrag", "decimal_separator": ",",
        "description_col": "Buchungstext",
    },
    "raiffeisen": {
        "encoding": "utf-8", "delimiter": ";", "date_col": "Buchungstag",
        "date_format": "%d.%m.%Y", "amount_col": "Betrag", "decimal_separator": ",",
        "description_col": "Zahlungsgrund",
    },
    "sparkasse": {
        "encoding": "utf-8", "delimiter": ";", "date_col": "Buchungsdatum",
        "date_format": "%d.%m.%Y", "amount_col": "Betrag", "decimal_separator": ",",
        "description_col": "Verwendungszweck",
    },
    "bawag": {
        "encoding": "utf-8", "delimiter": ";", "date_col": "Buchungsdatum",
        "date_format": "%d.%m.%Y", "amount_col": "Betrag", "decimal_separator": ",",
        "description_col": "Zahlungsreferenz",
    },
    "volksbank": {
        "encoding": "utf-8", "delimiter": ";", "date_col": "Buchungsdatum",
        "date_format": "%d.%m.%Y", "amount_col": "Betrag", "decimal_separator": ",",
        "description_col": "Verwendungszweck",
    },
    "auto": None,
}


class OnboardingWizard:
    """Komplett lokales Onboarding — kein DSGVO-Risiko."""

    def __init__(self, brain):
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self.group_id: str = brain.group_id

    def self_service_wizard(self) -> dict:
        """Komplett lokaler Self-Service-Wizard.

        Returns dict mit Steps und Ergebnissen.
        """
        return {
            "steps": [
                {"id": "bank_csv", "label": "Bankauszug importieren", "optional": True,
                 "description": "CSV-Export Ihrer Bank hochladen"},
                {"id": "customer_list", "label": "Kundenliste importieren", "optional": True,
                 "description": "CSV/JSON mit Kunden"},
                {"id": "invoices", "label": "Rechnungen scannen", "optional": True,
                 "description": "PDF-Ordner angeben"},
                {"id": "calendar", "label": "Kalender importieren", "optional": True,
                 "description": "iCal-Datei (.ics)"},
            ],
            "status": "ready",
            "data_stays_local": True,
            "gdpr_compliant": True,
        }

    def import_bank_csv(self, csv_path: str, bank_format: str = "auto") -> int:
        """Bankauszug → Episoden. Erkennt wiederkehrende Zahlungen."""
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"CSV nicht gefunden: {csv_path}")

        fmt = self._resolve_bank_format(csv_path, bank_format)
        if not fmt:
            raise ValueError("Bank-Format konnte nicht erkannt werden")

        encoding = fmt.get("encoding", "utf-8")
        delimiter = fmt.get("delimiter", ";")
        date_col = fmt.get("date_col", "Buchungsdatum")
        date_format = fmt.get("date_format", "%d.%m.%Y")
        amount_col = fmt.get("amount_col", "Betrag")
        decimal_sep = fmt.get("decimal_separator", ",")
        desc_col = fmt.get("description_col", "Buchungstext")

        count = 0
        recurring: dict[str, list[Decimal]] = {}  # Empfänger → Beträge

        with open(csv_path, encoding=encoding, newline="") as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
                # Datum parsen
                date_str = row.get(date_col, "").strip()
                if not date_str:
                    continue
                try:
                    dt = datetime.strptime(date_str, date_format)
                    ref_time = dt.replace(tzinfo=timezone.utc).isoformat()
                except ValueError:
                    ref_time = _now()

                # Betrag als Decimal
                amount_str = row.get(amount_col, "0").strip()
                amount_str = amount_str.replace(decimal_sep, ".").replace(" ", "")
                try:
                    amount = Decimal(amount_str)
                except Exception:
                    continue

                description = row.get(desc_col, "").strip()
                ep_type = "einnahme" if amount > 0 else "ausgabe"

                # Episode erstellen
                content = f"{ep_type.title()}: {abs(amount):.2f}€"
                if description:
                    content += f" — {description}"

                episode = Episode(
                    id=str(uuid.uuid4()),
                    content=content,
                    episode_type=ep_type,
                    source="bank_csv",
                    source_description=os.path.basename(csv_path),
                    reference_time=ref_time,
                    group_id=self.group_id,
                    metadata_json=json.dumps({
                        "amount": str(amount),
                        "description": description,
                        "raw_row": {k: v for k, v in row.items()},
                    }, ensure_ascii=False),
                    intensity=min(float(abs(amount)) / 1000.0, 1.0),
                )
                self.graph.add_episode(episode)
                count += 1

                # Wiederkehrende Zahlungen tracken
                if description:
                    key = self._normalize_payee(description)
                    recurring.setdefault(key, []).append(amount)

        # Wiederkehrende Muster als Neuronen
        for payee, amounts in recurring.items():
            if len(amounts) >= 2 and payee:
                neuron = self.graph.find_neuron(payee, self.group_id)
                if not neuron:
                    neuron = Neuron(
                        id=str(uuid.uuid4()),
                        name=payee,
                        neuron_type="entity",
                        entity_type="organization",
                        group_id=self.group_id,
                        attributes_json=json.dumps({
                            "recurring_payment": True,
                            "avg_amount": str(sum(amounts) / len(amounts)),
                            "payment_count": len(amounts),
                        }, ensure_ascii=False),
                    )
                    self.graph.upsert_neuron(neuron)

        return count

    def import_customer_list(self, file_path: str) -> int:
        """CSV/JSON → Kunden-Neuronen."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Datei nicht gefunden: {file_path}")

        ext = Path(file_path).suffix.lower()
        customers: list[dict] = []

        if ext == ".json":
            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                customers = data
            elif isinstance(data, dict) and "customers" in data:
                customers = data["customers"]

        elif ext == ".csv":
            with open(file_path, encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f, delimiter=";")
                for row in reader:
                    customers.append(dict(row))

        count = 0
        for cust in customers:
            name = cust.get("name") or cust.get("Name") or cust.get("firma") or ""
            if not name:
                continue

            existing = self.graph.find_neuron(name, self.group_id)
            if existing:
                # Attribute ergänzen
                attrs = json.loads(existing.attributes_json)
                attrs.update({k: v for k, v in cust.items() if k.lower() != "name"})
                existing.attributes_json = json.dumps(attrs, ensure_ascii=False)
                self.graph.upsert_neuron(existing)
            else:
                neuron = Neuron(
                    id=str(uuid.uuid4()),
                    name=name,
                    neuron_type="entity",
                    entity_type="person" if cust.get("typ", "").lower() == "person" else "organization",
                    group_id=self.group_id,
                    attributes_json=json.dumps(
                        {k: v for k, v in cust.items() if k.lower() != "name"},
                        ensure_ascii=False,
                    ),
                )
                self.graph.upsert_neuron(neuron)
            count += 1

        return count

    def import_invoices_folder(self, folder_path: str) -> int:
        """PDFs → Text-Extract → Episoden + Neuronen."""
        if not os.path.isdir(folder_path):
            raise NotADirectoryError(f"Ordner nicht gefunden: {folder_path}")

        from .receipt import ReceiptProcessor
        processor = ReceiptProcessor(self.brain)

        count = 0
        for filename in sorted(os.listdir(folder_path)):
            filepath = os.path.join(folder_path, filename)
            if filename.lower().endswith(".pdf"):
                try:
                    result = processor.process_invoice_pdf(filepath)
                    if result.get("content"):
                        count += 1
                except Exception:
                    continue
            elif filename.lower().endswith((".jpg", ".jpeg", ".png")):
                try:
                    result = processor.process_receipt(filepath)
                    if result.get("content"):
                        count += 1
                except Exception:
                    continue

        return count

    def import_calendar(self, ics_path: str) -> int:
        """iCal → Episoden + Pattern-Neuronen."""
        if not os.path.exists(ics_path):
            raise FileNotFoundError(f"iCal nicht gefunden: {ics_path}")

        with open(ics_path, encoding="utf-8") as f:
            content = f.read()

        count = 0
        events = self._parse_ical(content)

        for event in events:
            summary = event.get("summary", "")
            dtstart = event.get("dtstart", "")
            description = event.get("description", "")

            if not summary:
                continue

            ref_time = self._parse_ical_date(dtstart) or _now()

            episode = Episode(
                id=str(uuid.uuid4()),
                content=f"Termin: {summary}" + (f" — {description}" if description else ""),
                episode_type="event",
                source="calendar",
                source_description=os.path.basename(ics_path),
                reference_time=ref_time,
                group_id=self.group_id,
                metadata_json=json.dumps(event, ensure_ascii=False),
                intensity=0.4,
            )
            self.graph.add_episode(episode)
            count += 1

            # Wiederkehrende Termine als Pattern-Neuronen
            if event.get("rrule"):
                neuron = Neuron(
                    id=str(uuid.uuid4()),
                    name=f"Termin: {summary}",
                    neuron_type="pattern",
                    entity_type="event",
                    group_id=self.group_id,
                    attributes_json=json.dumps({
                        "recurring": True,
                        "rrule": event["rrule"],
                    }, ensure_ascii=False),
                )
                self.graph.upsert_neuron(neuron)

        return count

    def generate_day1_briefing(self) -> str:
        """Das erste Briefing nach Onboarding."""
        stats = self.graph.stats(self.group_id)
        neurons = self.graph.get_all_neurons(self.group_id)

        # Kategorien zählen
        categories: dict[str, int] = {}
        for n in neurons:
            categories[n.entity_type] = categories.get(n.entity_type, 0) + 1

        lines = [
            "# Willkommen bei murOS! 🧠",
            "",
            "## Dein Brain auf einen Blick",
            f"- **{stats['neurons']}** Neuronen (Entitäten, Konzepte, Muster)",
            f"- **{stats['synapses']}** Synapsen (Verbindungen)",
            f"- **{stats['episodes']}** Episoden (Ereignisse)",
            f"- **{stats['facts']}** Fakten",
            "",
        ]

        if categories:
            lines.append("## Was dein Brain kennt")
            type_labels = {
                "person": "Personen/Kunden",
                "organization": "Organisationen/Lieferanten",
                "product": "Produkte",
                "tool": "Tools",
                "event": "Termine/Ereignisse",
                "pattern": "Muster",
                "regulatory": "Vorschriften",
                "concept": "Konzepte",
            }
            for etype, count in sorted(categories.items(), key=lambda x: x[1], reverse=True):
                label = type_labels.get(etype, etype.title())
                lines.append(f"- {label}: {count}")

        # Top-Neuronen
        active = sorted(neurons, key=lambda n: n.activation_count, reverse=True)[:5]
        if active and any(n.activation_count > 0 for n in active):
            lines.extend(["", "## Wichtigste Entitäten"])
            for n in active:
                if n.activation_count > 0:
                    lines.append(f"- **{n.name}** ({n.entity_type}, {n.activation_count}x aktiviert)")

        lines.extend([
            "",
            "## Nächste Schritte",
            "1. Nutze das Brain-Widget für schnelle Fragen",
            "2. Buche mit natürlicher Sprache: 'Müller hat 340€ bezahlt'",
            "3. Scanne Belege mit der Kamera",
            "",
            "*Alle Daten bleiben lokal auf deinem Gerät. DSGVO-konform.*",
        ])

        return "\n".join(lines)

    # ── Hilfsfunktionen ──

    def _resolve_bank_format(self, csv_path: str, bank_format: str) -> dict | None:
        """Bank-Format ermitteln (explizit oder Auto-Detect)."""
        if bank_format != "auto" and bank_format in BANK_FORMATS:
            return BANK_FORMATS[bank_format]

        # Auto-Detect: Header lesen
        try:
            with open(csv_path, encoding="utf-8", newline="") as f:
                first_line = f.readline().strip()
        except UnicodeDecodeError:
            with open(csv_path, encoding="latin-1", newline="") as f:
                first_line = f.readline().strip()

        first_lower = first_line.lower()

        for fmt_name, fmt_info in BANK_FORMATS.items():
            if fmt_info is None:
                continue
            date_col = fmt_info.get("date_col", "")
            if date_col.lower() in first_lower:
                return fmt_info

        # Fallback: generisches Format
        return {
            "encoding": "utf-8", "delimiter": ";",
            "date_col": "Buchungsdatum", "date_format": "%d.%m.%Y",
            "amount_col": "Betrag", "decimal_separator": ",",
            "description_col": "Buchungstext",
        }

    def _normalize_payee(self, description: str) -> str:
        """Empfänger-Name aus Beschreibung normalisieren."""
        # Erste paar Wörter als Key
        words = description.split()[:3]
        return " ".join(words).strip()

    def _parse_ical(self, content: str) -> list[dict]:
        """Minimaler iCal-Parser (stdlib only)."""
        events: list[dict] = []
        current: dict | None = None

        for line in content.splitlines():
            line = line.strip()
            if line == "BEGIN:VEVENT":
                current = {}
            elif line == "END:VEVENT" and current is not None:
                events.append(current)
                current = None
            elif current is not None and ":" in line:
                key, _, value = line.partition(":")
                # Handle properties with params like DTSTART;VALUE=DATE:20240101
                key = key.split(";")[0].lower()
                if key == "summary":
                    current["summary"] = value
                elif key == "dtstart":
                    current["dtstart"] = value
                elif key == "dtend":
                    current["dtend"] = value
                elif key == "description":
                    current["description"] = value
                elif key == "rrule":
                    current["rrule"] = value

        return events

    def _parse_ical_date(self, date_str: str) -> str | None:
        """iCal-Datum → ISO."""
        if not date_str:
            return None
        # Format: 20240315T100000Z or 20240315
        date_str = date_str.strip()
        try:
            if "T" in date_str:
                date_str = date_str.rstrip("Z")
                dt = datetime.strptime(date_str[:15], "%Y%m%dT%H%M%S")
            else:
                dt = datetime.strptime(date_str[:8], "%Y%m%d")
            return dt.replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            return None
