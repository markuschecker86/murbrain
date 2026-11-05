"""MurBrain CLI — Command Line Interface."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from .memory import MurBrain


def get_default_db() -> str:
    return os.environ.get("MURBRAIN_DB", os.path.expanduser("~/.murbrain/brain.db"))


def _ensure_db_dir(db: str) -> None:
    """Create the parent directory; a bare file name has none."""
    parent = os.path.dirname(db)
    if parent:
        os.makedirs(parent, exist_ok=True)


def cmd_init(args: argparse.Namespace) -> None:
    db = args.db or get_default_db()
    _ensure_db_dir(db)
    brain = MurBrain(db)
    s = brain.stats()
    print(f"Brain initialisiert: {db}")
    print(f"  Neuronen: {s['neurons']}, Synapsen: {s['synapses']}, Fakten: {s['facts']}")
    brain.close()


def cmd_load_dna(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    count = brain.load_dna(args.pack)
    print(f"DNA-Pack '{args.pack}' geladen: {count} Elemente")
    s = brain.stats()
    print(f"  Neuronen: {s['neurons']}, Synapsen: {s['synapses']}, Fakten: {s['facts']}")
    brain.close()


def cmd_observe(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    event = {"content": args.text, "type": args.type or "message", "source": "cli"}
    loop = asyncio.new_event_loop()
    ep = loop.run_until_complete(brain.observe(event))
    loop.close()
    print(f"Episode gespeichert: {ep.id[:8]}...")
    print(f"  Typ: {ep.episode_type}, Intensität: {ep.intensity}")
    brain.close()


def cmd_think(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    result = brain.think(args.query)

    # Briefing-Ergebnis → an cmd_briefing delegieren
    if result.get("type") == "briefing":
        args_ns = argparse.Namespace(db=args.db)
        cmd_briefing(args_ns)
        return

    activated = result.get("activated", [])
    if not activated:
        print("Keine relevanten Neuronen aktiviert.")
    else:
        print(f"Aktivierte Neuronen ({len(activated)}):\n")
        for neuron, act in activated[:15]:
            facts = brain.get_facts(neuron.id)
            fact_str = ""
            if facts:
                fact_str = " | " + ", ".join(f"{f.key}={f.value}" for f in facts[:3])
            print(f"  {act:.2f}  {neuron.name} ({neuron.entity_type}){fact_str}")
    if result.get("insights"):
        print(f"\nInsights:")
        for ins in result["insights"]:
            print(f"  - {ins}")
    brain.close()


def cmd_recall(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    neurons = brain.recall(args.query, max_results=args.max or 10)
    if not neurons:
        print("Nichts gefunden.")
    else:
        for n in neurons:
            print(f"  {n.name} ({n.entity_type}) — {n.summary[:80] if n.summary else ''}")
    brain.close()


def cmd_entity(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    neuron = brain.get_entity(args.name)
    if not neuron:
        print(f"Entity '{args.name}' nicht gefunden.")
        brain.close()
        return

    print(f"\n  {neuron.name}")
    print(f"  Typ: {neuron.entity_type} | Neuron-Typ: {neuron.neuron_type}")
    print(f"  Aktivierung: {neuron.activation:.2f} | Zähler: {neuron.activation_count}")
    if neuron.summary:
        print(f"  {neuron.summary}")
    aliases = json.loads(neuron.aliases_json)
    if aliases:
        print(f"  Aliases: {', '.join(aliases)}")

    facts = brain.get_facts(neuron.id)
    if facts:
        print(f"\n  Fakten:")
        for f in facts:
            print(f"    {f.key}: {f.value} (Quelle: {f.source}, Konfidenz: {f.confidence})")

    if args.history:
        episodes = brain.graph.get_episodes_for_neuron(neuron.id, limit=10)
        if episodes:
            print(f"\n  Letzte Episoden:")
            for ep in episodes:
                print(f"    [{ep.reference_time[:10]}] {ep.content[:80]}")

    brain.close()


def cmd_associations(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    neuron = brain.get_entity(args.name)
    if not neuron:
        print(f"Entity '{args.name}' nicht gefunden.")
        brain.close()
        return

    assocs = brain.get_associations(neuron.id)
    print(f"\n  Assoziationen von {neuron.name}:\n")
    if not assocs:
        print("  Keine Assoziationen gefunden.")
    else:
        for target, weight, rel in assocs:
            print(f"  {weight:.2f}  —[{rel}]→  {target.name} ({target.entity_type})")
    brain.close()


def cmd_stats(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    s = brain.stats()
    print(f"\n  MurBrain Statistiken:")
    print(f"  Neuronen:         {s['neurons']}")
    print(f"  Synapsen:         {s['synapses']} (dormant: {s['synapses_dormant']})")
    print(f"  Episoden:         {s['episodes']}")
    print(f"  Fakten:           {s['facts']}")
    print(f"  DB: {brain.db_path}")
    brain.close()


def cmd_briefing(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    result = brain.briefing()
    health = result["health"]

    # Ampel-Symbol
    ampel = {"green": "GRÜN", "yellow": "GELB", "red": "ROT"}
    print(f"\n  === MurBrain Briefing ===\n")
    print(f"  Gesundheit: {ampel.get(health['overall'], health['overall'])} — {health['one_liner']}")

    # Dimensionen
    for dim, data in health["dimensions"].items():
        symbol = {"green": "+", "yellow": "~", "red": "!"}[data["status"]]
        print(f"    [{symbol}] {dim}: {data['detail']}")

    # Proaktive Vorschläge
    suggestions = result.get("suggestions", [])
    if suggestions:
        print(f"\n  Vorschläge ({len(suggestions)}):")
        for s in suggestions[:5]:
            print(f"    [{s['priority'].upper()}] {s['title']}")
            print(f"           {s['description']}")

    # Offene Loops
    open_loops = result.get("open_loops", [])
    if open_loops:
        print(f"\n  Offene Aufgaben ({len(open_loops)}):")
        for ol in open_loops[:5]:
            print(f"    - {ol['neuron_name']} (offen seit {ol['staleness_days']} Tagen)")

    # Predictions
    predictions = result.get("predictions", [])
    if predictions:
        print(f"\n  Bald fällig:")
        for p in predictions[:5]:
            print(f"    - in {p['days_until']}d: {p['description'][:70]}")

    print()
    brain.close()


def cmd_health(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    health = brain.health.get_health_score(brain.group_id)

    ampel = {"green": "GRÜN", "yellow": "GELB", "red": "ROT"}
    print(f"\n  Betriebsgesundheit: {ampel.get(health['overall'], health['overall'])}")
    print(f"  {health['one_liner']}\n")

    for dim, data in health["dimensions"].items():
        symbol = {"green": "+", "yellow": "~", "red": "!"}[data["status"]]
        print(f"  [{symbol}] {dim:20s} {data['detail']}")
        if data.get("trend"):
            print(f"  {'':22s} Trend: {data['trend']}")

    if health.get("top_action"):
        print(f"\n  Top-Aktion: {health['top_action']}")
    print()

    if args.widget:
        widget = brain.health.get_widget_state(brain.group_id)
        print(f"  Widget: Farbe={widget['color']}, Puls={widget['pulse_speed']}, Badge={widget['badge_count']}")

    brain.close()


def cmd_what_if(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    result = brain.what_if(args.scenario)

    print(f"\n  === Was-wäre-wenn: {args.scenario} ===\n")
    print(f"  Aktueller Health-Status: {result['current_health'].upper()}")

    if result["affected_dimensions"]:
        print(f"  Betroffene Dimensionen: {', '.join(result['affected_dimensions'])}")

    activated = result.get("activated", [])
    if activated:
        print(f"\n  Aktivierte Neuronen ({len(activated)}):")
        for neuron, act in activated[:10]:
            print(f"    {act:.2f}  {neuron.name} ({neuron.entity_type})")

    if result["effects"]:
        print(f"\n  Mögliche Auswirkungen:")
        for e in result["effects"][:5]:
            print(f"    - {e}")
    else:
        print("\n  Keine direkten Auswirkungen erkannt.")

    print()
    brain.close()


def cmd_receipt(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())

    if args.missing:
        missing = brain.receipt.suggest_missing_receipts()
        if not missing:
            print("Keine fehlenden Belege gefunden.")
        else:
            print(f"\n  Fehlende Belege ({len(missing)}):")
            for m in missing:
                print(f"    [{m['date']}] {m['amount']}€ — {m['description'][:50]}")
        brain.close()
        return

    path = args.path
    import os
    if os.path.isdir(path):
        results = brain.receipt.batch_process(path)
        print(f"\n  {len(results)} Belege verarbeitet:")
        for r in results:
            if "error" in r:
                print(f"    FEHLER: {r.get('file', '?')} — {r['error']}")
            else:
                print(f"    {r.get('supplier', '?')} — {r.get('amount', '?')}€ [{r.get('category', '?')}]")
    else:
        if path.lower().endswith(".pdf"):
            result = brain.receipt.process_invoice_pdf(path)
        else:
            result = brain.receipt.process_receipt(path)

        if "error" in result:
            print(f"  Fehler: {result['error']}")
        else:
            print(f"\n  Beleg erkannt:")
            print(f"    Lieferant:  {result.get('supplier', '?')}")
            print(f"    Betrag:     {result.get('amount', '?')}€")
            print(f"    Datum:      {result.get('date', '?')}")
            print(f"    Kategorie:  {result.get('category', '?')}")
            if result.get("ust_amount"):
                print(f"    USt:        {result['ust_amount']}€ ({result.get('ust_rate', '?')}%)")
            if result.get("one_click_book"):
                print(f"    → Buchungsvorschlag bereit (one-click)")

    print()
    brain.close()


def cmd_migrate(args: argparse.Namespace) -> None:
    from pathlib import Path
    from .migration import migrate_standalone_brain
    brain = MurBrain(args.target or get_default_db())
    stats = migrate_standalone_brain(
        source_db=Path(args.source),
        target_brain=brain,
        tool_name=args.tool,
        target_agent=args.agent or "finance_agent",
    )
    print(f"\n  Migration abgeschlossen:")
    print(f"    Quelle:    {stats['source_db']}")
    print(f"    Ziel:      {stats['target_group']}")
    print(f"    Neuronen:  {stats['neurons_migrated']} migriert, {stats['neurons_skipped']} übersprungen")
    print(f"    Synapsen:  {stats['synapses_migrated']} migriert")
    print(f"    Fakten:    {stats['facts_migrated']} migriert")
    print(f"    Episoden:  {stats['episodes_migrated']} migriert")
    print()
    brain.close()


def cmd_natural_book(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    result = brain.natural_booking.parse_natural_input(args.text)

    if result is None:
        print("  Buchung nicht erkannt. Beispiele:")
        print("    'Rechnung an Müller über 340 Euro'")
        print("    'Bei OBI Material gekauft um 89,90'")
        print("    'Müller hat 500€ überwiesen'")
        brain.close()
        return

    booking = result.get("booking", {})
    print(f"\n  Buchung erkannt:")
    print(f"    Typ:        {result['type']}")
    print(f"    Entity:     {booking.get('entity', '?')}")
    print(f"    Betrag:     {booking.get('amount', '?')}€")
    print(f"    Kategorie:  {result.get('category', '?')}")
    print(f"    Steuer:     {result.get('tax_mode', 'brutto')}")
    if booking.get("netto"):
        print(f"    Netto:      {booking['netto']}€ + {booking.get('ust', '?')}€ USt")

    if args.confirm:
        episode = brain.natural_booking.book(result)
        print(f"\n  Gebucht! Episode: {episode.id[:8]}...")
    else:
        print(f"\n  (Nutze --confirm um zu buchen)")

    print()
    brain.close()


def cmd_export(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    fmt = args.format or "json"
    result = brain.export(fmt)
    if fmt == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(result)
    brain.close()


# ═══════════════════════════════════════════════════════════
# SwarmBrain CLI Commands
# ═══════════════════════════════════════════════════════════

def cmd_swarm_init(args: argparse.Namespace) -> None:
    from .swarm import SwarmBrain
    db = args.db or get_default_db()
    _ensure_db_dir(db)
    brain = SwarmBrain(db, args.role)
    result = brain.load_coding_dna()
    print(f"SwarmBrain initialisiert: Rolle={args.role}, DB={db}")
    print(f"  DNA geladen: {result['neurons']} Neuronen, {result['synapses']} Synapsen")
    brain.close()


def cmd_swarm_learn(args: argparse.Namespace) -> None:
    from .swarm import SwarmBrain
    brain = SwarmBrain(args.db or get_default_db(), args.role)
    brain.learn_pattern(args.pattern, args.code or "", args.task or args.pattern, args.score)
    print(f"Pattern '{args.pattern}' gelernt (Score: {args.score})")
    if args.score > 7.0:
        print("  → In Shared Group geteilt (Score > 7)")
    brain.close()


def cmd_swarm_context(args: argparse.Namespace) -> None:
    from .swarm import SwarmBrain
    brain = SwarmBrain(args.db or get_default_db(), args.role)
    context = brain.get_context_for_prompt(args.task, max_tokens=args.max_tokens or 500)
    print(context)
    brain.close()


def cmd_swarm_profile(args: argparse.Namespace) -> None:
    from .swarm import SwarmBrain
    brain = SwarmBrain(args.db or get_default_db(), args.role)
    profile = brain.get_worker_profile()
    print(f"\n  Worker-Profil: {profile['role']}")
    print(f"  Level: {profile['experience_level']}")
    print(f"  Patterns: {profile['total_patterns']}, Anti-Patterns: {profile['total_anti_patterns']}")
    if profile['top_skills']:
        print(f"\n  Top-Skills:")
        for name, act in profile['top_skills'][:5]:
            print(f"    {act:.2f}  {name}")
    if profile['top_anti_patterns']:
        print(f"\n  Häufige Fehler:")
        for name, count in profile['top_anti_patterns'][:5]:
            print(f"    {name} ({count}x)")
    print()
    brain.close()


# ═══════════════════════════════════════════════════════════
# AgentBrain CLI Commands
# ═══════════════════════════════════════════════════════════

def cmd_agent_think(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    from .agents.agent_brain import AgentBrain
    agent = AgentBrain(brain, args.agent_name)
    result = agent.think(args.query)

    context = result.get("context", "")
    if context:
        print(f"\n  Kontext für {args.agent_name}:\n")
        print(f"  {context}")
    else:
        print(f"\n  Kein Kontext für '{args.query}' gefunden.")

    activated = result.get("activated_neurons", [])
    if activated:
        print(f"\n  Aktivierte Neuronen ({len(activated)}):")
        for name, act in activated[:10]:
            print(f"    {act:.2f}  {name}")

    print(f"\n  Confidence: {result['confidence']:.2f}")

    suggestions = result.get("suggestions", [])
    if suggestions:
        print(f"\n  Vorschläge:")
        for s in suggestions:
            print(f"    - {s}")
    print()
    brain.close()


def cmd_agent_confidence(args: argparse.Namespace) -> None:
    brain = MurBrain(args.db or get_default_db())
    from .agents.agent_brain import AgentBrain
    agent = AgentBrain(brain, args.agent_name)
    conf = agent.get_confidence(args.topic)
    print(f"\n  Agent: {args.agent_name}")
    print(f"  Thema: {args.topic}")
    print(f"  Confidence: {conf:.2f}")

    if conf < 0.3:
        print("  → Unsicher — bitte prüfen")
    elif conf < 0.6:
        print("  → Mittel — kann helfen")
    else:
        print("  → Sicher — kann übernehmen")
    print()
    brain.close()


def cmd_mcp_serve(args: argparse.Namespace) -> None:
    try:
        from .mcp_server import main as mcp_main
    except ImportError:
        sys.exit("mcp-serve braucht das Extra 'mcp': pip install -e \".[mcp]\"")
    mcp_main([
        "--mode", args.mode,
        "--db", args.db or get_default_db(),
        "--host", args.host,
        "--port", str(args.port),
    ])


def main(argv: list[str] | None = None) -> None:
    # SUPPRESS: a subcommand without --db must not overwrite a --db given before it.
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--db", help="Pfad zur Brain-DB", default=argparse.SUPPRESS)

    parser = argparse.ArgumentParser(prog="murbrain", description="MurBrain — Assoziatives Neuronales Netz")
    parser.add_argument("--db", help="Pfad zur Brain-DB", default=None)
    sub = parser.add_subparsers(dest="command")

    # init
    p = sub.add_parser("init", help="Neues Brain + Core DNA", parents=[parent])
    p.set_defaults(func=cmd_init)

    # load-dna
    p = sub.add_parser("load-dna", help="DNA-Pack laden", parents=[parent])
    p.add_argument("pack", help="Pack-Name (core, tool_finance)")
    p.set_defaults(func=cmd_load_dna)

    # observe
    p = sub.add_parser("observe", help="Event beobachten", parents=[parent])
    p.add_argument("text", help="Text des Events")
    p.add_argument("--type", help="Episode-Typ", default="message")
    p.set_defaults(func=cmd_observe)

    # think
    p = sub.add_parser("think", help="Brain befragen", parents=[parent])
    p.add_argument("query", help="Anfrage")
    p.set_defaults(func=cmd_think)

    # recall
    p = sub.add_parser("recall", help="Einfache Suche", parents=[parent])
    p.add_argument("query", help="Suchbegriff")
    p.add_argument("--max", type=int, default=10, help="Max Ergebnisse")
    p.set_defaults(func=cmd_recall)

    # entity
    p = sub.add_parser("entity", help="Entity anzeigen", parents=[parent])
    p.add_argument("name", help="Entity-Name")
    p.add_argument("--history", action="store_true", help="Episoden-Historie anzeigen")
    p.set_defaults(func=cmd_entity)

    # associations
    p = sub.add_parser("associations", help="Assoziationen anzeigen", parents=[parent])
    p.add_argument("name", help="Entity-Name")
    p.set_defaults(func=cmd_associations)

    # stats
    p = sub.add_parser("stats", help="Statistiken", parents=[parent])
    p.set_defaults(func=cmd_stats)

    # briefing
    p = sub.add_parser("briefing", help="Morgen-Briefing: Health + Vorschläge", parents=[parent])
    p.set_defaults(func=cmd_briefing)

    # health
    p = sub.add_parser("health", help="Betriebsgesundheits-Ampel", parents=[parent])
    p.add_argument("--widget", action="store_true", help="Widget-State anzeigen")
    p.set_defaults(func=cmd_health)

    # what-if
    p = sub.add_parser("what-if", help="Was-wäre-wenn Simulation", parents=[parent])
    p.add_argument("scenario", help="Szenario-Text")
    p.set_defaults(func=cmd_what_if)

    # receipt
    p = sub.add_parser("receipt", help="Beleg scannen/verarbeiten", parents=[parent])
    p.add_argument("path", nargs="?", help="Pfad zu Bild/PDF/Ordner")
    p.add_argument("--missing", action="store_true", help="Fehlende Belege anzeigen")
    p.set_defaults(func=cmd_receipt)

    # natural-book
    p = sub.add_parser("natural-book", help="Natürlichsprachliche Buchung", parents=[parent])
    p.add_argument("text", help="Buchungstext (z.B. 'Rechnung an Müller 340€')")
    p.add_argument("--confirm", action="store_true", help="Direkt buchen")
    p.set_defaults(func=cmd_natural_book)

    # export
    p = sub.add_parser("export", help="Brain exportieren", parents=[parent])
    p.add_argument("--format", choices=["json", "md"], default="json")
    p.set_defaults(func=cmd_export)

    # migrate
    p = sub.add_parser("migrate", help="Standalone-Brain in MurOS migrieren", parents=[parent])
    p.add_argument("--source", required=True, help="Pfad zur Quell-DB")
    p.add_argument("--target", help="Pfad zur Ziel-DB (default: ~/.murbrain/brain.db)")
    p.add_argument("--tool", required=True, help="Tool-Name (z.B. svs_rechner)")
    p.add_argument("--agent", default="finance_agent", help="Ziel-Agent (default: finance_agent)")
    p.set_defaults(func=cmd_migrate)

    # mcp-serve
    p = sub.add_parser("mcp-serve", help="MCP-Server starten (braucht das Extra 'mcp')", parents=[parent])
    p.add_argument("--mode", choices=["stdio", "http"], default="stdio", help="Transport (default: stdio)")
    p.add_argument("--host", default="127.0.0.1", help="HTTP-Host (default: 127.0.0.1, ohne Zugangsschutz)")
    p.add_argument("--port", type=int, default=8100, help="HTTP-Port (default: 8100)")
    p.set_defaults(func=cmd_mcp_serve)

    # ── SwarmBrain Commands ──
    swarm_parser = sub.add_parser("swarm", help="SwarmBrain Worker-Commands", parents=[parent])
    swarm_sub = swarm_parser.add_subparsers(dest="swarm_command")

    p = swarm_sub.add_parser("init", help="SwarmBrain initialisieren + DNA laden", parents=[parent])
    p.add_argument("--role", required=True, help="Worker-Rolle (architect/coder/reviewer/fixer/tester/merger)")
    p.set_defaults(func=cmd_swarm_init)

    p = swarm_sub.add_parser("learn", help="Pattern lernen", parents=[parent])
    p.add_argument("pattern", help="Pattern-Name")
    p.add_argument("--role", required=True, help="Worker-Rolle")
    p.add_argument("--code", help="Code-Snippet")
    p.add_argument("--task", help="Task-Beschreibung")
    p.add_argument("--score", type=float, required=True, help="Bewertung 0-10")
    p.set_defaults(func=cmd_swarm_learn)

    p = swarm_sub.add_parser("context", help="Prompt-Kontext generieren", parents=[parent])
    p.add_argument("task", help="Task-Beschreibung")
    p.add_argument("--role", required=True, help="Worker-Rolle")
    p.add_argument("--max-tokens", type=int, default=500, help="Max Tokens")
    p.set_defaults(func=cmd_swarm_context)

    p = swarm_sub.add_parser("profile", help="Worker-Profil anzeigen", parents=[parent])
    p.add_argument("--role", required=True, help="Worker-Rolle")
    p.set_defaults(func=cmd_swarm_profile)

    # ── AgentBrain Commands ──
    agent_parser = sub.add_parser("agent", help="AgentBrain Commands", parents=[parent])
    agent_sub = agent_parser.add_subparsers(dest="agent_command")

    p = agent_sub.add_parser("think", help="Agent denkt nach", parents=[parent])
    p.add_argument("agent_name", help="Agent-Name")
    p.add_argument("query", help="Anfrage")
    p.set_defaults(func=cmd_agent_think)

    p = agent_sub.add_parser("confidence", help="Agent-Confidence abfragen", parents=[parent])
    p.add_argument("agent_name", help="Agent-Name")
    p.add_argument("topic", help="Thema")
    p.set_defaults(func=cmd_agent_confidence)

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return

    if args.command == "swarm" and not getattr(args, "swarm_command", None):
        swarm_parser.print_help()
        return
    if args.command == "agent" and not getattr(args, "agent_command", None):
        agent_parser.print_help()
        return

    args.func(args)


if __name__ == "__main__":
    main()
