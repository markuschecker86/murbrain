"""
MurBrain adapter for LangChain.

Usage:
    from murbrain.adapters.langchain import MurBrainMemory
    memory = MurBrainMemory(db_path="agent.db")
    chain = ConversationChain(llm=llm, memory=memory)
"""
from typing import Any

from murbrain.brain import Brain

try:
    from langchain_core.memory import BaseMemory
    from langchain_core.messages import AIMessage, HumanMessage
    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False
    BaseMemory = object


class MurBrainMemory(BaseMemory):
    """LangChain memory backed by MurBrain's associative network."""

    brain: Any = None
    db_path: str = "langchain_brain.db"
    memory_key: str = "brain_context"
    input_key: str = "input"
    top_k: int = 10
    auto_observe: bool = True

    class Config:
        arbitrary_types_allowed = True

    def __init__(self, db_path: str = "langchain_brain.db", **kwargs):
        if not HAS_LANGCHAIN:
            raise ImportError("LangChain adapter requires: pip install murbrain[langchain]")
        super().__init__(db_path=db_path, **kwargs)
        self.brain = Brain(db_path)

    @property
    def memory_variables(self) -> list[str]:
        return [self.memory_key]

    def load_memory_variables(self, inputs: dict) -> dict:
        """Load relevant brain context based on input."""
        user_input = inputs.get(self.input_key, "")
        words = [w.lower().strip(".,!?") for w in user_input.split() if len(w) > 3]

        all_activations = {}
        for word in words[:5]:  # limit to first 5 significant words
            result = self.brain.think(word, max_results=self.top_k)
            for concept, activation in result.items():
                all_activations[concept] = max(
                    all_activations.get(concept, 0), activation
                )

        if not all_activations:
            return {self.memory_key: ""}

        sorted_context = sorted(all_activations.items(), key=lambda x: x[1], reverse=True)
        context_str = "Related concepts from memory: " + ", ".join(
            f"{c} ({a:.2f})" for c, a in sorted_context[:self.top_k]
        )
        return {self.memory_key: context_str}

    def save_context(self, inputs: dict, outputs: dict) -> None:
        """Learn associations from the conversation."""
        if not self.auto_observe:
            return

        user_input = inputs.get(self.input_key, "")
        ai_output = outputs.get("output", outputs.get("response", ""))

        user_words = [w.lower().strip(".,!?") for w in user_input.split() if len(w) > 3]
        ai_words = [w.lower().strip(".,!?") for w in ai_output.split() if len(w) > 3]

        # Observe co-occurrences between user and AI concepts
        for uw in user_words[:3]:
            for aw in ai_words[:3]:
                if uw != aw:
                    self.brain.observe(uw, aw)

    def clear(self) -> None:
        """Clear is a no-op — brains don't have a clear button."""
        pass
