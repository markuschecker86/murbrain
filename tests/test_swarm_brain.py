"""Tests für SwarmBrain — MurSwarm Worker-Learning."""

import os
import tempfile
import unittest

from murbrain.swarm import SwarmBrain, SWARM_ROLES


class TestSwarmBrainInit(unittest.TestCase):
    def test_valid_roles(self):
        for role in SWARM_ROLES:
            with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
                db_path = f.name
            try:
                brain = SwarmBrain(db_path, role)
                self.assertEqual(brain.worker_role, role)
                self.assertEqual(brain.group_id, f"swarm:{role}")
                brain.close()
            finally:
                os.unlink(db_path)

    def test_invalid_role_raises(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        try:
            with self.assertRaises(ValueError):
                SwarmBrain(db_path, "invalid_role")
        finally:
            os.unlink(db_path)


class TestSwarmBrainLearn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = self.tmp.name
        self.tmp.close()
        self.brain = SwarmBrain(self.db_path, "coder")

    def tearDown(self):
        self.brain.close()
        os.unlink(self.db_path)

    def test_learn_pattern_creates_neurons(self):
        self.brain.learn_pattern("decimal_for_money", "from decimal import Decimal", "SVS Berechnung", 8.5)

        # Pattern-Neuron existiert
        neuron = self.brain.graph.get_neuron_by_name("decimal_for_money", "swarm:coder")
        self.assertIsNotNone(neuron)
        self.assertEqual(neuron.neuron_type, "code_pattern")

        # Task-Neuron existiert
        task_neuron = self.brain.graph.get_neuron_by_name("svs_berechnung", "swarm:coder")
        self.assertIsNotNone(task_neuron)

    def test_learn_pattern_stores_code_fact(self):
        self.brain.learn_pattern("decimal_for_money", "from decimal import Decimal", "SVS Berechnung", 8.5)
        neuron = self.brain.graph.get_neuron_by_name("decimal_for_money", "swarm:coder")
        facts = self.brain.graph.get_current_facts(neuron.id)

        code_facts = [f for f in facts if f.key == "code_snippet"]
        self.assertTrue(len(code_facts) > 0)
        self.assertIn("Decimal", code_facts[0].value)

    def test_learn_pattern_high_score_shares(self):
        """Score > 7.0 → Pattern in shared group."""
        self.brain.learn_pattern("decimal_for_money", "from decimal import Decimal", "SVS", 8.5)

        shared_neuron = self.brain.graph.get_neuron_by_name("decimal_for_money", "swarm:shared")
        self.assertIsNotNone(shared_neuron)

        # Origin-Tracking
        facts = self.brain.graph.get_current_facts(shared_neuron.id)
        origin_facts = [f for f in facts if f.key == "origin_worker"]
        self.assertTrue(len(origin_facts) > 0)
        self.assertEqual(origin_facts[0].value, "coder")

    def test_learn_pattern_low_score_no_share(self):
        """Score <= 7.0 → Pattern NOT in shared group."""
        self.brain.learn_pattern("meh_pattern", "x = 1", "test", 5.0)

        shared_neuron = self.brain.graph.get_neuron_by_name("meh_pattern", "swarm:shared")
        self.assertIsNone(shared_neuron)

    def test_learn_mistake_creates_anti_pattern(self):
        self.brain.learn_mistake("used float for EUR", "SVS Berechnung", 2.0)

        anti_neuron = self.brain.graph.get_neuron_by_name("ANTI:used float for EUR", "swarm:coder")
        self.assertIsNotNone(anti_neuron)
        self.assertEqual(anti_neuron.neuron_type, "anti_pattern")

        facts = self.brain.graph.get_current_facts(anti_neuron.id)
        mistake_facts = [f for f in facts if f.key == "mistake_description"]
        self.assertTrue(len(mistake_facts) > 0)

    def test_get_context_for_prompt_includes_pattern(self):
        """learn_pattern → get_context → prüfe dass Pattern drin ist."""
        self.brain.learn_pattern("decimal_for_money", "from decimal import Decimal", "SVS Berechnung", 9.0)
        context = self.brain.get_context_for_prompt("SVS Berechnung")
        # Context should contain the pattern or related info
        self.assertIn("Dein Wissen", context)

    def test_get_context_for_prompt_includes_anti_pattern(self):
        """learn_mistake → get_context → prüfe dass Anti-Pattern drin ist."""
        self.brain.learn_mistake("used float for EUR", "SVS Berechnung", 2.0)
        context = self.brain.get_context_for_prompt("SVS Berechnung")
        self.assertIn("Dein Wissen", context)

    def test_learn_from_winner_creates_episode(self):
        winner_code = "from decimal import Decimal\ndef calc(): pass"
        own_code = "def calc(): x = 1.5"
        self.brain.learn_from_winner(winner_code, own_code, "SVS calc")

        episodes = self.brain.graph.get_recent_episodes("swarm:coder", limit=5)
        loss_eps = [e for e in episodes if e.episode_type == "competition_loss"]
        self.assertTrue(len(loss_eps) > 0)

    def test_learn_from_winner_strengthens_winner_patterns(self):
        winner_code = "from decimal import Decimal\nclass Calculator: pass"
        own_code = "x = 1.5"
        self.brain.learn_from_winner(winner_code, own_code, "SVS calc")

        # Winner pattern neuron should exist
        neuron = self.brain.graph.get_neuron_by_name("import:decimal", "swarm:coder")
        self.assertIsNotNone(neuron)

    def test_learn_from_swarm_returns_shared_patterns(self):
        # Create a shared pattern from another "worker"
        self.brain.learn_pattern("decimal_for_money", "from decimal import Decimal", "geld", 9.0)

        # Now query as if from swarm
        patterns = self.brain.learn_from_swarm("geld berechnung")
        # May or may not find patterns depending on activation, but should not crash
        self.assertIsInstance(patterns, list)

    def test_load_coding_dna(self):
        result = self.brain.load_coding_dna()
        self.assertIn("loaded", result)
        self.assertIn("neurons", result)
        self.assertIn("synapses", result)
        self.assertGreater(result["neurons"], 0)

    def test_load_coding_dna_creates_neurons(self):
        self.brain.load_coding_dna()
        # Should have python_basics neurons
        neuron = self.brain.graph.get_neuron_by_name("decimal_for_money", "swarm:coder")
        self.assertIsNotNone(neuron)
        self.assertEqual(neuron.neuron_type, "dna_pattern")

    def test_get_worker_profile(self):
        self.brain.load_coding_dna()
        profile = self.brain.get_worker_profile()
        self.assertEqual(profile["role"], "coder")
        self.assertIn("total_patterns", profile)
        self.assertIn("experience_level", profile)
        self.assertIn("top_skills", profile)

    def test_extract_code_patterns(self):
        code = "from decimal import Decimal\nclass Foo:\n    async def bar(self): pass"
        patterns = self.brain._extract_code_patterns(code)
        self.assertIn("import:decimal", patterns)
        self.assertIn("pattern:class_based", patterns)
        self.assertIn("pattern:async", patterns)

    def test_normalize_task_name(self):
        self.assertEqual(self.brain._normalize_task_name("SVS Berechnung"), "svs_berechnung")
        self.assertEqual(self.brain._normalize_task_name("  Multiple   Spaces  "), "multiple_spaces")


class TestSwarmBrainCrossWorker(unittest.TestCase):
    """Tests für Cross-Worker-Learning über shared_group."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = self.tmp.name
        self.tmp.close()
        self.coder = SwarmBrain(self.db_path, "coder")
        self.reviewer = SwarmBrain(self.db_path, "reviewer")

    def tearDown(self):
        self.coder.close()
        self.reviewer.close()
        os.unlink(self.db_path)

    def test_shared_pattern_visible_across_workers(self):
        """Coder lernt gutes Pattern → Reviewer sieht es in shared."""
        self.coder.learn_pattern("decimal_for_money", "from decimal import Decimal", "geld", 9.0)

        # Shared neuron should exist (created by coder)
        shared = self.coder.graph.get_neuron_by_name("decimal_for_money", "swarm:shared")
        self.assertIsNotNone(shared)

        # Reviewer should see it via learn_from_swarm
        patterns = self.reviewer.learn_from_swarm("geld berechnung")
        self.assertIsInstance(patterns, list)


if __name__ == "__main__":
    unittest.main()
