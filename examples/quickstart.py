"""
MurBrain Quickstart — Learn in 60 seconds.
"""
from murbrain import Brain

# Create a brain (in-memory for demo, use a file path for persistence)
brain = Brain(":memory:")

# === LEARN: Create associations ===
brain.learn("python", "fastapi", weight=0.9)
brain.learn("python", "django", weight=0.7)
brain.learn("fastapi", "async", weight=0.8)
brain.learn("fastapi", "pydantic", weight=0.9)
brain.learn("django", "orm", weight=0.8)
brain.learn("async", "performance", weight=0.7)
brain.learn("pydantic", "validation", weight=0.8)

print("=== Brain Stats ===")
print(brain.stats())

# === THINK: Spreading Activation ===
print("\n=== Think: 'fastapi' ===")
result = brain.think("fastapi")
for concept, activation in result.items():
    bar = "█" * int(activation * 30)
    print(f"  {concept:20s} {activation:.3f} {bar}")

# === OBSERVE: Hebbian Learning ===
print("\n=== Observe: 'fastapi' + 'pydantic' used together 5 times ===")
for i in range(5):
    w = brain.observe("fastapi", "pydantic")
    print(f"  Observation {i+1}: synapse weight = {w:.3f}")

# === THINK AGAIN: Notice stronger connections ===
print("\n=== Think: 'fastapi' (after learning) ===")
result = brain.think("fastapi")
for concept, activation in result.items():
    bar = "█" * int(activation * 30)
    print(f"  {concept:20s} {activation:.3f} {bar}")

# === CONFIDENCE ===
print(f"\nConfidence in 'fastapi': {brain.get_confidence('fastapi'):.3f}")
print(f"Confidence in 'cobol':   {brain.get_confidence('cobol'):.3f}")

# === EXPORT ===
print(f"\nBrain: {brain}")
