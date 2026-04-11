# Contributing to MurBrain

Thanks for your interest in contributing to MurBrain!

## Quick Start

```bash
git clone https://github.com/markuschecker86/murbrain
cd murbrain
pip install -e ".[all]"
pytest -v
```

## What We Need Most

1. **DNA Packs** — Domain knowledge packs for new fields (healthcare, education, marketing, etc.)
2. **Adapters** — Integrations with more agent frameworks (AutoGen, Semantic Kernel, Haystack, etc.)
3. **Benchmarks** — Performance comparisons with Mem0, Zep, and other memory systems
4. **Examples** — Real-world usage examples with popular tools
5. **Documentation** — Tutorials, guides, architecture docs

## Creating a DNA Pack

DNA Packs are the easiest way to contribute:

```python
from murbrain.dna import DnaPack

pack = DnaPack("healthcare", description="Medical terminology relationships")
pack.add_concept("diagnosis", tags=["clinical"])
pack.add_concept("treatment", tags=["clinical"])
pack.add_relationship("diagnosis", "treatment", weight=0.9)
pack.add_fact("hippocratic", "First, do no harm", domain="ethics")
pack.save("murbrain/dna/healthcare.json")
```

Submit your pack as a PR with at least 50 concepts and 30 relationships.

## Code Style

- Python 3.10+
- Formatted with `ruff format`
- Linted with `ruff check`
- All new features need tests
- Zero external dependencies in the core `brain.py`

## Pull Request Process

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Write tests first
4. Make your changes
5. Run `pytest -v` and `ruff check .`
6. Submit PR with a clear description

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
