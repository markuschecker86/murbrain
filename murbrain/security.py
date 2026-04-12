"""BrainSecurity — Encryption, DSGVO, Sensitive Data Protection."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from .graph import BrainGraph, _now
from .models import Neuron


class BrainSecurity:
    """Sicherheit und Datenschutz für MurBrain.

    DSGVO-konform: Export, Löschung, Sensible Daten schützen.
    """

    SENSITIVE_TYPES = ["api_key", "password", "iban", "credential", "personal_data"]

    def __init__(self, graph: BrainGraph):
        self.graph = graph

    def mark_sensitive(self, neuron_id: str) -> None:
        """Neuron als sensibel markieren."""
        neuron = self.graph.get_neuron(neuron_id)
        if not neuron:
            raise ValueError(f"Neuron nicht gefunden: {neuron_id}")

        neuron.sensitive = True
        self.graph.upsert_neuron(neuron)

    def unmark_sensitive(self, neuron_id: str) -> None:
        """Sensibel-Markierung entfernen."""
        neuron = self.graph.get_neuron(neuron_id)
        if not neuron:
            raise ValueError(f"Neuron nicht gefunden: {neuron_id}")

        neuron.sensitive = False
        self.graph.upsert_neuron(neuron)

    def auto_detect_sensitive(self, group_id: str) -> list[str]:
        """Automatisch sensible Neuronen erkennen und markieren."""
        marked: list[str] = []
        neurons = self.graph.get_all_neurons(group_id)

        for neuron in neurons:
            if neuron.sensitive:
                continue

            is_sensitive = False

            # Name-Check
            name_lower = neuron.name.lower()
            for stype in self.SENSITIVE_TYPES:
                if stype in name_lower:
                    is_sensitive = True
                    break

            # Attribute-Check
            if not is_sensitive:
                attrs = json.loads(neuron.attributes_json)
                for key in attrs:
                    key_lower = key.lower()
                    if any(s in key_lower for s in self.SENSITIVE_TYPES):
                        is_sensitive = True
                        break

            # Fact-Check
            if not is_sensitive:
                facts = self.graph.get_current_facts(neuron.id)
                for f in facts:
                    if any(s in f.key.lower() for s in self.SENSITIVE_TYPES):
                        is_sensitive = True
                        break

            if is_sensitive:
                self.mark_sensitive(neuron.id)
                marked.append(neuron.id)

        return marked

    def get_safe_context(self, neurons: list[Neuron], max_tokens: int) -> str:
        """Context ohne sensitive Neuronen — sicher für LLM-Prompts."""
        lines: list[str] = []
        budget = max_tokens

        for neuron in neurons:
            if neuron.sensitive:
                continue  # Überspringe sensible Neuronen

            block = f"**{neuron.name}** ({neuron.entity_type})"
            if neuron.summary:
                block += f": {neuron.summary[:100]}"

            # Nur nicht-sensible Fakten
            facts = self.graph.get_current_facts(neuron.id)
            safe_facts = [
                f for f in facts
                if not any(s in f.key.lower() for s in self.SENSITIVE_TYPES)
            ]
            if safe_facts:
                fact_str = ", ".join(f"{f.key}={f.value}" for f in safe_facts[:3])
                block += f" [{fact_str}]"

            block_tokens = len(block) // 4
            if budget - block_tokens < 0:
                break

            budget -= block_tokens
            lines.append(block)

        return "\n".join(lines)

    def export_gdpr(self, group_id: str) -> dict:
        """DSGVO-konformer Datenexport (Art. 20 DSGVO)."""
        neurons = self.graph.get_all_neurons(group_id)
        episodes = self.graph.get_recent_episodes(group_id, limit=100000)

        export: dict = {
            "export_date": _now(),
            "gdpr_article": "Art. 20 DSGVO — Recht auf Datenübertragbarkeit",
            "group_id": group_id,
            "neurons": [],
            "episodes": [],
            "facts": [],
        }

        for n in neurons:
            neuron_data: dict = {
                "id": n.id,
                "name": n.name,
                "type": n.entity_type,
                "created_at": n.created_at,
                "attributes": json.loads(n.attributes_json),
                "aliases": json.loads(n.aliases_json),
            }
            export["neurons"].append(neuron_data)

            # Fakten
            facts = self.graph.get_current_facts(n.id)
            for f in facts:
                export["facts"].append({
                    "neuron": n.name,
                    "key": f.key,
                    "value": f.value,
                    "valid_from": f.valid_from,
                    "source": f.source,
                })

        for ep in episodes:
            export["episodes"].append({
                "id": ep.id,
                "content": ep.content,
                "type": ep.episode_type,
                "source": ep.source,
                "time": ep.reference_time,
            })

        export["stats"] = {
            "total_neurons": len(export["neurons"]),
            "total_episodes": len(export["episodes"]),
            "total_facts": len(export["facts"]),
        }

        return export

    def delete_gdpr(self, group_id: str) -> None:
        """DSGVO-konforme Datenlöschung (Art. 17 DSGVO — Recht auf Löschung).

        ACHTUNG: Unwiderruflich! Löscht ALLE Daten einer Gruppe.
        """
        conn = self.graph.conn

        # Episodische Kanten löschen
        conn.execute(
            """DELETE FROM episodic_edges WHERE episode_id IN
               (SELECT id FROM episodes WHERE group_id=?)""",
            (group_id,),
        )

        # Fakten löschen
        conn.execute("DELETE FROM facts WHERE group_id=?", (group_id,))

        # Episoden löschen
        conn.execute("DELETE FROM episodes WHERE group_id=?", (group_id,))

        # Synapsen löschen
        conn.execute("DELETE FROM synapses WHERE group_id=?", (group_id,))

        # Neuronen löschen
        conn.execute("DELETE FROM neurons WHERE group_id=?", (group_id,))

        # Erlebnisse löschen
        conn.execute("DELETE FROM experiences WHERE group_id=?", (group_id,))

        conn.commit()

    def get_sensitive_neurons(self, group_id: str) -> list[Neuron]:
        """Alle sensiblen Neuronen einer Gruppe."""
        neurons = self.graph.get_all_neurons(group_id)
        return [n for n in neurons if n.sensitive]

    def audit_data_access(self, group_id: str) -> dict:
        """Audit-Log: Welche Daten wurden wann zugegriffen?"""
        neurons = self.graph.get_all_neurons(group_id)
        episodes = self.graph.get_recent_episodes(group_id, limit=100)

        return {
            "timestamp": _now(),
            "group_id": group_id,
            "total_neurons": len(neurons),
            "sensitive_neurons": sum(1 for n in neurons if n.sensitive),
            "recent_episodes": len(episodes),
            "data_sources": list(set(ep.source for ep in episodes)),
            "gdpr_note": "Alle Daten werden lokal verarbeitet. Kein Cloud-Transfer.",
        }
