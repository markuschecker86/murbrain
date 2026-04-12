"""DNALoader — Lädt DNA-Packs (angeborenes Wissen) ins Brain."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from ..graph import BrainGraph, _now
from ..models import Neuron, Synapse
from ..temporal import TemporalManager
from . import core
from .tools import finance


_PACKS = {
    "core": core,
    "tool_finance": finance,
}


class DNALoader:
    def __init__(self, graph: BrainGraph, temporal: TemporalManager, group_id: str = "default"):
        self.graph = graph
        self.temporal = temporal
        self.group_id = group_id

    def load_pack(self, pack_name: str) -> int:
        """DNA-Pack ins Brain laden."""
        pack = _PACKS.get(pack_name)
        if not pack:
            raise ValueError(f"Unknown DNA pack: {pack_name}. Available: {list(_PACKS.keys())}")

        existing_version = self.graph.get_dna_version(pack_name)
        if existing_version == pack.VERSION:
            return 0  # Bereits geladen

        now = _now()
        neuron_count = 0
        synapse_count = 0

        # Neuronen-Name → ID Mapping
        name_to_id: dict[str, str] = {}

        # Erst existierende Neuronen laden
        for n in self.graph.get_all_neurons(self.group_id):
            name_to_id[n.name] = n.id

        # Neuronen laden
        for ndata in pack.NEURONS:
            name = ndata["name"]
            if name in name_to_id:
                continue  # Schon da
            nid = str(uuid.uuid4())
            name_to_id[name] = nid
            import json
            neuron = Neuron(
                id=nid,
                name=name,
                neuron_type=ndata.get("type", "entity"),
                entity_type=ndata.get("entity_type", "concept"),
                resting_potential=0.1,  # DNA-Neuronen haben Ruhepotential
                summary=ndata.get("summary", ""),
                aliases_json=json.dumps(ndata.get("aliases", [])),
                group_id=self.group_id,
                created_at=now,
                updated_at=now,
            )
            self.graph.upsert_neuron(neuron)
            neuron_count += 1

        # Synapsen laden
        for src_name, tgt_name, rel_type, bidir in pack.SYNAPSES:
            src_id = name_to_id.get(src_name)
            tgt_id = name_to_id.get(tgt_name)
            if not src_id or not tgt_id:
                continue
            existing = self.graph.get_synapse(src_id, tgt_id, rel_type)
            if existing:
                continue
            syn = Synapse(
                id=str(uuid.uuid4()),
                source_id=src_id,
                target_id=tgt_id,
                weight=0.5,  # DNA-Synapsen starten mit mittlerer Stärke
                relation_type=rel_type,
                bidirectional=bidir,
                group_id=self.group_id,
                created_at=now,
                valid_from=now,
            )
            self.graph.add_synapse(syn)
            synapse_count += 1

        # Fakten laden
        if hasattr(pack, "FACTS"):
            for neuron_name, key, value, fact_type in pack.FACTS:
                nid = name_to_id.get(neuron_name)
                if not nid:
                    continue
                self.temporal.add_fact(
                    neuron_id=nid,
                    key=key,
                    value=value,
                    reference_time=now,
                    source="dna",
                    group_id=self.group_id,
                )

        self.graph.set_dna_version(pack_name, pack.VERSION, neuron_count, synapse_count)
        return neuron_count + synapse_count

    def load_core(self) -> int:
        """Core DNA laden."""
        return self.load_pack("core")

    def update_dna(self, pack_name: str) -> int:
        """DNA updaten OHNE individuelles Lernen zu überschreiben."""
        # Version zurücksetzen um Reload zu erzwingen
        self.graph.conn.execute("DELETE FROM dna_versions WHERE pack_name=?", (pack_name,))
        self.graph.conn.commit()
        return self.load_pack(pack_name)

    def available_packs(self) -> list[str]:
        return list(_PACKS.keys())
