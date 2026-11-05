# Contributing to MurBrain

## Setup

```bash
git clone https://github.com/markuschecker86/murbrain
cd murbrain
pip install -e . pytest
pytest -v
```

## Where to start

The list of [known limitations](README.md#known-limitations) in the README is the best place to start.

## Creating a DNA pack

A DNA pack is a Python module that defines `VERSION`, `NEURONS` and `SYNAPSES`, and optionally `FACTS`. See `murbrain/dna/tools/finance.py` for an example, and register a new pack in `_PACKS` in `murbrain/dna/loader.py`.

## Rules

- Python 3.10 or newer.
- No third-party packages in the core.
- New features need tests.
- Every Python block in the README needs an `Output:` block with its real output. `tests/test_readme.py` checks this.
- Every file in `examples/` has to run without errors. CI runs them all.
- Numbers in the README have to be measured, with machine and date.
- `ruff check murbrain/` currently reports a backlog of findings, so CI shows them without blocking. New code should not add to them.

## Pull requests

1. Fork the repository and create a feature branch.
2. Make your change with tests.
3. Run `pytest -v`.
4. Open a pull request with a clear description.

## License

By contributing, you agree that your contributions are licensed under the MIT License.
