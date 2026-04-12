"""OfflineFirstSync — Alles funktioniert offline. Sync nur wenn online."""

from __future__ import annotations

import json
import os
import socket
import urllib.request
import urllib.error
from pathlib import Path

from .graph import _now

_SYNC_QUEUE_FILE = "~/.mursolutions/sync_queue.json"


class OfflineFirstSync:
    """Alles funktioniert offline. Sync nur wenn online."""

    def __init__(self, brain):
        self.brain = brain
        self._queue_path = str(Path(_SYNC_QUEUE_FILE).expanduser())

    def check_connectivity(self) -> bool:
        """DNS-Check, timeout 2s."""
        try:
            socket.create_connection(("updates.mursolutions.at", 443), timeout=2).close()
            return True
        except (OSError, socket.timeout):
            pass

        # Fallback: Google DNS
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=2).close()
            return True
        except (OSError, socket.timeout):
            return False

    def sync_if_online(self) -> dict:
        """DNA-Updates + Schwarm (wenn opted_in) + optional Backup."""
        result: dict = {
            "timestamp": _now(),
            "online": False,
            "actions": [],
        }

        if not self.check_connectivity():
            result["actions"].append("offline — sync übersprungen")
            return result

        result["online"] = True

        # 1. DNA-Updates
        try:
            from .update import BrainUpdater
            updater = BrainUpdater(self.brain)
            available = updater.check_for_updates()
            if available:
                for update in available:
                    if update["free"]:
                        try:
                            path = updater.download_update(
                                update["name"], update["available_version"]
                            )
                            if updater.verify_update(path):
                                updater.apply_update(path)
                                result["actions"].append(
                                    f"DNA-Update: {update['name']} → {update['available_version']}"
                                )
                        except Exception:
                            continue
            else:
                result["actions"].append("DNA: auf aktuellem Stand")
        except Exception as e:
            result["actions"].append(f"DNA-Check fehlgeschlagen: {e}")

        # 2. Schwarm-Sync (wenn opted_in)
        try:
            from .swarm_benchmarks import SwarmIntelligence
            swarm = SwarmIntelligence(self.brain)
            if swarm.is_opted_in:
                pattern = swarm.generate_anonymous_pattern()
                if pattern:
                    submitted = swarm.submit_pattern(pattern)
                    result["actions"].append(
                        f"Schwarm-Pattern: {'gesendet' if submitted else 'fehlgeschlagen'}"
                    )
        except Exception:
            pass

        # 3. Queued Actions verarbeiten
        queued = self._load_queue()
        processed = 0
        remaining: list[dict] = []

        for item in queued:
            try:
                self._process_queued_action(item)
                processed += 1
            except Exception:
                remaining.append(item)

        if processed:
            result["actions"].append(f"{processed} queued Actions verarbeitet")

        self._save_queue(remaining)

        return result

    def queue_for_sync(self, action: str, data: dict) -> None:
        """Aktion für späteren Sync vormerken."""
        queue = self._load_queue()
        queue.append({
            "action": action,
            "data": data,
            "queued_at": _now(),
        })
        self._save_queue(queue)

    # ── Hilfsfunktionen ──

    def _load_queue(self) -> list[dict]:
        """Queue laden."""
        try:
            with open(self._queue_path, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    def _save_queue(self, queue: list[dict]) -> None:
        """Queue speichern."""
        queue_dir = os.path.dirname(self._queue_path)
        os.makedirs(queue_dir, exist_ok=True)

        with open(self._queue_path, "w", encoding="utf-8") as f:
            json.dump(queue, f, ensure_ascii=False, indent=2)

    def _process_queued_action(self, item: dict) -> None:
        """Queued Action verarbeiten."""
        action = item.get("action")
        data = item.get("data", {})

        if action == "swarm_submit":
            from .swarm_benchmarks import SwarmIntelligence
            swarm = SwarmIntelligence(self.brain)
            if swarm.is_opted_in:
                swarm.submit_pattern(data)
        elif action == "backup":
            # Remote-Backup (Zukunft)
            pass
