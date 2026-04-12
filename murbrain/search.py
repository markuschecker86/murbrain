"""BrainSearch — FTS5 Hybrid-Suche."""

from __future__ import annotations

from .graph import BrainGraph
from .models import Episode, Fact, Neuron


class BrainSearch:
    def __init__(self, graph: BrainGraph):
        self.graph = graph

    def search_neurons(self, query: str, group_id: str, max_results: int = 10) -> list[tuple[Neuron, float]]:
        """FTS + Activation-Score Hybrid."""
        neurons = self.graph.search_neurons(query, group_id, limit=max_results)
        # Score = FTS-Relevanz (Position) + Activation
        scored = []
        for i, n in enumerate(neurons):
            fts_score = 1.0 / (i + 1)
            total = fts_score + n.activation
            scored.append((n, total))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:max_results]

    def search_episodes(
        self,
        query: str,
        group_id: str,
        max_results: int = 10,
        time_range: tuple[str, str] | None = None,
    ) -> list[tuple[Episode, float]]:
        """Episode-Suche mit optionalem Zeitfilter."""
        if time_range:
            rows = self.graph.conn.execute(
                """SELECT e.* FROM episodes e
                   JOIN episodes_fts f ON e.rowid=f.rowid
                   WHERE episodes_fts MATCH ? AND e.group_id=?
                   AND e.reference_time >= ? AND e.reference_time <= ?
                   ORDER BY e.reference_time DESC LIMIT ?""",
                (query, group_id, time_range[0], time_range[1], max_results),
            ).fetchall()
            episodes = [self.graph._row_to_episode(r) for r in rows]
        else:
            episodes = self.graph.search_episodes(query, group_id, limit=max_results)

        scored = []
        for i, ep in enumerate(episodes):
            fts_score = 1.0 / (i + 1)
            total = fts_score + ep.intensity
            scored.append((ep, total))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:max_results]

    def search_facts(
        self,
        key: str | None = None,
        value: str | None = None,
        entity_type: str | None = None,
        group_id: str | None = None,
    ) -> list[Fact]:
        """Fakten-Suche nach Key/Value/Entity-Type."""
        conditions = ["valid_until IS NULL"]
        params: list[str] = []
        if key:
            conditions.append("f.key=?")
            params.append(key)
        if value:
            conditions.append("f.value LIKE ?")
            params.append(f"%{value}%")
        if entity_type:
            conditions.append("n.entity_type=?")
            params.append(entity_type)
        if group_id:
            conditions.append("f.group_id=?")
            params.append(group_id)

        where = " AND ".join(conditions)
        rows = self.graph.conn.execute(
            f"""SELECT f.* FROM facts f
                JOIN neurons n ON f.neuron_id=n.id
                WHERE {where}
                ORDER BY f.valid_from DESC""",
            params,
        ).fetchall()
        return [self.graph._row_to_fact(r) for r in rows]

    def search_decisions(self, topic: str | None = None, group_id: str | None = None) -> list[Fact]:
        """Entscheidungen suchen."""
        conditions = ["f.fact_type='decision'", "f.valid_until IS NULL"]
        params: list[str] = []
        if topic:
            conditions.append("(f.key LIKE ? OR f.value LIKE ?)")
            params.extend([f"%{topic}%", f"%{topic}%"])
        if group_id:
            conditions.append("f.group_id=?")
            params.append(group_id)

        where = " AND ".join(conditions)
        rows = self.graph.conn.execute(
            f"SELECT f.* FROM facts f WHERE {where} ORDER BY f.valid_from DESC",
            params,
        ).fetchall()
        return [self.graph._row_to_fact(r) for r in rows]
