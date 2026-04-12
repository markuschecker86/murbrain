"""murOS Ökosystem-Map — Zentrale Tool-Registry."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from .graph import BrainGraph, _now
from .models import Neuron, Synapse, Fact

MUROS_ECOSYSTEM: dict[str, dict] = {
    "EPU-Cockpit": {
        "type": "product", "category": "anchor", "status": "phase_1_complete",
        "tech_stack": ["Python 3.11", "FastAPI", "SQLAlchemy", "SQLite", "CustomTkinter"],
        "integrates_with": ["KassaLight.at", "Zeiterfassung", "Förder-Finder"],
        "regulatory": ["EAR", "SVS", "FinanzOnline", "Kleinunternehmerregelung"],
    },
    "HandwerkerPro": {
        "type": "product", "category": "standalone_connector", "status": "completed",
        "connects_to": "EPU-Cockpit",
    },
    "KassaLight.at": {
        "type": "product", "category": "standalone_connector", "status": "completed",
        "regulatory": ["RKSV"], "connects_to": "EPU-Cockpit",
    },
    "Marktstand-Manager": {
        "type": "product", "category": "standalone_connector", "status": "completed",
        "tech_stack": ["React", "PWA"], "connects_to": "EPU-Cockpit",
    },
    "MeinVerein.at": {
        "type": "product", "category": "standalone", "status": "completed",
        "regulatory": ["ZVR"],
    },
    "MeinStall.at": {
        "type": "product", "category": "standalone", "status": "completed",
        "regulatory": ["AMA", "VIS", "ÖPUL"],
    },
    "MeineMiete.at": {
        "type": "product", "category": "standalone", "status": "v0.2.0",
        "regulatory": ["MRG"],
    },
    "FörderCheck.at": {
        "type": "product", "category": "standalone", "status": "v6",
    },
    "Förderantrags-Helfer": {
        "type": "product", "category": "standalone", "status": "mvp_complete",
    },
    "BabySchlaf.at": {
        "type": "product", "category": "standalone", "status": "live",
    },
    "MurSwarm": {"type": "dev_tool", "status": "v6"},
    "MurAssistant": {"type": "dev_tool", "status": "completed"},
    "MurCodeGraph": {"type": "dev_tool", "status": "in_development"},
    "MurBrain": {"type": "dev_tool", "status": "in_development"},
    "TRADERBOT": {"type": "finance_tool", "status": "v1.0"},
    "HörbuchStudio": {"type": "content_tool", "status": "v3.1"},
    "BuchFabrik": {"type": "content_tool", "status": "v4.4"},
    "AI Content Studio": {"type": "content_tool", "status": "v61"},
    # Konkurrenz
    "BuchhaltGenie": {"type": "competitor", "threat_level": "highest_single_product"},
    "Zoho One": {"type": "competitor", "threat_level": "structurally_closest"},
}


class MurOSEcosystem:
    """Verwaltet das murOS Ökosystem als Neuronen + Synapsen im Graph."""

    def __init__(self, brain):
        """brain: MurBrain-Instanz."""
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self.group_id: str = brain.group_id

    def initialize(self) -> None:
        """Alle Einträge als Neuronen + Synapsen in den Graph laden."""
        now = _now()
        product_ids: dict[str, str] = {}

        for name, info in MUROS_ECOSYSTEM.items():
            nid = f"ecosystem:{name.lower().replace(' ', '_').replace('.', '_')}"
            product_ids[name] = nid

            # Entity-Type aus Tool-Type ableiten
            etype = info["type"]
            if etype == "competitor":
                entity_type = "competitor"
            elif etype in ("dev_tool", "finance_tool", "content_tool"):
                entity_type = "tool"
            else:
                entity_type = "product"

            neuron = Neuron(
                id=nid,
                name=name,
                neuron_type="entity",
                entity_type=entity_type,
                group_id=self.group_id,
                attributes_json=json.dumps(info, ensure_ascii=False),
                created_at=now,
                updated_at=now,
            )
            self.graph.upsert_neuron(neuron)

            # Status als Fakt
            if "status" in info:
                fact = Fact(
                    id=str(uuid.uuid4()),
                    neuron_id=nid,
                    fact_type="status",
                    key="status",
                    value=info["status"],
                    valid_from=now,
                    source="ecosystem_init",
                    group_id=self.group_id,
                    created_at=now,
                )
                self.graph.add_fact(fact)

        # Synapsen: connects_to + integrates_with
        for name, info in MUROS_ECOSYSTEM.items():
            src_id = product_ids[name]
            connects = info.get("connects_to")
            if connects and connects in product_ids:
                syn = Synapse(
                    id=str(uuid.uuid4()),
                    source_id=src_id,
                    target_id=product_ids[connects],
                    weight=0.8,
                    relation_type="connects_to",
                    bidirectional=True,
                    group_id=self.group_id,
                    created_at=now,
                )
                self.graph.add_synapse(syn)

            for target_name in info.get("integrates_with", []):
                if target_name in product_ids:
                    syn = Synapse(
                        id=str(uuid.uuid4()),
                        source_id=src_id,
                        target_id=product_ids[target_name],
                        weight=0.6,
                        relation_type="integrates_with",
                        bidirectional=True,
                        group_id=self.group_id,
                        created_at=now,
                    )
                    self.graph.add_synapse(syn)

    def update_status(self, product: str, new_status: str, reason: str | None = None) -> None:
        """Status eines Produkts aktualisieren."""
        neuron = self.graph.find_neuron(product, self.group_id)
        if not neuron:
            raise ValueError(f"Produkt '{product}' nicht im Ökosystem gefunden")

        now = _now()
        # Alten Status invalidieren
        old_facts = self.graph.get_current_facts(neuron.id)
        for f in old_facts:
            if f.key == "status":
                new_id = str(uuid.uuid4())
                self.graph.invalidate_fact(f.id, new_id, now)

        # Neuen Status setzen
        fact = Fact(
            id=str(uuid.uuid4()),
            neuron_id=neuron.id,
            fact_type="status",
            key="status",
            value=new_status,
            valid_from=now,
            source="ecosystem_update",
            group_id=self.group_id,
            created_at=now,
        )
        self.graph.add_fact(fact)

        # Reason als Episode
        if reason:
            from .models import Episode
            ep = Episode(
                id=str(uuid.uuid4()),
                content=f"Status von {product} geändert auf '{new_status}': {reason}",
                episode_type="status_change",
                source="ecosystem",
                reference_time=now,
                group_id=self.group_id,
                created_at=now,
            )
            self.graph.add_episode(ep)

    def get_product_overview(self, product: str) -> dict:
        """Übersicht eines Produkts."""
        neuron = self.graph.find_neuron(product, self.group_id)
        if not neuron:
            return {}

        attrs = json.loads(neuron.attributes_json)
        facts = self.graph.get_current_facts(neuron.id)
        fact_dict = {f.key: f.value for f in facts}

        # Verbindungen
        connections: list[str] = []
        for syn in self.graph.get_synapses_from(neuron.id):
            target = self.graph.get_neuron(syn.target_id)
            if target:
                connections.append(target.name)
        for syn in self.graph.get_synapses_to(neuron.id):
            if syn.bidirectional:
                source = self.graph.get_neuron(syn.source_id)
                if source:
                    connections.append(source.name)

        return {
            "name": neuron.name,
            "type": attrs.get("type", "unknown"),
            "category": attrs.get("category", ""),
            "status": fact_dict.get("status", attrs.get("status", "unknown")),
            "tech_stack": attrs.get("tech_stack", []),
            "regulatory": attrs.get("regulatory", []),
            "connections": list(set(connections)),
            "activation": neuron.activation,
            "activation_count": neuron.activation_count,
        }

    def get_ecosystem_map(self) -> dict:
        """Komplette Ökosystem-Map."""
        products: list[dict] = []
        for name in MUROS_ECOSYSTEM:
            overview = self.get_product_overview(name)
            if overview:
                products.append(overview)

        # Kategorisiert
        categories: dict[str, list[dict]] = {}
        for p in products:
            cat = p.get("type", "unknown")
            categories.setdefault(cat, []).append(p)

        return {
            "total_products": len(products),
            "categories": categories,
            "products": products,
        }

    def get_roadmap(self) -> list[dict]:
        """Roadmap basierend auf Status."""
        roadmap: list[dict] = []
        status_order = {
            "in_development": 0, "mvp_complete": 1, "phase_1_complete": 2,
            "v0.2.0": 3, "completed": 4, "live": 5,
        }
        for name in MUROS_ECOSYSTEM:
            overview = self.get_product_overview(name)
            if overview and overview["type"] != "competitor":
                overview["priority"] = status_order.get(overview["status"], 10)
                roadmap.append(overview)

        roadmap.sort(key=lambda x: x["priority"])
        return roadmap

    def get_dependencies_of(self, product: str) -> dict:
        """Abhängigkeiten eines Produkts."""
        neuron = self.graph.find_neuron(product, self.group_id)
        if not neuron:
            return {"depends_on": [], "depended_by": []}

        depends_on: list[str] = []
        depended_by: list[str] = []

        for syn in self.graph.get_synapses_from(neuron.id):
            target = self.graph.get_neuron(syn.target_id)
            if target:
                depends_on.append(target.name)

        for syn in self.graph.get_synapses_to(neuron.id):
            source = self.graph.get_neuron(syn.source_id)
            if source:
                depended_by.append(source.name)

        return {"depends_on": depends_on, "depended_by": depended_by}
