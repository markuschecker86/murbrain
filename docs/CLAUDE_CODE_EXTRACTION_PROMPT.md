# CLAUDE CODE PROMPT — MurBrain Public Release

## Context
MurBrain exists as a working module inside ~/muros/ on the Hive. It powers 49 agents with spreading activation, Hebbian learning, and temporal decay. 34/34 tests pass. The goal is to extract it into a standalone, pip-installable open-source package at ~/murbrain-public/.

## What exists on Hive:
- brain.py inside ~/muros/ (the production version with MurOS-specific imports)
- brain_bridge.py (237 lines, wires into FastAPI)
- Plugin SDK (958 lines, murbrain-sdk)
- SwarmBrain (swarm.py upgrade)
- AgentBrain extensions
- SPEC_MURBRAIN_FINAL.md
- CalcForge DNA data (2,304 datasets)
- 3D Visualization (murbrain_3d.html/jsx)

## Task: Build the public release package

### Step 1: Create directory structure
```
~/murbrain-public/
├── murbrain/
│   ├── __init__.py
│   ├── brain.py          # STANDALONE version (no MurOS imports)
│   ├── cli.py            # CLI with typer: murbrain think/learn/stats/viz/mcp-serve
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── langchain.py  # MurBrainMemory class for LangChain
│   │   ├── crewai.py     # MurBrainCrewMemory for CrewAI
│   │   └── mcp_server.py # MCP server (stdio transport)
│   └── dna/
│       ├── __init__.py   # load_pack(), DnaPack class
│       ├── finance_basics.json
│       ├── project_management.json
│       └── software_dev.json
├── examples/
│   ├── quickstart.py
│   ├── multi_agent.py
│   ├── with_langchain.py
│   └── with_ollama.py
├── tests/
│   ├── test_brain.py
│   ├── test_adapters.py
│   └── test_dna.py
├── viz/
│   └── brain_viz.html    # Standalone 3D viz (generic, NOT Kürbis)
├── docs/
│   ├── SOCIAL_MEDIA_LAUNCH.md
│   └── architecture.md
├── .github/workflows/
│   └── ci.yml
├── README.md
├── LICENSE               # MIT
├── pyproject.toml
├── CONTRIBUTING.md
└── .gitignore
```

### Step 2: Extract brain.py
Take the WORKING brain.py from ~/muros/ and strip ALL MurOS-specific imports:
- Remove MurMessage references
- Remove MessageBus references  
- Remove MurOS config references
- Keep: SQLite, spreading activation, Hebb's rule, temporal decay, DNA packs
- The standalone brain.py I've already written is in the uploaded repo structure — use it as the base but port over any production improvements from the Hive version

### Step 3: Build CLI (cli.py)
Using typer:
```python
import typer
app = typer.Typer()

@app.command()
def think(db: str, concept: str): ...

@app.command()
def learn(db: str, a: str, b: str, weight: float = 0.5): ...

@app.command()
def stats(db: str): ...

@app.command()
def viz(db: str, port: int = 3333): ...

@app.command()
def mcp_serve(db: str, port: int = 8765): ...

@app.command()
def load_dna(db: str, pack: str): ...

@app.command()
def export(db: str, output: str): ...

@app.command()
def merge(source: str, target: str): ...
```

### Step 4: Build MCP Server (mcp_server.py)
Expose these MCP tools:
- brain_think(concept) → spreading activation results
- brain_learn(concept_a, concept_b, weight) → create association
- brain_observe(concept_a, concept_b) → Hebbian strengthening
- brain_forget(concept) → remove concept
- brain_stats() → brain statistics
- brain_confidence(concept) → confidence score

### Step 5: Build LangChain Adapter
```python
class MurBrainMemory(BaseChatMessageHistory):
    """Drop-in LangChain memory backed by MurBrain."""
```

### Step 6: Build DNA Packs
Create 3 generic DNA packs (JSON files):
- finance_basics.json: 200+ accounting/invoicing concepts
- project_management.json: 150+ agile/kanban concepts  
- software_dev.json: 300+ programming concepts

### Step 7: Build 3D Visualization
Take the Three.js viz from murbrain_3d.html but:
- Remove the Kürbis shell (use generic sphere cloud)
- Keep the neuron glow shader
- Keep the synapse fiber animation
- Keep the spreading activation visual effect
- Make it standalone (single HTML file, CDN imports)
- Add URL param: ?db=path/to/brain.db or WebSocket connection

### Step 8: GitHub Actions CI
```yaml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.10", "3.11", "3.12", "3.13"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "${{ matrix.python-version }}" }
      - run: pip install -e ".[all]" pytest pytest-cov
      - run: pytest --cov=murbrain -v
```

### Step 9: Test everything
- All existing tests must pass
- New adapter tests must pass
- CLI must work
- MCP server must respond to tool calls
- DNA pack loading must work
- Viz must render

### Step 10: Git init + push
```bash
cd ~/murbrain-public
git init
git add .
git commit -m "🧠 MurBrain v0.1.0 — Neuroscience-inspired memory for AI agents"
git remote add origin https://github.com/markuschecker86/murbrain.git
git push -u origin main
```

## CRITICAL RULES:
1. ZERO MurOS-specific code in the public repo
2. ZERO Austrian tax data in DNA packs (keep generic)
3. ZERO references to internal MurOS agents/tools
4. MIT license — no proprietary code leakage
5. The README.md and pyproject.toml are already written — use them
6. Every feature must have a test
7. The viz must NOT be the Kürbis — use a generic brain sphere
