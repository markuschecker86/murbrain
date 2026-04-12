"""MurOS Desktop-Integration — Layout-Management."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .graph import _now

_DEFAULT_LAYOUT_FILE = "~/.mursolutions/desktop_layout.json"


class MurOSDesktop:
    """Desktop-Layout: Max 3-4 Icons, Brain-Widget in der Ecke."""

    DEFAULT_DESKTOP_ICONS: int = 3

    def __init__(self, brain=None):
        self.brain = brain
        self.layout_path = str(Path(_DEFAULT_LAYOUT_FILE).expanduser())

    def generate_desktop_config(
        self,
        installed_tools: list[str],
        user_preferences: dict | None = None,
    ) -> dict:
        """Desktop-Layout generieren.

        Max 3-4 Icons auf Desktop. Meistgenutzte zuerst (nach activation_count).
        Alles andere im Arbeitsplatz. Brain-Widget schwebt dezent in der Ecke.
        """
        from .discovery import KNOWN_TOOLS

        max_icons = self.DEFAULT_DESKTOP_ICONS
        if user_preferences and "max_icons" in user_preferences:
            max_icons = min(user_preferences["max_icons"], 6)

        # Tool-Infos sammeln und nach Nutzung sortieren
        tool_infos: list[dict] = []
        for tool_name in installed_tools:
            normalized = tool_name.lower().replace("-", "").replace("_", "")
            info = None
            for known_key, known_info in KNOWN_TOOLS.items():
                if known_key.replace("-", "") == normalized or tool_name == known_key:
                    info = {**known_info, "key": known_key}
                    break

            activation_count = 0
            if self.brain:
                neuron = self.brain.graph.find_neuron(tool_name, self.brain.group_id)
                if neuron:
                    activation_count = neuron.activation_count

            tool_infos.append({
                "name": tool_name,
                "display_name": info["desktop_name"] if info else tool_name,
                "icon": info["icon"] if info else "default.svg",
                "category": info["category"] if info else "sonstiges",
                "activation_count": activation_count,
            })

        # Sortieren: meistgenutzte zuerst
        tool_infos.sort(key=lambda x: x["activation_count"], reverse=True)

        # Desktop vs Arbeitsplatz
        desktop_icons = tool_infos[:max_icons]
        workspace_icons = tool_infos[max_icons:]

        config: dict = {
            "version": 1,
            "generated_at": _now(),
            "desktop": {
                "icons": [
                    {
                        "name": t["name"],
                        "display_name": t["display_name"],
                        "icon": t["icon"],
                        "position": i,
                    }
                    for i, t in enumerate(desktop_icons)
                ],
            },
            "workspace": {
                "categories": {},
            },
            "brain_widget": {
                "enabled": True,
                "position": "bottom_right",
                "size": "compact",
                "show_pulse": True,
            },
        }

        # Workspace nach Kategorien
        for t in workspace_icons:
            cat = t["category"]
            config["workspace"]["categories"].setdefault(cat, []).append({
                "name": t["name"],
                "display_name": t["display_name"],
                "icon": t["icon"],
            })

        # User-Preferences anwenden
        if user_preferences:
            if "brain_widget_position" in user_preferences:
                config["brain_widget"]["position"] = user_preferences["brain_widget_position"]
            if "brain_widget_enabled" in user_preferences:
                config["brain_widget"]["enabled"] = user_preferences["brain_widget_enabled"]

        return config

    def save_layout(self, config: dict) -> None:
        """Layout speichern."""
        layout_dir = os.path.dirname(self.layout_path)
        os.makedirs(layout_dir, exist_ok=True)

        with open(self.layout_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

    def restore_layout(self) -> dict:
        """Gespeichertes Layout laden."""
        if not os.path.exists(self.layout_path):
            return {}
        with open(self.layout_path, encoding="utf-8") as f:
            return json.load(f)
