"""DNA Pack loader — pre-built knowledge for MurBrain."""
import json
from pathlib import Path
from typing import Optional

DNA_DIR = Path(__file__).parent


def load_pack(brain, pack_name: str) -> int:
    """Load a built-in DNA pack into a brain."""
    pack_file = DNA_DIR / f"{pack_name}.json"
    if not pack_file.exists():
        available = [f.stem for f in DNA_DIR.glob("*.json")]
        raise FileNotFoundError(
            f"DNA pack '{pack_name}' not found. Available: {available}"
        )
    with open(pack_file) as f:
        data = json.load(f)
    return brain.load_dna(data)


def list_packs() -> list[str]:
    """List available DNA packs."""
    return [f.stem for f in DNA_DIR.glob("*.json")]


class DnaPack:
    """Builder for custom DNA packs."""

    def __init__(self, name: str, description: str = ""):
        self.name = name
        self.description = description
        self.concepts = []
        self.relationships = []
        self.facts = []

    def add_concept(self, name: str, tags: Optional[list] = None,
                    metadata: Optional[dict] = None):
        self.concepts.append({
            "name": name,
            "tags": tags or [],
            "metadata": metadata or {},
        })
        return self

    def add_relationship(self, source: str, target: str, weight: float = 0.5,
                        bidirectional: bool = True):
        self.relationships.append({
            "source": source, "target": target,
            "weight": weight, "bidirectional": bidirectional,
        })
        return self

    def add_fact(self, key: str, value: str, domain: Optional[str] = None):
        self.facts.append({
            "domain": domain or self.name,
            "key": key, "value": value,
        })
        return self

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "concepts": self.concepts,
            "relationships": self.relationships,
            "facts": self.facts,
        }

    def save(self, path: str):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
