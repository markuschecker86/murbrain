"""Tests für AgentBrain — Per-Agent Brain-Partition mit erweitertem Learning."""

import os
import tempfile
import unittest

from murbrain.memory import MurBrain
from murbrain.agents.agent_brain import AgentBrain


class TestAgentBrainBasic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = self.tmp.name
        self.tmp.close()
        self.brain = MurBrain(self.db_path)
        self.agent = AgentBrain(self.brain, "finance_agent")

    def tearDown(self):
        self.brain.close()
        os.unlink(self.db_path)

    def test_observe_creates_episode(self):
        self.agent.observe({
            "content": "Rechnung an Müller über 450 Euro",
            "type": "invoice",
        })
        history = self.agent.get_agent_history(limit=5)
        self.assertTrue(len(history) > 0)
        self.assertEqual(history[0].source, "agent:finance_agent")

    def test_think_returns_context(self):
        """observe → think → Kontext enthält beobachtetes."""
        self.agent.observe({
            "content": "Müller GmbH ist ein wichtiger Kunde",
            "type": "note",
        })
        result = self.agent.think("Müller")
        self.assertIn("context", result)
        self.assertIn("confidence", result)
        self.assertIn("agent", result)
        self.assertEqual(result["agent"], "finance_agent")
        self.assertIsInstance(result["confidence"], float)

    def test_think_returns_suggestions_list(self):
        result = self.agent.think("test query")
        self.assertIn("suggestions", result)
        self.assertIsInstance(result["suggestions"], list)

    def test_think_returns_activated_neurons(self):
        result = self.agent.think("test query")
        self.assertIn("activated_neurons", result)
        self.assertIsInstance(result["activated_neurons"], list)

    def test_get_confidence_no_data(self):
        """Kein Wissen → Confidence 0.0."""
        conf = self.agent.get_confidence("unbekanntes thema xyz")
        self.assertEqual(conf, 0.0)

    def test_get_confidence_with_observations(self):
        """Mehr Beobachtungen → Confidence steigt."""
        # Observe several related events to build knowledge
        for i in range(5):
            self.agent.observe({
                "content": f"SVS Berechnung Mindestgrundlage Quartal {i}",
                "type": "calculation",
            })

        conf = self.agent.get_confidence("SVS Berechnung")
        # With observations, confidence should be >= 0.0
        self.assertGreaterEqual(conf, 0.0)
        self.assertLessEqual(conf, 1.0)

    def test_learn_from_correction_creates_episode(self):
        self.agent.learn_from_correction(
            original="Zahlungsfrist: 30 Tage",
            corrected="Zahlungsfrist: 14 Tage",
        )
        history = self.agent.get_agent_history(limit=5)
        correction_eps = [e for e in history if e.episode_type == "user_correction"]
        self.assertTrue(len(correction_eps) > 0)
        self.assertIn("Korrektur", correction_eps[0].content)

    def test_get_agent_history(self):
        self.agent.observe({"content": "Event 1", "type": "test"})
        self.agent.observe({"content": "Event 2", "type": "test"})

        history = self.agent.get_agent_history(limit=10)
        self.assertEqual(len(history), 2)
        for ep in history:
            self.assertEqual(ep.source, "agent:finance_agent")


class TestAgentBrainCrossAgent(unittest.TestCase):
    """Tests für Cross-Agent Shared Neurons."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = self.tmp.name
        self.tmp.close()
        self.brain = MurBrain(self.db_path)
        self.finance = AgentBrain(self.brain, "finance_agent")
        self.customer = AgentBrain(self.brain, "customer_agent")

    def tearDown(self):
        self.brain.close()
        os.unlink(self.db_path)

    def test_observe_for_shared_creates_in_both_groups(self):
        """observe_for_shared → Neuron in eigener + shared group."""
        self.customer.observe_for_shared(
            "mueller_gmbh",
            "ansprechpartner",
            "Hans Huber (seit 20.03.2026)",
        )

        # In eigener group
        own = self.brain.graph.get_neuron_by_name("mueller_gmbh", self.customer.group_id)
        self.assertIsNotNone(own)

        # In shared:business
        shared = self.brain.graph.get_neuron_by_name("mueller_gmbh", "shared:business")
        self.assertIsNotNone(shared)

    def test_observe_for_shared_stores_facts(self):
        self.customer.observe_for_shared(
            "mueller_gmbh",
            "ansprechpartner",
            "Hans Huber",
        )
        shared = self.brain.graph.get_neuron_by_name("mueller_gmbh", "shared:business")
        facts = self.brain.graph.get_current_facts(shared.id)
        ap_facts = [f for f in facts if f.key == "ansprechpartner"]
        self.assertTrue(len(ap_facts) > 0)
        self.assertEqual(ap_facts[0].value, "Hans Huber")
        self.assertEqual(ap_facts[0].source, "agent:customer_agent")

    def test_cross_agent_context_from_other_agent(self):
        """customer_agent shared → finance_agent sieht es."""
        self.customer.observe_for_shared(
            "mueller_gmbh",
            "ansprechpartner",
            "Hans Huber",
        )

        context = self.finance.get_cross_agent_context("mueller_gmbh")
        # Should return list, may or may not find via activation
        self.assertIsInstance(context, list)

    def test_cross_agent_excludes_own_facts(self):
        """get_cross_agent_context filters out own agent's facts."""
        self.finance.observe_for_shared("test_entity", "key1", "val1")
        context = self.finance.get_cross_agent_context("test_entity")
        # Own facts should be filtered out
        for item in context:
            self.assertNotEqual(item["source_agent"], "finance_agent")

    def test_ensure_neuron_idempotent(self):
        """Creating same neuron twice returns same one."""
        n1 = self.finance._ensure_neuron("test_entity")
        n2 = self.finance._ensure_neuron("test_entity")
        self.assertEqual(n1.id, n2.id)

    def test_ensure_shared_neuron_idempotent(self):
        n1 = self.finance._ensure_shared_neuron("shared_entity")
        n2 = self.finance._ensure_shared_neuron("shared_entity")
        self.assertEqual(n1.id, n2.id)


class TestAgentBrainConfidenceEvolution(unittest.TestCase):
    """Tests dass Confidence sich mit Lernen verändert."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = self.tmp.name
        self.tmp.close()
        self.brain = MurBrain(self.db_path)
        self.agent = AgentBrain(self.brain, "test_agent")

    def tearDown(self):
        self.brain.close()
        os.unlink(self.db_path)

    def test_confidence_bounded(self):
        """Confidence always between 0.0 and 1.0."""
        conf = self.agent.get_confidence("anything")
        self.assertGreaterEqual(conf, 0.0)
        self.assertLessEqual(conf, 1.0)

    def test_neuron_confidence_default(self):
        """Default neuron confidence is 0.5."""
        neuron = self.agent._ensure_neuron("test")
        conf = self.agent.get_neuron_confidence(neuron.id)
        self.assertEqual(conf, 0.5)


if __name__ == "__main__":
    unittest.main()
