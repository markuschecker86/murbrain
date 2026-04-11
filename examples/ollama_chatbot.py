"""
MurBrain + Ollama — A chatbot that LEARNS your patterns.

Unlike vanilla Ollama chat, this bot remembers:
- What topics you discuss often (stronger associations)
- Related concepts it discovered (spreading activation)  
- Things you stopped talking about (temporal decay)

Requirements:
    pip install murbrain requests

    # Ollama running locally:
    ollama serve
    ollama pull qwen3:14b  # or any model
"""

import requests
import json
from murbrain import Brain

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3:14b"  # change to your model


def chat_with_memory():
    brain = Brain("chatbot_memory.db")
    history = []

    print("🧠 MurBrain Chatbot — I learn from every conversation")
    print("   Type 'memory' to see what I've learned")
    print("   Type 'quit' to exit\n")

    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() == "quit":
            break

        # Show what the brain knows
        if user_input.lower() == "memory":
            s = brain.stats()
            print(f"\n   🧠 Brain: {s['neurons']} concepts, {s['synapses']} connections")
            # Show top concepts by finding what activates most
            all_neurons = brain._conn.execute(
                "SELECT name FROM neurons ORDER BY last_activated DESC LIMIT 10"
            ).fetchall()
            if all_neurons:
                print("   📊 Most active concepts:")
                for n in all_neurons:
                    conf = brain.get_confidence(n[0])
                    bar = "█" * int(conf * 20)
                    print(f"      {n[0]:20s} {conf:.2f} {bar}")
            print()
            continue

        # Step 1: Get brain context for this input
        words = [w.lower().strip(".,!?") for w in user_input.split() if len(w) > 3]
        brain_context = {}
        for word in words[:5]:
            result = brain.think(word, max_results=5)
            for concept, activation in result.items():
                brain_context[concept] = max(brain_context.get(concept, 0), activation)

        # Build enhanced system prompt with brain context
        system_prompt = "You are a helpful assistant."
        if brain_context:
            top_context = sorted(brain_context.items(), key=lambda x: x[1], reverse=True)[:10]
            context_str = ", ".join(f"{c} ({a:.1f})" for c, a in top_context)
            system_prompt += (
                f"\n\nYour memory recalls these related concepts: {context_str}"
                f"\nUse this context naturally — don't mention 'brain' or 'memory system'."
            )

        # Step 2: Call Ollama
        history.append({"role": "user", "content": user_input})

        try:
            response = requests.post(OLLAMA_URL, json={
                "model": MODEL,
                "messages": [{"role": "system", "content": system_prompt}] + history[-10:],
                "stream": False,
            }, timeout=120)
            reply = response.json()["message"]["content"]
        except Exception as e:
            print(f"   ❌ Ollama error: {e}")
            print(f"   Make sure Ollama is running: ollama serve")
            continue

        history.append({"role": "assistant", "content": reply})
        print(f"\nBot: {reply}\n")

        # Step 3: Brain learns from this exchange
        reply_words = [w.lower().strip(".,!?") for w in reply.split() if len(w) > 3]

        # Learn associations between user concepts
        for i, w1 in enumerate(words[:4]):
            for w2 in words[i + 1:4]:
                brain.observe(w1, w2)

        # Learn associations between user input and bot response
        for uw in words[:3]:
            for rw in reply_words[:3]:
                if uw != rw:
                    brain.observe(uw, rw)

    # Show final brain state
    s = brain.stats()
    print(f"\n🧠 Final brain: {s['neurons']} concepts, {s['synapses']} connections learned")
    brain.close()


if __name__ == "__main__":
    chat_with_memory()
