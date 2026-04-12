"""AgentBundleBuilder — Vorkonfigurierte Agent-Bundles."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .graph import _now

PREDEFINED_BUNDLES: dict[str, dict] = {
    "finanzen_basic": {
        "agents": ["FinanceAgent", "KassaAgent"],
        "price_once": 149,
        "description": "Grundlegende Finanzverwaltung: SVS-Tracking, RKSV-konforme Kassa",
    },
    "finanzen_pro": {
        "agents": ["FinanceAgent", "KassaAgent", "PricingAgent", "InvestmentAgent"],
        "price_once": 249,
        "description": "Komplette Finanzsuite: Kalkulation, Cashflow-Analyse, SVS, Kassa",
    },
    "marketing": {
        "agents": ["ContentAgent", "SocialMediaAgent", "SEOAgent", "BrandAgent"],
        "price_once": 99,
        "description": "Marketing-Automatisierung: Content, Social Media, SEO, Branding",
    },
    "handwerk_komplett": {
        "agents": ["FinanceAgent", "KassaAgent", "PricingAgent", "CustomerAgent", "ScheduleAgent"],
        "price_once": 299,
        "description": "Alles für Handwerksbetriebe: Finanzen, Kunden, Termine, Kalkulation",
    },
    "verein": {
        "agents": ["FinanceAgent", "CustomerAgent", "ScheduleAgent"],
        "price_once": 79,
        "description": "Vereinsverwaltung: Mitglieder, Finanzen, Termine",
    },
    "landwirtschaft": {
        "agents": ["FinanceAgent", "InventoryAgent", "ScheduleAgent", "LegalAgent"],
        "price_once": 199,
        "description": "Landwirtschaft: Finanzen, Lager, Termine, AMA/ÖPUL-Compliance",
    },
}

_BUNDLE_DIR = "~/.mursolutions/bundles/"


class AgentBundleBuilder:
    """Baut und verwaltet Agent-Bundles."""

    def __init__(self, brain=None):
        self.brain = brain
        self._bundle_dir = str(Path(_BUNDLE_DIR).expanduser())

    def build_bundle(self, bundle_name: str) -> str:
        """Vordefiniertes Bundle bauen."""
        if bundle_name not in PREDEFINED_BUNDLES:
            raise ValueError(f"Unbekanntes Bundle: {bundle_name}")

        bundle_def = PREDEFINED_BUNDLES[bundle_name]
        return self._create_bundle(
            name=bundle_name,
            agents=bundle_def["agents"],
            description=bundle_def.get("description", ""),
            price=bundle_def.get("price_once", 0),
        )

    def custom_bundle(self, agent_names: list[str], name: str) -> str:
        """Benutzerdefiniertes Bundle erstellen."""
        from .agents.agent_registry import AGENT_TIERS

        # Validieren
        all_agents: set[str] = set()
        for tier_agents in AGENT_TIERS.values():
            all_agents.update(tier_agents.keys())

        invalid = [a for a in agent_names if a not in all_agents]
        if invalid:
            raise ValueError(f"Unbekannte Agents: {', '.join(invalid)}")

        return self._create_bundle(
            name=name,
            agents=agent_names,
            description=f"Custom Bundle: {', '.join(agent_names)}",
            price=0,
        )

    def list_bundles(self) -> list[dict]:
        """Alle verfügbaren Bundles."""
        bundles: list[dict] = []
        for name, info in PREDEFINED_BUNDLES.items():
            bundles.append({
                "name": name,
                "agents": info["agents"],
                "agent_count": len(info["agents"]),
                "price": info["price_once"],
                "description": info.get("description", ""),
            })
        return bundles

    def get_bundle_info(self, bundle_name: str) -> dict | None:
        """Details eines Bundles."""
        if bundle_name not in PREDEFINED_BUNDLES:
            return None

        info = PREDEFINED_BUNDLES[bundle_name]
        from .agents.agent_registry import AGENT_TIERS

        # Agent-Details anreichern
        agent_details: list[dict] = []
        for agent_name in info["agents"]:
            for tier, agents in AGENT_TIERS.items():
                if agent_name in agents:
                    agent_details.append({
                        "name": agent_name,
                        "role": agents[agent_name],
                        "tier": tier,
                    })
                    break

        return {
            "name": bundle_name,
            "agents": agent_details,
            "price": info["price_once"],
            "description": info.get("description", ""),
        }

    def install_bundle(self, bundle_name: str) -> dict:
        """Bundle installieren (Agents aktivieren)."""
        if bundle_name not in PREDEFINED_BUNDLES:
            raise ValueError(f"Unbekanntes Bundle: {bundle_name}")

        bundle_def = PREDEFINED_BUNDLES[bundle_name]
        installed: list[str] = []

        from .agents.agent_registry import AgentRegistry
        registry = AgentRegistry()

        for agent_name in bundle_def["agents"]:
            registry.enable_agent(agent_name)
            installed.append(agent_name)

        return {
            "bundle": bundle_name,
            "installed_agents": installed,
            "timestamp": _now(),
        }

    # ── Hilfsfunktionen ──

    def _create_bundle(self, name: str, agents: list[str], description: str, price: int) -> str:
        """Bundle-Datei erstellen."""
        os.makedirs(self._bundle_dir, exist_ok=True)

        bundle_data: dict = {
            "name": name,
            "agents": agents,
            "description": description,
            "price": price,
            "created_at": _now(),
            "version": "1.0.0",
        }

        output_path = os.path.join(self._bundle_dir, f"{name}.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(bundle_data, f, ensure_ascii=False, indent=2)

        return output_path
