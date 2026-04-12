"""ContextAssembler — Optimierte Kontext-Blöcke für Agent-Prompts."""

from __future__ import annotations

import json

from .graph import BrainGraph
from .models import Neuron
from .network import NeuralNetwork


class ContextAssembler:
    def __init__(self, graph: BrainGraph, network: NeuralNetwork):
        self.graph = graph
        self.network = network

    def for_query(self, query: str, group_id: str, max_tokens: int = 2000) -> str:
        """Optimierter Kontext-Block für eine Anfrage."""
        result = self.network.query(query, group_id)
        if not result["activated"]:
            return ""

        lines: list[str] = ["## Brain-Kontext\n"]
        budget = max_tokens
        for neuron, activation in result["activated"]:
            if budget <= 0:
                break
            block = self._neuron_block(neuron, activation)
            budget -= len(block) // 4  # ~4 chars per token
            if budget > 0:
                lines.append(block)

        return "\n".join(lines)

    def for_entity(self, neuron_id: str, max_tokens: int = 1500) -> str:
        """Kontext für eine spezifische Entity."""
        neuron = self.graph.get_neuron(neuron_id)
        if not neuron:
            return ""

        lines = [f"## {neuron.name}\n"]
        lines.append(f"Typ: {neuron.entity_type} | Aktivierung: {neuron.activation:.2f}")
        if neuron.summary:
            lines.append(f"\n{neuron.summary}\n")

        # Fakten
        facts = self.graph.get_current_facts(neuron_id)
        if facts:
            lines.append("\n### Fakten")
            for f in facts:
                lines.append(f"- **{f.key}**: {f.value}")

        # Assoziationen
        assocs = self.network.find_associations(neuron_id)
        if assocs:
            lines.append("\n### Assoziationen")
            for target, weight, rel_type in assocs[:10]:
                lines.append(f"- {target.name} ({rel_type}, {weight:.2f})")

        # Episoden
        episodes = self.graph.get_episodes_for_neuron(neuron_id, limit=5)
        if episodes:
            lines.append("\n### Letzte Episoden")
            for ep in episodes:
                lines.append(f"- [{ep.reference_time[:10]}] {ep.content[:100]}")

        text = "\n".join(lines)
        # Truncate if needed
        max_chars = max_tokens * 4
        if len(text) > max_chars:
            text = text[:max_chars] + "\n..."
        return text

    def for_coding_task(self, project_name: str, task: str, group_id: str, max_tokens: int = 3000) -> str:
        """Kontext für eine Coding-Aufgabe."""
        lines: list[str] = [f"## Projekt-Kontext: {project_name}\n"]

        # Projekt-Neuron finden
        project = self.graph.find_neuron(project_name, group_id)
        if project:
            lines.append(self.for_entity(project.id, max_tokens=1000))

        # Task-bezogene Aktivierung
        result = self.network.query(task, group_id)
        if result["activated"]:
            lines.append("\n### Relevanter Kontext")
            for neuron, act in result["activated"][:5]:
                if project and neuron.id == project.id:
                    continue
                facts = self.graph.get_current_facts(neuron.id)
                fact_str = ", ".join(f"{f.key}={f.value}" for f in facts[:3])
                lines.append(f"- **{neuron.name}** ({act:.2f}): {fact_str}")

        text = "\n".join(lines)
        max_chars = max_tokens * 4
        if len(text) > max_chars:
            text = text[:max_chars] + "\n..."
        return text

    def _neuron_block(self, neuron: Neuron, activation: float) -> str:
        """Kompakter Neuron-Block."""
        if neuron.sensitive:
            return ""
        parts = [f"**{neuron.name}** ({neuron.entity_type}, {activation:.2f})"]
        if neuron.summary:
            parts.append(f": {neuron.summary[:120]}")
        facts = self.graph.get_current_facts(neuron.id)
        if facts:
            fact_parts = [f"{f.key}={f.value}" for f in facts[:3]]
            parts.append(f" [{', '.join(fact_parts)}]")
        return "".join(parts)
