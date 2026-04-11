"""
MurBrain adapter for CrewAI.

Usage:
    from murbrain.adapters.crewai import MurBrainCrewMemory
    crew = Crew(agents=[...], memory=MurBrainCrewMemory("crew.db"))
"""
from murbrain.brain import Brain


class MurBrainCrewMemory:
    """
    CrewAI-compatible memory backed by MurBrain.

    Each agent gets its own neuron namespace, but all share
    the same brain — enabling cross-agent learning via synapses.
    """

    def __init__(self, db_path: str = "crew_brain.db"):
        self.brain = Brain(db_path)

    def save(self, key: str, value: str, agent: str = "default") -> None:
        """Save a memory association for a specific agent."""
        agent_key = f"{agent}:{key}"
        self.brain.learn(agent_key, value, weight=0.7)
        # Also create a cross-agent link
        self.brain.learn(key, value, weight=0.5)

    def search(self, query: str, agent: str = "default", limit: int = 10) -> list[dict]:
        """Search brain for relevant memories."""
        # Try agent-specific first
        agent_query = f"{agent}:{query}"
        results = self.brain.think(agent_query, max_results=limit)

        # Also search global namespace
        global_results = self.brain.think(query, max_results=limit)

        # Merge, preferring agent-specific
        merged = {}
        for concept, activation in global_results.items():
            clean = concept.split(":", 1)[-1] if ":" in concept else concept
            merged[clean] = activation * 0.8  # slight penalty for global

        for concept, activation in results.items():
            clean = concept.split(":", 1)[-1] if ":" in concept else concept
            merged[clean] = max(merged.get(clean, 0), activation)

        return [
            {"concept": k, "activation": v}
            for k, v in sorted(merged.items(), key=lambda x: x[1], reverse=True)[:limit]
        ]

    def observe(self, concept_a: str, concept_b: str, agent: str = "default") -> float:
        """Record co-activation for Hebbian learning."""
        return self.brain.observe(f"{agent}:{concept_a}", f"{agent}:{concept_b}")

    def get_agent_context(self, agent: str, task_description: str) -> str:
        """Get brain context formatted for an agent's task."""
        words = [w.lower().strip(".,!?") for w in task_description.split() if len(w) > 3]
        all_results = {}
        for word in words[:5]:
            for result in [self.brain.think(f"{agent}:{word}"), self.brain.think(word)]:
                for concept, activation in result.items():
                    clean = concept.split(":", 1)[-1] if ":" in concept else concept
                    all_results[clean] = max(all_results.get(clean, 0), activation)

        if not all_results:
            return ""

        top = sorted(all_results.items(), key=lambda x: x[1], reverse=True)[:10]
        return "Brain context: " + ", ".join(f"{c}" for c, _ in top)

    def close(self):
        self.brain.close()
