"""SwarmIntelligence — Anonymisierte Schwarm-Intelligenz (opt-in).

DSGVO: NUR anonymisierte Pattern-Hashes. Opt-in. Mindest-Sample 20. Jederzeit widerrufbar.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
import urllib.error
from decimal import Decimal
from pathlib import Path

from .graph import BrainGraph, _now

_CONFIG_FILE = "~/.mursolutions/swarm_config.json"


class SwarmIntelligence:
    """Anonymisierte Branchen-Benchmarks via Opt-In."""

    UPDATE_SERVER = "https://updates.mursolutions.at/swarm/"
    MIN_SAMPLE_SIZE = 20  # Anonymitäts-Schwelle

    def __init__(self, brain, opted_in: bool = False):
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self.group_id: str = brain.group_id
        self._opted_in = opted_in
        self._config_path = str(Path(_CONFIG_FILE).expanduser())

        # Gespeicherten Opt-In-Status laden
        self._load_config()

    def generate_anonymous_pattern(self) -> dict | None:
        """Lokal berechnet. Nur Brackets, keine exakten Werte. Kein PII."""
        if not self._opted_in:
            return None

        episodes = self.graph.get_recent_episodes(self.group_id, limit=1000)

        # Nur aggregierte, anonyme Brackets
        total_einnahmen = Decimal("0")
        total_ausgaben = Decimal("0")
        einnahmen_count = 0
        ausgaben_count = 0

        for ep in episodes:
            meta = json.loads(ep.metadata_json)
            amount_str = meta.get("amount", "0")
            try:
                amount = abs(Decimal(amount_str))
            except Exception:
                continue

            if ep.episode_type in ("einnahme", "zahlungseingang"):
                total_einnahmen += amount
                einnahmen_count += 1
            elif ep.episode_type == "ausgabe":
                total_ausgaben += amount
                ausgaben_count += 1

        if einnahmen_count < 5:
            return None  # Zu wenig Daten

        # Brackets statt exakte Werte
        pattern = {
            "revenue_bracket": self._to_bracket(total_einnahmen),
            "expense_bracket": self._to_bracket(total_ausgaben),
            "transaction_count_bracket": self._count_bracket(einnahmen_count + ausgaben_count),
            "margin_bracket": self._margin_bracket(total_einnahmen, total_ausgaben),
            # Hash statt ID — nicht rückverfolgbar
            "pattern_hash": hashlib.sha256(
                f"{self.group_id}:{_now()[:7]}".encode()
            ).hexdigest()[:16],
        }

        return pattern

    def submit_pattern(self, pattern: dict) -> bool:
        """HTTPS, keine IP-Speicherung."""
        if not self._opted_in:
            return False
        if not pattern:
            return False

        try:
            data = json.dumps(pattern).encode("utf-8")
            req = urllib.request.Request(
                self.UPDATE_SERVER + "submit",
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except (urllib.error.URLError, OSError):
            return False

    def get_benchmark(self, branche: str, region: str) -> dict | None:
        """Nur bei n >= 20 Teilnehmern (Anonymitäts-Schwelle)."""
        if not self._opted_in:
            return None

        try:
            url = f"{self.UPDATE_SERVER}benchmark?branche={branche}&region={region}"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            # Anonymitäts-Check
            sample_size = data.get("sample_size", 0)
            if sample_size < self.MIN_SAMPLE_SIZE:
                return {
                    "error": f"Zu wenige Teilnehmer ({sample_size}/{self.MIN_SAMPLE_SIZE})",
                    "available": False,
                }

            return data
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            return None

    def opt_in(self) -> None:
        """Opt-In für Schwarm-Intelligenz."""
        self._opted_in = True
        self._save_config()

    def opt_out(self) -> None:
        """Opt-Out — jederzeit widerrufbar."""
        self._opted_in = False
        self._save_config()

    @property
    def is_opted_in(self) -> bool:
        return self._opted_in

    # ── Hilfsfunktionen ──

    def _to_bracket(self, amount: Decimal) -> str:
        """Betrag → anonymes Bracket."""
        if amount < 1000:
            return "<1k"
        elif amount < 5000:
            return "1k-5k"
        elif amount < 10000:
            return "5k-10k"
        elif amount < 25000:
            return "10k-25k"
        elif amount < 50000:
            return "25k-50k"
        elif amount < 100000:
            return "50k-100k"
        elif amount < 250000:
            return "100k-250k"
        else:
            return ">250k"

    def _count_bracket(self, count: int) -> str:
        """Anzahl → Bracket."""
        if count < 10:
            return "<10"
        elif count < 50:
            return "10-50"
        elif count < 100:
            return "50-100"
        elif count < 500:
            return "100-500"
        else:
            return ">500"

    def _margin_bracket(self, einnahmen: Decimal, ausgaben: Decimal) -> str:
        """Marge → Bracket."""
        if einnahmen == 0:
            return "n/a"
        margin = (einnahmen - ausgaben) / einnahmen * 100
        if margin < 0:
            return "negativ"
        elif margin < 10:
            return "<10%"
        elif margin < 25:
            return "10-25%"
        elif margin < 50:
            return "25-50%"
        else:
            return ">50%"

    def _load_config(self) -> None:
        """Gespeicherten Status laden."""
        try:
            with open(self._config_path, encoding="utf-8") as f:
                config = json.load(f)
            self._opted_in = config.get("opted_in", self._opted_in)
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def _save_config(self) -> None:
        """Status speichern."""
        config_dir = os.path.dirname(self._config_path)
        os.makedirs(config_dir, exist_ok=True)

        config = {"opted_in": self._opted_in, "updated_at": _now()}
        with open(self._config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
