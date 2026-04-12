"""MurOS Preismodell — Tier-basiertes Feature-Gating."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from .graph import BrainGraph, _now

TIERS: dict[str, dict] = {
    "basic": {
        "price": 0,
        "tools": 1,
        "onboarding": "none",
        "brain_merge": False,
        "swarm": False,
        "agent_bundles": False,
        "tax_export": False,
        "receipt_scan": True,
        "natural_booking": True,
        "max_neurons": 500,
    },
    "pro": {
        "price_monthly": 29,
        "tools": "unlimited",
        "onboarding": "wizard",
        "brain_merge": True,
        "swarm": True,
        "agent_bundles": True,
        "tax_export": True,
        "receipt_scan": True,
        "natural_booking": True,
        "max_neurons": None,  # Unlimited
    },
    "concierge": {
        "price_setup": "500-1000",
        "price_monthly": 49,
        "tools": "unlimited",
        "onboarding": "concierge",
        "brain_merge": True,
        "swarm": True,
        "agent_bundles": True,
        "tax_export": True,
        "receipt_scan": True,
        "natural_booking": True,
        "max_neurons": None,
    },
}

# Feature → benötigter Tier
_FEATURE_TIERS: dict[str, str] = {
    "brain_merge": "pro",
    "swarm": "pro",
    "agent_bundles": "pro",
    "tax_export": "pro",
    "receipt_scan": "basic",
    "natural_booking": "basic",
    "multi_tool": "pro",
    "concierge_onboarding": "concierge",
}

_TIER_ORDER = {"basic": 0, "pro": 1, "concierge": 2}


class MurOSPricing:
    """Tier-basiertes Feature-Gating."""

    def __init__(self, graph: BrainGraph):
        self.graph = graph
        self._user_tiers: dict[str, str] = {}
        self._last_upgrade_suggestion: dict[str, str] = {}

    def get_tier(self, group_id: str) -> str:
        """Aktuellen Tier eines Users."""
        if group_id in self._user_tiers:
            return self._user_tiers[group_id]

        # Aus Fakten laden
        neurons = self.graph.get_neurons_by_type("concept", group_id)
        for n in neurons:
            if n.name == "_muros_subscription":
                facts = self.graph.get_current_facts(n.id)
                for f in facts:
                    if f.key == "tier":
                        self._user_tiers[group_id] = f.value
                        return f.value

        return "basic"

    def set_tier(self, group_id: str, tier: str) -> None:
        """Tier setzen."""
        if tier not in TIERS:
            raise ValueError(f"Unbekannter Tier: {tier}")
        self._user_tiers[group_id] = tier

    def can_use_feature(self, group_id: str, feature: str) -> bool:
        """Prüft ob ein Feature im aktuellen Tier verfügbar ist."""
        user_tier = self.get_tier(group_id)
        required_tier = _FEATURE_TIERS.get(feature, "basic")

        return _TIER_ORDER.get(user_tier, 0) >= _TIER_ORDER.get(required_tier, 0)

    def suggest_upgrade(self, group_id: str) -> str | None:
        """Max 1x/Monat. Nur bei echtem Mehrwert."""
        user_tier = self.get_tier(group_id)
        if user_tier == "concierge":
            return None  # Höchster Tier

        # Rate-Limiting: max 1x/Monat
        now = datetime.now(timezone.utc)
        last = self._last_upgrade_suggestion.get(group_id, "")
        if last:
            try:
                last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
                if (now - last_dt).days < 30:
                    return None
            except ValueError:
                pass

        # Echter Mehrwert prüfen
        stats = self.graph.stats(group_id)
        suggestion = None

        if user_tier == "basic":
            # Braucht der User mehr?
            if stats["neurons"] > 300:
                suggestion = (
                    "Du hast schon über 300 Neuronen — mit murOS Pro "
                    "hast du unbegrenzten Platz und kannst mehrere Tools verbinden."
                )
            elif stats["episodes"] > 100:
                suggestion = (
                    "Mit murOS Pro bekommst du Steuerberater-Export "
                    "und automatische Belegerkennung für alle deine Buchungen."
                )

        elif user_tier == "pro":
            if stats["neurons"] > 1000:
                suggestion = (
                    "Dein Brain wächst stark — mit dem Concierge-Paket "
                    "helfen wir dir beim Setup und der Optimierung."
                )

        if suggestion:
            self._last_upgrade_suggestion[group_id] = now.isoformat()

        return suggestion

    def get_tier_info(self, tier: str) -> dict:
        """Tier-Details."""
        return TIERS.get(tier, {})

    def get_pricing_overview(self) -> dict:
        """Alle Tiers im Überblick."""
        return {
            "tiers": TIERS,
            "features": _FEATURE_TIERS,
        }
