"""DataToolsIngestor — RAG-Chunks, Q&A, Intents, Seeds → Brain."""

from __future__ import annotations

import glob
import json
import os
import uuid
from pathlib import Path

from ..graph import BrainGraph, _now
from ..models import Episode, Fact, Neuron, Synapse


class DataToolsIngestor:
    """Importiert Training-Daten aus verschiedenen Quellen ins Brain."""

    TRAINING_DIR = "/data/training/"

    def __init__(self, brain):
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self.group_id: str = brain.group_id

    def ingest_all(self) -> dict:
        """Alle verfügbaren Trainingsdaten importieren."""
        results: dict = {
            "timestamp": _now(),
            "rag_chunks": 0,
            "qa_pairs": 0,
            "intent_pairs": 0,
            "brain_seeds": 0,
        }

        base = Path(self.TRAINING_DIR)
        if not base.exists():
            return results

        results["rag_chunks"] = self.ingest_rag_chunks(str(base / "rag_chunks" / "*.json"))
        results["qa_pairs"] = self.ingest_qa_pairs(str(base / "qa_pairs" / "*.json"))
        results["intent_pairs"] = self.ingest_intent_pairs(str(base / "intents" / "*.json"))
        results["brain_seeds"] = self.ingest_brain_seeds(str(base / "seeds" / "*.json"))

        return results

    def ingest_rag_chunks(self, glob_pattern: str) -> int:
        """RAG-Chunks → Neuronen + Fakten + Synapsen."""
        count = 0

        for filepath in glob.glob(glob_pattern):
            try:
                with open(filepath, encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            chunks = data if isinstance(data, list) else data.get("chunks", [])

            for chunk in chunks:
                text = chunk.get("text", "")
                metadata = chunk.get("metadata", {})
                topic = metadata.get("topic") or metadata.get("title") or ""

                if not text:
                    continue

                # Neuron für Topic
                nid = None
                if topic:
                    existing = self.graph.find_neuron(topic, self.group_id)
                    if existing:
                        nid = existing.id
                    else:
                        nid = str(uuid.uuid4())
                        neuron = Neuron(
                            id=nid,
                            name=topic,
                            neuron_type="entity",
                            entity_type=metadata.get("entity_type", "concept"),
                            summary=text[:200],
                            group_id=self.group_id,
                            attributes_json=json.dumps(metadata, ensure_ascii=False),
                        )
                        self.graph.upsert_neuron(neuron)

                # Episode
                episode = Episode(
                    id=str(uuid.uuid4()),
                    content=text[:2000],
                    episode_type="rag_chunk",
                    source="data_tools",
                    source_description=os.path.basename(filepath),
                    reference_time=_now(),
                    group_id=self.group_id,
                    metadata_json=json.dumps(metadata, ensure_ascii=False),
                )
                self.graph.add_episode(episode)

                # Fakten aus Metadata
                if nid and metadata:
                    for key, value in metadata.items():
                        if key not in ("topic", "title", "entity_type") and isinstance(value, str):
                            fact = Fact(
                                id=str(uuid.uuid4()),
                                neuron_id=nid,
                                fact_type="attribute",
                                key=key,
                                value=value,
                                valid_from=_now(),
                                source="rag_ingest",
                                group_id=self.group_id,
                            )
                            self.graph.add_fact(fact)

                count += 1

        return count

    def ingest_qa_pairs(self, glob_pattern: str) -> int:
        """Q&A-Paare → LoRA Training Queue."""
        count = 0

        for filepath in glob.glob(glob_pattern):
            try:
                with open(filepath, encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            pairs = data if isinstance(data, list) else data.get("pairs", [])

            for pair in pairs:
                question = pair.get("question") or pair.get("q", "")
                answer = pair.get("answer") or pair.get("a", "")

                if not question or not answer:
                    continue

                # Als Episode speichern
                episode = Episode(
                    id=str(uuid.uuid4()),
                    content=f"Q: {question}\nA: {answer}",
                    episode_type="qa_pair",
                    source="data_tools",
                    source_description=os.path.basename(filepath),
                    reference_time=_now(),
                    group_id=self.group_id,
                    metadata_json=json.dumps({
                        "question": question,
                        "answer": answer,
                        "training_type": "lora",
                        **{k: v for k, v in pair.items() if k not in ("question", "answer", "q", "a")},
                    }, ensure_ascii=False),
                )
                self.graph.add_episode(episode)
                count += 1

        return count

    def ingest_intent_pairs(self, glob_pattern: str) -> int:
        """Intent-Paare → MurAssistent Mapping."""
        count = 0

        for filepath in glob.glob(glob_pattern):
            try:
                with open(filepath, encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            intents = data if isinstance(data, list) else data.get("intents", [])

            for intent in intents:
                intent_name = intent.get("intent", "")
                examples = intent.get("examples", [])

                if not intent_name or not examples:
                    continue

                # Intent als Neuron
                existing = self.graph.find_neuron(f"intent:{intent_name}", self.group_id)
                if existing:
                    nid = existing.id
                else:
                    nid = str(uuid.uuid4())
                    neuron = Neuron(
                        id=nid,
                        name=f"intent:{intent_name}",
                        neuron_type="pattern",
                        entity_type="concept",
                        summary=f"Intent: {intent_name}",
                        group_id=self.group_id,
                        attributes_json=json.dumps({
                            "intent": intent_name,
                            "example_count": len(examples),
                            "action": intent.get("action", ""),
                        }, ensure_ascii=False),
                    )
                    self.graph.upsert_neuron(neuron)

                # Beispiele als Episoden
                for example in examples:
                    episode = Episode(
                        id=str(uuid.uuid4()),
                        content=example,
                        episode_type="intent_example",
                        source="data_tools",
                        reference_time=_now(),
                        group_id=self.group_id,
                        metadata_json=json.dumps({
                            "intent": intent_name,
                            "action": intent.get("action", ""),
                        }, ensure_ascii=False),
                    )
                    self.graph.add_episode(episode)
                    count += 1

        return count

    def ingest_brain_seeds(self, glob_pattern: str) -> int:
        """Seeds → direkt als Neuronen + Synapsen."""
        count = 0

        for filepath in glob.glob(glob_pattern):
            try:
                with open(filepath, encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            seeds = data if isinstance(data, list) else data.get("seeds", [])

            for seed in seeds:
                name = seed.get("name", "")
                if not name:
                    continue

                # Neuron
                nid = seed.get("id") or str(uuid.uuid4())
                neuron = Neuron(
                    id=nid,
                    name=name,
                    neuron_type=seed.get("neuron_type", "entity"),
                    entity_type=seed.get("entity_type", "concept"),
                    summary=seed.get("summary", ""),
                    aliases_json=json.dumps(seed.get("aliases", [])),
                    attributes_json=json.dumps(seed.get("attributes", {}), ensure_ascii=False),
                    group_id=self.group_id,
                )
                self.graph.upsert_neuron(neuron)

                # Fakten
                for key, value in seed.get("facts", {}).items():
                    fact = Fact(
                        id=str(uuid.uuid4()),
                        neuron_id=nid,
                        fact_type="attribute",
                        key=key,
                        value=str(value),
                        valid_from=_now(),
                        source="seed",
                        group_id=self.group_id,
                    )
                    self.graph.add_fact(fact)

                # Synapsen
                for rel in seed.get("relations", []):
                    target_name = rel.get("target", "")
                    target = self.graph.find_neuron(target_name, self.group_id)
                    if target:
                        syn = Synapse(
                            id=str(uuid.uuid4()),
                            source_id=nid,
                            target_id=target.id,
                            weight=rel.get("weight", 0.5),
                            relation_type=rel.get("type", "associated"),
                            bidirectional=rel.get("bidirectional", False),
                            group_id=self.group_id,
                        )
                        self.graph.add_synapse(syn)

                count += 1

        return count

    def build_dna_from_tools(self, output_dir: str) -> list[str]:
        """Tool-Outputs → DNA-Packs für Kunden-Brains."""
        os.makedirs(output_dir, exist_ok=True)
        built: list[str] = []

        neurons = self.graph.get_all_neurons(self.group_id)
        synapses = self.graph.get_all_active_synapses()

        # Nach Entity-Type gruppieren
        type_groups: dict[str, list] = {}
        for n in neurons:
            if not n.sensitive:
                type_groups.setdefault(n.entity_type, []).append(n)

        for etype, type_neurons in type_groups.items():
            pack_name = f"dna_{etype}"
            pack_data: dict = {
                "name": pack_name,
                "version": "1.0.0",
                "generated_at": _now(),
                "neurons": [],
                "synapses": [],
            }

            neuron_ids = {n.id for n in type_neurons}

            for n in type_neurons:
                pack_data["neurons"].append({
                    "id": n.id,
                    "name": n.name,
                    "neuron_type": n.neuron_type,
                    "entity_type": n.entity_type,
                    "summary": n.summary,
                    "aliases": json.loads(n.aliases_json),
                    "attributes": json.loads(n.attributes_json),
                })

            for syn in synapses:
                if syn.source_id in neuron_ids and syn.target_id in neuron_ids:
                    pack_data["synapses"].append({
                        "source_id": syn.source_id,
                        "target_id": syn.target_id,
                        "weight": syn.weight,
                        "relation_type": syn.relation_type,
                        "bidirectional": syn.bidirectional,
                    })

            # Content-Hash
            import hashlib
            content_str = json.dumps(
                {k: v for k, v in pack_data.items() if k != "content_hash"},
                sort_keys=True,
            )
            pack_data["content_hash"] = hashlib.sha256(content_str.encode()).hexdigest()

            output_path = os.path.join(output_dir, f"{pack_name}.json")
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(pack_data, f, ensure_ascii=False, indent=2)

            built.append(output_path)

        return built
