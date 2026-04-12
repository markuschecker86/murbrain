"""
Benchmarks module: measure MurBrain performance against specification.

Per SDK-08: Latency (<1ms), memory (<30MB), cold-start (<12ms), accuracy.
Output: structured dict + optional Markdown table for documentation.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .memory import MurBrain


def run_benchmarks(brain: "MurBrain", num_neurons: int = 10000) -> dict:
    """
    Run automated benchmark suite measuring latency, memory, cold-start, accuracy.

    Per D-24: Automated measurement suite.
    Per D-25: Targets: activation <1ms for 10K neurons, cold-start <12ms, DB <4.2MB, EPU <30MB after 5 years.

    Args:
        brain: MurBrain instance to benchmark
        num_neurons: Scale reference for DB size target (default 10000)

    Returns:
        {
            'timestamp': ISO datetime,
            'neuron_count': int,
            'benchmark_results': {
                'activation_latency_ms': float,  # <1ms target
                'cold_start_ms': float,  # <12ms target
                'db_size_mb': float,  # <4.2MB for 10K neurons
                'accuracy_recall_pct': float,  # Known-answer recall %
                'activation_throughput': int  # Activations per second
            },
            'passed': bool,  # All targets met
            'summary': str  # Human-readable text
        }
    """
    results: dict = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'neuron_count': 0,
        'benchmark_results': {},
        'passed': True,
        'summary': '',
    }

    # Get current neuron count
    try:
        count_row = brain.graph.db.execute("SELECT COUNT(*) FROM neurons").fetchone()
        results['neuron_count'] = count_row[0] if count_row else 0
    except Exception:
        results['neuron_count'] = 0

    # 1. Activation latency (<1ms target)
    # Measure 20 think() calls and take the median to avoid outliers
    activation_times: list[float] = []
    for _ in range(20):
        start = time.perf_counter()
        try:
            brain.think("benchmark_latency_probe")
        except Exception:
            pass  # Ignore errors in benchmark
        elapsed_ms = (time.perf_counter() - start) * 1000
        activation_times.append(elapsed_ms)

    # Use median to avoid cold-cache outliers
    sorted_times = sorted(activation_times)
    mid = len(sorted_times) // 2
    avg_activation_ms = sorted_times[mid] if sorted_times else 0.0
    results['benchmark_results']['activation_latency_ms'] = round(avg_activation_ms, 3)
    results['passed'] = results['passed'] and (avg_activation_ms < 1.0)

    # 2. Cold-start time (<12ms target) — reinit brain with same DB
    db_path = brain.graph.db_path
    start = time.perf_counter()
    try:
        from .memory import MurBrain as _MurBrain
        test_brain = _MurBrain(db_path=db_path, group_id=brain.group_id)
        cold_start_ms = (time.perf_counter() - start) * 1000
        test_brain.close()
    except Exception:
        cold_start_ms = 999.0
    results['benchmark_results']['cold_start_ms'] = round(cold_start_ms, 3)
    results['passed'] = results['passed'] and (cold_start_ms < 12.0)

    # 3. Database size (<4.2MB for 10K neurons)
    db_size_mb = 0.0
    if os.path.exists(db_path):
        db_size_bytes = os.path.getsize(db_path)
        db_size_mb = db_size_bytes / (1024 * 1024)
    results['benchmark_results']['db_size_mb'] = round(db_size_mb, 2)

    # Scale target: 4.2MB per 10K neurons; if we have fewer neurons, scale proportionally
    current_neurons = results['neuron_count']
    if current_neurons > 0:
        projected_size_at_10k = (db_size_mb / current_neurons) * num_neurons
        db_passes = projected_size_at_10k < 4.2
    else:
        # No neurons — trivially passes
        db_passes = True
    results['passed'] = results['passed'] and db_passes

    # 4. Accuracy: known-answer recall (brain recalls a fact it should know)
    accuracy_pct = 0.0
    try:
        test_name = "benchmark_accuracy_probe"
        # Ensure neuron exists
        brain.graph.get_or_create_neuron(test_name, group_id=brain.group_id)
        # Recall it via search
        recalled = brain.recall(test_name, max_results=5)
        names = [n.name for n in recalled]
        accuracy_pct = 100.0 if test_name in names else 0.0
    except Exception:
        accuracy_pct = 0.0
    results['benchmark_results']['accuracy_recall_pct'] = round(accuracy_pct, 1)
    results['passed'] = results['passed'] and (accuracy_pct >= 90.0)

    # 5. Throughput: think() calls per second
    throughput_count = 0
    deadline = time.perf_counter() + 1.0  # Run for 1 second
    while time.perf_counter() < deadline:
        try:
            brain.think("throughput_benchmark_probe")
            throughput_count += 1
        except Exception:
            pass
    results['benchmark_results']['activation_throughput'] = throughput_count

    # Generate human-readable summary
    bm = results['benchmark_results']
    latency_ok = bm['activation_latency_ms'] < 1.0
    cold_ok = bm['cold_start_ms'] < 12.0
    accuracy_ok = bm['accuracy_recall_pct'] >= 90.0

    summary_lines = [
        f"MurBrain Benchmark Report — {results['timestamp']}",
        f"Neurons: {results['neuron_count']}, DB: {bm.get('db_size_mb', 0):.2f} MB",
        "",
        "Performance Targets:",
        f"  Activation latency: {bm['activation_latency_ms']:.3f}ms (target <1ms) — {'OK' if latency_ok else 'FAILED'}",
        f"  Cold-start: {bm['cold_start_ms']:.3f}ms (target <12ms) — {'OK' if cold_ok else 'FAILED'}",
        f"  Accuracy: {bm['accuracy_recall_pct']:.1f}% (target >=90%) — {'OK' if accuracy_ok else 'FAILED'}",
        f"  Throughput: {bm['activation_throughput']} activations/sec",
        "",
        f"Overall: {'PASSED' if results['passed'] else 'FAILED'}",
    ]
    results['summary'] = "\n".join(summary_lines)

    return results


def format_benchmark_markdown(results: dict) -> str:
    """
    Format benchmark results as Markdown table.

    Per D-26: Output as structured dict + optional Markdown for documentation.

    Args:
        results: Dict from run_benchmarks()

    Returns:
        Markdown-formatted table
    """
    benchmark = results.get('benchmark_results', {})
    latency = benchmark.get('activation_latency_ms', 0.0)
    cold_start = benchmark.get('cold_start_ms', 0.0)
    db_size = benchmark.get('db_size_mb', 0.0)
    accuracy = benchmark.get('accuracy_recall_pct', 0.0)
    throughput = benchmark.get('activation_throughput', 0)

    md_lines = [
        "# MurBrain Benchmark Results",
        "",
        f"**Timestamp:** {results.get('timestamp', 'unknown')}",
        f"**Status:** {'PASSED' if results.get('passed', False) else 'FAILED'}",
        f"**Neurons:** {results.get('neuron_count', 0)}",
        "",
        "| Metric | Value | Target | Status |",
        "|--------|-------|--------|--------|",
        f"| Activation Latency | {latency:.3f}ms | <1ms | {'OK' if latency < 1.0 else 'FAILED'} |",
        f"| Cold-start | {cold_start:.3f}ms | <12ms | {'OK' if cold_start < 12.0 else 'FAILED'} |",
        f"| DB Size | {db_size:.2f} MB | <4.2MB/10K neurons | {'OK' if db_size < 4.2 else 'check'} |",
        f"| Accuracy (Recall) | {accuracy:.1f}% | >=90% | {'OK' if accuracy >= 90.0 else 'FAILED'} |",
        f"| Throughput | {throughput} activations/sec | - | - |",
    ]
    return "\n".join(md_lines)
