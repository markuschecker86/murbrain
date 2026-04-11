"""Tests for MurBrain core functionality."""
import pytest
from murbrain import Brain


@pytest.fixture
def brain():
    b = Brain(":memory:")
    yield b
    b.close()


class TestLearn:
    def test_learn_creates_neurons(self, brain):
        brain.learn("a", "b")
        assert brain.stats()["neurons"] == 2

    def test_learn_creates_bidirectional_synapses(self, brain):
        brain.learn("a", "b")
        assert brain.stats()["synapses"] == 2  # a→b and b→a

    def test_learn_unidirectional(self, brain):
        brain.learn("a", "b", bidirectional=False)
        assert brain.stats()["synapses"] == 1


class TestThink:
    def test_think_returns_self(self, brain):
        brain.learn("a", "b")
        result = brain.think("a")
        assert "a" in result
        assert result["a"] == 1.0

    def test_think_finds_direct_connection(self, brain):
        brain.learn("a", "b", weight=0.8)
        result = brain.think("a")
        assert "b" in result
        assert result["b"] > 0.5

    def test_think_finds_indirect_connection(self, brain):
        brain.learn("a", "b", weight=0.8)
        brain.learn("b", "c", weight=0.8)
        result = brain.think("a")
        assert "c" in result
        assert result["c"] < result["b"]  # Weaker because 2 hops

    def test_think_unknown_concept(self, brain):
        result = brain.think("nonexistent")
        assert result == {}


class TestObserve:
    def test_observe_strengthens_synapse(self, brain):
        brain.learn("a", "b", weight=0.3)
        w1 = brain.observe("a", "b")
        assert w1 > 0.3

    def test_observe_repeated_strengthens_more(self, brain):
        brain.learn("a", "b", weight=0.3)
        w1 = brain.observe("a", "b")
        w2 = brain.observe("a", "b")
        assert w2 > w1

    def test_observe_creates_new_synapse(self, brain):
        brain.learn("a", "x")  # just to create neuron a
        brain.learn("b", "x")  # just to create neuron b
        w = brain.observe("a", "b")
        assert w > 0.0


class TestForget:
    def test_forget_removes_concept(self, brain):
        brain.learn("a", "b")
        brain.forget("a")
        assert brain.stats()["neurons"] == 1

    def test_forget_nonexistent_returns_false(self, brain):
        assert brain.forget("nope") is False


class TestMerge:
    def test_merge_adds_new_concepts(self, brain):
        other = Brain(":memory:")
        other.learn("x", "y")
        added = brain.merge_from(other)
        assert added >= 1
        assert brain.stats()["neurons"] >= 2
        other.close()


class TestDna:
    def test_load_dna_pack(self, brain):
        pack = {
            "concepts": [
                {"name": "invoice", "tags": ["finance"]},
                {"name": "payment", "tags": ["finance"]},
            ],
            "relationships": [
                {"source": "invoice", "target": "payment", "weight": 0.8}
            ],
            "facts": [
                {"domain": "finance", "key": "vat_rate", "value": "20%"}
            ]
        }
        loaded = brain.load_dna(pack)
        assert loaded == 1
        assert brain.stats()["neurons"] >= 2
        assert brain.stats()["dna_facts"] == 1


class TestExport:
    def test_export_json(self, brain):
        brain.learn("a", "b")
        data = brain.export_json()
        assert len(data["neurons"]) == 2
        assert len(data["synapses"]) == 2


class TestContextManager:
    def test_context_manager(self):
        with Brain(":memory:") as brain:
            brain.learn("a", "b")
            assert brain.stats()["neurons"] == 2


class TestRepr:
    def test_repr(self, brain):
        brain.learn("a", "b")
        r = repr(brain)
        assert "neurons=2" in r
        assert "synapses=2" in r
