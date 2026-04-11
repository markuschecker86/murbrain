"""
MurBrain + CrewAI — Agents that learn from each other.

THE PROBLEM:
    In CrewAI, each agent starts fresh every run.
    The researcher finds insights → gone next run.
    The writer develops a style → gone next run.
    No institutional knowledge accumulates.

THE SOLUTION:
    MurBrain gives each agent persistent memory that
    grows stronger with use and shares across the crew.

Requirements:
    pip install murbrain crewai

NOTE: This example works WITHOUT crewai installed too —
      it demonstrates the memory patterns standalone.
"""

from murbrain import Brain
from murbrain.adapters.crewai import MurBrainCrewMemory


def simulate_crew():
    """Simulate a content creation crew over multiple runs."""

    memory = MurBrainCrewMemory("crew_brain.db")

    print("=" * 60)
    print("🚀 RUN 1: First content creation task")
    print("=" * 60)

    # Researcher finds information
    print("\n🔍 Researcher working...")
    memory.save("ai_agents", "trending topic in 2026", agent="researcher")
    memory.save("ai_agents", "memory systems", agent="researcher")
    memory.save("memory systems", "spreading activation", agent="researcher")
    memory.save("spreading activation", "neuroscience", agent="researcher")
    memory.observe("ai_agents", "memory systems", agent="researcher")
    memory.observe("ai_agents", "memory systems", agent="researcher")
    memory.observe("ai_agents", "memory systems", agent="researcher")

    # Writer creates content based on research
    print("✍️  Writer working...")
    context = memory.get_agent_context("researcher", "write about AI agent memory")
    print(f"   Writer sees researcher's context: {context}")
    memory.save("blog_post", "technical audience", agent="writer")
    memory.save("blog_post", "code examples", agent="writer")
    memory.observe("blog_post", "code examples", agent="writer")

    # Editor reviews
    print("📝 Editor working...")
    context = memory.get_agent_context("writer", "review the blog post")
    print(f"   Editor sees writer's context: {context}")
    memory.save("review", "needs more examples", agent="editor")

    print("\n" + "=" * 60)
    print("🚀 RUN 2: Second task (different topic, same crew)")
    print("=" * 60)

    # Researcher starts new task — but REMEMBERS patterns
    print("\n🔍 Researcher working on new topic...")
    context = memory.get_agent_context("researcher", "research AI coding tools")
    print(f"   Researcher recalls: {context}")
    print("   → Knows to look for 'memory systems' angle (learned from Run 1)")

    memory.save("coding_tools", "claude code", agent="researcher")
    memory.save("coding_tools", "opencode", agent="researcher")
    memory.save("claude code", "mcp servers", agent="researcher")
    memory.observe("coding_tools", "ai_agents", agent="researcher")

    # Writer already knows the style
    print("\n✍️  Writer working...")
    context = memory.get_agent_context("writer", "write about coding tools")
    print(f"   Writer recalls: {context}")
    print("   → Knows 'code examples' are important (learned from Run 1)")
    print("   → Knows 'technical audience' preference (remembered)")

    print("\n" + "=" * 60)
    print("🧠 BRAIN STATE after 2 runs")
    print("=" * 60)

    brain = memory.brain

    print(f"\n📊 Stats: {brain.stats()}")

    print("\n🔍 What does 'ai_agents' activate?")
    result = brain.think("ai_agents")
    for concept, activation in list(result.items())[:10]:
        bar = "█" * int(activation * 25)
        print(f"   {concept:30s} {activation:.3f} {bar}")

    print("\n🔍 Cross-agent discovery: 'blog_post' →")
    result = brain.think("blog_post")
    for concept, activation in list(result.items())[:8]:
        bar = "█" * int(activation * 25)
        print(f"   {concept:30s} {activation:.3f} {bar}")

    print("\n💡 KEY INSIGHT:")
    print("   The writer never explicitly learned about 'spreading activation'")
    print("   or 'neuroscience' — but through the shared brain, the researcher's")
    print("   knowledge flows to the writer via synapse connections.")
    print("   This is EXACTLY how institutional knowledge works in real teams.")

    memory.close()

    # Cleanup
    import os
    os.remove("crew_brain.db")


if __name__ == "__main__":
    simulate_crew()
