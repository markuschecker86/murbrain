"""MurOS Auto-Discovery — Findet installierte MurSolutions-Tools."""

from __future__ import annotations

import json
import os
import platform
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .graph import _now

KNOWN_TOOLS: dict[str, dict] = {
    "marktstand-manager": {
        "icon": "marktstand.svg", "desktop_name": "Marktstand", "category": "verkauf",
    },
    "handwerkerpro": {
        "icon": "werkstatt.svg", "desktop_name": "Werkstatt", "category": "handwerk",
    },
    "kassalight": {
        "icon": "kassa.svg", "desktop_name": "Kassa", "category": "finanzen",
    },
    "meinverein": {
        "icon": "verein.svg", "desktop_name": "Verein", "category": "verein",
    },
    "meinstall": {
        "icon": "stall.svg", "desktop_name": "Stall", "category": "landwirtschaft",
    },
    "meinemiete": {
        "icon": "miete.svg", "desktop_name": "Vermietung", "category": "immobilien",
    },
    "foerdercheck": {
        "icon": "foerder.svg", "desktop_name": "Förderungen", "category": "foerderung",
    },
}


class MurOSDiscovery:
    """Auto-Discovery von MurSolutions-Tools auf dem System."""

    def __init__(self, brain=None):
        self.brain = brain

    def scan(self) -> list[dict]:
        """Findet vorhandene MurSolutions-Tools auf dem System."""
        found: list[dict] = []
        search_paths = self._get_search_paths()

        for base_path in search_paths:
            base = Path(base_path)
            if not base.exists():
                continue

            for item in base.iterdir():
                if not item.is_dir():
                    continue
                tool_name = item.name.lower().replace("-", "").replace("_", "")

                # Bekanntes Tool?
                for known_key, known_info in KNOWN_TOOLS.items():
                    normalized = known_key.replace("-", "").replace("_", "")
                    if tool_name == normalized or tool_name.startswith(normalized):
                        tool_info = {
                            "name": known_key,
                            "display_name": known_info["desktop_name"],
                            "category": known_info["category"],
                            "icon": known_info["icon"],
                            "path": str(item),
                            "has_brain": (item / "brain.db").exists(),
                            "has_config": (item / "config.json").exists(),
                        }

                        # Version aus config.json lesen
                        config_path = item / "config.json"
                        if config_path.exists():
                            try:
                                with open(config_path, encoding="utf-8") as f:
                                    config = json.load(f)
                                tool_info["version"] = config.get("version", "unknown")
                            except (json.JSONDecodeError, OSError):
                                tool_info["version"] = "unknown"
                        else:
                            tool_info["version"] = "unknown"

                        found.append(tool_info)
                        break

        return found

    def generate_merge_plan(self, discovered: list[dict]) -> dict:
        """Merge-Plan für User-Anzeige."""
        plan: dict = {
            "timestamp": _now(),
            "tools_found": len(discovered),
            "tools": [],
            "merge_actions": [],
            "estimated_neurons": 0,
        }

        for tool in discovered:
            tool_plan: dict = {
                "name": tool["name"],
                "display_name": tool["display_name"],
                "path": tool["path"],
                "actions": [],
            }

            if tool.get("has_brain"):
                tool_plan["actions"].append("brain_merge")
                # Grobe Schätzung
                plan["estimated_neurons"] += 50
            if tool.get("has_config"):
                tool_plan["actions"].append("config_import")

            tool_plan["actions"].append("desktop_integration")
            plan["tools"].append(tool_plan)
            plan["merge_actions"].append(f"Merge {tool['display_name']}")

        return plan

    def execute_integration(self, plan: dict) -> dict:
        """Backup → Init → Merge → Desktop-Config → Post-Merge Pulse."""
        if not self.brain:
            raise RuntimeError("Brain-Instanz benötigt für Integration")

        result: dict = {
            "timestamp": _now(),
            "steps": [],
            "success": True,
            "errors": [],
        }

        # Step 1: Backup
        backup_path = self.brain.db_path + ".pre_integration_backup"
        try:
            shutil.copy2(self.brain.db_path, backup_path)
            result["steps"].append({"step": "backup", "status": "ok", "path": backup_path})
        except OSError as e:
            result["errors"].append(f"Backup fehlgeschlagen: {e}")
            result["success"] = False
            return result

        # Step 2: Brain Merger
        from .merger import BrainMerger
        merger = BrainMerger(self.brain)

        brain_paths = [
            t["path"] + "/brain.db"
            for t in plan.get("tools", [])
            if "brain_merge" in t.get("actions", [])
        ]
        existing_paths = [p for p in brain_paths if os.path.exists(p)]

        if existing_paths:
            try:
                merge_report = merger.merge(existing_paths)
                result["steps"].append({"step": "merge", "status": "ok", "report": merge_report})
            except Exception as e:
                result["errors"].append(f"Merge fehlgeschlagen: {e}")
                result["success"] = False

        # Step 3: Desktop-Config
        from .desktop import MurOSDesktop
        desktop = MurOSDesktop(self.brain)
        tool_names = [t["name"] for t in plan.get("tools", [])]
        desktop_config = desktop.generate_desktop_config(tool_names)
        desktop.save_layout(desktop_config)
        result["steps"].append({"step": "desktop", "status": "ok", "config": desktop_config})

        # Step 4: Post-Merge Pulse
        if hasattr(self.brain, 'network'):
            neurons = self.brain.graph.get_all_neurons(self.brain.group_id)
            new_ids = [n.id for n in neurons if n.activation_count == 0][:20]
            if new_ids:
                self.brain.network.activate(new_ids, initial_activation=0.2)
            result["steps"].append({"step": "pulse", "status": "ok"})

        return result

    def _get_search_paths(self) -> list[str]:
        """Plattform-spezifische Suchpfade."""
        paths: list[str] = []
        system = platform.system()
        home = Path.home()

        if system == "Linux":
            paths.extend([
                str(home / ".mursolutions"),
                str(home / ".local" / "share" / "mursolutions"),
                "/opt/mursolutions",
            ])
        elif system == "Windows":
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                paths.append(str(Path(appdata) / "MurSolutions"))
            localappdata = os.environ.get("LOCALAPPDATA", "")
            if localappdata:
                paths.append(str(Path(localappdata) / "MurSolutions"))
        elif system == "Darwin":
            paths.extend([
                str(home / "Library" / "Application Support" / "MurSolutions"),
                str(home / ".mursolutions"),
            ])

        # Portable
        paths.append("./mursolutions")

        return paths
