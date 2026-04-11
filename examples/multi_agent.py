"""
MurBrain — Multi-Agent Example

Each agent has its own brain. When they collaborate,
their brains can be merged so knowledge flows between agents.
"""
from murbrain import Brain
from murbrain.dna import load_pack


def main():
    # === Agent 1: Finance Agent ===
    print("🏦 Finance Agent")
    finance_brain = Brain("finance_agent.db")
    load_pack(finance_brain, "finance_basics")

    # Finance agent learns from daily work
    finance_brain.observe("invoice", "customer")
    finance_brain.observe("invoice", "payment")
    finance_brain.observe("payment", "deadline")

    result = finance_brain.think("invoice")
    print(f"   Thinks about 'invoice': {list(result.keys())[:5]}")

    # === Agent 2: Project Agent ===
    print("\n📋 Project Agent")
    project_brain = Brain("project_agent.db")
    load_pack(project_brain, "project_management")

    # Project agent learns its patterns
    project_brain.observe("task", "sprint")
    project_brain.observe("sprint", "deadline")
    project_brain.observe("blocker", "risk")

    result = project_brain.think("deadline")
    print(f"   Thinks about 'deadline': {list(result.keys())[:5]}")

    # === Merge: Knowledge flows between agents ===
    print("\n🔀 Merging Finance → Project brain...")
    added = project_brain.merge_from(finance_brain)
    print(f"   Added {added} new synapses")

    # Now project agent knows about deadlines AND payments
    result = project_brain.think("deadline")
    print(f"\n   Project agent now thinks about 'deadline':")
    for concept, activation in list(result.items())[:8]:
        source = "📋" if activation > 0.5 else "🏦"
        print(f"   {source} {concept:20s} {activation:.3f}")

    # Cross-domain discovery!
    print(f"\n   💡 The project agent discovered 'payment' → 'deadline' connection")
    print(f"      from the finance agent's experience!")

    # Cleanup
    finance_brain.close()
    project_brain.close()

    import os
    os.remove("finance_agent.db")
    os.remove("project_agent.db")


if __name__ == "__main__":
    main()
