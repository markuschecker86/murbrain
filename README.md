# MurBrain

Associative memory for AI agents and business software, in pure Python and SQLite. It stores concepts and weighted connections, spreads activation through them, and needs no language model for `observe`, `think` and `recall`.

Status: version 0.1.0, early. Text extraction is rule-based and built for German and Austrian business text. The bundled knowledge is Austrian tax and authority terms. Read [Known limitations](#known-limitations) before relying on it.

## Installation

MurBrain is not published on PyPI. Install it from source (Python 3.10 or newer, no third-party packages):

```bash
git clone https://github.com/markuschecker86/murbrain
cd murbrain
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e .
```

## Quickstart

```python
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
```

Output:

```text
Offer: 1.000
Order: 0.921
Delivery: 0.405
weight before: 0.7000
weight after:  0.7075
```

The same script is in [examples/quickstart.py](examples/quickstart.py).

## Learning from events

`observe_sync` stores an event and extracts concepts from its text. Concepts in the same event become connected. Each new brain starts with 14 Austrian tax and authority concepts.

```python
from murbrain import MurBrain

brain = MurBrain(":memory:")
for _ in range(3):
    brain.observe_sync({"text": "Rechnung an Frau Maier, wir nutzen Python mit Docker"})

print(brain.get_entity("Maier").entity_type)
activated = brain.think("Python")["activated"]
print(sorted((n.name, round(a, 3)) for n, a in activated))

# Connections learned this way start weak: this list stays empty below weight 0.1
print(brain.get_associations(brain.get_entity("Python").id))

# English words outside the rule set are not recognised as concepts
brain.observe_sync({"text": "invoice customer payment"})
print(brain.get_entity("invoice"))
brain.close()
```

Output:

```text
person
[('Docker', 0.019), ('Frau Maier', 0.019), ('Maier', 0.019), ('Python', 1.0)]
[]
None
```

## How it works

**Spreading activation.** A query finds matching concepts by name and full-text search. They start at activation 1.0. Each step passes on `activation × weight × 0.85`, for at most 4 steps. Only concepts at 0.3 or above pass activation further.

**Hebbian learning.** Concepts that occur together get a stronger connection. One step adds `0.05 × plasticity`. The plasticity factor is 0.15 for a brain younger than 7 days and falls as the brain ages, so a new brain adds 0.0075 per step. A connection learned only from events therefore needs 14 joint observations to appear in `get_associations` (weight 0.1) and 48 to reach activation 0.3 from a query.

**Temporal decay.** `brain.network.decay(hours_elapsed=...)` reduces each weight by 1 % per day at the default rate, and connections below 0.01 become dormant. Decay does not run on its own: the application has to call it.

```python
from murbrain import MurBrain

brain = MurBrain(":memory:")
a = brain.graph.get_or_create_neuron("Offer")
b = brain.graph.get_or_create_neuron("Order")
brain.network.hebbian_strengthen(a, b, amount=0.8)

brain.network.decay(hours_elapsed=24 * 30)
print(round(brain.get_associations(a)[0][1], 2))
brain.close()
```

Output:

```text
0.56
```

### How this differs from a vector store

A vector store turns text into embeddings and returns the nearest neighbours of a query. MurBrain stores no embeddings. It keeps named concepts and weighted connections, and a query starts from concepts that match by name or full-text search. It can therefore return something that shares no words with the query if a connection leads there, and the path is inspectable. It will not find text that only means something similar: a query needs a matching word, and `recall("Dock")` does not find `Docker`.

### Architecture

```
┌──────────────────────────────────────────────┐
│                   MurBrain                    │
│                                               │
│  ┌──────────┐  ┌───────────┐  ┌────────────┐ │
│  │ Neurons  │  │ Synapses  │  │ DNA packs  │ │
│  │ Episodes │  │           │  │ (Python    │ │
│  │ Facts    │  │           │  │  modules)  │ │
│  └────┬─────┘  └─────┬─────┘  └─────┬──────┘ │
│       │     SQLite   │              │        │
│  ┌────┴──────────────┴──────────────┴─────┐  │
│  │  Rule-based extraction                 │  │
│  │  Spreading activation, Hebb, decay     │  │
│  └───────────────────┬────────────────────┘  │
│                      │                       │
│  ┌───────────────────┴────────────────────┐  │
│  │  observe  think  recall  forget        │  │
│  └───────┬───────────────────────┬────────┘  │
│       Python API            CLI, MCP server  │
└──────────────────────────────────────────────┘
```

## DNA packs

A DNA pack is bundled knowledge in a Python module. There are two:

| Pack | Content | Loaded |
|---|---|---|
| `core` | 14 concepts, 18 connections, 19 facts: Austrian taxes, authorities, deadlines | automatically in every new brain |
| `tool_finance` | 5 concepts, 8 connections, 14 facts: Austrian finance terms | `brain.load_dna("tool_finance")` |

The tax values in these packs are fixed in the code and have not been verified for this release. They may be out of date and are not tax advice.

## Command line

Pass the database with `--db`, or set `MURBRAIN_DB`. Without either, the CLI uses `~/.murbrain/brain.db`. Create a brain with `init` first. The CLI's help and output are in German.

```bash
murbrain init --db ./brain.db
murbrain observe "Rechnung an Frau Maier, Python mit Docker" --db ./brain.db
murbrain think Python --db ./brain.db
murbrain recall Docker --db ./brain.db
murbrain entity Python --db ./brain.db
murbrain associations SVS --db ./brain.db
murbrain stats --db ./brain.db
murbrain load-dna tool_finance --db ./brain.db
murbrain export --format md --db ./brain.db
murbrain briefing --db ./brain.db
murbrain health --db ./brain.db
murbrain what-if SVS --db ./brain.db
murbrain natural-book "Rechnung an Müller 340€" --db ./brain.db
```

`briefing`, `health`, `what-if` and `natural-book` are aimed at Austrian sole traders. `swarm` and `agent` hold further subcommands for separate worker and agent memories.

## MCP server

```bash
pip install -e ".[mcp]"
murbrain mcp-serve --db ./brain.db
```

This installs `fastmcp` and its dependencies and serves the tools `recall`, `remember`, `connect`, `forget`, `status` and `search` over stdio. The tools were called through a FastMCP client over stdio. Use an absolute database path in a client configuration:

```json
{
  "mcpServers": {
    "murbrain": {
      "command": "murbrain",
      "args": ["mcp-serve", "--db", "/absolute/path/to/brain.db"]
    }
  }
}
```

`--mode http` serves on `127.0.0.1:8100` by default. The server has no access control, so do not expose it to a network.

## Measurements

Measured on 2026-11-05 with [tools/measure_timings.py](tools/measure_timings.py): Intel Core i5-7200U, 16 GB RAM, Windows 11, Python 3.11.9, with the database file on disk. The graphs are synthetic, with random connections, and real data will behave differently. Values are the median in milliseconds, with the worst run in brackets.

| Neurons | Synapses | File | `think()`, concept exists | `think()`, no match | `recall()` | `observe_sync()` |
|---:|---:|---:|---:|---:|---:|---:|
| 1,016 | 1,019 | 1.2 MB | 49 (99) | 153 (702) | 22 (41) | 12 (87) |
| 1,016 | 5,013 | 3.4 MB | 215 (403) | 162 (551) | 25 (217) | 15 (76) |
| 10,016 | 10,019 | 8.7 MB | 632 (964) | 1,714 (3,172) | 337 (573) | 137 (736) |
| 10,016 | 50,014 | 31.4 MB | 1,433 (2,469) | 1,640 (2,084) | 219 (300) | 177 (791) |

Each row uses 100 runs at about 1,000 neurons and 30 runs at about 10,000. The built-in `run_benchmarks()` was not used because it is defective (see below).

## Privacy

`observe`, `think` and `recall` work without a language model, an API key or network access. This was checked with a Python audit hook that records socket and subprocess events during these calls (Windows, Python 3.11). The only socket activity was the local `127.0.0.1` pair that asyncio creates on Windows. MurBrain contains no telemetry. The `groq_api_key` constructor argument is stored and never used.

Data is kept in a local, unencrypted SQLite file. Optional functions can send data and are off by default:

- **Federation** (`brain.federation`): after `opt_in()`, `submit` and `get_benchmark` contact `updates.mursolutions.at`. The opt-in applies to all brains of the operating system user. That host currently has no DNS entry, so the service is not available.
- **Updates** (`murbrain/sync.py`, `murbrain/update.py`): connect to the same host and, as a connectivity check, to `8.8.8.8`. Neither the `MurBrain` class nor the CLI calls this code. It checks downloads only against a hash in the same file, not a signature, so do not use it as it stands.

Using MurBrain does not make an application GDPR-compliant. Things to know when storing personal data:

- The extractor creates concepts of type `person` from names in the text on its own.
- `forget()` deactivates a concept but deletes nothing: its name and the event text stay in the file and remain searchable.
- `BrainSecurity.delete_gdpr(group_id)` deletes a whole group, not one person. The text stays readable in the file until you also run SQLite's `VACUUM`.

## Known limitations

- There is no method to create a connection in the `MurBrain` class. The quickstart uses the `brain.graph` and `brain.network` attributes for this.
- `detect_sequences()` always returns an empty list.
- `think_now()` always reports the verdict `low` and confidence `0.0`.
- `get_facts(id, current_only=False)` always returns an empty list.
- `run_benchmarks()` reports 0 neurons, measures only queries without a match, and leaves a test concept in the measured brain.
- `think()` also writes to the database. Queries containing `status` or `update`, even inside a word, return a briefing instead of search results.
- `observe_sync()` fails after `asyncio.run()` in the same process and inside a running event loop. Use `await brain.observe(...)` there.
- `import_diff()` into a new brain duplicates the core pack concepts.
- `compress()` reduced nothing in the test runs.
- Receipt scanning needs Tesseract and was not tested.
- CI covers Python 3.10 to 3.13 on Linux. The measurements above come from Python 3.11 on Windows.

## Background

The approach is inspired by these works. It is a simplified software model, not a model of the brain.

- Collins & Loftus (1975): A Spreading-Activation Theory of Semantic Processing
- Hebb (1949): The Organization of Behavior
- Ebbinghaus (1885): Über das Gedächtnis

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE).

## Made in Austria

Built by [MurSolutions](https://mursolutions.at).
