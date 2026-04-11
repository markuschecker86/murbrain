# MurBrain Launch — Social Media & Hype Strategy

## GITHUB LAUNCH POST (Repo Description)
> 🧠 Neuroscience-inspired memory for AI agents. Spreading Activation + Hebbian Learning + Temporal Decay. No LLM required. No vector DB. Pure Python + SQLite. pip install murbrain

## TOPICS/TAGS für GitHub:
ai, agents, memory, neural-network, spreading-activation, hebbian-learning, mcp, langchain, crewai, ollama, claude-code, python, sqlite, cognitive-science, brain

---

## POST 1 — LAUNCH (LinkedIn + X/Twitter)

### LinkedIn (lang)
🧠 I just open-sourced MurBrain — a fundamentally different approach to AI agent memory.

While everyone is building smarter vector stores, I went back to neuroscience.

MurBrain implements:
→ Spreading Activation (Collins & Loftus, 1975)
→ Hebbian Learning ("neurons that fire together wire together")
→ Temporal Decay (unused memories fade, like in your brain)

The result? A memory system that LEARNS from how agents use it. No LLM calls. No vector database. No embeddings. Pure Python + SQLite.

3 lines to get started:
```
pip install murbrain
brain = Brain("agent.db")
brain.think("invoice")  # finds ALL related concepts in 0.3ms
```

Why does this matter?

Mem0 (41K stars) is brilliant — but it needs an LLM call for every memory operation. That's 500ms-2s per write.

MurBrain does the same in 0.1ms. Because there's no LLM in the loop.

It's MIT licensed. Use it commercially. I'm one solo founder in Austria, and this powers the memory of 51 AI agents in my operating system for small businesses.

Paper validation: The Tsinghua SYNAPSE paper (Jan 2026) uses the same Spreading Activation approach. MurBrain is the first open-source production implementation.

GitHub: github.com/markuschecker86/murbrain

#AI #OpenSource #Agents #Memory #Neuroscience #Python #MadeInAustria

### X/Twitter (kurz)
🧠 Just open-sourced MurBrain — neuroscience-inspired memory for AI agents.

→ Spreading Activation
→ Hebbian Learning  
→ Temporal Decay
→ No LLM. No vector DB. Pure SQLite.
→ 0.1ms per operation (1000x faster than Mem0)

3 lines of code. MIT license.

pip install murbrain

github.com/markuschecker86/murbrain

---

## POST 2 — TECHNICAL DEEP DIVE (1 Tag nach Launch)

### LinkedIn
Most AI memory systems are filing cabinets. You put documents in, you search by similarity, you get results.

That works. But it doesn't LEARN.

Here's what MurBrain does differently:

1️⃣ SPREADING ACTIVATION
When you activate "invoice", energy spreads through connections:
invoice → customer (0.85) → payment (0.61) → deadline (0.39)

Your brain does this in ~300ms. MurBrain does it in 0.3ms.

2️⃣ HEBBIAN LEARNING
Every time two concepts are used together, their connection gets stronger:
- First use: weight 0.30
- Second use: weight 0.41  
- Fifth use: weight 0.66

This is EXACTLY how your brain learns to associate things.

3️⃣ TEMPORAL DECAY
Connections you don't use gradually weaken. The brain stays clean and relevant — no garbage collection needed.

The entire system runs on SQLite. No Redis. No Postgres. No Pinecone. One file. 5MB RAM.

I built this because I needed memory for 51 AI agents in a business OS, and vector search wasn't enough. I needed agents that LEARN patterns, not just retrieve chunks.

Full code: github.com/markuschecker86/murbrain

---

## POST 3 — VS MEM0 COMPARISON (2-3 Tage nach Launch)

### X/Twitter Thread
🧵 Thread: Why I built MurBrain instead of using Mem0

1/ Mem0 is great (41K stars!). But every memory operation requires an LLM call. Add a memory? LLM extracts facts. Search? LLM generates embeddings.

That's $$$. And slow.

2/ MurBrain: 0 LLM calls. Ever.
- learn() = SQLite write (0.1ms)
- think() = graph traversal (0.3ms)  
- observe() = weight update (0.2ms)

3/ "But without an LLM, how does it understand meaning?"

It doesn't need to. It learns associations from USE.

When your code calls brain.observe("invoice", "Mueller") 50 times, that synapse becomes STEEL. No understanding needed.

4/ The killer feature: Multi-hop discovery.

Ask Mem0 "what's related to invoices?" → similarity search on the word "invoice"

Ask MurBrain → spreading activation finds invoice→customer→payment→deadline→tax

It discovers connections that were NEVER explicitly stored.

5/ MIT licensed. Zero dependencies. Runs on a Raspberry Pi.

github.com/markuschecker86/murbrain

---

## POST 4 — 3D VISUALIZATION (3-4 Tage nach Launch)

### Instagram / X (mit GIF/Video)
🧠✨ This is what an AI agent's brain looks like.

[VIDEO: 3D Brain Visualization — Neurons glowing, synapses pulsing, spreading activation in real-time]

Every dot is a concept your agent knows.
Every line is a learned connection.
When you click — watch the activation SPREAD.

The brighter the glow, the stronger the memory.
Unused connections fade to darkness.

This isn't a mockup. This is a LIVE brain with 500+ neurons powering 51 AI agents.

Built with Three.js. Open source. MIT license.

`murbrain viz --db agent.db`

github.com/markuschecker86/murbrain

---

## POST 5 — MCP SERVER (4-5 Tage nach Launch)

### X/Twitter
🔌 MurBrain now works as an MCP server.

That means Claude Code, Cline, Roo Code, OpenCode — ANY MCP-compatible tool gets persistent associative memory.

Your agent remembers PATTERNS, not just facts.

```json
{
  "mcpServers": {
    "murbrain": {
      "command": "murbrain",
      "args": ["mcp-serve", "--db", "project.db"]
    }
  }
}
```

One line in your config. Permanent memory. Free.

---

## POST 6 — AUSTRIA ANGLE (für lokale Medien + LinkedIn AT)

### LinkedIn (Deutsch)
🇦🇹 Made in Austria: MurBrain ist jetzt Open Source.

Ein Gedächtnissystem für KI-Agenten, basierend auf Neurowissenschaft — nicht auf Vector-Datenbanken.

Spreading Activation. Hebb'sches Lernen. Temporaler Verfall. Wie im echten Gehirn.

Null Abhängigkeiten. Läuft auf SQLite. MIT-Lizenz.

Entwickelt als Teil von MurOS — einem KI-Betriebssystem für österreichische Ein-Personen-Unternehmen.

Das Paper "SYNAPSE" der Tsinghua University (Jänner 2026) nutzt denselben Ansatz. MurBrain ist die erste Open-Source-Produktionsimplementierung.

github.com/markuschecker86/murbrain

#MadeInAustria #Austria #AI #OpenSource #Steiermark

---

## POSTING SCHEDULE

| Tag | Plattform | Post | Typ |
|-----|-----------|------|-----|
| Tag 0 (Launch) | GitHub + X + LinkedIn | Post 1: Launch Announcement | Text |
| Tag 0 | Reddit (r/MachineLearning, r/Python, r/LocalLLaMA) | Crosspost | Link |
| Tag 0 | Hacker News | "Show HN: MurBrain – Neuroscience-inspired memory for AI agents" | Link |
| Tag 1 | LinkedIn | Post 2: Technical Deep Dive | Text + Code |
| Tag 2 | X | Post 3: vs Mem0 Thread | Thread |
| Tag 3 | Instagram + X | Post 4: 3D Viz Video | Video/GIF |
| Tag 4 | X + LinkedIn | Post 5: MCP Server | Text + Config |
| Tag 5 | LinkedIn DE | Post 6: Austria Angle | Deutsch |
| Tag 7 | Dev.to | Full technical blog post | Artikel |

## KEY HASHTAGS
#MurBrain #AI #AIAgents #Memory #OpenSource #Python #Neuroscience #SpreadingActivation #HebbianLearning #MCP #LangChain #Claude #MadeInAustria

## ZIELGRUPPE FÜR STARS
1. AI Agent Developers (LangChain, CrewAI, AutoGen Community)
2. Local LLM Users (r/LocalLLaMA, Ollama Community)
3. Claude Code / Cline / OpenCode Users (MCP angle)
4. Neuroscience + AI Researchers (SYNAPSE paper citation)
5. Austrian Tech Community (Made in Austria angle)

---

## HACKER NEWS "Show HN" POST

**Title:** Show HN: MurBrain – Neuroscience-inspired memory for AI agents (no LLM required)

**Text:**
Hi HN, I built MurBrain because I needed memory for 51 AI agents and vector search wasn't enough.

Most AI memory systems (Mem0, Zep, RAG) store embeddings and do similarity search. That's a filing cabinet, not memory.

MurBrain implements three neuroscience principles:
- Spreading Activation (Collins & Loftus, 1975) — activate a concept and energy spreads to related ones
- Hebbian Learning — connections strengthen with use
- Temporal Decay — unused connections fade

The result: agents that learn patterns from usage, not from LLM calls. Zero external dependencies — pure Python + SQLite. 0.3ms per think() operation.

I'm a solo founder in Austria building an AI operating system for small businesses. MurBrain is the memory layer. MIT licensed.

https://github.com/markuschecker86/murbrain
