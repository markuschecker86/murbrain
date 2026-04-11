"""
MurBrain + Claude Code — Persistent memory across sessions.

THE PROBLEM:
    Every new Claude Code session starts from zero.
    You explain the same things over and over:
    "This project uses FastAPI", "We prefer Typer for CLIs",
    "Tests go in tests/", "Use ruff not flake8"

THE SOLUTION:
    MurBrain as MCP server. Claude Code learns your patterns
    automatically and recalls them in every new session.

SETUP (30 seconds):
    pip install murbrain[mcp]
    
    # Add to your Claude Code config:
    claude mcp add murbrain -- murbrain mcp-serve project-brain.db

    # Or manually in ~/.claude/settings.json:
    {
        "mcpServers": {
            "murbrain": {
                "command": "murbrain",
                "args": ["mcp-serve", "project-brain.db"]
            }
        }
    }

WHAT HAPPENS:
    Session 1: You work on a FastAPI project with pytest
    → MurBrain silently learns: fastapi↔pytest, fastapi↔sqlmodel, etc.
    
    Session 2: You start fresh, ask "set up tests for this endpoint"
    → Claude Code calls brain_think("tests")
    → Gets back: pytest (0.92), fastapi (0.85), coverage (0.71)
    → Automatically knows to use pytest, not unittest

    Session 5: You barely mention "api" 
    → brain_think("api") returns your ENTIRE project context:
       fastapi, sqlmodel, pydantic, pytest, docker, alembic...
    → All learned from usage, never explicitly told

ALSO WORKS WITH:
    - Cline (VS Code)
    - Roo Code (VS Code)  
    - OpenCode (Terminal)
    - Cursor (with MCP plugin)
    - Any MCP-compatible tool

ADVANCED — Pre-load project knowledge:
"""

from murbrain import Brain
from murbrain.dna import DnaPack


def setup_project_brain():
    """Pre-load a brain with your project's knowledge before using with Claude Code."""

    brain = Brain("project-brain.db")

    # === Your tech stack ===
    brain.learn("python", "fastapi", weight=0.95)
    brain.learn("python", "sqlmodel", weight=0.9)
    brain.learn("python", "pydantic", weight=0.9)
    brain.learn("fastapi", "uvicorn", weight=0.85)
    brain.learn("fastapi", "async", weight=0.8)

    # === Your preferences ===
    brain.learn("testing", "pytest", weight=0.95)
    brain.learn("testing", "pytest-cov", weight=0.8)
    brain.learn("linting", "ruff", weight=0.95)
    brain.learn("formatting", "ruff", weight=0.9)
    brain.learn("cli", "typer", weight=0.9)
    brain.learn("packaging", "uv", weight=0.85)

    # === Your project structure ===
    brain.learn("source", "src/", weight=0.9)
    brain.learn("tests", "tests/", weight=0.9)
    brain.learn("config", "pyproject.toml", weight=0.85)
    brain.learn("database", "sqlite", weight=0.9)

    # === Things to AVOID ===
    brain.learn("avoid", "flask", weight=0.7)
    brain.learn("avoid", "unittest", weight=0.7)
    brain.learn("avoid", "black", weight=0.6)  # use ruff instead
    brain.learn("avoid", "pip", weight=0.6)    # use uv instead

    s = brain.stats()
    print(f"🧠 Project brain ready: {s['neurons']} concepts, {s['synapses']} connections")
    print(f"📁 Saved to: project-brain.db")
    print(f"\n🔌 Start MCP server:")
    print(f"   murbrain mcp-serve project-brain.db")
    print(f"\n⚡ Or add to Claude Code:")
    print(f"   claude mcp add murbrain -- murbrain mcp-serve project-brain.db")

    brain.close()


if __name__ == "__main__":
    setup_project_brain()
