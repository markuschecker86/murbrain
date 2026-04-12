"""BrainUpdater — DNA-Updates vom Server.

Ed25519 Signatur-Prüfung. Individuelles Lernen bleibt unangetastet.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import urllib.request
import urllib.error
from pathlib import Path

from .graph import BrainGraph, _now

_UPDATE_DIR = "~/.mursolutions/updates/"
_VERSIONS_FILE = "~/.mursolutions/dna_versions.json"


class BrainUpdater:
    """DNA-Updates vom Server laden und anwenden."""

    UPDATE_SERVER = "https://updates.mursolutions.at/dna/"

    FREE_UPDATE_PACKS = ["core_at", "tool_finance", "tool_kassa", "tool_legal"]

    def __init__(self, brain):
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self._update_dir = str(Path(_UPDATE_DIR).expanduser())
        self._versions_file = str(Path(_VERSIONS_FILE).expanduser())

    def check_for_updates(self) -> list[dict]:
        """Verfügbare Updates prüfen."""
        available: list[dict] = []

        try:
            url = self.UPDATE_SERVER + "manifest.json"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=10) as resp:
                manifest = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            return available

        installed = self._get_installed_versions()

        for pack in manifest.get("packs", []):
            pack_name = pack["name"]
            remote_version = pack["version"]
            local_version = installed.get(pack_name)

            if local_version != remote_version:
                available.append({
                    "name": pack_name,
                    "current_version": local_version,
                    "available_version": remote_version,
                    "size": pack.get("size", "unknown"),
                    "description": pack.get("description", ""),
                    "free": pack_name in self.FREE_UPDATE_PACKS,
                })

        return available

    def download_update(self, pack_name: str, version: str) -> str:
        """Update herunterladen."""
        os.makedirs(self._update_dir, exist_ok=True)
        target_path = os.path.join(self._update_dir, f"{pack_name}_{version}.json")

        try:
            url = f"{self.UPDATE_SERVER}packs/{pack_name}/{version}.json"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()

            with open(target_path, "wb") as f:
                f.write(data)

            return target_path
        except (urllib.error.URLError, OSError) as e:
            raise ConnectionError(f"Download fehlgeschlagen: {e}") from e

    def verify_update(self, pack_path: str) -> bool:
        """Ed25519 Signatur-Prüfung.

        In Produktion: echte Ed25519-Prüfung.
        Hier: SHA256-Hash-Check als Platzhalter (stdlib only).
        """
        if not os.path.exists(pack_path):
            return False

        try:
            with open(pack_path, encoding="utf-8") as f:
                data = json.load(f)

            content_hash = data.get("content_hash")
            if not content_hash:
                return False

            # Inhalt ohne Hash-Feld hashen
            check_data = {k: v for k, v in data.items() if k not in ("content_hash", "signature")}
            computed = hashlib.sha256(
                json.dumps(check_data, sort_keys=True).encode("utf-8")
            ).hexdigest()

            return computed == content_hash
        except (json.JSONDecodeError, OSError):
            return False

    def apply_update(self, pack_path: str) -> dict:
        """DNA-Pack anwenden. Individuelles Lernen bleibt unangetastet."""
        if not os.path.exists(pack_path):
            raise FileNotFoundError(f"Pack nicht gefunden: {pack_path}")

        with open(pack_path, encoding="utf-8") as f:
            pack_data = json.load(f)

        pack_name = pack_data.get("name", "unknown")
        version = pack_data.get("version", "0.0.0")

        # Backup
        backup_path = self.graph.db_path + f".pre_update_{pack_name}"
        shutil.copy2(self.graph.db_path, backup_path)

        # DNA laden
        neuron_count = 0
        synapse_count = 0

        if hasattr(self.brain, 'dna_loader'):
            neurons = pack_data.get("neurons", [])
            synapses = pack_data.get("synapses", [])

            for n_data in neurons:
                from .models import Neuron
                neuron = Neuron(
                    id=n_data.get("id", str(os.urandom(16).hex())),
                    name=n_data["name"],
                    neuron_type=n_data.get("neuron_type", "entity"),
                    entity_type=n_data.get("entity_type", "concept"),
                    summary=n_data.get("summary", ""),
                    aliases_json=json.dumps(n_data.get("aliases", [])),
                    attributes_json=json.dumps(n_data.get("attributes", {})),
                    group_id=self.brain.group_id,
                )
                self.graph.upsert_neuron(neuron)
                neuron_count += 1

            for s_data in synapses:
                from .models import Synapse
                synapse = Synapse(
                    id=s_data.get("id", str(os.urandom(16).hex())),
                    source_id=s_data["source_id"],
                    target_id=s_data["target_id"],
                    weight=s_data.get("weight", 0.5),
                    relation_type=s_data.get("relation_type", "associated"),
                    bidirectional=s_data.get("bidirectional", False),
                    group_id=self.brain.group_id,
                )
                self.graph.add_synapse(synapse)
                synapse_count += 1

        # Version tracken
        self.graph.set_dna_version(pack_name, version, neuron_count, synapse_count)
        self._update_installed_version(pack_name, version)

        return {
            "pack_name": pack_name,
            "version": version,
            "neurons_added": neuron_count,
            "synapses_added": synapse_count,
            "backup_path": backup_path,
        }

    def auto_update(self, interval_hours: int = 24) -> None:
        """Auto-Update prüfen und anwenden.

        In Produktion: als Background-Task. Hier synchron.
        """
        available = self.check_for_updates()
        for update in available:
            if update["free"]:
                try:
                    path = self.download_update(update["name"], update["available_version"])
                    if self.verify_update(path):
                        self.apply_update(path)
                except Exception:
                    continue

    def rollback_update(self, pack_name: str, to_version: str) -> bool:
        """Update rückgängig machen."""
        backup_path = self.graph.db_path + f".pre_update_{pack_name}"
        if not os.path.exists(backup_path):
            return False

        self.graph.close()
        shutil.copy2(backup_path, self.graph.db_path)
        self.graph.__init__(self.graph.db_path)
        self._update_installed_version(pack_name, to_version)
        return True

    # ── Hilfsfunktionen ──

    def _get_installed_versions(self) -> dict[str, str]:
        """Installierte Versionen laden."""
        try:
            with open(self._versions_file, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _update_installed_version(self, pack_name: str, version: str) -> None:
        """Version speichern."""
        versions = self._get_installed_versions()
        versions[pack_name] = version

        os.makedirs(os.path.dirname(self._versions_file), exist_ok=True)
        with open(self._versions_file, "w", encoding="utf-8") as f:
            json.dump(versions, f, ensure_ascii=False, indent=2)
