"""MurBrain Datenmodell — Neuronen, Synapsen, Episoden, Fakten."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Neuron:
    id: str
    name: str
    neuron_type: str  # 'entity' | 'concept' | 'event' | 'pattern' | 'decision'
    entity_type: str  # 'project' | 'tool' | 'person' | 'regulatory' | ...
    activation: float = 0.0
    resting_potential: float = 0.0
    threshold: float = 0.3
    last_activated: str = ""
    activation_count: int = 0
    summary: str = ""
    aliases_json: str = "[]"
    attributes_json: str = "{}"
    sensitive: bool = False
    group_id: str = "default"
    created_at: str = ""
    updated_at: str = ""


@dataclass
class Synapse:
    id: str
    source_id: str
    target_id: str
    weight: float = 0.1
    relation_type: str = "associated"
    bidirectional: bool = False
    formation_count: int = 1
    last_strengthened: str = ""
    decay_rate: float = 0.01
    valid_from: str = ""
    valid_until: str | None = None
    episode_ids_json: str = "[]"
    dormant: bool = False
    group_id: str = "default"
    created_at: str = ""


@dataclass
class Episode:
    id: str
    content: str
    episode_type: str  # 'message' | 'transaction' | 'booking' | ...
    source: str
    source_description: str = ""
    reference_time: str = ""
    created_at: str = ""
    group_id: str = "default"
    metadata_json: str = "{}"
    processed: bool = False
    experience_id: str | None = None
    intensity: float = 0.5


@dataclass
class Experience:
    """Erlebnis = Cluster zusammenhängender Episoden."""
    id: str
    title: str
    summary: str = ""
    start_time: str = ""
    end_time: str | None = None
    episode_count: int = 0
    dominant_neurons_json: str = "[]"
    group_id: str = "default"
    created_at: str = ""


@dataclass
class Fact:
    id: str
    neuron_id: str
    fact_type: str  # 'attribute' | 'status' | 'metric' | 'decision' | ...
    key: str
    value: str
    valid_from: str = ""
    valid_until: str | None = None
    confidence: float = 1.0
    episode_id: str = ""
    superseded_by: str | None = None
    source: str = "extracted"
    group_id: str = "default"
    created_at: str = ""


@dataclass
class EpisodicEdge:
    episode_id: str
    neuron_id: str
    role: str = "mentioned"  # 'mentioned' | 'subject' | 'object' | 'context' | 'changed' | 'created'


@dataclass
class ExtractionResult:
    entities: list[dict] = field(default_factory=list)
    relationships: list[dict] = field(default_factory=list)
    facts: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
