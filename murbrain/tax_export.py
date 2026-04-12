"""TaxAdvisorExport — Steuerberater-Export.

DISCLAIMER: Ersetzt NICHT den Steuerberater. Immer einblenden.
"""

from __future__ import annotations

import csv
import io
import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from .graph import BrainGraph, _now

_DISCLAIMER = (
    "HINWEIS: Diese Aufstellung dient als Vorarbeit für Ihren Steuerberater. "
    "Sie ersetzt NICHT die professionelle steuerliche Beratung. "
    "Alle Angaben ohne Gewähr."
)

# AT Einkommensteuer-Stufen 2024
_TAX_BRACKETS_AT = [
    (Decimal("12816"), Decimal("0")),
    (Decimal("20818"), Decimal("0.20")),
    (Decimal("34513"), Decimal("0.30")),
    (Decimal("66612"), Decimal("0.40")),
    (Decimal("99266"), Decimal("0.48")),
    (Decimal("1000000"), Decimal("0.50")),
    (None, Decimal("0.55")),
]

# SVS Beiträge 2024 (Gewerbliche Sozialversicherung)
_SVS_RATES = {
    "pensionsversicherung": Decimal("0.1855"),
    "krankenversicherung": Decimal("0.0680"),
    "unfallversicherung": Decimal("10.97"),  # Fixbetrag monatlich
    "selbstaendigenpvorsorge": Decimal("0.0153"),
}


class TaxAdvisorExport:
    """Steuerberater-Export mit FETTEN Disclaimern."""

    DISCLAIMER = _DISCLAIMER

    def __init__(self, graph: BrainGraph):
        self.graph = graph

    def generate_package(
        self,
        year: int,
        group_id: str,
        format: str = "pdf_bundle",
    ) -> str:
        """Steuerberater-Paket generieren.

        Inhalt: EAR-Übersicht, Offene Posten, SVS-Zusammenfassung,
        USt/KU-Tracking, Anlagenverzeichnis, Belege-Index, Steuerberater-Notizen.

        Alle Berechnungen mit Decimal!
        """
        data = self._collect_year_data(year, group_id)

        if format == "csv_export":
            return self._generate_csv(data, year)
        else:
            return self._generate_text_report(data, year)

    def check_completeness(self, year: int, group_id: str) -> dict:
        """Fehlende Belege? Lücken? Unklare Kategorien?"""
        data = self._collect_year_data(year, group_id)

        issues: list[dict] = []
        warnings: list[str] = []

        # Fehlende Belege
        for ep in data["ausgaben"]:
            meta = json.loads(ep.metadata_json)
            if not meta.get("source_file") and ep.source == "bank_csv":
                issues.append({
                    "type": "missing_receipt",
                    "date": ep.reference_time[:10],
                    "amount": meta.get("amount", "?"),
                    "description": ep.content[:80],
                })

        # Monatslücken prüfen
        months_with_data: set[int] = set()
        for ep in data["alle_episoden"]:
            try:
                dt = datetime.fromisoformat(ep.reference_time.replace("Z", "+00:00"))
                if dt.year == year:
                    months_with_data.add(dt.month)
            except ValueError:
                continue

        for m in range(1, 13):
            if m not in months_with_data and m <= datetime.now().month:
                warnings.append(f"Keine Daten für {year}-{m:02d}")

        # Unklare Kategorien
        for ep in data["ausgaben"]:
            meta = json.loads(ep.metadata_json)
            cat = meta.get("category", "")
            if cat in ("Sonstige", "Sonstige Betriebsausgaben", ""):
                issues.append({
                    "type": "unclear_category",
                    "date": ep.reference_time[:10],
                    "amount": meta.get("amount", "?"),
                    "description": ep.content[:80],
                })

        return {
            "year": year,
            "disclaimer": _DISCLAIMER,
            "issues": issues,
            "warnings": warnings,
            "missing_receipts": sum(1 for i in issues if i["type"] == "missing_receipt"),
            "unclear_categories": sum(1 for i in issues if i["type"] == "unclear_category"),
            "months_with_gaps": len([m for m in range(1, 13) if m not in months_with_data]),
            "completeness_score": max(0, 100 - len(issues) * 5 - len(warnings) * 10),
        }

    def estimate_tax_burden(self, year: int, group_id: str) -> dict:
        """Grobe Schätzung mit FETTEN Disclaimern. confidence absichtlich niedrig."""
        data = self._collect_year_data(year, group_id)

        total_einnahmen = data["total_einnahmen"]
        total_ausgaben = data["total_ausgaben"]
        gewinn = total_einnahmen - total_ausgaben

        # SVS-Schätzung
        svs_pv = gewinn * _SVS_RATES["pensionsversicherung"]
        svs_kv = gewinn * _SVS_RATES["krankenversicherung"]
        svs_sv = _SVS_RATES["selbstaendigenpvorsorge"] * gewinn
        svs_uv = _SVS_RATES["unfallversicherung"] * 12  # Fixbetrag
        svs_total = svs_pv + svs_kv + svs_sv + svs_uv

        # Gewinn nach SVS
        gewinn_nach_svs = gewinn - svs_total

        # Einkommensteuer (grobe Schätzung)
        est = self._estimate_income_tax(gewinn_nach_svs)

        # Kleinunternehmerregelung Check
        ku_grenze = Decimal("42000")  # 2024
        is_ku = total_einnahmen <= ku_grenze

        return {
            "disclaimer": _DISCLAIMER,
            "confidence": "LOW — nur grobe Schätzung, viele Faktoren nicht berücksichtigt",
            "year": year,
            "einnahmen": str(total_einnahmen.quantize(Decimal("0.01"))),
            "ausgaben": str(total_ausgaben.quantize(Decimal("0.01"))),
            "gewinn_vor_svs": str(gewinn.quantize(Decimal("0.01"))),
            "svs_schaetzung": {
                "pensionsversicherung": str(svs_pv.quantize(Decimal("0.01"))),
                "krankenversicherung": str(svs_kv.quantize(Decimal("0.01"))),
                "unfallversicherung": str(svs_uv.quantize(Decimal("0.01"))),
                "selbstaendigenpvorsorge": str(svs_sv.quantize(Decimal("0.01"))),
                "total": str(svs_total.quantize(Decimal("0.01"))),
            },
            "gewinn_nach_svs": str(gewinn_nach_svs.quantize(Decimal("0.01"))),
            "est_schaetzung": str(est.quantize(Decimal("0.01"))),
            "kleinunternehmer": is_ku,
            "ust_pflicht": not is_ku,
            "gesamtbelastung_schaetzung": str((svs_total + est).quantize(Decimal("0.01"))),
            "nicht_beruecksichtigt": [
                "Gewinnfreibetrag",
                "Sonderausgaben",
                "Außergewöhnliche Belastungen",
                "Absetzbeträge",
                "Vorauszahlungen",
                "Andere Einkünfte",
            ],
        }

    # ── Interne Methoden ──

    def _collect_year_data(self, year: int, group_id: str) -> dict:
        """Alle relevanten Daten für ein Jahr sammeln."""
        episodes = self.graph.get_recent_episodes(group_id, limit=10000)

        year_episodes = []
        einnahmen = []
        ausgaben = []
        total_einnahmen = Decimal("0")
        total_ausgaben = Decimal("0")

        for ep in episodes:
            try:
                dt = datetime.fromisoformat(ep.reference_time.replace("Z", "+00:00"))
                if dt.year != year:
                    continue
            except ValueError:
                continue

            year_episodes.append(ep)
            meta = json.loads(ep.metadata_json)
            amount_str = meta.get("amount", "0")
            try:
                amount = abs(Decimal(amount_str))
            except Exception:
                amount = Decimal("0")

            if ep.episode_type in ("einnahme", "zahlungseingang"):
                einnahmen.append(ep)
                total_einnahmen += amount
            elif ep.episode_type in ("ausgabe",):
                ausgaben.append(ep)
                total_ausgaben += amount

        return {
            "alle_episoden": year_episodes,
            "einnahmen": einnahmen,
            "ausgaben": ausgaben,
            "total_einnahmen": total_einnahmen,
            "total_ausgaben": total_ausgaben,
        }

    def _generate_text_report(self, data: dict, year: int) -> str:
        """Text-Report generieren."""
        lines = [
            f"{'=' * 60}",
            f"STEUERBERATER-AUFSTELLUNG {year}",
            f"{'=' * 60}",
            "",
            _DISCLAIMER,
            "",
            f"EINNAHMEN-AUSGABEN-RECHNUNG (EAR)",
            f"{'-' * 40}",
            f"Einnahmen gesamt:  {data['total_einnahmen']:>12.2f} €",
            f"Ausgaben gesamt:   {data['total_ausgaben']:>12.2f} €",
            f"{'─' * 40}",
            f"Gewinn/Verlust:    {(data['total_einnahmen'] - data['total_ausgaben']):>12.2f} €",
            "",
        ]

        # Einnahmen-Details
        if data["einnahmen"]:
            lines.append("EINNAHMEN")
            lines.append(f"{'Datum':<12} {'Beschreibung':<40} {'Betrag':>12}")
            lines.append("-" * 66)
            for ep in sorted(data["einnahmen"], key=lambda e: e.reference_time):
                meta = json.loads(ep.metadata_json)
                amount = meta.get("amount", "0")
                lines.append(f"{ep.reference_time[:10]:<12} {ep.content[:40]:<40} {amount:>12}")
            lines.append("")

        # Ausgaben-Details
        if data["ausgaben"]:
            lines.append("AUSGABEN")
            lines.append(f"{'Datum':<12} {'Beschreibung':<40} {'Betrag':>12}")
            lines.append("-" * 66)
            for ep in sorted(data["ausgaben"], key=lambda e: e.reference_time):
                meta = json.loads(ep.metadata_json)
                amount = meta.get("amount", "0")
                lines.append(f"{ep.reference_time[:10]:<12} {ep.content[:40]:<40} {amount:>12}")
            lines.append("")

        lines.extend([
            "",
            f"Generiert: {_now()[:10]}",
            _DISCLAIMER,
        ])

        return "\n".join(lines)

    def _generate_csv(self, data: dict, year: int) -> str:
        """CSV-Export (BMD/DATEV-kompatibel)."""
        output = io.StringIO()
        writer = csv.writer(output, delimiter=";")

        writer.writerow(["Datum", "Typ", "Beschreibung", "Betrag", "Kategorie", "Beleg"])

        all_eps = data["einnahmen"] + data["ausgaben"]
        for ep in sorted(all_eps, key=lambda e: e.reference_time):
            meta = json.loads(ep.metadata_json)
            writer.writerow([
                ep.reference_time[:10],
                ep.episode_type,
                ep.content[:80],
                meta.get("amount", "0"),
                meta.get("category", ""),
                meta.get("source_file", ""),
            ])

        return output.getvalue()

    def _estimate_income_tax(self, taxable_income: Decimal) -> Decimal:
        """Grobe ESt-Schätzung nach AT-Stufen."""
        if taxable_income <= 0:
            return Decimal("0")

        tax = Decimal("0")
        prev_limit = Decimal("0")

        for limit, rate in _TAX_BRACKETS_AT:
            if limit is None:
                tax += (taxable_income - prev_limit) * rate
                break
            if taxable_income <= limit:
                tax += (taxable_income - prev_limit) * rate
                break
            tax += (limit - prev_limit) * rate
            prev_limit = limit

        return max(tax, Decimal("0"))
