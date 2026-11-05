# MurBrain: tatsächlicher Stand der API

Erzeugt am 05.11.2026 19:07 aus echten Läufen gegen Commit `12e01ff`, frisch von GitHub geklont und mit `pip install -e .` installiert.  
Python 3.11.9, Windows 10. Andere Python-Versionen wurden nicht getestet.

Jede Ausgabe stammt aus einem Lauf. Temporäre Pfade sind durch `<tmp>` ersetzt, lange Ausgaben sind als gekürzt markiert.

**Status:** `OK` läuft wie beschrieben · `MANGEL` läuft, aber mit Einschränkung · `DEFEKT` tut nicht, was der Name sagt.

## 1. Installation

Ohne Fremdpakete: `pip list` zeigt nach `pip install -e .` nur `murbrain`, `pip` und `setuptools`.

## 2. Methoden

Alle Beispiele laufen nacheinander auf demselben Brain, daher wachsen die Zahlen. `MurBrain` hat die Eigenschaften `health`, `proactive`, `receipt`, `natural_booking` sowie das Attribut `federation`; diese sind keine Methoden.

### MurBrain(...) · `OK`

Öffnet oder erzeugt die SQLite-Datei; eine neue Datei bekommt automatisch das Core-Pack (14 österreichische Steuer-/Behörden-Begriffe, 18 Synapsen, 19 Fakten).

```python
b2 = MurBrain(os.path.join(d, "neu.db"))
print(b2.stats()); b2.close()
```

Ausgabe:

```text
{'neurons': 14, 'synapses': 18, 'synapses_dormant': 0, 'episodes': 0, 'facts': 19}
```

### observe_sync · `MANGEL`

`observe_sync(self, event: dict) -> Episode`

Speichert ein Ereignis als Episode und legt per Regex erkannte Begriffe als Neuronen an. `ep.processed` im Rückgabeobjekt bleibt `False`, obwohl verarbeitet wurde.

```python
ep = brain.observe_sync({"type": "rechnung", "text": "Rechnung an Herr Maier, wir nutzen Python mit Docker", "amount": "450"})
print(ep.episode_type, ep.processed, ep.content)
print(brain.stats())
```

Ausgabe:

```text
rechnung False Rechnung an Herr Maier, wir nutzen Python mit Docker
{'neurons': 18, 'synapses': 24, 'synapses_dormant': 0, 'episodes': 1, 'facts': 19}
```

### observe_sync mit englischem Text · `MANGEL`

Der Extraktor erkennt nur Technikbegriffe, CamelCase, österreichische Fachbegriffe und deutsche Muster wie „an/bei/mit Name“. „invoice customer payment“ erzeugt eine Episode, aber kein einziges Neuron.

```python
ep = brain.observe_sync({"text": "invoice customer payment"})
print(brain.stats()); print(brain.get_entity("invoice"))
```

Ausgabe:

```text
{'neurons': 18, 'synapses': 24, 'synapses_dormant': 0, 'episodes': 2, 'facts': 19}
None
```

### observe · `MANGEL`

`observe(self, event: dict) -> Episode`

Asynchrone Variante. Nach einem `asyncio.run()` bricht jedes weitere `observe_sync()` ab, siehe unten.

```python
ep = asyncio.run(brain.observe({"text": "Python mit Docker"}))
print(ep.content, brain.stats())
```

Ausgabe:

```text
Python mit Docker {'neurons': 32, 'synapses': 41, 'synapses_dormant': 12, 'episodes': 23, 'facts': 34}
```

### observe_sync nach asyncio.run() · `DEFEKT`

`observe_sync` nutzt `asyncio.get_event_loop()` und schlägt im selben Prozess nach `asyncio.run()` fehl, ebenso in einer laufenden Event-Loop (z. B. Jupyter, FastAPI).

```python
try:
    brain.observe_sync({"text": "Python mit Docker"})
except RuntimeError as e:
    print("RuntimeError:", e)
```

Ausgabe:

```text
RuntimeError: There is no current event loop in thread 'MainThread'.
```

### get_entity · `OK`

`get_entity(self, name: str) -> Neuron | None`

Sucht ein Neuron über den Namen; `None`, wenn es nicht existiert.

```python
n = brain.get_entity("Python"); print(n.name, n.entity_type, n.activation_count)
print(brain.get_entity("gibtesnicht"))
```

Ausgabe:

```text
Python tool 1
None
```

### think · `OK`

`think(self, query: str) -> dict`

Findet Neuronen zur Anfrage und breitet die Aktivierung über Synapsen aus. Schreibt dabei in die Datenbank (Aktivierungen, und zwischen Treffern auch Hebb-Verstärkung).

```python
r = brain.think("Python")
print(sorted(r))
print([(n.name, round(a, 3)) for n, a in r["activated"]])
print(r["insights"], r["verdict"], r["confidence_score"])
print(r["context"])
```

Ausgabe:

```text
['activated', 'confidence_score', 'context', 'hops', 'insights', 'query_neurons', 'verdict']
[('Python', 1.0)]
[] wahrscheinlich 0.609
## Brain-Kontext

**Python** (tool, 1.00)
```

### think über das Core-Pack · `OK`

Über vorgeladene Synapsen (Gewicht 0,5) läuft die Ausbreitung über mehrere Schritte.

```python
r = brain.think("SVS")
print([(n.name, round(a, 3)) for n, a in r["activated"]][:6])
print(r["insights"][:3])
```

Ausgabe:

```text
[('SVS', 1.0), ('SVS-Mindestbeitrag', 1.0), ('SVS-Quartal', 1.0), ('WKO', 0.425), ('DSGVO', 0.181)]
['SVS: pv_satz = 18,50%', 'SVS: kv_satz = 6,80%', 'SVS-Mindestbeitrag: quartal_2026 = 1.847,50 EUR']
```

### think mit Briefing-Wort · `OK`

Fragen wie „Was steht an?“ liefern statt der Aktivierung ein Briefing.

```python
r = brain.think("Was steht an?")
print(r["type"], r["insights"])
```

Ausgabe:

```text
briefing ['Gesundheit: YELLOW — 2 Warnung(en), Rest OK', 'Dringend: Umsatz: €0.00 (Vormonat: €0.00)']
```

### think: Fehlauslösung · `MANGEL`

Das Briefing wird per Teilwort ausgelöst: „Rechnungsstatus Maier“ enthält „status“ und liefert ein Briefing statt einer Suche. Dasselbe gilt für „update“.

```python
r = brain.think("Rechnungsstatus Maier")
print(r.get("type"), r["activated"])
```

Ausgabe:

```text
briefing []
```

### think_now · `DEFEKT`

`think_now(self, query: str, max_hops: int | None = None, group_id: str | None = None) -> dict`

Wie `think`, zusätzlich mit Zeit-Neuronen (Wochentag, Monat, Quartal), die dauerhaft angelegt werden. `verdict` ist immer `low` und `confidence_score` immer `0.0`, weil der Code den nicht existierenden Schlüssel `overall_confidence` liest (vorhanden ist `total_score`).

```python
r = brain.think_now("Python")
print(sorted(r)); print(r["verdict"], r["confidence_score"], r["temporal_context"])
```

Ausgabe:

```text
['activation', 'activations', 'confidence_score', 'neurons', 'query_neuron_ids', 'temporal_context', 'verdict']
low 0.0 {'weekday': 'b584a8c6-b7f0-4d80-afbe-cb0066a8f49e', 'month': 'fe3880aa-bae1-464c-bc5f-41f4b15255d4', 'quarter': 'c5c80c25-a89d-4ca0-8fef-642a2485fd0a'}
```

### recall · `OK`

`recall(self, query: str, max_results: int = 10) -> list[Neuron]`

Volltextsuche (FTS5) nach Neuronen, ganze Wörter; „Dock“ findet „Docker“ nicht.

```python
print([n.name for n in brain.recall("Docker")])
print([n.name for n in brain.recall("Dock")])
```

Ausgabe:

```text
['Docker']
[]
```

### get_associations · `MANGEL`

`get_associations(self, neuron_id: str) -> list[tuple]`

Listet Nachbarn ab Gewicht 0,1. Gelernte Synapsen erreichen das erst nach 14 gemeinsamen Beobachtungen (siehe Abschnitt 4), davor ist die Liste leer.

```python
n = brain.get_entity("Python")
print(brain.get_associations(n.id))
n = brain.get_entity("SVS")
print([(t.name, round(w, 3), rel) for t, w, rel in brain.get_associations(n.id)])
```

Ausgabe:

```text
[]
[('SVS-Mindestbeitrag', 0.515, 'teil_von'), ('SVS-Quartal', 0.515, 'fuehrt_zu'), ('WKO', 0.5, 'associated')]
```

### get_facts · `OK`

`get_facts(self, neuron_id: str, current_only: bool = True) -> list`

Aktuell gültige Fakten eines Neurons.

```python
n = brain.get_entity("SVS")
print([(f.key, f.value) for f in brain.get_facts(n.id)])
```

Ausgabe:

```text
[('pv_satz', '18,50%'), ('kv_satz', '6,80%'), ('uv_satz', '1,20%')]
```

### get_facts(current_only=False) · `DEFEKT`

Liefert immer eine leere Liste, weil intern mit dem leeren Schlüssel `""` gesucht wird.

```python
n = brain.get_entity("SVS")
print([(f.key, f.value) for f in brain.get_facts(n.id, current_only=False)])
```

Ausgabe:

```text
[]
```

### correct · `OK`

`correct(self, neuron_id: str, key: str, new_value: str) -> object`

Setzt einen Fakt neu, mit Quelle `correction`.

```python
n = brain.get_entity("Python")
print(brain.correct(n.id, "version", "3.11").value)
print([(f.key, f.value) for f in brain.get_facts(n.id)])
```

Ausgabe:

```text
3.11
[('version', '3.11')]
```

### feedback · `OK`

`feedback(self, insight_id: str, feedback_type: str, group_id: str | None = None) -> None`

Nimmt `wrong`, `correct` oder `irrelevant` an, andere Werte lösen `ValueError` aus.

```python
n = brain.get_entity("Python")
print(brain.feedback(n.id, "correct"))
try:
    brain.feedback(n.id, "falsch")
except ValueError as e:
    print("ValueError:", e)
```

Ausgabe:

```text
None
ValueError: feedback_type must be 'wrong', 'correct', or 'irrelevant', got 'falsch'
```

### forget · `MANGEL`

`forget(self, neuron_id: str) -> None`

Setzt die Aktivierung auf 0 und die Synapsen auf ruhend. **Löscht nichts:** Neuron, Name und Episodentext bleiben gespeichert und über `recall` auffindbar (Abschnitt 3).

```python
brain.observe_sync({"text": "Redis mit Nginx"})
n = brain.get_entity("Redis"); before = brain.stats()["synapses_dormant"]
print(brain.forget(n.id), before, brain.stats()["synapses_dormant"])
print(brain.get_entity("Redis").name, "(Neuron bleibt erhalten)")
```

Ausgabe:

```text
None 0 1
Redis (Neuron bleibt erhalten)
```

### what_if · `OK`

`what_if(self, scenario: str) -> dict`

Schickt einen Text durchs Netz und meldet betroffene Bereiche. Bewertet nur drei fest eingebaute Fakt-Schlüssel; es ist keine Simulation im engeren Sinn.

```python
r = brain.what_if("SVS")
print(r["type"], r["affected_dimensions"], r["current_health"], r["insights"])
```

Ausgabe:

```text
what_if ['compliance', 'kunden'] yellow ['Keine direkten Auswirkungen erkannt.']
```

### briefing · `OK`

`briefing(self) -> dict`

Fasst Gesundheitsampel, Vorschläge und offene Vorgänge zusammen; ausgelegt auf österreichische Einzelunternehmen.

```python
r = brain.briefing()
print(sorted(r)); print(r["insights"])
```

Ausgabe:

```text
['activated', 'context', 'health', 'hops', 'insights', 'open_loops', 'predictions', 'query_neurons', 'suggestions', 'type']
['Gesundheit: YELLOW — 2 Warnung(en), Rest OK', 'Dringend: Umsatz: €0.00 (Vormonat: €0.00)']
```

### assemble_context · `OK`

`assemble_context(self, query: str, max_tokens: int = 2000) -> str`

Baut aus dem aktivierten Teilgraphen einen Textblock für einen Prompt.

```python
print(brain.assemble_context("Python", max_tokens=200))
```

Ausgabe:

```text
## Brain-Kontext

**Python** (tool, 1.00) [version=3.11]
**Docker** (tool, 0.05)
```

### stats · `OK`

`stats(self) -> dict`

Zählt Neuronen, Synapsen, ruhende Synapsen, Episoden und Fakten.

```python
print(brain.stats())
```

Ausgabe:

```text
{'neurons': 23, 'synapses': 31, 'synapses_dormant': 1, 'episodes': 3, 'facts': 20}
```

### export · `OK`

`export(self, format: str = json) -> str | dict`

Liefert das Brain als dict oder Markdown; Synapsen sind nicht enthalten.

```python
print(list(brain.export())); print(brain.export()["stats"])
print(brain.export("md")[:150])
```

Ausgabe:

```text
['stats', 'neurons']
{'neurons': 23, 'synapses': 31, 'synapses_dormant': 1, 'episodes': 3, 'facts': 20}
# MurBrain Export

Neuronen: 23 | Synapsen: 31 | Episoden: 3


## Einkommensteuer (regulatory)
Activation: 1.00
Einkommensteuer für Einzelunternehmer
```

### export_diff / import_diff · `MANGEL`

`export_diff(self, since_timestamp: str | None = None, group_id: str | None = None) -> str`

Überträgt Daten als JSON. Beim Import in ein neues Brain entstehen Duplikate, weil beide Seiten das Core-Pack mit eigenen IDs haben (14 Neuronen doppelt, Ergebnis unten: 35 statt 21).

```python
bundle = brain.export_diff()
other = MurBrain(os.path.join(d, "other.db"))
r = other.import_diff(bundle); print({k: v for k, v in r.items() if k != "conflicts"})
print(other.stats(), other.get_entity("Docker") is not None); other.close()
```

Ausgabe:

```text
{'neurons_imported': 23, 'neurons_skipped_conflict': 0, 'synapses_imported': 31, 'synapses_skipped_conflict': 0, 'episodes_imported': 3, 'facts_imported': 20}
{'neurons': 37, 'synapses': 49, 'synapses_dormant': 1, 'episodes': 3, 'facts': 39} True
```

### load_dna · `OK`

`load_dna(self, pack_name: str) -> int`

Lädt `core` oder `tool_finance`, mehr Packs gibt es nicht. Liefert die Zahl neuer Elemente, beim zweiten Mal 0.

```python
print(brain.load_dna("tool_finance")); print(brain.load_dna("tool_finance"))
try:
    brain.load_dna("finance-basics")
except ValueError as e:
    print("ValueError:", e)
```

Ausgabe:

```text
13
0
ValueError: Unknown DNA pack: finance-basics. Available: ['core', 'tool_finance']
```

### update_dna · `OK`

`update_dna(self, pack_name: str) -> int`

Lädt ein Pack erneut, ohne Vorhandenes zu überschreiben.

```python
print(brain.update_dna("tool_finance")); print(brain.stats())
```

Ausgabe:

```text
0
{'neurons': 28, 'synapses': 39, 'synapses_dormant': 1, 'episodes': 3, 'facts': 34}
```

### compress · `MANGEL`

`compress(self, group_id: str | None = None) -> dict`

Läuft fehlerfrei, hat in meinen Läufen aber nichts verkleinert (0 %). Die Docstring-Aussage „30–50 %“ ist nicht belegt. In einem Lauf mit nicht zusammengeführter WAL-Datei meldete es −6400 %, weil die Größe davor falsch erfasst wird.

```python
s0 = brain.stats(); print(s0); print(brain.compress()); print(brain.stats())
```

Ausgabe:

```text
{'neurons': 28, 'synapses': 39, 'synapses_dormant': 1, 'episodes': 3, 'facts': 34}
{'neurons_merged': 0, 'neurons_archived': 0, 'synapses_thinned': 0, 'size_before': 274432, 'size_after': 274432, 'size_reduction_pct': 0.0}
{'neurons': 28, 'synapses': 39, 'synapses_dormant': 1, 'episodes': 3, 'facts': 34}
```

### detect_sequences · `DEFEKT`

`detect_sequences(self, group_id: str | None = None) -> list[SequencePattern]`

Liefert immer `[]`: `pattern.py` greift auf `graph.db` zu, das Attribut heißt `graph.conn`; der `AttributeError` wird von `except Exception` verschluckt.

```python
for i in range(6):
    for t in ("Python", "Docker", "Redis"):
        brain.observe_sync({"text": f"{t} wurde verwendet", "description": "projektX", "type": "schritt"})
print(brain.detect_sequences())
```

Ausgabe:

```text
[]
```

### run_benchmarks · `DEFEKT`

`run_benchmarks(self, num_neurons: int = 10000) -> dict`

Misst nur eine Anfrage ohne Treffer, meldet wegen desselben `graph.db`-Fehlers immer 0 Neuronen und **schreibt ein Test-Neuron dauerhaft in das gemessene Brain** (Neuronenzahl daneben).

```python
r = brain.run_benchmarks(); print(r["summary"])
print(brain.get_entity("benchmark_accuracy_probe") is not None, r["neuron_count"], brain.stats()["neurons"])
```

Ausgabe:

```text
MurBrain Benchmark Report — 2026-11-05T18:07:04.627125+00:00
Neurons: 0, DB: 0.26 MB

Performance Targets:
  Activation latency: 8.067ms (target <1ms) — FAILED
  Cold-start: 3.253ms (target <12ms) — OK
  Accuracy: 100.0% (target >=90%) — OK
  Throughput: 101 activations/sec

Overall: FAILED
True 0 29
```

### brain.network.decay · `OK`

Der Verfall läuft nicht automatisch und ist keine Methode von `MurBrain`, sondern muss hier oder über `pulse.py` aufgerufen werden.

```python
print(brain.network.decay(hours_elapsed=24*30)); print(brain.stats())
```

Ausgabe:

```text
11
{'neurons': 29, 'synapses': 39, 'synapses_dormant': 12, 'episodes': 22, 'facts': 34}
```

### brain.graph / brain.network direkt · `OK`

Der einzige Weg zu einer Assoziation mit frei gewähltem Gewicht. Hier läuft die Ausbreitung nachweislich über zwei Schritte.

```python
g = brain.graph
a = g.get_or_create_neuron("Rechnungslauf"); b_ = g.get_or_create_neuron("Mahnung"); c = g.get_or_create_neuron("Inkasso")
brain.network.hebbian_strengthen(a, b_, amount=0.8); brain.network.hebbian_strengthen(b_, c, amount=0.7)
print([(n.name, round(x, 3)) for n, x in brain.think("Rechnungslauf")["activated"]])
print([(t.name, round(w, 3)) for t, w, _ in brain.get_associations(a)])
```

Ausgabe:

```text
[('Rechnungslauf', 1.0), ('Mahnung', 0.921), ('Inkasso', 0.405)]
[('Mahnung', 0.8)]
```

### Eigenschaft health · `OK`

Betriebsampel aus Finanz-Episoden.

```python
print(brain.health.get_health_score("default")["overall"]); print(brain.health.get_widget_state("default"))
```

Ausgabe:

```text
yellow
{'color': 'yellow', 'pulse_speed': 'medium', 'badge_count': 2, 'one_liner': '2 Warnung(en), Rest OK'}
```

### Eigenschaft proactive · `OK`

Regelbasierte Vorschläge; hier ohne passende Daten leer.

```python
print(brain.proactive.generate_action_suggestions("default"))
```

Ausgabe:

```text
[]
```

### Eigenschaft natural_booking · `OK`

Erkennt deutsche Buchungssätze per Regex; rechnet standardmäßig 20 % USt.

```python
b = brain.natural_booking
p = b.parse_natural_input("Rechnung an Müller 340€"); print(p)
print(b.interactive_booking("Rechnung an Müller 340€"))
print(b.book(p).content if p else None)
```

Ausgabe:

```text
{'type': 'einnahme', 'raw_input': 'Rechnung an Müller 340€', 'matched_pattern': 'rechnung\\s+(?:an|für)\\s+(\\S+(?:\\s+\\S+)?)\\s+.*?(\\d+[\\.,]?\\d*)\\s*(?:€|euro)', 'customer': 'Müller', 'amount': Decimal('340'), 'category': 'Erlöse', 'tax_mode': 'brutto', 'booking': {'type': 'einnahme', 'entity': 'Müller', 'amount': '340', 'category': 'Erlöse', 'tax_mode': 'brutto', 'timestamp': '2026-11-05T18:07:05.825417+00:00', 'netto': '283.33', 'ust': '56.67', 'ust_rate': '20'}}
['Buchung: einnahme — Müller — 340€ — Erlöse', 'Soll ich buchen? (ja/nein)']
Einnahme: Müller — 340€ (Erlöse)
```

### Eigenschaft receipt · `NICHT GETESTET`

`suggest_missing_receipts` lief. Die Belegerkennung braucht das Programm Tesseract, das hier nicht installiert ist; sie wurde daher nicht ausgeführt und darf nicht beworben werden.

```python
print(brain.receipt.suggest_missing_receipts())
try:
    brain.receipt.process_receipt(os.path.join(d, "fehlt.png"))
except FileNotFoundError:
    print("FileNotFoundError (Datei fehlt, erwartetes Verhalten)")
```

Ausgabe:

```text
[]
FileNotFoundError (Datei fehlt, erwartetes Verhalten)
```

### brain.federation · `OK, ABER KEIN SERVER`

`opt_in/opt_out/is_opted_in/get_benchmark/submit` gehören zu `brain.federation`, nicht zu `MurBrain`. Ohne Opt-in geht nichts raus. Die Abfragen gehen an `updates.mursolutions.at`, das keinen DNS-Eintrag hat. Für diesen Lauf war `urlopen` abgefangen, es wurde also nichts gesendet; unten steht, was gesendet worden wäre.

```python
cfg = os.path.expanduser("~/.mursolutions/swarm_config.json")
print(brain.federation.is_opted_in, brain.federation.get_benchmark("handwerk"), os.path.exists(cfg))
brain.federation.opt_in(); print(brain.federation.is_opted_in, os.path.exists(cfg))
print(brain.federation.get_benchmark("handwerk", "AT"))
print(brain._swarm.submit_pattern({"probe": 1}))
print(brain._swarm.generate_anonymous_pattern())
brain.federation.opt_out(); print(brain.federation.is_opted_in); print("abgefangen:", sent)
```

Ausgabe:

```text
False None False
True True
{'error': 'Zu wenige Teilnehmer (0/20)', 'available': False}
True
None
False
abgefangen: [{'url': 'https://updates.mursolutions.at/swarm/benchmark?branche=handwerk&region=AT', 'method': 'GET', 'body': ''}, {'url': 'https://updates.mursolutions.at/swarm/submit', 'method': 'POST', 'body': '{"probe": 1}'}]
```

### close · `OK`

`close(self) -> None`

Schließt die Verbindung.

```python
b3 = MurBrain(os.path.join(d, "c.db")); print(b3.close())
try:
    b3.stats()
except Exception as e:
    print(type(e).__name__, e)
```

Ausgabe:

```text
None
ProgrammingError Cannot operate on a closed database.
```

## 3. Kernfrage: Braucht der Kernpfad ein Sprachmodell? Bleiben die Daten lokal?

**Sprachmodell: Nein.** `EntityExtractor.__init__` speichert `groq_api_key` nur, `extract` verwendet ihn nie, und es gibt im Paket keinen Groq-Aufruf. Mit und ohne Schlüssel läuft derselbe Regex-Code; der Parameter ist ein toter Rest.

**Netzwerk im Kernpfad: Keins nach außen.** Gemessen mit einem Python-Audit-Hook, der jedes Socket-, Subprozess- und Datei-Schreibereignis protokolliert. Die vier Socket-Ereignisse sind das interne `127.0.0.1`-Socket-Paar der asyncio-Event-Loop unter Windows; dieselben Ereignisse entstehen auch durch eine leere Event-Loop ohne MurBrain (geprüft). Es gab keine Namensauflösung und keine Verbindung nach außen. Der Hook sieht nur, was über Python läuft.

```text
init: net/proc/write-events so far = 0
observe: net/proc/write-events so far = 4
think: net/proc/write-events so far = 4
recall: net/proc/write-events so far = 4
rest: net/proc/write-events so far = 4
NON-FILE EVENTS: [('socket.__new__', '(<socket.socket fd=-1, family=0, type=0, proto=0>, 2, 1, 0)'), ('socket.bind', "(<socket.socket fd=592, family=2, type=1, proto=0>, ('127.0.0.1', 0))"), ('socket.__new__', '(<socket.socket fd=-1, family=0, type=0, proto=0>, 2, 1, 0)'), ('socket.connect', "(<socket.socket fd=600, family=2, type=1, proto=0>, ('127.0.0.1', 65474))")]
WRITES OUTSIDE DB DIR: []
groq arg stored only:
 events with key set: []
 extractor source uses key: False
```

**Was der Satz „No data leaves your machine“ trotzdem nicht decken würde:**

- `brain.federation` kann nach Opt-in Daten an `updates.mursolutions.at` senden (`submit` per POST, `get_benchmark` übergibt Branche und Region). Der Opt-in gilt pro Benutzer für alle Brains (`~/.mursolutions/swarm_config.json`), nicht pro Brain. Der Host hat derzeit keinen DNS-Eintrag.
- `murbrain/sync.py` (`OfflineFirstSync.sync_if_online`) baut Verbindungen zu `updates.mursolutions.at` und ersatzweise zu `8.8.8.8:53` auf und lädt Updates. Aus `MurBrain` und der CLI wird das nicht aufgerufen.
- `murbrain/update.py`: Die im Docstring genannte Ed25519-Prüfung gibt es nicht. `verify_update` vergleicht nur einen SHA-256-Wert aus derselben heruntergeladenen Datei, das schützt nicht gegen Manipulation.
- `viz/brain_viz.html` lädt three.js und Schriften von fremden Servern (cdnjs, Google Fonts). Die Datei liegt außerhalb des Pakets.
- `murbrain.mcp_server --mode http` bindet standardmäßig an `0.0.0.0`. Der Server selbst prüft keinen Zugang, das Gedächtnis wäre damit im Netzwerk erreichbar.

**Was „GDPR-compliant“ nicht trägt:**

- `forget()` löscht nichts (Lauf unten).
- Personenbezogene Daten liegen im Klartext in der Datei; im Code gibt es keine Verschlüsselung, obwohl `security.py` sie im Titel nennt.
- `BrainSecurity.delete_gdpr(group_id)` löscht eine ganze Gruppe, nicht eine einzelne Person, und ist nicht über `MurBrain` erreichbar. Der Text bleibt danach in der Datei lesbar, bis zusätzlich `VACUUM` läuft (Lauf unten).
- „Never infers personal data“ stimmt nicht: Der Extraktor legt aus „Herr Maier“ selbsttätig ein Neuron vom Typ `person` an. `relationships.py` enthält Kundenwert-Ranking und Abwanderungsrisiko, also Profilbildung, falls man es aufruft.

```text
--- forget(): was bleibt?
Neuron noch da: True
Episodentext noch da: Rechnung an Herr Maier, Telefon 0664 1234567
recall findet noch: ['Herr Maier', 'Maier']
Klartext in DB-Datei: True
--- BrainSecurity API
['SENSITIVE_TYPES', 'audit_data_access', 'auto_detect_sensitive', 'delete_gdpr', 'export_gdpr', 'get_safe_context', 'get_sensitive_neurons', 'graph', 'mark_sensitive', 'unmark_sensitive']
(self, group_id: 'str') -> 'None'
 löschen
        conn.execute("DELETE FROM episodes WHERE group_id=?", (group_id,))

        # Synapsen löschen
        conn.execute("DELETE FROM synapses WHERE group_id=?", (group_id,))

        # Neuronen löschen
        conn.execute("DELETE FROM neurons WHERE group_id=?", (group_id,))

        # Erlebnisse löschen
        conn.execute("DELETE FROM experiences WHERE group_id=?", (group_id,))

        conn.commit()

--- delete_gdpr
None
{'neurons': 0, 'synapses': 0, 'synapses_dormant': 0, 'episodes': 0, 'facts': 0}
Klartext in DB-Datei nach delete_gdpr: True
Klartext nach zusaetzlichem VACUUM: False
--- Merge: woher kommen die Synapsen?
{'neurons': 14, 'synapses': 18, 'synapses_dormant': 0, 'episodes': 0, 'facts': 19} -> {'neurons': 16, 'synapses': 92, 'synapses_dormant': 0, 'episodes': 1, 'facts': 19}
{'neurons_added': 2, 'neurons_merged': 14, 'synapses_added': 1, 'cross_tool_synapses': 19}
[('associated', 78), ('fuehrt_zu', 6), ('nutzt', 7), ('teil_von', 1)]
Redis/Nginx: ['Redis', 'Nginx']
Episode: 1
```

**Vorschlag für eine belastbare Formulierung:** „`observe`, `think` und `recall` kommen ohne Sprachmodell, API-Schlüssel und Netzwerkzugriff aus; die Daten liegen in einer lokalen, unverschlüsselten SQLite-Datei. Optionale Funktionen können Daten senden und sind standardmäßig aus: die Föderation (Opt-in) und der Update-Abgleich.“

## 4. Wie die Assoziation wirklich lernt

Gelernt wird nur aus Begriffen, die der Extraktor erkennt und die in derselben Beobachtung vorkommen. Ein Schritt erhöht das Gewicht in einem jungen Brain um 0,05 × 0,15 = 0,0075; die README behauptet 0,3 → 0,51 → 0,66. Damit bleibt eine gelernte Verbindung lange schwach: Für `get_associations` braucht sie 14 Beobachtungen, damit sie die Aktivierung weitergibt 48. Danach sinkt die Lernrate mit dem Alter des Brains weiter. Die Zwei-Schritt-Ausbreitung aus der README funktioniert also über vorgeladene oder direkt gesetzte Synapsen, kaum über gelernte.

```text
--- detect_sequences (6x gleiche Abfolge, gleicher Kontext)
result: []
graph hat .db: False
AttributeError: 'BrainGraph' object has no attribute 'db' (von pattern.py per except Exception verschluckt)
--- think_now Confidence-Schluessel
['corrections', 'frequency', 'recency', 'total_score', 'verdict', 'weight'] False
think  : wahrscheinlich 0.63
think_now: low 0.0
--- Zwei-Hop-Ausbreitung ueber explizite Synapsen
[('Rechnungslauf', 1.0), ('Mahnung', 0.921), ('Inkasso', 0.405)]
[('Mahnung', 0.8)]
--- Wie viele Ko-Vorkommen, bis eine GELERNTE Synapse weiterleitet? (junges Brain)
n=  1 Nginx-Aktivierung=0.000 get_associations=[]
n=  2 Nginx-Aktivierung=0.013 get_associations=[]
n=  3 Nginx-Aktivierung=0.019 get_associations=[]
n=  5 Nginx-Aktivierung=0.032 get_associations=[]
n= 10 Nginx-Aktivierung=0.064 get_associations=[]
n= 14 Nginx-Aktivierung=0.089 get_associations=[('Nginx', 0.105)]
n= 20 Nginx-Aktivierung=0.128 get_associations=[('Nginx', 0.15)]
n= 47 Nginx-Aktivierung=0.300 get_associations=[('Nginx', 0.3525)]
n= 48 Nginx-Aktivierung=0.306 get_associations=[('Nginx', 0.36)]
schwelle (Aktivierung >= 0.3) bei n = 48
--- Merge
source: {'neurons': 15, 'synapses': 18, 'synapses_dormant': 0, 'episodes': 1, 'facts': 19}
target vorher: {'neurons': 14, 'synapses': 18, 'synapses_dormant': 0, 'episodes': 0, 'facts': 19}
{'neurons_added': 1, 'neurons_merged': 14, 'synapses_added': 0, 'episodes_imported': 1, 'facts_imported': 0, 'cross_tool_synapses': 18}
target nachher: {'neurons': 15, 'synapses': 91, 'synapses_dormant': 0, 'episodes': 1, 'facts': 19} Kafka da: False Backup: True
Duplikate: []
--- import_diff Duplikate
[('DSGVO', 2), ('E1-Frist', 2), ('EAR', 2), ('Einkommensteuer', 2)] {'neurons': 28, 'synapses': 36, 'synapses_dormant': 0, 'episodes': 0, 'facts': 38}
--- Viz-State
['clusters', 'colors', 'edges', 'nodes', 'stats', 'timestamp'] {'nodes': 23, 'edges': 26, 'clusters': 5, 'stats': 5, 'colors': 11, 'timestamp': 32}
--- compress auf gefuelltem Brain
{'neurons_merged': 0, 'neurons_archived': 0, 'synapses_thinned': 0, 'size_before': 262144, 'size_after': 262144, 'size_reduction_pct': 0.0} {'neurons': 23, 'synapses': 26, 'synapses_dormant': 0, 'episodes': 18, 'facts': 19}
--- observe_sync nach asyncio.run()
RuntimeError: There is no current event loop in thread 'MainThread'.
in laufender Loop: RuntimeError: This event loop is already running
--- :memory:
{'neurons': 14, 'synapses': 18, 'synapses_dormant': 0, 'episodes': 0, 'facts': 19}
```

## 5. CLI

Die obersten Unterbefehle sind: `init load-dna observe think recall entity associations stats briefing health what-if receipt natural-book export migrate swarm agent`. `init/learn/context/profile` gehören zu `swarm`, `think/confidence` zu `agent`. Es gibt also kein `murbrain learn`.

`--db` funktioniert vor und nach dem Unterbefehl, auch mit reinem Dateinamen (repariert, Commit `b82a200`). Vor der Reparatur wurde es vor dem Unterbefehl ignoriert und stürzte dahinter bei einem reinen Dateinamen ab.

`murbrain init --db ./cli.db ` (Exit 0)

```text
Brain initialisiert: ./cli.db
  Neuronen: 14, Synapsen: 18, Fakten: 19
```

`murbrain stats --db ./cli.db ` (Exit 0)

```text
MurBrain Statistiken:
  Neuronen:         14
  Synapsen:         18 (dormant: 0)
  Episoden:         0
  Fakten:           19
  DB: ./cli.db
```

`murbrain observe --db ./cli.db Rechnung an Herr Maier, Python mit Docker` (Exit 0)

```text
Episode gespeichert: 5bdc2975...
  Typ: message, Intensität: 0.5
```

`murbrain think --db ./cli.db Python` (Exit 0)

```text
Aktivierte Neuronen (1):

  1.00  Python (tool)
```

`murbrain recall --db ./cli.db Docker` (Exit 0)

```text
Docker (tool) —
```

`murbrain entity --db ./cli.db Python` (Exit 0)

```text
Python
  Typ: tool | Neuron-Typ: entity
  Aktivierung: 1.00 | Zähler: 2
```

`murbrain associations --db ./cli.db SVS` (Exit 0)

```text
Assoziationen von SVS:

  0.50  —[teil_von]→  SVS-Mindestbeitrag (regulatory)
  0.50  —[fuehrt_zu]→  SVS-Quartal (regulatory)
  0.50  —[associated]→  WKO (organization)
```

`murbrain load-dna --db ./cli.db tool_finance` (Exit 0)

```text
DNA-Pack 'tool_finance' geladen: 13 Elemente
  Neuronen: 23, Synapsen: 32, Fakten: 33
```

`murbrain briefing --db ./cli.db ` (Exit 0)

```text
=== MurBrain Briefing ===

  Gesundheit: GELB — 3 Warnung(en), Rest OK
    [~] umsatz: Umsatz: €0.00 (Vormonat: €0.00)
    [~] liquiditaet: Keine Finanzdaten vorhanden
    [+] forderungen: Keine überfälligen Forderungen
    [+] compliance: Alle Fristen eingehalten
    [+] kunden: Kunden (90 Tage): +0 neu, -0 verloren (netto: +0)
    [~] arbeitsbelastung: Diese Woche: 1 Events (Schnitt: 0/Woche)
```

`murbrain health --db ./cli.db ` (Exit 0)

```text
Betriebsgesundheit: GELB
  3 Warnung(en), Rest OK

  [~] umsatz               Umsatz: €0.00 (Vormonat: €0.00)
                         Trend: stabil
  [~] liquiditaet          Keine Finanzdaten vorhanden
                         Trend: unbekannt
  [+] forderungen          Keine überfälligen Forderungen
                         Trend: stabil
  [+] compliance           Alle Fristen eingehalten
                         Trend: stabil
  [+] kunden               Kunden (90 Tage): +0 neu, -0 verloren (
… (gekürzt, insgesamt 701 Zeichen)
```

`murbrain what-if --db ./cli.db SVS` (Exit 0)

```text
=== Was-wäre-wenn: SVS ===

  Aktueller Health-Status: YELLOW
  Betroffene Dimensionen: compliance, kunden

  Aktivierte Neuronen (5):
    1.00  SVS (regulatory)
    1.00  SVS-Mindestbeitrag (regulatory)
    1.00  SVS-Quartal (regulatory)
    1.00  WKO (organization)
    0.79  DSGVO (regulatory)

  Keine direkten Auswirkungen erkannt.
```

`murbrain receipt --db ./cli.db --missing` (Exit 0)

```text
Keine fehlenden Belege gefunden.
```

`murbrain natural-book --db ./cli.db Rechnung an Müller 340€` (Exit 0)

```text
Buchung erkannt:
    Typ:        einnahme
    Entity:     Müller
    Betrag:     340€
    Kategorie:  Erlöse
    Steuer:     brutto
    Netto:      283.33€ + 56.67€ USt

  (Nutze --confirm um zu buchen)
```

`murbrain export --db ./cli.db --format md` (Exit 0)

```text
# MurBrain Export

Neuronen: 23 | Synapsen: 32 | Episoden: 1


## Einkommensteuer (regulatory)
Activation: 0.00
Einkommensteuer für Einzelunternehmer in Österreich (ESt). Progressive Steuersätze.

## Umsatzsteuer (regulatory)
Activation: 0.00
Umsatzsteuer (USt) in Österreich. Normalsteuersatz 20%, ermäßigt 10%/13%.
- normalsatz: 20%
- ermaessigt_10: 10%
- ermaessigt_13: 13%

## Kleinunternehmerregelung (regulatory)
Activation: 0.00
Umsatzsteuerbefreiung bis zur Kleinunternehmergrenze. Keine USt 
… (gekürzt, insgesamt 3735 Zeichen)
```

`murbrain swarm init --db ./cli.db --role coder` (Exit 0)

```text
SwarmBrain initialisiert: Rolle=coder, DB=./cli.db
  DNA geladen: 8 Neuronen, 10 Synapsen
```

`murbrain swarm profile --db ./cli.db --role coder` (Exit 0)

```text
Worker-Profil: coder
  Level: junior
  Patterns: 8, Anti-Patterns: 0

  Top-Skills:
    1.00  type_hints
    1.00  decimal_for_money
    1.00  rounding
    1.00  async_await
    1.00  sqlite_wal
```

`murbrain agent confidence --db ./cli.db finance_agent SVS` (Exit 0)

```text
Agent: finance_agent
  Thema: SVS
  Confidence: 0.00
  → Unsicher — bitte prüfen
```

`murbrain migrate` wurde nur mit `--help` ausgeführt, nicht mit echten Daten, und steht deshalb nicht in der README.

## 6. Unterbefehle aus der alten README

| Befehl | Ergebnis | Begründung |
|---|---|---|
| `mcp-serve` | gebaut | Alle 6 Werkzeuge über stdio mit einem MCP-Client aufgerufen, der HTTP-Modus startete auf `127.0.0.1`. Das Extra `mcp` installiert jetzt `fastmcp`, weil `mcp_server.py` das importiert. |
| `merge` | gestrichen | `BrainMerger.merge()` läuft, aber aus 18 Synapsen wurden beim Zusammenführen zweier fast leerer Brains 92, gemeldet waren davon nur 20. |
| `viz` | gestrichen | `viz/brain_viz.html` enthält fest eingebaute Demodaten und liest kein Brain. `viz.py` liefert nur JSON. |

## 7. Tests und CI

`pytest` läuft durch. Die CI führt Tests und alle Dateien in `examples/` auf Python 3.10 bis 3.13 aus. `ruff check murbrain/` meldet weiterhin Altlasten (244 beim Stand `bf87a14`); der Job läuft mit, blockiert aber nicht.

## 8. Messwerte

Gemessen mit `tools/measure_timings.py` auf Intel Core i5-7200U, 16 GB RAM, Windows 11, ohne parallele Last. Künstliche Graphen.

2026-11-05, Python 3.11.9, Windows-10-10.0.26200-SP0

| Neurons | Synapses | Activated by think() | File | Operation | Runs | Median | p95 | Worst |
|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 1016 | 1019 | 6 | 1.2 MB | open existing brain | 10 | 5.2 ms | 7.3 ms | 7.3 ms |
| 1016 | 1019 | 6 | 1.2 MB | think(), concept exists | 100 | 48.7 ms | 89.0 ms | 99.2 ms |
| 1016 | 1019 | 6 | 1.2 MB | think(), no match | 100 | 152.6 ms | 252.3 ms | 701.6 ms |
| 1016 | 1019 | 6 | 1.2 MB | recall(), concept exists | 100 | 21.5 ms | 30.4 ms | 40.6 ms |
| 1016 | 1019 | 6 | 1.2 MB | observe_sync(), two concepts | 100 | 11.8 ms | 20.7 ms | 87.4 ms |
| 1016 | 5013 | 546 | 3.4 MB | open existing brain | 10 | 12.8 ms | 14.5 ms | 14.5 ms |
| 1016 | 5013 | 546 | 3.4 MB | think(), concept exists | 100 | 215.1 ms | 354.0 ms | 402.9 ms |
| 1016 | 5013 | 546 | 3.4 MB | think(), no match | 100 | 162.2 ms | 281.2 ms | 551.0 ms |
| 1016 | 5013 | 546 | 3.4 MB | recall(), concept exists | 100 | 25.1 ms | 46.9 ms | 216.7 ms |
| 1016 | 5013 | 546 | 3.4 MB | observe_sync(), two concepts | 100 | 15.1 ms | 29.6 ms | 76.1 ms |
| 10016 | 10019 | 4 | 8.7 MB | open existing brain | 10 | 12.8 ms | 17.9 ms | 17.9 ms |
| 10016 | 10019 | 4 | 8.7 MB | think(), concept exists | 30 | 632.2 ms | 939.6 ms | 964.3 ms |
| 10016 | 10019 | 4 | 8.7 MB | think(), no match | 30 | 1714.0 ms | 2818.0 ms | 3172.2 ms |
| 10016 | 10019 | 4 | 8.7 MB | recall(), concept exists | 30 | 337.3 ms | 488.9 ms | 572.9 ms |
| 10016 | 10019 | 4 | 8.7 MB | observe_sync(), two concepts | 30 | 137.0 ms | 245.8 ms | 735.5 ms |
| 10016 | 50014 | 375 | 31.4 MB | open existing brain | 10 | 40.0 ms | 48.8 ms | 48.8 ms |
| 10016 | 50014 | 375 | 31.4 MB | think(), concept exists | 30 | 1432.9 ms | 2159.3 ms | 2468.7 ms |
| 10016 | 50014 | 375 | 31.4 MB | think(), no match | 30 | 1639.9 ms | 1956.1 ms | 2084.1 ms |
| 10016 | 50014 | 375 | 31.4 MB | recall(), concept exists | 30 | 218.6 ms | 264.9 ms | 299.6 ms |
| 10016 | 50014 | 375 | 31.4 MB | observe_sync(), two concepts | 30 | 176.6 ms | 235.3 ms | 790.5 ms |

