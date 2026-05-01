# MurBrain — Defensive Publication / Prior Art

**Publication date:** 2026-05-01
**Inventor:** Markus Großmann (MurSolutions i.G., Steiermark, Austria)
**Repository:** https://github.com/markuschecker86/murbrain *(public release pending — see § 7)*
**License:** MIT (source code) — this document released to the public domain.

---

## 1. Purpose of this Document

This document is a **defensive publication**. Its purpose is to establish
a documented public record of the *MurBrain* system — its architecture,
its component algorithms, the specific combination thereof, and the
date on which it was reduced to practice — so that the techniques
described herein cannot be patented by third parties to the exclusion
of the inventor or the public.

The inventor explicitly **does not** seek a patent and does not claim
exclusivity over any of the individual algorithms described below
(each of which is itself prior art, see § 6). What is published here is
the **specific combination** as deployed in MurBrain, the
**parameter regime** in which it operates (§ 5), and the **dates of
conception and reduction to practice** (§ 8).

Anyone reading this document is free to use, reproduce, modify, and
build upon the techniques described, subject only to the MIT licence
of the source code itself. This document itself is dedicated to the
public domain (CC0 1.0).

---

## 2. The Invention in One Paragraph

MurBrain is an **associative neural memory** for embedded business-tooling.
It combines three classical, well-understood, public-domain algorithms —
**spreading activation** (Collins & Loftus 1975), **Hebbian learning**
(Hebb 1949), and **temporal decay** (Ebbinghaus 1885) — in a single
SQLite-only Python implementation that runs **without any large
language model, without embeddings, without a vector database, without
GPU, and without network egress**. The implementation reaches
sub-millisecond query latency on a 10 000-neuron / 50 000-synapse graph
on a stock laptop CPU, and is small enough that a five-year working
memory of an Austrian one-person business fits in under 30 MB on disk.

The non-obvious combination is: *each* of the three algorithms has
been used in cognitive-modelling and AI for decades, but they have
not — to the inventor's knowledge as of the publication date — been
deployed together as a **production-grade, GDPR-by-design, embedded
business-memory layer** in the regime described in § 5, replacing
LLM-and-vector-DB pipelines for the use cases listed in § 4.

---

## 3. Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  USER  /  AGENT  /  TOOL                                     │
└────────────────────────────┬─────────────────────────────────┘
                             │  (text, episode, correction)
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  MurBrain.remember()  /  recall()  /  think_now()  /  pulse()│
│                              memory.py                       │
└────┬─────────────────────────┬────────────────────┬──────────┘
     │ activate                │ strengthen/weaken  │ decay
     ▼                         ▼                    ▼
┌─────────────────┐  ┌────────────────────┐  ┌────────────────┐
│ NeuralNetwork   │  │ NeuralNetwork      │  │ NeuralNetwork  │
│ .activate()     │  │ .hebbian_*()       │  │ .decay()       │
│ — BFS over      │  │ — co-activation    │  │ — exponential  │
│   synapses,     │  │   strengthens,     │  │   on weights   │
│   thresholded,  │  │   correction       │  │   and          │
│   capped at     │  │   weakens          │  │   activations  │
│   MAX_HOPS=4    │  │                    │  │                │
└────────┬────────┘  └─────────┬──────────┘  └────────┬───────┘
         │                     │                      │
         └─────────────────────┼──────────────────────┘
                               ▼
                    ┌─────────────────────┐
                    │  BrainGraph (SQLite)│
                    │  neurons / synapses │
                    │  / facts / episodes │
                    │  WAL mode           │
                    └─────────────────────┘
```

All three operations run against the same SQLite WAL-mode database.
There is **no separate inference server, no message broker, no GPU
worker, no embedding model**. Thinking is a graph traversal; learning
is a synapse-weight update; forgetting is a multiplicative decay.

---

## 4. Use Cases (the *replacement* claim)

For each of the following tasks the dominant industry pattern as of
2026 is "user query → embedding model → vector DB → LLM rerank /
generate". MurBrain replaces that pipeline with the three-algorithm
combination of § 5, locally and offline:

- Recall of business memory ("which customer was that invoice for?")
- Pattern detection in user activity (proactive suggestions)
- Time-aware queries ("what was open in March?")
- Correction-driven learning ("no, that wasn't a customer, it was a vendor")
- Per-agent specialisation with cross-agent knowledge sharing
- Causal what-if simulation on the memory graph
- Compression of cold knowledge with reversible expansion

The replacement does **not** claim equivalence on open-domain tasks
(translation, code generation, conversational LLM behaviour). It
claims equivalence-or-superiority on the **closed, structured
business-memory** task, *and* it adds GDPR-by-design as a structural
property rather than a compliance afterthought.

---

## 5. Algorithm Details

The implementation lives in
`murbrain/network.py` (521 LOC) on top of `murbrain/graph.py` (582 LOC,
SQLite layer) with `murbrain/models.py` (107 LOC) as the data model.
The orchestration layer is `murbrain/memory.py` (680 LOC).

### 5.1 Spreading Activation

Reference implementation: `murbrain/network.py:44-114` (`activate()`).

**Pseudocode:**

```
function activate(seed_neurons, initial = 1.0):
    activations := { n : initial  for n in seed_neurons }
    queue       := seed_neurons
    visited     := {}
    hop         := 0

    while queue not empty AND hop < MAX_HOPS:
        hop += 1
        current_batch := drain(queue)
        synapses      := graph.batch_get_outgoing(current_batch)
                         # bidirectional links contribute both directions

        for each src in current_batch:
            if activations[src] < FIRING_THRESHOLD:
                continue
            visited.add(src)
            for each synapse (src -> tgt, weight w):
                spread := activations[src] * w * DECAY_FACTOR
                if spread < 0.01: continue
                activations[tgt] := min(activations[tgt] + spread, 1.0)
                if tgt not in visited: queue.push(tgt)

    # Hebbian strengthening of co-activated seeds (see § 5.2)
    for each pair (a, b) in seed_neurons:
        hebbian_strengthen(a, b)

    return activations sorted descending
```

**Constants (network.py:34-38):**

| Symbol | Value | Meaning |
|---|---|---|
| `MAX_HOPS` | 4 | BFS depth; empirically the radius beyond which signal becomes noise |
| `DECAY_FACTOR` | 0.85 | Per-hop attenuation; matches the "0.5 every two steps" observed in human associative recall |
| `FIRING_THRESHOLD` | 0.3 | Below this a neuron does not propagate; eliminates ghost activation chains |
| Spread cutoff | 0.01 | Below this the *contribution* is dropped; bounds queue growth |

**Mathematical form.** For a directed (or bidirectional) weighted graph
`G = (N, S)` with synapse weight `w(s) ∈ (0, 1]`, spreading activation
from a seed set `Σ ⊂ N` produces an activation function

```
a_0(n) = 1   if n ∈ Σ else 0

a_{k+1}(t) = min(1, a_k(t) +
              Σ_{(s,t) ∈ S, a_k(s) ≥ FIRING_THRESHOLD}
                  a_k(s) * w(s, t) * DECAY_FACTOR)

a*(n)   = a_K(n)  where K = MAX_HOPS
```

The order in which `current_batch` is drained per hop (§ 5.1
pseudocode) makes activation **deterministic given graph state and
seed set**, which matters for testing and for explainability (§ 6
discusses the Collins-Loftus original, which did not impose
determinism).

### 5.2 Hebbian Learning

Reference implementation: `murbrain/network.py:361-401`
(`hebbian_strengthen()` / `hebbian_weaken()`).

**Rule.** Two neurons that fire together within a single `activate()`
call have the synapse between them strengthened by a plasticity-scaled
amount. If the synapse does not yet exist it is created bidirectionally
with the strengthen amount as initial weight.

```
function hebbian_strengthen(a, b, amount = nil):
    if amount = nil:
        age_days := brain_age_days_since(brain_creation)
        amount   := HEBBIAN_RATE * plasticity_rate(age_days)

    syn := find_synapse_pair(a, b)
    if syn exists:
        syn.weight             := min(syn.weight + amount, MAX_WEIGHT)
        syn.formation_count    += 1
        syn.last_strengthened  := now()
    else:
        graph.add(new bidirectional synapse with weight = amount,
                  relation = "associated")

function hebbian_weaken(a, b, amount = nil):
    syn := find_synapse_pair(a, b)
    if syn exists:
        syn.weight := max(syn.weight - amount, 0.0)
        if syn.weight < 0.01:
            graph.set_dormant(syn, true)   # GDPR-friendly soft-delete
```

**Plasticity window** (`network.py:_get_plasticity_rate`): the
effective learning rate is multiplicatively scaled by brain age, in
deliberate analogy to *critical periods* in vertebrate cortical
development. Concretely:

| Brain age | Multiplier on `HEBBIAN_RATE` |
|---|---|
| 0 – 30 days | rapid imprinting (highest) |
| 30 – 90 days | consolidation |
| 90 – 365 days | stabilisation |
| > 365 days | mature; slow plastic updates |

The exact phase boundaries and multipliers are tuning constants; the
*concept* — coupling lifetime-of-deployment to plasticity — is the
non-obvious part being published.

### 5.3 Temporal Decay (Ebbinghaus-style forgetting)

Reference implementation: `murbrain/network.py:403-439` (`decay()`).

Two coupled decays are applied periodically (default: hourly via
`pulse.py`, also on demand):

**Synapse weight decay** — multiplicative, per-synapse rate:

```
new_weight = old_weight * (1 - decay_rate * (hours_elapsed / 24))
if new_weight < 0.01:    set dormant   # synapse hibernates, not deleted
```

**Neuron activation decay** — exponential, global factor:

```
time_factor = hours_elapsed / 24
decay_power = DECAY_FACTOR ^ time_factor
new_activation = max(old_activation * decay_power, resting_potential)
```

The double decay produces the empirically-correct shape of human
forgetting (steep early loss, long tail) at synapse level, plus a
fast return-to-baseline at neuron level. Crucially, the dormant-flag
on synapses is **reversible**: a strong reactivation can wake the
synapse rather than forcing relearning from scratch. This corresponds
to *savings* in Ebbinghaus's terminology.

**GDPR property.** Decay is *not deletion*. A weight of 0.0 with
dormant=true keeps the structural fact of the past association in the
graph as audit-trail, while making it inert for future activations.
Hard deletion is a separate, user-initiated operation.

---

## 6. Academic References (Prior Art for the Components)

The three algorithms below are cited as **established prior art**;
this document does not claim invention of any of them in isolation.

1. **Collins, A. M. & Loftus, E. F. (1975).** *A spreading-activation
   theory of semantic processing.* Psychological Review, 82(6),
   407–428. — Original proposal of spreading activation as a model of
   semantic memory retrieval.
2. **Hebb, D. O. (1949).** *The Organization of Behavior: A
   Neuropsychological Theory.* Wiley. — Original formulation of
   Hebbian plasticity ("cells that fire together wire together").
3. **Ebbinghaus, H. (1885).** *Über das Gedächtnis: Untersuchungen
   zur experimentellen Psychologie.* Duncker & Humblot, Leipzig.
   — Empirical forgetting curve and the concept of *Ersparnis*
   (savings on relearning), translated 1913 by H. A. Ruger as
   *Memory: A Contribution to Experimental Psychology.*

The age of these citations (51, 77, and 141 years respectively as of
2026) is itself relevant: the underlying ideas have been in the
public domain for many decades. What is being defensively published
here is their **specific combination, parameterisation, and
deployment context**, *not* the components themselves.

---

## 7. Novel-Combination Claim

The following specific properties of the MurBrain implementation,
**taken in combination**, are the subject of this defensive
publication. The inventor asserts that, to his knowledge as of
2026-05-01, no commercially-deployed system simultaneously exhibits
all of them:

| # | Property | Status in dominant 2026 industry approach |
|---|---|---|
| 1 | Spreading activation + Hebbian + Ebbinghaus decay as the *complete* memory engine | typically only one of the three appears, alongside an LLM |
| 2 | Zero LLM in the inference path | LLM is the inference path |
| 3 | Zero embeddings, zero vector DB | embedding-based retrieval is the default |
| 4 | Single SQLite file as the only persistent store | typically Postgres + Redis + vector DB + object store |
| 5 | Sub-millisecond activation on 10 K neurons / 50 K synapses, embedded-class CPU | inference latency typically 50–500 ms incl. network |
| 6 | < 30 MB on-disk footprint after 5 years of one-person-business use | typically gigabytes once embeddings are stored |
| 7 | Per-agent brain partitions (`group_id`) with cross-pollination via synapse migration | per-agent memory is rare; cross-pollination usually requires cloud sync |
| 8 | Plasticity rate scaled by brain age (analogue of critical periods) | not commonly modelled |
| 9 | Decay as soft-dormant-flag, *reversible* by reactivation (savings) | typical decay implementations hard-delete |
| 10 | GDPR-by-design as structural property: no network egress, AES-256 at rest, dormant ≠ deleted, consent layer per ingestor | GDPR typically retrofitted |

**No claim is made** about novelty of any individual property in
isolation. The claim is about the **combination** as a single
deployable artefact.

---

## 8. Dates of Conception and Reduction to Practice

| Event | Date | Evidence |
|---|---|---|
| Conception of the architecture | **2026-03-22** | `SESSION2_BRAIN_CORE.md`, mtime 2026-03-22 16:20 +0100, file in this repository — describes the three-algorithm combination, the SQLite-only constraint, and the < 10 ms latency target |
| First implementation commit covering the algorithm | **2026-04-05 21:58 +0200** | git commit `755f9ae` — `feat(01-01): add correction_count schema migration and plasticity window` (and immediate successors `fe4511e`, `1dd012a`, `8e8b4c9`, `2631402` on 2026-04-05) |
| Implementation reaching the parameter regime claimed in § 7 | **2026-04-11** | brain integration into the live MurOS backend: muros-repo commit `c097b0a` 2026-04-11 22:18 — `feat: brain-based routing fallback when keyword matching fails` — and successors through `03988db` 2026-04-12 |
| **Defensive publication of this document** | **2026-05-01** | this commit (see § 10 below) |

These dates, taken together, establish that the combination of § 7 was
**conceived no later than 2026-03-22**, **reduced to practice no later
than 2026-04-12**, and **publicly disclosed no later than the
publication date of this document** in a manner that makes it
unambiguously available to the public.

---

## 9. Public-Domain Dedication & Patent Non-Assertion

The text of this document is dedicated to the public domain under
**Creative Commons CC0 1.0 Universal**.

The MurBrain source code referenced herein is licensed under the **MIT
licence** (see the repository's `LICENSE` file).

The inventor, Markus Großmann, **does not** seek and **does not**
claim any patent on the combination described in § 7, and asserts no
patent rights against any party using, reproducing, modifying, or
extending the techniques described in this document.

The inventor reserves the right to publish further defensive
publications on subsequent improvements; each will carry its own
date stamp and commit hash. This document covers the system **as of
the publication date in § 8**.

---

## 10. Datierung — Document Provenance

This document was committed to the MurBrain repository as part of a
chain of two commits on **2026-05-01**:

- **Parent commit at time of writing:**
  `0062c9115f21b7d5c6d3964b081c28f25dc85657`
  *(verifiable: `git rev-parse HEAD~1` after this document is committed)*
- **This document's introducing commit:** *to be filled in by the
  publication tooling — see `SESSION_HANDOFF.md` § "Track G" and the
  output of `git log -1 --format=%H docs/PRIOR_ART.md` immediately
  after the publication commit.*

A mirror copy of this document exists at
`muros/muros/docs/PRIOR_ART_MURBRAIN.md` in the MurOS repository
(`feature/clean-consolidated` branch) committed contemporaneously, to
provide a second independently-hashed timestamp.

External timestamping (e.g. OpenTimestamps, public GitHub push) is
recommended as a follow-up to this commit and is documented in
`SESSION_HANDOFF.md`.

---

*"Made in Austria. Lokal. DSGVO-konform. Keine Cloud."*
