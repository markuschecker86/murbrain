"""MurBrain — Assoziatives Neuronales Netz mit Spreading Activation."""

from .memory import MurBrain
from .models import Neuron, Synapse, Episode, Fact, Experience, EpisodicEdge

__version__ = "0.1.0"
__all__ = ["MurBrain", "Neuron", "Synapse", "Episode", "Fact", "Experience", "EpisodicEdge"]
