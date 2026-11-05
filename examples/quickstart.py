"""MurBrain quickstart: associate, query, strengthen. No extra packages, no API key."""
from murbrain import MurBrain

brain = MurBrain(":memory:")  # pass a file path to keep the data
graph, network = brain.graph, brain.network

# Associate: create concepts and connect them with a chosen weight
offer = graph.get_or_create_neuron("Offer")
order = graph.get_or_create_neuron("Order")
delivery = graph.get_or_create_neuron("Delivery")
network.hebbian_strengthen(offer, order, amount=0.8)
network.hebbian_strengthen(order, delivery, amount=0.7)

# Query: activation spreads from "Offer" over two steps to "Delivery"
for neuron, activation in brain.think("Offer")["activated"]:
    print(f"{neuron.name}: {activation:.3f}")

# Strengthen: each use adds a small step to the connection
print(f"weight before: {brain.get_associations(delivery)[0][1]:.4f}")
network.hebbian_strengthen(order, delivery)
print(f"weight after:  {brain.get_associations(delivery)[0][1]:.4f}")
brain.close()

# Output:
# Offer: 1.000
# Order: 0.921
# Delivery: 0.405
# weight before: 0.7000
# weight after:  0.7075
