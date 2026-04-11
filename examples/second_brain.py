"""
MurBrain — Personal Second Brain

Build a knowledge graph that works like your actual brain:
- Things you use often become stronger
- Things you forget fade away
- Connections you never explicitly made get discovered

This is NOT a note-taking app. It's a THINKING tool.
Ask it "what's related to X?" and it finds connections
you didn't know existed.

Usage:
    python second_brain.py

    Commands:
      learn <concept1> <concept2>    Connect two ideas
      think <concept>                What's related?
      note <concept> <note>          Add a note to a concept
      stats                          Brain overview
      quit                           Exit
"""

from murbrain import Brain
import json


def run_second_brain():
    brain = Brain("my_brain.db")
    
    print("🧠 MurBrain — Personal Second Brain")
    print("   Your knowledge graph that learns like you do.\n")
    print("   Commands: learn, think, note, stats, quit\n")

    # Check if brain already has data
    s = brain.stats()
    if s["neurons"] > 0:
        print(f"   📂 Loaded existing brain: {s['neurons']} concepts, {s['synapses']} connections\n")
    else:
        print("   📂 New brain. Start learning!\n")
        print("   Try: learn python automation")
        print("        learn automation productivity")
        print("        think python\n")

    while True:
        try:
            raw = input("brain> ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not raw:
            continue

        parts = raw.split(maxsplit=2)
        cmd = parts[0].lower()

        if cmd == "quit":
            break

        elif cmd == "learn" and len(parts) >= 3:
            a, b = parts[1].lower(), parts[2].lower()
            brain.learn(a, b, weight=0.7)
            brain.observe(a, b)  # extra Hebb boost for explicit learning
            print(f"   ✅ {a} ↔ {b}")

        elif cmd == "think" and len(parts) >= 2:
            concept = parts[1].lower()
            result = brain.think(concept, max_results=15)
            if not result:
                print(f"   🤷 Never heard of '{concept}'")
            else:
                print(f"\n   🧠 '{concept}' activates:\n")
                for name, activation in result.items():
                    conf = brain.get_confidence(name)
                    bar = "█" * int(activation * 25)
                    strength = "🔥" if conf > 0.7 else "💡" if conf > 0.3 else "💤"
                    print(f"   {strength} {name:25s} {activation:.2f} {bar}")
                print()

        elif cmd == "note" and len(parts) >= 3:
            concept = parts[1].lower()
            note_text = parts[2]
            # Store note as a DNA fact
            brain._conn.execute(
                "INSERT OR REPLACE INTO dna_facts (domain, key, value, source, created_at) VALUES (?, ?, ?, ?, ?)",
                ("notes", concept, note_text, "user", __import__("time").time())
            )
            brain._conn.commit()
            print(f"   📝 Note saved for '{concept}'")

        elif cmd == "stats":
            s = brain.stats()
            print(f"\n   🧠 Brain Statistics:")
            print(f"      Concepts:    {s['neurons']}")
            print(f"      Connections: {s['synapses']}")
            print(f"      Notes:       {s['dna_facts']}")
            print(f"      Avg Weight:  {s['avg_synapse_weight']:.2f}")
            print(f"      File:        {s['db_path']}")

            # Find strongest connections
            top = brain._conn.execute("""
                SELECT n1.name, n2.name, s.weight, s.fire_count
                FROM synapses s
                JOIN neurons n1 ON s.source_id = n1.id
                JOIN neurons n2 ON s.target_id = n2.id
                ORDER BY s.weight DESC LIMIT 5
            """).fetchall()
            if top:
                print(f"\n   🔗 Strongest connections:")
                for src, tgt, w, fires in top:
                    print(f"      {src} → {tgt}  (weight: {w:.2f}, used {fires}x)")
            print()

        else:
            print("   Commands: learn <a> <b> | think <concept> | note <concept> <text> | stats | quit")

    s = brain.stats()
    print(f"\n   🧠 Brain saved: {s['neurons']} concepts, {s['synapses']} connections")
    print(f"   📁 File: {brain.db_path}")
    brain.close()


if __name__ == "__main__":
    run_second_brain()
