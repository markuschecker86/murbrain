"""MurBrain MCP Server — Exposes MurBrain as persistent memory for Claude Desktop.

Usage:
    python3 -m murbrain.mcp_server --mode stdio --db ~/.murbrain/brain.db
    python3 -m murbrain.mcp_server --mode http --port 8100
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

from fastmcp import FastMCP

# Ensure the project root is importable
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from murbrain.graph import BrainGraph, _now
from murbrain.models import Neuron, Synapse
from murbrain.memory import MurBrain

# ── Globals (set in main()) ──
_brain: MurBrain | None = None

mcp = FastMCP(
    "MurBrain",
    instructions="Assoziatives neuronales Gedächtnis — Spreading Activation, Hebbian Learning, Ebbinghaus Decay. 100% offline, SQLite-basiert.",
)


def _get_brain() -> MurBrain:
    """Return the global brain instance, raising if not initialized."""
    if _brain is None:
        raise RuntimeError("Brain not initialized. Start the server with --db <path>.")
    return _brain


# ── 1. recall ──

@mcp.tool()
def recall(query: str, max_hops: int = 3, limit: int = 10) -> str:
    """Recall knowledge from MurBrain via Spreading Activation.

    Searches the associative network and returns the most activated neurons.

    Args:
        query: Search term or concept (e.g., "React", "Müller", "Rechnung")
        max_hops: Maximum spreading activation hops (1-5, default 3)
        limit: Maximum number of results (default 10)

    Returns:
        JSON with activated neurons sorted by activation strength.
    """
    brain = _get_brain()
    result = brain.network.query(query, brain.group_id)
    activated = result.get("activated", [])[:limit]

    nodes = []
    for neuron, activation in activated:
        facts = brain.graph.get_current_facts(neuron.id)
        nodes.append({
            "id": neuron.id,
            "name": neuron.name,
            "type": neuron.entity_type,
            "activation": round(activation, 4),
            "facts": {f.key: f.value for f in facts[:5]},
        })

    return json.dumps({"query": query, "results": nodes, "count": len(nodes)}, ensure_ascii=False, indent=2)


# ── 2. remember ──

@mcp.tool()
def remember(content: str, context: str | None = None, related_to: str | None = None) -> str:
    """Remember something in MurBrain. Creates neurons and synapses via Hebbian Learning.

    Args:
        content: What to remember (e.g., "React Projekt mit TypeScript")
        context: Optional context/category (e.g., "projekt", "kunde")
        related_to: Optional existing concept to link to (creates synapse)

    Returns:
        JSON with created neurons and connections.
    """
    brain = _get_brain()
    now = _now()

    # Build event for observe
    event = {
        "content": content,
        "type": context or "memory",
        "source": "mcp",
        "time": now,
    }

    import asyncio
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            episode = pool.submit(asyncio.run, brain.observe(event)).result()
    else:
        episode = asyncio.run(brain.observe(event))

    result = {"episode_id": episode.id, "content": content}

    # If related_to specified, find that neuron and create explicit synapse
    if related_to:
        target = brain.graph.find_neuron(related_to, brain.group_id)
        if target:
            # Find neurons from the episode to connect
            ep_neurons = brain.graph.get_neurons_for_episode(episode.id)
            for n in ep_neurons:
                synapse = Synapse(
                    id=str(uuid.uuid4()),
                    source_id=n.id,
                    target_id=target.id,
                    weight=0.5,
                    relation_type="related",
                    group_id=brain.group_id,
                    created_at=now,
                )
                brain.graph.add_synapse(synapse)
            result["linked_to"] = target.name

    return json.dumps(result, ensure_ascii=False, indent=2)


# ── 3. connect ──

@mcp.tool()
def connect(node_a: str, node_b: str, weight: float = 0.5) -> str:
    """Create or strengthen a synapse between two concepts.

    Args:
        node_a: First concept name (e.g., "React")
        node_b: Second concept name (e.g., "Frontend")
        weight: Connection strength 0.0-1.0 (default 0.5)

    Returns:
        JSON with connection details.
    """
    brain = _get_brain()
    now = _now()

    neuron_a = brain.graph.find_neuron(node_a, brain.group_id)
    neuron_b = brain.graph.find_neuron(node_b, brain.group_id)

    # Auto-create neurons if they don't exist
    if not neuron_a:
        neuron_a = Neuron(
            id=str(uuid.uuid4()),
            name=node_a,
            neuron_type="entity",
            entity_type="concept",
            aliases_json="[]",
            group_id=brain.group_id,
            created_at=now,
            updated_at=now,
        )
        brain.graph.upsert_neuron(neuron_a)

    if not neuron_b:
        neuron_b = Neuron(
            id=str(uuid.uuid4()),
            name=node_b,
            neuron_type="entity",
            entity_type="concept",
            aliases_json="[]",
            group_id=brain.group_id,
            created_at=now,
            updated_at=now,
        )
        brain.graph.upsert_neuron(neuron_b)

    synapse = Synapse(
        id=str(uuid.uuid4()),
        source_id=neuron_a.id,
        target_id=neuron_b.id,
        weight=max(0.0, min(1.0, weight)),
        relation_type="associated",
        bidirectional=True,
        group_id=brain.group_id,
        created_at=now,
    )
    brain.graph.add_synapse(synapse)

    return json.dumps({
        "connected": True,
        "node_a": neuron_a.name,
        "node_b": neuron_b.name,
        "weight": synapse.weight,
    }, ensure_ascii=False, indent=2)


# ── 4. forget ──

@mcp.tool()
def forget(concept: str) -> str:
    """Forget a concept — sets activation to 0 and marks synapses dormant.

    Does NOT delete data (DSGVO-compliant decay, not deletion).

    Args:
        concept: Name of the concept to forget (e.g., "React")

    Returns:
        JSON with forget result.
    """
    brain = _get_brain()
    neuron = brain.graph.find_neuron(concept, brain.group_id)

    if not neuron:
        return json.dumps({"forgotten": False, "reason": f"Concept '{concept}' not found."}, ensure_ascii=False)

    brain.forget(neuron.id)

    return json.dumps({
        "forgotten": True,
        "concept": neuron.name,
        "id": neuron.id,
    }, ensure_ascii=False, indent=2)


# ── 5. status ──

@mcp.tool()
def status() -> str:
    """Get MurBrain status — neuron count, synapse count, and top clusters.

    Returns:
        JSON with brain statistics.
    """
    brain = _get_brain()
    stats = brain.stats()

    # Get top neurons by activation
    all_neurons = brain.graph.get_all_neurons(brain.group_id)
    top = sorted(all_neurons, key=lambda n: n.activation, reverse=True)[:10]
    top_clusters = [{"name": n.name, "type": n.entity_type, "activation": round(n.activation, 4)} for n in top]

    return json.dumps({
        "neurons": stats.get("neurons", 0),
        "synapses": stats.get("synapses", 0),
        "episodes": stats.get("episodes", 0),
        "top_clusters": top_clusters,
    }, ensure_ascii=False, indent=2)


# ── 6. search ──

@mcp.tool()
def search(query: str, limit: int = 20) -> str:
    """Full-text search across MurBrain neurons via FTS5.

    Args:
        query: Search term (supports SQLite FTS5 syntax, e.g., "Type*")
        limit: Maximum results (default 20)

    Returns:
        JSON with matching neurons.
    """
    brain = _get_brain()
    results = brain.graph.search_neurons(query, brain.group_id, limit=limit)

    nodes = []
    for neuron in results:
        nodes.append({
            "id": neuron.id,
            "name": neuron.name,
            "type": neuron.entity_type,
            "activation": round(neuron.activation, 4),
        })

    return json.dumps({"query": query, "results": nodes, "count": len(nodes)}, ensure_ascii=False, indent=2)


# ── CLI + Main ──

def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="murbrain.mcp_server",
        description="MurBrain MCP Server — Assoziatives Gedächtnis für Claude Desktop",
    )
    parser.add_argument("--mode", choices=["stdio", "http"], default="stdio",
                        help="Transport mode (default: stdio)")
    parser.add_argument("--db", type=str, default=os.path.expanduser("~/.murbrain/brain.db"),
                        help="Brain DB path (default: ~/.murbrain/brain.db)")
    parser.add_argument("--port", type=int, default=8100,
                        help="HTTP port (default: 8100)")
    parser.add_argument("--host", type=str, default="0.0.0.0",
                        help="HTTP host (default: 0.0.0.0)")
    parser.add_argument("--auto-remember", action="store_true",
                        help="Automatically remember all interactions")
    parser.add_argument("--decay-interval", type=int, default=3600,
                        help="Decay interval in seconds (default: 3600)")
    return parser.parse_args(args)


def main(args: list[str] | None = None) -> None:
    global _brain
    opts = parse_args(args)

    # Ensure DB directory exists
    db_dir = os.path.dirname(opts.db)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    # Initialize brain
    _brain = MurBrain(opts.db)

    # Run server
    if opts.mode == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="sse", host=opts.host, port=opts.port)


if __name__ == "__main__":
    main()
