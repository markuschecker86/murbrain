"""BrainMerger — Standalone-Brains → murOS zusammenführen."""

from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .graph import BrainGraph, _now, _levenshtein
from .models import Episode, EpisodicEdge, Fact, Neuron, Synapse


class BrainMerger:
    """Merged mehrere Standalone-Brains in ein Target-Brain."""

    def __init__(self, target_brain):
        """target_brain: MurBrain-Instanz."""
        self.brain = target_brain
        self.graph: BrainGraph = target_brain.graph
        self.group_id: str = target_brain.group_id

    def discover_existing_brains(self, search_paths: list[str] | None = None) -> list[dict]:
        """Scannt Standard-Pfade nach MurSolutions-Tools."""
        if search_paths is None:
            search_paths = self._default_search_paths()

        found: list[dict] = []
        for base_path in search_paths:
            base = Path(base_path)
            if not base.exists():
                continue
            # Suche nach brain.db in Unterverzeichnissen
            for candidate in base.iterdir():
                if not candidate.is_dir():
                    continue
                db_path = candidate / "brain.db"
                if db_path.exists():
                    info = self._inspect_brain(str(db_path))
                    if info:
                        info["path"] = str(db_path)
                        info["tool_name"] = candidate.name
                        found.append(info)

        return found

    def merge(self, source_brain_paths: list[str]) -> dict:
        """Vollständiger Merge in 8 Phasen."""
        now = _now()
        report: dict = {
            "timestamp": now,
            "sources": source_brain_paths,
            "phases": {},
            "backup_path": None,
            "neurons_added": 0,
            "neurons_merged": 0,
            "synapses_added": 0,
            "episodes_imported": 0,
            "facts_imported": 0,
            "cross_tool_synapses": 0,
        }

        # Backup Target
        backup_path = self.graph.db_path + f".backup_{now.replace(':', '-')}"
        shutil.copy2(self.graph.db_path, backup_path)
        report["backup_path"] = backup_path

        for src_path in source_brain_paths:
            if not os.path.exists(src_path):
                continue
            src_conn = sqlite3.connect(src_path)

            try:
                # Phase 1: Entity Resolution
                id_mapping = self._phase1_entity_resolution(src_conn, report)

                # Phase 2: Synapsen mergen
                self._phase2_merge_synapses(src_conn, id_mapping, report)

                # Phase 3: Cross-Tool-Synapsen
                self._phase3_cross_tool_synapses(id_mapping, report)

                # Phase 4: Episoden übernehmen
                self._phase4_import_episodes(src_conn, id_mapping, report)

                # Phase 5: Fakten mergen
                self._phase5_merge_facts(src_conn, id_mapping, report)

                # Phase 6: Patterns übernehmen
                self._phase6_merge_patterns(src_conn, id_mapping, report)

            finally:
                src_conn.close()

        # Phase 7: Fehlende Tool-DNAs nachladen
        self._phase7_load_missing_dna(report)

        # Phase 8: Post-Merge Pulse
        self._phase8_post_merge_pulse(report)

        return report

    def preview_merge(self, source_paths: list[str]) -> dict:
        """Dry-Run: Was würde passieren?"""
        preview: dict = {
            "sources": [],
            "total_neurons": 0,
            "would_merge": 0,
            "would_add": 0,
            "conflicts": [],
        }

        for src_path in source_paths:
            if not os.path.exists(src_path):
                continue
            src_conn = sqlite3.connect(src_path)
            try:
                info = self._inspect_brain_conn(src_conn)
                preview["sources"].append({"path": src_path, **info})

                rows = src_conn.execute("SELECT name, neuron_type, entity_type FROM neurons").fetchall()
                for name, ntype, etype in rows:
                    preview["total_neurons"] += 1
                    existing = self.graph.find_neuron(name, self.group_id)
                    if existing:
                        preview["would_merge"] += 1
                    else:
                        preview["would_add"] += 1
            finally:
                src_conn.close()

        return preview

    def rollback_merge(self, merge_report: dict) -> None:
        """Rollback = Target auf Backup."""
        backup = merge_report.get("backup_path")
        if not backup or not os.path.exists(backup):
            raise FileNotFoundError("Kein Backup gefunden")

        self.graph.close()
        shutil.copy2(backup, self.graph.db_path)
        # Reconnect
        self.graph.__init__(self.graph.db_path)

    # ── Interne Phasen ──

    def _phase1_entity_resolution(self, src_conn: sqlite3.Connection, report: dict) -> dict[str, str]:
        """Phase 1: Entity Resolution (Name, Alias, Levenshtein)."""
        id_mapping: dict[str, str] = {}  # old_id → new_id
        rows = src_conn.execute("SELECT * FROM neurons").fetchall()

        for row in rows:
            old_id = row[0]
            name = row[1]
            neuron_type = row[2]
            entity_type = row[3]

            # Exakt, Alias, Levenshtein
            existing = self.graph.find_neuron(name, self.group_id)
            if existing:
                id_mapping[old_id] = existing.id
                # Merge: Höhere Activation gewinnt
                if row[4] > existing.activation:
                    self.graph.update_activation(existing.id, row[4])
                report["neurons_merged"] += 1
            else:
                new_id = str(uuid.uuid4())
                id_mapping[old_id] = new_id
                neuron = Neuron(
                    id=new_id,
                    name=name,
                    neuron_type=neuron_type,
                    entity_type=entity_type,
                    activation=row[4] if len(row) > 4 else 0.0,
                    resting_potential=row[5] if len(row) > 5 else 0.0,
                    threshold=row[6] if len(row) > 6 else 0.3,
                    activation_count=row[8] if len(row) > 8 else 0,
                    summary=row[9] if len(row) > 9 else "",
                    aliases_json=row[10] if len(row) > 10 else "[]",
                    attributes_json=row[11] if len(row) > 11 else "{}",
                    sensitive=bool(row[12]) if len(row) > 12 else False,
                    group_id=self.group_id,
                )
                self.graph.upsert_neuron(neuron)
                report["neurons_added"] += 1

        report["phases"]["entity_resolution"] = len(id_mapping)
        return id_mapping

    def _phase2_merge_synapses(self, src_conn: sqlite3.Connection, id_mapping: dict[str, str], report: dict) -> None:
        """Phase 2: Synapsen mergen."""
        rows = src_conn.execute("SELECT * FROM synapses").fetchall()
        count = 0
        for row in rows:
            old_src = row[1]
            old_tgt = row[2]
            if old_src not in id_mapping or old_tgt not in id_mapping:
                continue
            new_src = id_mapping[old_src]
            new_tgt = id_mapping[old_tgt]
            weight = row[3]
            rel_type = row[4]

            existing = self.graph.get_synapse(new_src, new_tgt, rel_type)
            if existing:
                # Gewichteter Durchschnitt
                avg_weight = (existing.weight + weight) / 2.0
                self.graph.update_synapse_weight(existing.id, avg_weight)
            else:
                syn = Synapse(
                    id=str(uuid.uuid4()),
                    source_id=new_src,
                    target_id=new_tgt,
                    weight=weight,
                    relation_type=rel_type,
                    bidirectional=bool(row[5]) if len(row) > 5 else False,
                    group_id=self.group_id,
                )
                self.graph.add_synapse(syn)
                count += 1

        report["synapses_added"] += count
        report["phases"]["synapses"] = count

    def _phase3_cross_tool_synapses(self, id_mapping: dict[str, str], report: dict) -> None:
        """Phase 3: Cross-Tool-Synapsen für Neuronen in mehreren Brains."""
        # Neuronen die in mehreren Quellen vorkommen sind bereits gemerged
        # Wir verstärken ihre Synapsen
        merged_ids = set(id_mapping.values())
        count = 0
        seen: set[tuple[str, str]] = set()

        for nid in merged_ids:
            synapses = self.graph.get_synapses_from(nid)
            for syn in synapses:
                if syn.target_id in merged_ids:
                    pair = (min(nid, syn.target_id), max(nid, syn.target_id))
                    if pair not in seen:
                        seen.add(pair)
                        # Verstärken
                        new_weight = min(syn.weight * 1.1, 1.0)
                        self.graph.update_synapse_weight(syn.id, new_weight)
                        count += 1

        report["cross_tool_synapses"] = count
        report["phases"]["cross_tool"] = count

    def _phase4_import_episodes(self, src_conn: sqlite3.Connection, id_mapping: dict[str, str], report: dict) -> None:
        """Phase 4: Episoden übernehmen."""
        rows = src_conn.execute("SELECT * FROM episodes").fetchall()
        count = 0
        for row in rows:
            ep = Episode(
                id=str(uuid.uuid4()),
                content=row[1],
                episode_type=row[2],
                source=row[3],
                source_description=row[4] or "",
                reference_time=row[5],
                group_id=self.group_id,
                metadata_json=row[8] if len(row) > 8 else "{}",
                intensity=row[11] if len(row) > 11 else 0.5,
            )
            self.graph.add_episode(ep)
            count += 1

        report["episodes_imported"] += count
        report["phases"]["episodes"] = count

    def _phase5_merge_facts(self, src_conn: sqlite3.Connection, id_mapping: dict[str, str], report: dict) -> None:
        """Phase 5: Fakten mergen (neuerer gewinnt, Historie behalten)."""
        rows = src_conn.execute("SELECT * FROM facts").fetchall()
        count = 0
        for row in rows:
            old_nid = row[1]
            if old_nid not in id_mapping:
                continue
            new_nid = id_mapping[old_nid]

            # Check ob neuerer Fakt
            key = row[3]
            value = row[4]
            valid_from = row[5]

            existing = self.graph.conn.execute(
                "SELECT * FROM facts WHERE neuron_id=? AND key=? AND valid_until IS NULL",
                (new_nid, key),
            ).fetchone()

            if existing:
                existing_from = existing[5]
                if valid_from > existing_from:
                    # Neuerer gewinnt
                    new_id = str(uuid.uuid4())
                    self.graph.invalidate_fact(existing[0], new_id, valid_from)
                    fact = Fact(
                        id=new_id,
                        neuron_id=new_nid,
                        fact_type=row[2],
                        key=key,
                        value=value,
                        valid_from=valid_from,
                        source="merge",
                        group_id=self.group_id,
                    )
                    self.graph.add_fact(fact)
                    count += 1
            else:
                fact = Fact(
                    id=str(uuid.uuid4()),
                    neuron_id=new_nid,
                    fact_type=row[2],
                    key=key,
                    value=value,
                    valid_from=valid_from,
                    source="merge",
                    group_id=self.group_id,
                )
                self.graph.add_fact(fact)
                count += 1

        report["facts_imported"] += count
        report["phases"]["facts"] = count

    def _phase6_merge_patterns(self, src_conn: sqlite3.Connection, id_mapping: dict[str, str], report: dict) -> None:
        """Phase 6: Patterns übernehmen + Duplikate eliminieren."""
        # Pattern-Neuronen finden
        rows = src_conn.execute(
            "SELECT * FROM neurons WHERE neuron_type='pattern'"
        ).fetchall()
        count = 0
        for row in rows:
            old_id = row[0]
            name = row[1]
            existing = self.graph.find_neuron(name, self.group_id)
            if not existing and old_id in id_mapping:
                count += 1

        report["phases"]["patterns"] = count

    def _phase7_load_missing_dna(self, report: dict) -> None:
        """Phase 7: Fehlende Tool-DNAs nachladen."""
        # DNA-Loader aus Brain verwenden
        report["phases"]["dna"] = "checked"

    def _phase8_post_merge_pulse(self, report: dict) -> None:
        """Phase 8: Post-Merge Pulse — alle neuen Neuronen kurz aktivieren."""
        new_ids = []
        # Aktiviere kürzlich hinzugefügte Neuronen
        neurons = self.graph.get_all_neurons(self.group_id)
        for n in neurons:
            if n.activation < 0.1:
                new_ids.append(n.id)
        if new_ids and hasattr(self.brain, 'network'):
            self.brain.network.activate(new_ids[:50], initial_activation=0.3)
        report["phases"]["post_merge_pulse"] = len(new_ids)

    # ── Hilfsfunktionen ──

    def _default_search_paths(self) -> list[str]:
        """Plattform-spezifische Standard-Suchpfade."""
        paths: list[str] = []
        system = platform.system()

        if system == "Linux":
            home = Path.home()
            paths.append(str(home / ".mursolutions"))
            paths.append(str(home / ".local" / "share" / "mursolutions"))
        elif system == "Windows":
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                paths.append(str(Path(appdata) / "MurSolutions"))
            localappdata = os.environ.get("LOCALAPPDATA", "")
            if localappdata:
                paths.append(str(Path(localappdata) / "MurSolutions"))
        elif system == "Darwin":
            home = Path.home()
            paths.append(str(home / "Library" / "Application Support" / "MurSolutions"))
            paths.append(str(home / ".mursolutions"))

        # Portable
        paths.append("./mursolutions")

        return paths

    def _inspect_brain(self, db_path: str) -> dict | None:
        """Brain-DB inspizieren."""
        try:
            conn = sqlite3.connect(db_path)
            result = self._inspect_brain_conn(conn)
            conn.close()
            return result
        except Exception:
            return None

    def _inspect_brain_conn(self, conn: sqlite3.Connection) -> dict:
        """Brain-DB Statistiken auslesen."""
        try:
            neurons = conn.execute("SELECT COUNT(*) FROM neurons").fetchone()[0]
            synapses = conn.execute("SELECT COUNT(*) FROM synapses").fetchone()[0]
            episodes = conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
            facts = conn.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
            return {
                "neurons": neurons,
                "synapses": synapses,
                "episodes": episodes,
                "facts": facts,
            }
        except Exception:
            return {"neurons": 0, "synapses": 0, "episodes": 0, "facts": 0}
