"""SwarmBrain — MurBrain-Integration für MurSwarm Worker.

Ersetzt das flache brain.py (Counters, FewShot-Snippets) mit echtem
assoziativem Lernen via Spreading Activation.

Jeder der 6 Worker-Rollen hat eine eigene group_id ("swarm:{role}").
Shared Neurons unter "swarm:shared" ermöglichen Cross-Worker-Learning.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict

from .graph import BrainGraph, _now
from .network import NeuralNetwork
from .memory import MurBrain
from .context import ContextAssembler
from .models import Episode, Neuron, Fact


SWARM_ROLES = ["architect", "coder", "reviewer", "fixer", "tester", "merger"]

# Rolle → bevorzugte Neuron-Typen für Kontext
ROLE_FOCUS = {
    "architect": ["architecture", "pattern", "design", "api", "structure"],
    "coder": ["code", "implementation", "function", "class", "module"],
    "reviewer": ["quality", "bug", "style", "security", "performance"],
    "fixer": ["error", "fix", "regression", "hotfix", "workaround"],
    "tester": ["test", "assertion", "coverage", "edge_case", "fixture"],
    "merger": ["integration", "conflict", "dependency", "entrypoint", "export"],
}


class SwarmBrain:
    """
    MurBrain-Integration für einen MurSwarm Worker.

    Usage:
        brain = SwarmBrain(db_path="/path/to/swarm_brain.db", worker_role="coder")
        brain.load_coding_dna()

        # Nach jedem Task
        brain.learn_pattern("decimal_for_money", "from decimal import Decimal", "SVS Berechnung", 8.5)
        brain.learn_mistake("used float for EUR", "SVS Berechnung", 2.0)

        # Vor jedem Task — Prompt anreichern
        context = brain.get_context_for_prompt("Baue eine SVS-Berechnung mit Mindestgrundlage", max_tokens=500)

        # Cross-Worker
        brain.learn_from_winner(winner_code="...", own_code="...", task="SVS calc")
        swarm_patterns = brain.learn_from_swarm("svs_berechnung")
    """

    def __init__(self, db_path: str, worker_role: str):
        if worker_role not in SWARM_ROLES:
            raise ValueError(f"Unbekannte Rolle: {worker_role}. Erlaubt: {SWARM_ROLES}")

        self.worker_role = worker_role
        self.group_id = f"swarm:{worker_role}"
        self.shared_group = "swarm:shared"

        # MurBrain Core
        self.graph = BrainGraph(db_path)
        self.network = NeuralNetwork(self.graph)
        self.context = ContextAssembler(self.graph, self.network)
        self.focus_types = ROLE_FOCUS.get(worker_role, [])

    # ═══════════════════════════════════════════════════════════
    # LERNEN — Kompatibel mit altem brain.py Interface
    # ═══════════════════════════════════════════════════════════

    def learn_pattern(self, pattern: str, code: str, task: str, score: float) -> None:
        """
        Worker hat ein Pattern gelernt das funktioniert hat.

        Args:
            pattern: Name des Patterns (z.B. "decimal_for_money", "service_layer")
            code: Code-Snippet das funktioniert hat (max 2000 chars)
            task: Beschreibung des Tasks
            score: Bewertung 0-10
        """
        now = _now()

        # Pattern-Neuron finden/erstellen
        pattern_neuron = self._ensure_neuron(
            name=pattern,
            neuron_type="code_pattern",
            group_id=self.group_id,
        )

        # Task-Neuron finden/erstellen
        task_neuron = self._ensure_neuron(
            name=self._normalize_task_name(task),
            neuron_type="task_type",
            group_id=self.group_id,
        )

        # Code als Fact speichern
        self.graph.add_fact(Fact(
            id=str(uuid.uuid4()),
            neuron_id=pattern_neuron.id,
            fact_type="attribute",
            key="code_snippet",
            value=code[:2000],
            confidence=min(score / 10.0, 1.0),
            source=f"swarm:{self.worker_role}",
            valid_from=now,
            group_id=self.group_id,
        ))

        # Score als Fact
        self.graph.add_fact(Fact(
            id=str(uuid.uuid4()),
            neuron_id=pattern_neuron.id,
            fact_type="metric",
            key="score",
            value=str(score),
            confidence=1.0,
            source=f"swarm:{self.worker_role}",
            valid_from=now,
            group_id=self.group_id,
        ))

        # Hebb: Pattern ↔ Task verknüpfen
        self.network.hebbian_strengthen(pattern_neuron.id, task_neuron.id)

        # Gutes Pattern → in Shared Group teilen
        if score > 7.0:
            shared_neuron = self._ensure_neuron(
                name=pattern,
                neuron_type="code_pattern",
                group_id=self.shared_group,
            )
            self.graph.add_fact(Fact(
                id=str(uuid.uuid4()),
                neuron_id=shared_neuron.id,
                fact_type="attribute",
                key="code_snippet",
                value=code[:2000],
                confidence=min(score / 10.0, 1.0),
                source=f"swarm:{self.worker_role}",
                valid_from=now,
                group_id=self.shared_group,
            ))
            # Herkunfts-Tracking
            self.graph.add_fact(Fact(
                id=str(uuid.uuid4()),
                neuron_id=shared_neuron.id,
                fact_type="attribute",
                key="origin_worker",
                value=self.worker_role,
                confidence=1.0,
                source=f"swarm:{self.worker_role}",
                valid_from=now,
                group_id=self.shared_group,
            ))

    def learn_mistake(self, mistake: str, task: str, score: float) -> None:
        """
        Worker hat einen Fehler gemacht.

        Anti-Patterns haben langsameren Decay — Fehler werden
        länger erinnert als Erfolge.
        """
        now = _now()

        # Anti-Pattern Neuron
        anti_neuron = self._ensure_neuron(
            name=f"ANTI:{mistake[:80]}",
            neuron_type="anti_pattern",
            group_id=self.group_id,
        )

        # Mistake-Details als Fact
        self.graph.add_fact(Fact(
            id=str(uuid.uuid4()),
            neuron_id=anti_neuron.id,
            fact_type="attribute",
            key="mistake_description",
            value=mistake[:2000],
            confidence=1.0,
            source=f"swarm:{self.worker_role}",
            valid_from=now,
            group_id=self.group_id,
        ))

        self.graph.add_fact(Fact(
            id=str(uuid.uuid4()),
            neuron_id=anti_neuron.id,
            fact_type="metric",
            key="score",
            value=str(score),
            confidence=1.0,
            source=f"swarm:{self.worker_role}",
            valid_from=now,
            group_id=self.group_id,
        ))

        # Task-Neuron
        task_neuron = self._ensure_neuron(
            name=self._normalize_task_name(task),
            neuron_type="task_type",
            group_id=self.group_id,
        )

        # Anti-Hebb: Synapse abschwächen
        self.network.hebbian_weaken(anti_neuron.id, task_neuron.id)

    def learn_from_winner(self, winner_code: str, own_code: str, task: str) -> None:
        """
        Cross-Worker Learning: Anderer Worker hat besser abgeschnitten.

        Gewinner-Patterns werden gestärkt, eigene verlorene geschwächt.
        """
        now = _now()
        task_name = self._normalize_task_name(task)

        # Episode
        episode = Episode(
            id=str(uuid.uuid4()),
            content=f"Lost to winner. Task: {task[:200]}",
            episode_type="competition_loss",
            source=f"swarm:{self.worker_role}",
            source_description="Cross-worker learning from competition",
            reference_time=now,
            group_id=self.group_id,
            metadata_json=json.dumps({
                "task": task[:500],
                "winner_code_len": len(winner_code),
                "own_code_len": len(own_code),
            }, ensure_ascii=False),
            intensity=0.7,
        )
        self.graph.add_episode(episode)

        # Gewinner-Patterns extrahieren
        winner_patterns = self._extract_code_patterns(winner_code)
        own_patterns = self._extract_code_patterns(own_code)

        task_neuron = self._ensure_neuron(name=task_name, neuron_type="task_type", group_id=self.group_id)

        # Gewinner-Patterns stärken
        for pattern in winner_patterns:
            p_neuron = self._ensure_neuron(name=pattern, neuron_type="learned_pattern", group_id=self.group_id)
            self.network.hebbian_strengthen(p_neuron.id, task_neuron.id)

        # Eigene verlorene Patterns schwächen
        only_mine = own_patterns - winner_patterns
        for pattern in only_mine:
            p_neuron = self._ensure_neuron(name=pattern, neuron_type="weak_pattern", group_id=self.group_id)
            self.network.hebbian_weaken(p_neuron.id, task_neuron.id)

        # Gewinner-Code als Referenz
        self.graph.add_fact(Fact(
            id=str(uuid.uuid4()),
            neuron_id=task_neuron.id,
            fact_type="attribute",
            key="reference_implementation",
            value=winner_code[:3000],
            confidence=0.9,
            source="swarm:competition",
            valid_from=now,
            group_id=self.group_id,
        ))

    def learn_from_swarm(self, task_description: str, limit: int = 5) -> list[dict]:
        """
        Passives Lernen aus gesamter Schwarm-History (shared_group).

        Nicht keyword-basiert sondern aktivierungsbasiert.

        Returns: [{pattern, code_snippet, activation_level, origin_worker}]
        """
        result = self.network.query(task_description, self.shared_group)
        activated = result.get("activated", [])

        patterns = []
        for neuron, activation in activated[:limit * 2]:
            if not neuron or neuron.neuron_type not in ("code_pattern", "learned_pattern"):
                continue

            facts = self.graph.get_current_facts(neuron.id)
            code_snippet = ""
            origin = "unknown"
            for f in facts:
                if f.key == "code_snippet":
                    code_snippet = f.value
                elif f.key == "origin_worker":
                    origin = f.value

            if code_snippet:
                patterns.append({
                    "pattern": neuron.name,
                    "code_snippet": code_snippet,
                    "activation_level": activation,
                    "origin_worker": origin,
                })

            if len(patterns) >= limit:
                break

        return patterns

    # ═══════════════════════════════════════════════════════════
    # PROMPT-ANREICHERUNG
    # ═══════════════════════════════════════════════════════════

    def get_context_for_prompt(self, task_description: str, max_tokens: int = 500) -> str:
        """
        Ersetzt get_few_shots_for_prompt() aus altem brain.py.

        Output-Format:
        ```
        ## Dein Wissen zu diesem Task:

        BEWÄHRT (starke Aktivierung):
        - Pattern X: [code snippet] (Aktivierung: 0.92)

        VERMEIDE (Anti-Patterns):
        - Mistake A: [beschreibung]

        KONTEXT (schwache Aktivierung, aber relevant):
        - Verwandter Task Z nutzte Pattern W erfolgreich
        ```
        """
        # 1. Eigene Patterns via Spreading Activation
        own_result = self.network.query(task_description, self.group_id)
        own_activated = own_result.get("activated", [])

        # 2. Shared Patterns (was andere Worker gelernt haben)
        shared_result = self.network.query(task_description, self.shared_group)
        shared_activated = shared_result.get("activated", [])

        # 3. Sammeln: Bewährt, Anti-Patterns, Kontext
        proven = []
        anti_patterns = []
        context_hints = []

        own_ids = set()
        for neuron, activation in own_activated[:20]:
            if not neuron:
                continue
            own_ids.add(neuron.id)

            facts = self.graph.get_current_facts(neuron.id)
            code = next((f.value for f in facts if f.key == "code_snippet"), "")
            score = next((f.value for f in facts if f.key == "score"), "0")
            mistake = next((f.value for f in facts if f.key == "mistake_description"), "")

            if neuron.neuron_type == "anti_pattern" and mistake:
                anti_patterns.append({
                    "name": neuron.name.replace("ANTI:", "").strip(),
                    "description": mistake[:200],
                    "activation": activation,
                })
            elif code and activation > 0.3:
                proven.append({
                    "pattern": neuron.name,
                    "code": code[:300],
                    "activation": activation,
                    "score": score,
                })

        # Shared Patterns als Kontext
        for neuron, activation in shared_activated[:10]:
            if not neuron or neuron.neuron_type == "anti_pattern":
                continue
            if neuron.id in own_ids:
                continue
            facts = self.graph.get_current_facts(neuron.id)
            code = next((f.value for f in facts if f.key == "code_snippet"), "")
            origin = next((f.value for f in facts if f.key == "origin_worker"), "swarm")
            if code:
                context_hints.append({
                    "pattern": neuron.name,
                    "code": code[:200],
                    "origin": origin,
                    "activation": activation,
                })

        # 4. Text zusammenbauen
        lines = ["## Dein Wissen zu diesem Task:\n"]

        if proven:
            lines.append("BEWÄHRT:")
            for p in sorted(proven, key=lambda x: x["activation"], reverse=True)[:5]:
                lines.append(f"- {p['pattern']}: {p['code'][:150]} (Score: {p['score']}, Akt: {p['activation']:.2f})")
            lines.append("")

        if anti_patterns:
            lines.append("VERMEIDE:")
            for a in anti_patterns[:3]:
                lines.append(f"- {a['name']}: {a['description'][:150]}")
            lines.append("")

        if context_hints:
            lines.append("KONTEXT (von anderen Workern):")
            for c in context_hints[:3]:
                lines.append(f"- {c['origin']}'s Pattern '{c['pattern']}': {c['code'][:100]}")
            lines.append("")

        result_text = "\n".join(lines)

        # Token-Limit (grobe Schätzung: 1 Token ≈ 4 chars)
        max_chars = max_tokens * 4
        if len(result_text) > max_chars:
            result_text = result_text[:max_chars] + "\n[... gekürzt]"

        return result_text

    # ═══════════════════════════════════════════════════════════
    # DNA-PACKS — Vorwissen für Worker
    # ═══════════════════════════════════════════════════════════

    def load_coding_dna(self) -> dict:
        """
        Lädt vordefinierte Coding-Patterns als Neuronen.

        Returns: {"loaded": int, "neurons": int, "synapses": int}
        """
        dna_packs = self._get_dna_packs_for_role()
        total_neurons = 0
        total_synapses = 0

        for pack_name, patterns in dna_packs.items():
            for pattern_name, pattern_data in patterns.items():
                # Neuron erstellen
                neuron = self._ensure_neuron(
                    name=pattern_name,
                    neuron_type="dna_pattern",
                    group_id=self.group_id,
                )
                total_neurons += 1

                # Code-Snippet als Fact
                if "code" in pattern_data:
                    self.graph.add_fact(Fact(
                        id=str(uuid.uuid4()),
                        neuron_id=neuron.id,
                        fact_type="attribute",
                        key="code_snippet",
                        value=pattern_data["code"],
                        confidence=0.8,
                        source=f"dna:{pack_name}",
                        valid_from=_now(),
                        group_id=self.group_id,
                    ))

                # Beschreibung als Fact
                if "description" in pattern_data:
                    self.graph.add_fact(Fact(
                        id=str(uuid.uuid4()),
                        neuron_id=neuron.id,
                        fact_type="attribute",
                        key="description",
                        value=pattern_data["description"],
                        confidence=0.9,
                        source=f"dna:{pack_name}",
                        valid_from=_now(),
                        group_id=self.group_id,
                    ))

                # Verknüpfungen zu verwandten Patterns
                for related in pattern_data.get("related", []):
                    related_neuron = self._ensure_neuron(
                        name=related,
                        neuron_type="dna_pattern",
                        group_id=self.group_id,
                    )
                    self.network.hebbian_strengthen(neuron.id, related_neuron.id, amount=0.3)
                    total_synapses += 1

        return {"loaded": len(dna_packs), "neurons": total_neurons, "synapses": total_synapses}

    def _get_dna_packs_for_role(self) -> dict:
        """Gibt rollenspezifische DNA-Packs zurück."""
        packs = {
            "python_basics": {
                "type_hints": {
                    "code": "def calc(amount: Decimal, rate: float) -> Decimal:",
                    "description": "Immer Type Hints verwenden",
                    "related": ["decimal_for_money"],
                },
                "decimal_for_money": {
                    "code": "from decimal import Decimal, ROUND_HALF_UP\namount = Decimal('450.00')",
                    "description": "Geldbeträge IMMER mit Decimal, nie float",
                    "related": ["type_hints", "rounding"],
                },
                "rounding": {
                    "code": "result.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)",
                    "description": "Cent-genaue Rundung mit ROUND_HALF_UP",
                    "related": ["decimal_for_money"],
                },
                "async_await": {
                    "code": "async def process(self, msg: MurMessage) -> MurMessage:",
                    "description": "Alle I/O-Operationen async",
                    "related": ["sqlite_wal"],
                },
                "sqlite_wal": {
                    "code": "conn.execute('PRAGMA journal_mode=WAL')\nconn.execute('PRAGMA busy_timeout=5000')",
                    "description": "SQLite WAL mode für concurrent access",
                    "related": ["async_await", "parameterized_queries"],
                },
                "parameterized_queries": {
                    "code": "cursor.execute('SELECT * FROM t WHERE id = ?', (user_id,))",
                    "description": "IMMER parameterized queries, nie f-strings in SQL",
                    "related": ["sqlite_wal"],
                },
            },
        }

        role_packs = {
            "architect": {
                "api_design": {
                    "rest_endpoints": {
                        "code": "@router.post('/items', response_model=ItemResponse, status_code=201)",
                        "description": "RESTful Endpoints mit Pydantic Response Models",
                        "related": ["error_handling"],
                    },
                    "error_handling": {
                        "code": "raise HTTPException(status_code=404, detail={'error': 'not_found', 'message': '...'})",
                        "description": "Strukturierte Error Responses",
                        "related": ["rest_endpoints"],
                    },
                },
            },
            "coder": {
                "fastapi_patterns": {
                    "dependency_injection": {
                        "code": "async def get_db() -> AsyncGenerator[sqlite3.Connection, None]:\n    conn = sqlite3.connect(DB_PATH)\n    try:\n        yield conn\n    finally:\n        conn.close()",
                        "description": "FastAPI Dependency Injection für DB Connections",
                        "related": ["sqlite_wal"],
                    },
                    "pydantic_models": {
                        "code": "class InvoiceCreate(BaseModel):\n    customer: str\n    amount: Decimal\n    class Config:\n        json_encoders = {Decimal: str}",
                        "description": "Pydantic Models mit Decimal Support",
                        "related": ["decimal_for_money"],
                    },
                },
            },
            "reviewer": {
                "code_quality": {
                    "no_bare_except": {
                        "code": "# SCHLECHT: except:\n# GUT: except (ValueError, KeyError) as e:",
                        "description": "Keine bare excepts, immer spezifische Exceptions",
                        "related": ["error_handling"],
                    },
                    "no_hardcoded_secrets": {
                        "code": "api_key = os.environ.get('API_KEY')  # NIE: api_key = 'sk-...'",
                        "description": "Secrets aus Environment, nie hardcoded",
                        "related": ["parameterized_queries"],
                    },
                },
            },
            "tester": {
                "pytest_patterns": {
                    "fixtures": {
                        "code": "@pytest.fixture\ndef db():\n    conn = sqlite3.connect(':memory:')\n    yield conn\n    conn.close()",
                        "description": "In-Memory SQLite Fixtures für Tests",
                        "related": ["sqlite_wal"],
                    },
                    "parametrize": {
                        "code": "@pytest.mark.parametrize('amount,expected', [('100', '100.00'), ('0', '0.00')])",
                        "description": "Parametrisierte Tests für Edge Cases",
                        "related": ["decimal_for_money"],
                    },
                },
            },
        }

        if self.worker_role in role_packs:
            packs.update(role_packs[self.worker_role])

        return packs

    # ═══════════════════════════════════════════════════════════
    # WORKER-PROFIL — Emergentes Skill-Profil aus Brain-State
    # ═══════════════════════════════════════════════════════════

    def get_worker_profile(self) -> dict:
        """
        Emergentes Profil: Nicht konfiguriert, sondern aus dem Brain abgeleitet.

        Returns: {
            "role": "coder",
            "total_patterns": 42,
            "top_skills": [("fastapi", 0.92), ("sqlite", 0.87), ...],
            "top_anti_patterns": [("bare_except", 3), ...],
            "experience_level": "mid",
        }
        """
        all_neurons = self.graph.get_all_neurons(self.group_id)

        patterns = [n for n in all_neurons if n.neuron_type in ("code_pattern", "dna_pattern", "learned_pattern")]
        anti_patterns_list = [n for n in all_neurons if n.neuron_type == "anti_pattern"]

        # Top Skills: Neuronen mit höchster Aktivierung
        top_skills = []
        for n in patterns:
            activation = self.network.activate([n.id]).get(n.id, 0.0)
            top_skills.append((n.name, activation))
        top_skills.sort(key=lambda x: x[1], reverse=True)

        # Experience Level
        pattern_count = len(patterns)
        if pattern_count < 10:
            level = "junior"
        elif pattern_count < 30:
            level = "mid"
        else:
            level = "senior"

        return {
            "role": self.worker_role,
            "total_patterns": pattern_count,
            "total_anti_patterns": len(anti_patterns_list),
            "top_skills": top_skills[:10],
            "top_anti_patterns": [(n.name.replace("ANTI:", ""), 1) for n in anti_patterns_list[:5]],
            "experience_level": level,
        }

    # ═══════════════════════════════════════════════════════════
    # HILFSFUNKTIONEN
    # ═══════════════════════════════════════════════════════════

    def _ensure_neuron(self, name: str, neuron_type: str, group_id: str) -> Neuron:
        """Finde existierendes Neuron oder erstelle neues."""
        existing = self.graph.get_neuron_by_name(name, group_id)
        if existing:
            return existing

        neuron = Neuron(
            id=str(uuid.uuid4()),
            name=name,
            neuron_type=neuron_type,
            entity_type=neuron_type,
            group_id=group_id,
            created_at=_now(),
            last_activated=_now(),
            activation_count=0,
        )
        self.graph.upsert_neuron(neuron)
        return neuron

    def _normalize_task_name(self, task: str) -> str:
        """Normalisiert Task-Beschreibung zu kurzem Key."""
        normalized = task[:50].lower().strip()
        normalized = "_".join(normalized.split())
        return normalized

    def _extract_code_patterns(self, code: str) -> set[str]:
        """
        Extrahiert Patterns aus Code (einfache Heuristik, kein AST).

        Erkennt: imports, Klassen, Funktionen, Decorators, bekannte Idiome.
        """
        patterns: set[str] = set()
        for line in code.split("\n"):
            line = line.strip()
            if line.startswith("from ") or line.startswith("import "):
                parts = line.split()
                if len(parts) >= 2:
                    patterns.add(f"import:{parts[1].split('.')[0]}")
            elif line.startswith("class "):
                patterns.add("pattern:class_based")
            elif line.startswith("async def"):
                patterns.add("pattern:async")
            elif line.startswith("def "):
                patterns.add("pattern:function_based")
            elif "Decimal(" in line:
                patterns.add("pattern:decimal")
            elif "pytest" in line.lower():
                patterns.add("pattern:pytest")
            elif "@router" in line or "@app" in line:
                patterns.add("pattern:fastapi")
            elif "PRAGMA" in line:
                patterns.add("pattern:sqlite_pragma")

        return patterns

    def close(self) -> None:
        """DB-Verbindung schließen."""
        self.graph.conn.close()
