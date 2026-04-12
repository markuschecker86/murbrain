"""AgentRegistry — Tier-basierte Agent-Verwaltung."""

from __future__ import annotations

from dataclasses import dataclass, field

AGENT_TIERS: dict[int, dict[str, str]] = {
    0: {
        "MurAgent": "CEO",
        "WatchdogAgent": "Monitoring",
        "NightShiftAgent": "Batch",
        "VaultAgent": "Security",
        "MaintenanceAgent": "Updates",
        "MurAssistent": "NLU",
    },
    1: {
        "VibeFlowAgent": "Code",
        "GitAgent": "Git",
        "TestPilotAgent": "Tests",
        "DocAgent": "Docs",
        "RefactorAgent": "Refactor",
        "CloneAgent": "Bootstrap",
        "FocusAgent": "DeepWork",
        "PromptAgent": "Prompts",
    },
    2: {
        "ContentAgent": "Content",
        "SocialMediaAgent": "Social",
        "SEOAgent": "SEO",
        "BrandAgent": "Branding",
        "DesignAgent": "Design",
    },
    3: {
        "FinanceAgent": "SVS/Steuern",
        "PricingAgent": "Kalkulation",
        "LegalAgent": "DSGVO/AGB",
        "InvestmentAgent": "Cashflow",
        "MonetizeAgent": "Revenue",
        "KassaAgent": "RKSV",
    },
    4: {
        "CustomerAgent": "CRM",
        "ScheduleAgent": "Terminplanung",
        "InventoryAgent": "Lager",
        "ProjectAgent": "Projekte",
    },
}


@dataclass
class AgentInfo:
    """Metadaten eines registrierten Agents."""
    name: str
    role: str
    tier: int
    enabled: bool = True
    config: dict = field(default_factory=dict)


class AgentRegistry:
    """Verwaltet verfügbare Agents nach Tiers."""

    def __init__(self):
        self._agents: dict[str, AgentInfo] = {}
        self._initialize_from_tiers()

    def _initialize_from_tiers(self) -> None:
        """Alle Agents aus AGENT_TIERS registrieren."""
        for tier, agents in AGENT_TIERS.items():
            for name, role in agents.items():
                self._agents[name] = AgentInfo(
                    name=name,
                    role=role,
                    tier=tier,
                )

    def get_agent(self, name: str) -> AgentInfo | None:
        """Agent nach Name."""
        return self._agents.get(name)

    def get_agents_by_tier(self, tier: int) -> list[AgentInfo]:
        """Alle Agents eines Tiers."""
        return [a for a in self._agents.values() if a.tier == tier]

    def get_all_agents(self) -> list[AgentInfo]:
        """Alle registrierten Agents."""
        return list(self._agents.values())

    def get_enabled_agents(self) -> list[AgentInfo]:
        """Nur aktive Agents."""
        return [a for a in self._agents.values() if a.enabled]

    def enable_agent(self, name: str) -> bool:
        """Agent aktivieren."""
        agent = self._agents.get(name)
        if agent:
            agent.enabled = True
            return True
        return False

    def disable_agent(self, name: str) -> bool:
        """Agent deaktivieren."""
        agent = self._agents.get(name)
        if agent:
            agent.enabled = False
            return True
        return False

    def register_custom_agent(self, name: str, role: str, tier: int, config: dict | None = None) -> AgentInfo:
        """Benutzerdefinierten Agent registrieren."""
        info = AgentInfo(
            name=name,
            role=role,
            tier=tier,
            config=config or {},
        )
        self._agents[name] = info
        return info

    def get_tier_overview(self) -> dict[int, list[dict]]:
        """Übersicht nach Tiers."""
        overview: dict[int, list[dict]] = {}
        for agent in self._agents.values():
            overview.setdefault(agent.tier, []).append({
                "name": agent.name,
                "role": agent.role,
                "enabled": agent.enabled,
            })
        return overview
