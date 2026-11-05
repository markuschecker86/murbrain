"""Measure MurBrain timings on synthetic graphs and print a Markdown table.

Usage: python tools/measure_timings.py [neurons ...]        (default: 1000 10000)

Each neuron gets `fan` random bidirectional synapses with a weight between 0.1
and 0.9. Graphs are filled with synchronous=OFF for speed, then reopened, so the
timed calls use the default settings on a file on disk.
"""
import os
import platform
import random
import statistics
import sys
import tempfile
import time
import uuid

from murbrain import MurBrain
from murbrain.graph import _now
from murbrain.models import Neuron, Synapse


def timed(func, args):
    result = []
    for arg in args:
        start = time.perf_counter()
        func(arg)
        result.append((time.perf_counter() - start) * 1000)
    return result


def fill(path, size, fan, rng):
    brain = MurBrain(path)
    graph = brain.graph
    graph.conn.execute("PRAGMA synchronous=OFF")
    now = _now()
    ids = []
    for i in range(size):
        nid = str(uuid.uuid4())
        graph.upsert_neuron(Neuron(id=nid, name=f"Concept{i}", neuron_type="entity", entity_type="concept",
                                   group_id="default", created_at=now, updated_at=now))
        ids.append(nid)
    for source in ids:
        for target in rng.sample(ids, fan):
            if target != source:
                graph.add_synapse(Synapse(id=str(uuid.uuid4()), source_id=source, target_id=target,
                                          weight=rng.uniform(0.1, 0.9), relation_type="associated",
                                          bidirectional=True, group_id="default", created_at=now, valid_from=now))
    brain.close()


def measure(size, fan, seed=42):
    rng = random.Random(seed)
    path = os.path.join(tempfile.mkdtemp(), "brain.db")
    fill(path, size, fan, rng)

    def cold_start(_):
        MurBrain(path).close()

    rows = [("open existing brain", timed(cold_start, range(10)))]
    brain = MurBrain(path)
    repeats = 30 if size >= 10000 else 100
    names = [f"Concept{rng.randrange(size)}" for _ in range(repeats)]
    activated = [len(brain.think(name)["activated"]) for name in names[:10]]
    rows.append(("think(), concept exists", timed(brain.think, names)))
    rows.append(("think(), no match", timed(brain.think, [f"missing{i}" for i in range(repeats)])))
    rows.append(("recall(), concept exists", timed(brain.recall, names)))
    rows.append(("observe_sync(), two concepts", timed(brain.observe_sync, [{"text": "Python mit Docker"}] * repeats)))
    stats = brain.stats()
    brain.close()
    return stats, os.path.getsize(path) / 1048576, statistics.median(activated), rows


def main():
    sizes = [int(arg) for arg in sys.argv[1:]] or [1000, 10000]
    print(f"{time.strftime('%Y-%m-%d')}, Python {platform.python_version()}, {platform.platform()}\n")
    print("| Neurons | Synapses | Activated by think() | File | Operation | Runs | Median | p95 | Worst |")
    print("|---:|---:|---:|---:|---|---:|---:|---:|---:|")
    for size in sizes:
        for fan in (1, 5):
            stats, megabytes, activated, rows = measure(size, fan)
            for name, values in rows:
                ordered = sorted(values)
                p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
                print(f"| {stats['neurons']} | {stats['synapses']} | {activated:.0f} | {megabytes:.1f} MB | {name} "
                      f"| {len(values)} | {statistics.median(values):.1f} ms | {p95:.1f} ms | {ordered[-1]:.1f} ms |",
                      flush=True)


if __name__ == "__main__":
    main()
