"""EntityExtractor — Entity/Relationship Extraction (Regex-basiert, stdlib only)."""

from __future__ import annotations

import json
import re
from typing import Optional

from .models import ExtractionResult, Neuron
from .graph import _levenshtein


# Tech-Terms
_TECH_TERMS = {
    "python", "fastapi", "react", "docker", "kubernetes", "postgresql", "postgres",
    "sqlite", "redis", "nginx", "linux", "git", "github", "typescript", "javascript",
    "node", "vue", "angular", "django", "flask", "textual", "tmux", "ansible",
    "terraform", "grafana", "prometheus", "elasticsearch", "mongodb",
}

# AT Business-Terms
_AT_TERMS = {
    "svs": "regulatory", "ear": "regulatory", "wko": "organization",
    "finanzonline": "regulatory", "rksv": "regulatory", "uva": "regulatory",
    "dsgvo": "regulatory", "est": "regulatory", "ust": "regulatory",
    "einkommensteuer": "regulatory", "umsatzsteuer": "regulatory",
    "kleinunternehmerregelung": "regulatory", "finanzamt": "organization",
    "wirtschaftskammer": "organization", "sozialversicherung": "regulatory",
    "gewerbeschein": "regulatory", "gmbh": "organization", "e.u.": "organization",
    "kg": "organization", "og": "organization", "gwg": "regulatory",
    "betriebsausgabe": "regulatory", "abschreibung": "regulatory",
    "pauschalierung": "regulatory", "vorauszahlung": "regulatory",
    "gewinnfreibetrag": "regulatory",
}


class EntityExtractor:
    """Regex/Pattern-basierte Entity-Extraction (stdlib only)."""

    def __init__(self, groq_api_key: str | None = None):
        self.groq_api_key = groq_api_key

    def extract(self, text: str, existing_neurons: list[Neuron] | None = None) -> ExtractionResult:
        """Extrahiert Entities, Relationships und Fakten aus Text."""
        result = self.extract_with_patterns(text)

        # Entity Resolution gegen existierende Neuronen
        if existing_neurons:
            resolved = []
            for ent in result.entities:
                match = self.resolve_entity(ent["name"], ent.get("type", "concept"), existing_neurons)
                if match:
                    ent["resolved_id"] = match.id
                    ent["resolved_name"] = match.name
                resolved.append(ent)
            result.entities = resolved

        return result

    def extract_with_patterns(self, text: str) -> ExtractionResult:
        """Regex-basierte Extraction."""
        entities: list[dict] = []
        relationships: list[dict] = []
        facts: list[dict] = []
        decisions: list[dict] = []
        seen_names: set[str] = set()

        def add_entity(name: str, etype: str, ent_type: str = "concept"):
            key = name.lower()
            if key not in seen_names and len(name) > 1:
                seen_names.add(key)
                entities.append({"name": name, "type": etype, "entity_type": ent_type, "aliases": []})

        # CamelCase → Projekte/Tools
        for m in re.finditer(r"\b([A-Z][a-z]+(?:[A-Z][a-z]+)+)\b", text):
            add_entity(m.group(1), "entity", "project")

        # Tech-Terms
        for term in _TECH_TERMS:
            if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE):
                add_entity(term.capitalize() if term[0].islower() else term, "entity", "tool")

        # AT Business-Terms
        text_lower = text.lower()
        for term, ent_type in _AT_TERMS.items():
            if term in text_lower:
                # Original-Casing finden
                match = re.search(re.escape(term), text, re.IGNORECASE)
                if match:
                    add_entity(match.group(0), "entity", ent_type)

        # Named Entities: "Herr/Frau [Name]"
        for m in re.finditer(r"\b(?:Herr|Frau|Hr\.|Fr\.)\s+([A-ZÄÖÜ][a-zäöüß]+(?:\s+[A-ZÄÖÜ][a-zäöüß]+)?)", text):
            add_entity(m.group(1), "entity", "person")

        # Firmennamen: "[Name] GmbH/e.U./KG"
        for m in re.finditer(r"\b([A-ZÄÖÜ][a-zäöüß]+(?:\s+[A-ZÄÖÜ][a-zäöüß]+)*)\s+(?:GmbH|e\.U\.|KG|OG|AG)\b", text):
            add_entity(m.group(0), "entity", "organization")

        # Einfache Eigennamen (Großbuchstabe am Satzanfang ignorieren)
        for m in re.finditer(r"(?:an|von|bei|für|über|mit|Kunde|Lieferant|Firma)\s+([A-ZÄÖÜ][a-zäöüß]+(?:\s+[A-ZÄÖÜ][a-zäöüß]+)?)", text):
            name = m.group(1)
            if name.lower() not in _TECH_TERMS and name.lower() not in _AT_TERMS and name not in ("Euro", "Rechnung", "Bestellung"):
                add_entity(name, "entity", "person")

        # Geldbeträge: €X.XXX,XX oder X Euro
        for m in re.finditer(r"(?:€\s*|EUR\s*)(\d[\d.,]*)|(\d[\d.,]*)\s*(?:€|Euro|EUR)", text):
            amount = m.group(1) or m.group(2)
            facts.append({"entity": None, "key": "betrag", "value": amount.strip()})

        # Decision Patterns
        for m in re.finditer(r"(?:verwende|nutze|setze\s+auf)\s+(\S+)\s+(?:weil|da|wegen)\s+(.+?)(?:\.|$)", text, re.IGNORECASE):
            decisions.append({"choice": m.group(1), "reason": m.group(2).strip(), "alternative": ""})
        for m in re.finditer(r"(\S+)\s+statt\s+(\S+)", text, re.IGNORECASE):
            decisions.append({"choice": m.group(1), "reason": "", "alternative": m.group(2)})

        # Relationships zwischen gefundenen Entities
        entity_names = [e["name"] for e in entities]
        if len(entity_names) >= 2:
            for i, a in enumerate(entity_names):
                for b in entity_names[i + 1:]:
                    relationships.append({"source": a, "target": b, "type": "associated"})

        return ExtractionResult(
            entities=entities,
            relationships=relationships,
            facts=facts,
            decisions=decisions,
        )

    def resolve_entity(self, name: str, entity_type: str, existing: list[Neuron]) -> Neuron | None:
        """Entity Resolution: Exakt → Alias → Levenshtein."""
        name_lower = name.lower()

        # 1. Exakter Match
        for n in existing:
            if n.name.lower() == name_lower:
                return n

        # 2. Alias-Match
        for n in existing:
            aliases = json.loads(n.aliases_json) if n.aliases_json else []
            for alias in aliases:
                if alias.lower() == name_lower:
                    return n

        # 3. Levenshtein
        threshold = 2 if len(name) <= 6 else 3
        best, best_dist = None, threshold + 1
        for n in existing:
            dist = _levenshtein(name_lower, n.name.lower())
            if dist < best_dist:
                best, best_dist = n, dist
        if best_dist <= threshold:
            return best

        return None
