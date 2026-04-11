"""MurBrain CLI — manage brains from the terminal."""
import json
import sys

try:
    import typer
    app = typer.Typer(help="🧠 MurBrain — Neuroscience-inspired memory for AI agents.")
except ImportError:
    app = None

from murbrain.brain import Brain


def main():
    if app is None:
        print("CLI requires typer: pip install murbrain[all]")
        sys.exit(1)
    app()


# ── Commands ──────────────────────────────────────

if app:
    @app.command()
    def think(
        db: str = typer.Argument(..., help="Path to brain database"),
        concept: str = typer.Argument(..., help="Concept to activate"),
        limit: int = typer.Option(20, help="Max results"),
    ):
        """Activate a concept and show all associations via spreading activation."""
        brain = Brain(db)
        result = brain.think(concept, max_results=limit)
        if not result:
            typer.echo(f"No neurons found for '{concept}'")
            raise typer.Exit(1)
        typer.echo(f"\n🧠 Spreading Activation: '{concept}'\n")
        for name, activation in result.items():
            bar = "█" * int(activation * 30)
            color = typer.colors.CYAN if activation > 0.5 else typer.colors.WHITE
            typer.echo(typer.style(f"  {name:25s} {activation:.3f} {bar}", fg=color))
        brain.close()

    @app.command()
    def learn(
        db: str = typer.Argument(..., help="Path to brain database"),
        concept_a: str = typer.Argument(..., help="First concept"),
        concept_b: str = typer.Argument(..., help="Second concept"),
        weight: float = typer.Option(0.5, help="Synapse weight (0.0-1.0)"),
    ):
        """Create or strengthen a connection between two concepts."""
        brain = Brain(db)
        brain.learn(concept_a, concept_b, weight=weight)
        typer.echo(f"✅ Learned: {concept_a} ←({weight})→ {concept_b}")
        brain.close()

    @app.command()
    def observe(
        db: str = typer.Argument(..., help="Path to brain database"),
        concept_a: str = typer.Argument(..., help="First concept"),
        concept_b: str = typer.Argument(..., help="Second concept"),
    ):
        """Record co-activation (Hebbian strengthening)."""
        brain = Brain(db)
        new_weight = brain.observe(concept_a, concept_b)
        typer.echo(f"🔗 Observed: {concept_a} + {concept_b} → weight: {new_weight:.3f}")
        brain.close()

    @app.command()
    def stats(db: str = typer.Argument(..., help="Path to brain database")):
        """Show brain statistics."""
        brain = Brain(db)
        s = brain.stats()
        typer.echo(f"\n🧠 Brain: {db}\n")
        typer.echo(f"  Neurons:         {s['neurons']}")
        typer.echo(f"  Synapses:        {s['synapses']}")
        typer.echo(f"  DNA Facts:       {s['dna_facts']}")
        typer.echo(f"  Avg Weight:      {s['avg_synapse_weight']:.3f}")
        brain.close()

    @app.command(name="load-dna")
    def load_dna_cmd(
        db: str = typer.Argument(..., help="Path to brain database"),
        pack: str = typer.Argument(..., help="DNA pack name or path to JSON file"),
    ):
        """Load a DNA knowledge pack into the brain."""
        brain = Brain(db)
        if pack.endswith(".json"):
            with open(pack) as f:
                data = json.load(f)
            loaded = brain.load_dna(data)
        else:
            from murbrain.dna import load_pack
            loaded = load_pack(brain, pack)
        typer.echo(f"🧬 Loaded DNA pack '{pack}': {loaded} relationships")
        s = brain.stats()
        typer.echo(f"   Brain now has {s['neurons']} neurons, {s['synapses']} synapses")
        brain.close()

    @app.command()
    def export(
        db: str = typer.Argument(..., help="Path to brain database"),
        output: str = typer.Argument(..., help="Output JSON file path"),
    ):
        """Export the entire brain as JSON."""
        brain = Brain(db)
        data = brain.export_json()
        with open(output, "w") as f:
            json.dump(data, f, indent=2)
        typer.echo(f"📤 Exported {len(data['neurons'])} neurons, {len(data['synapses'])} synapses → {output}")
        brain.close()

    @app.command()
    def merge(
        source: str = typer.Argument(..., help="Source brain database"),
        target: str = typer.Argument(..., help="Target brain database"),
        strategy: str = typer.Option("strongest", help="Conflict strategy: strongest or average"),
    ):
        """Merge one brain into another."""
        src = Brain(source)
        tgt = Brain(target)
        added = tgt.merge_from(src, conflict_strategy=strategy)
        typer.echo(f"🔀 Merged {source} → {target}: {added} new synapses added")
        s = tgt.stats()
        typer.echo(f"   Target brain: {s['neurons']} neurons, {s['synapses']} synapses")
        src.close()
        tgt.close()

    @app.command()
    def forget(
        db: str = typer.Argument(..., help="Path to brain database"),
        concept: str = typer.Argument(..., help="Concept to forget"),
    ):
        """Remove a concept and all its connections."""
        brain = Brain(db)
        if brain.forget(concept):
            typer.echo(f"🗑️  Forgot '{concept}' and all connections")
        else:
            typer.echo(f"❌ Concept '{concept}' not found")
        brain.close()

    @app.command(name="mcp-serve")
    def mcp_serve(
        db: str = typer.Argument(..., help="Path to brain database"),
    ):
        """Start MurBrain as an MCP server (stdio transport)."""
        try:
            from murbrain.adapters.mcp_server import serve
            serve(db)
        except ImportError:
            typer.echo("MCP server requires: pip install murbrain[mcp]")
            raise typer.Exit(1)

    @app.command()
    def viz(
        db: str = typer.Argument(..., help="Path to brain database"),
        port: int = typer.Option(3333, help="HTTP port for visualization"),
    ):
        """Open interactive 3D brain visualization in browser."""
        try:
            from murbrain.adapters.viz_server import serve_viz
            serve_viz(db, port)
        except ImportError:
            typer.echo("Visualization requires: pip install murbrain[viz]")
            raise typer.Exit(1)
