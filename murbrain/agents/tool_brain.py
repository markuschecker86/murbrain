"""ToolBrain — Lightweight per-tool learning.

Each tool gets its own group_id (tool:{agent}:{tool_name}) so it can learn
common parameters and typical results without polluting the agent brain.

Usage:
    tb = ToolBrain(brain, "svs_calculator", "finance_agent")
    suggestions = tb.before_execute(params)
    # ... tool runs ...
    tb.after_execute(params, result)
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from ..graph import _now
from ..models import Episode, Neuron, Fact


class ToolBrain:
    """Lightweight brain partition for a single tool."""

    def __init__(self, brain: Any, tool_name: str, agent_name: str):
        self.brain = brain
        self.graph = brain.graph
        self.tool_name = tool_name
        self.agent_name = agent_name
        self.group_id = f"tool:{agent_name}:{tool_name}"

    def before_execute(self, params: dict) -> dict:
        """Get context BEFORE tool execution. Can suggest parameter enrichment."""
        try:
            query_text = f"{self.tool_name} {json.dumps(params, ensure_ascii=False)}"
            result = self.brain.network.query(query_text, self.group_id)
            activated = result.get("activated", [])

            suggestions = []
            for neuron, activation in activated[:5]:
                neuron_obj = neuron if isinstance(neuron, Neuron) else self.graph.get_neuron(neuron)
                if not neuron_obj:
                    continue
                facts = self.graph.get_current_facts(neuron_obj.id)
                for fact in facts:
                    suggestions.append({
                        "key": fact.key,
                        "value": fact.value[:200],
                        "confidence": fact.confidence,
                    })

            return {"suggestions": suggestions}
        except Exception:
            return {"suggestions": []}

    def after_execute(self, params: dict, result: dict) -> None:
        """Learn AFTER tool execution — store params + outcome."""
        try:
            success = result.get("success", True)
            content = (
                f"Tool {self.tool_name}: "
                f"params={json.dumps(params, ensure_ascii=False)[:300]}, "
                f"success={success}"
            )

            episode = Episode(
                id=str(uuid.uuid4()),
                content=content,
                episode_type="tool_execution",
                source=f"tool:{self.agent_name}:{self.tool_name}",
                source_description=f"{self.tool_name} execution",
                reference_time=_now(),
                group_id=self.group_id,
                metadata_json=json.dumps({
                    "tool": self.tool_name,
                    "agent": self.agent_name,
                    "success": success,
                    "params_keys": list(params.keys()),
                }, ensure_ascii=False),
                intensity=0.6 if success else 0.8,
            )
            self.graph.add_episode(episode)

            # Store frequent parameter patterns as neurons
            for key, value in params.items():
                if isinstance(value, (str, int, float)) and str(value).strip():
                    neuron_name = f"{self.tool_name}:{key}"
                    existing = self.graph.get_neuron_by_name(neuron_name, self.group_id)
                    if existing:
                        self.graph.activate_neuron(existing.id)
                    else:
                        neuron = Neuron(
                            id=str(uuid.uuid4()),
                            name=neuron_name,
                            neuron_type="tool_param",
                            entity_type="tool_param",
                            group_id=self.group_id,
                            created_at=_now(),
                            last_activated=_now(),
                            activation_count=1,
                        )
                        self.graph.upsert_neuron(neuron)
        except Exception:
            pass  # Tool brain errors must never block tool execution
