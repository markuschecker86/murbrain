"""ReceiptProcessor — Beleg-Erkennung, komplett lokal.

DSGVO: Alles lokal. OCR via Tesseract (subprocess, kein Cloud).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .graph import BrainGraph, _now
from .models import Episode, EpisodicEdge, Neuron

# Häufige Kategorien für AT-Belege
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Büromaterial": ["papier", "toner", "drucker", "büro", "schreibwaren", "pagro"],
    "Material": ["obi", "hornbach", "bauhaus", "baumax", "lagerhaus", "material"],
    "Kfz-Betriebskosten": ["tank", "benzin", "diesel", "bp", "shell", "eni", "öamtc", "asfinag"],
    "Telefon/Internet": ["a1", "magenta", "drei", "bob", "telekom", "internet"],
    "Raumkosten": ["miete", "strom", "gas", "heizung", "wien energie", "evn"],
    "Versicherung": ["versicherung", "uniqa", "generali", "allianz", "wiener städtische"],
    "Bewirtung": ["restaurant", "gasthaus", "café", "kaffee", "essen"],
    "Reisekosten": ["hotel", "flug", "bahn", "öbb", "taxi", "uber"],
    "Werbung": ["werbung", "marketing", "google ads", "facebook", "flyer"],
    "Software/Lizenzen": ["software", "lizenz", "abo", "subscription", "saas"],
}


class ReceiptProcessor:
    """Beleg-Erkennung: OCR → Daten-Extraktion → Brain-Integration."""

    def __init__(self, brain):
        self.brain = brain
        self.graph: BrainGraph = brain.graph
        self.group_id: str = brain.group_id

    def process_receipt(self, image_path: str) -> dict:
        """Beleg-Bild → strukturierte Daten.

        1. Tesseract OCR (subprocess)
        2. Daten extrahieren: Lieferant, Datum, Betrag, USt
        3. Entity Resolution: Bekannter Lieferant?
        4. Kategorie vorschlagen
        5. Buchungsvorschlag mit one_click_book=True
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Beleg nicht gefunden: {image_path}")

        # 1. OCR
        text = self._ocr_image(image_path)
        if not text:
            return {"error": "OCR lieferte keinen Text", "content": ""}

        # 2. Daten extrahieren
        extracted = self._extract_receipt_data(text)
        extracted["ocr_text"] = text
        extracted["source_file"] = os.path.basename(image_path)

        # 3. Entity Resolution
        supplier = extracted.get("supplier", "")
        if supplier:
            existing = self.graph.find_neuron(supplier, self.group_id)
            if existing:
                extracted["supplier_neuron_id"] = existing.id
                extracted["supplier_known"] = True
            else:
                # Neuen Lieferanten anlegen
                nid = str(uuid.uuid4())
                neuron = Neuron(
                    id=nid,
                    name=supplier,
                    neuron_type="entity",
                    entity_type="organization",
                    group_id=self.group_id,
                )
                self.graph.upsert_neuron(neuron)
                extracted["supplier_neuron_id"] = nid
                extracted["supplier_known"] = False

        # 4. Kategorie vorschlagen
        extracted["category"] = self._suggest_category(text, supplier)

        # 5. Buchungsvorschlag
        extracted["one_click_book"] = bool(
            extracted.get("amount") and extracted.get("supplier")
        )
        extracted["booking_type"] = "ausgabe"
        extracted["content"] = text

        # Episode im Brain
        if extracted.get("amount"):
            amount_str = str(extracted["amount"])
            ep_content = f"Beleg: {supplier or 'Unbekannt'} — {amount_str}€"
            episode = Episode(
                id=str(uuid.uuid4()),
                content=ep_content,
                episode_type="receipt",
                source="receipt_scan",
                source_description=extracted["source_file"],
                reference_time=extracted.get("date_iso", _now()),
                group_id=self.group_id,
                metadata_json=json.dumps({
                    k: str(v) if isinstance(v, Decimal) else v
                    for k, v in extracted.items()
                    if k not in ("ocr_text", "content")
                }, ensure_ascii=False),
                intensity=min(float(extracted["amount"]) / 500.0, 1.0),
            )
            self.graph.add_episode(episode)

            # Episodische Kante zum Lieferanten
            if "supplier_neuron_id" in extracted:
                self.graph.add_episodic_edge(EpisodicEdge(
                    episode_id=episode.id,
                    neuron_id=extracted["supplier_neuron_id"],
                    role="subject",
                ))

        return extracted

    def process_invoice_pdf(self, pdf_path: str) -> dict:
        """PDF → pdftotext → strukturierte Daten."""
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF nicht gefunden: {pdf_path}")

        text = self._extract_pdf_text(pdf_path)
        if not text:
            return {"error": "Kein Text extrahierbar", "content": ""}

        extracted = self._extract_receipt_data(text)
        extracted["ocr_text"] = text
        extracted["source_file"] = os.path.basename(pdf_path)
        extracted["category"] = self._suggest_category(text, extracted.get("supplier", ""))
        extracted["one_click_book"] = bool(extracted.get("amount") and extracted.get("supplier"))
        extracted["booking_type"] = "ausgabe"
        extracted["content"] = text

        # Episode
        if extracted.get("amount"):
            supplier = extracted.get("supplier", "Unbekannt")
            episode = Episode(
                id=str(uuid.uuid4()),
                content=f"Rechnung: {supplier} — {extracted['amount']}€",
                episode_type="invoice",
                source="invoice_pdf",
                source_description=extracted["source_file"],
                reference_time=extracted.get("date_iso", _now()),
                group_id=self.group_id,
                metadata_json=json.dumps({
                    k: str(v) if isinstance(v, Decimal) else v
                    for k, v in extracted.items()
                    if k not in ("ocr_text", "content")
                }, ensure_ascii=False),
            )
            self.graph.add_episode(episode)

        return extracted

    def batch_process(self, folder_path: str) -> list[dict]:
        """Alle Belege in einem Ordner verarbeiten."""
        if not os.path.isdir(folder_path):
            raise NotADirectoryError(f"Ordner nicht gefunden: {folder_path}")

        results: list[dict] = []
        for filename in sorted(os.listdir(folder_path)):
            filepath = os.path.join(folder_path, filename)
            lower = filename.lower()
            try:
                if lower.endswith((".jpg", ".jpeg", ".png", ".tiff", ".bmp")):
                    results.append(self.process_receipt(filepath))
                elif lower.endswith(".pdf"):
                    results.append(self.process_invoice_pdf(filepath))
            except Exception as e:
                results.append({"error": str(e), "file": filename})

        return results

    def suggest_missing_receipts(self) -> list[dict]:
        """Banktransaktionen ohne Beleg."""
        missing: list[dict] = []

        # Ausgaben-Episoden ohne zugehörigen Beleg
        episodes = self.graph.get_recent_episodes(self.group_id, limit=200)
        receipt_dates: set[str] = set()
        bank_transactions: list[Episode] = []

        for ep in episodes:
            if ep.source in ("receipt_scan", "invoice_pdf"):
                receipt_dates.add(ep.reference_time[:10])
            elif ep.source == "bank_csv" and ep.episode_type == "ausgabe":
                bank_transactions.append(ep)

        for tx in bank_transactions:
            tx_date = tx.reference_time[:10]
            meta = json.loads(tx.metadata_json)
            amount = meta.get("amount", "0")

            # Prüfen ob es einen passenden Beleg gibt
            has_receipt = tx_date in receipt_dates
            if not has_receipt:
                missing.append({
                    "date": tx_date,
                    "amount": amount,
                    "description": meta.get("description", ""),
                    "episode_id": tx.id,
                })

        return missing

    # ── OCR / Text-Extraktion ──

    def _ocr_image(self, image_path: str) -> str:
        """Tesseract OCR via subprocess."""
        try:
            result = subprocess.run(
                ["tesseract", image_path, "stdout", "-l", "deu"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            return result.stdout.strip()
        except FileNotFoundError:
            # Tesseract nicht installiert
            return ""
        except subprocess.TimeoutExpired:
            return ""

    def _extract_pdf_text(self, pdf_path: str) -> str:
        """pdftotext via subprocess."""
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", pdf_path, "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            return result.stdout.strip()
        except FileNotFoundError:
            return ""
        except subprocess.TimeoutExpired:
            return ""

    # ── Daten-Extraktion ──

    def _extract_receipt_data(self, text: str) -> dict:
        """Strukturierte Daten aus OCR-Text extrahieren."""
        result: dict = {}

        # Betrag (größter Betrag = wahrscheinlich Gesamtsumme)
        amounts = self._extract_amounts(text)
        if amounts:
            result["amount"] = max(amounts)
            result["all_amounts"] = [str(a) for a in amounts]

        # USt extrahieren
        ust = self._extract_ust(text)
        if ust:
            result["ust_amount"] = ust["amount"]
            result["ust_rate"] = ust["rate"]

        # Datum
        date = self._extract_date(text)
        if date:
            result["date"] = date["formatted"]
            result["date_iso"] = date["iso"]

        # Lieferant (erste Zeile oder bekannter Name)
        supplier = self._extract_supplier(text)
        if supplier:
            result["supplier"] = supplier

        return result

    def _extract_amounts(self, text: str) -> list[Decimal]:
        """Alle Geldbeträge aus Text extrahieren."""
        amounts: list[Decimal] = []
        # Patterns: 89,90 | 89.90 | EUR 89,90 | 89,90€ | € 89,90
        pattern = r"(?:EUR|€)\s*(\d{1,6}[.,]\d{2})|(\d{1,6}[.,]\d{2})\s*(?:EUR|€)"
        for match in re.finditer(pattern, text, re.IGNORECASE):
            num_str = match.group(1) or match.group(2)
            num_str = num_str.replace(",", ".")
            try:
                amounts.append(Decimal(num_str))
            except InvalidOperation:
                continue

        # Fallback: nackte Zahlen mit Komma
        if not amounts:
            for match in re.finditer(r"(\d{1,6},\d{2})\b", text):
                num_str = match.group(1).replace(",", ".")
                try:
                    amounts.append(Decimal(num_str))
                except InvalidOperation:
                    continue

        return amounts

    def _extract_ust(self, text: str) -> dict | None:
        """USt-Betrag und -Satz extrahieren."""
        # MwSt/USt Patterns
        for pattern in [
            r"(?:MwSt|USt|Ust|Mwst|MWST)\s*(\d{1,2})\s*%\s*:?\s*(\d{1,6}[.,]\d{2})",
            r"(\d{1,2})\s*%\s*(?:MwSt|USt|Ust)\s*:?\s*(\d{1,6}[.,]\d{2})",
        ]:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                rate = int(match.group(1))
                amount_str = match.group(2).replace(",", ".")
                try:
                    return {"rate": rate, "amount": Decimal(amount_str)}
                except InvalidOperation:
                    continue
        return None

    def _extract_date(self, text: str) -> dict | None:
        """Datum extrahieren."""
        # DD.MM.YYYY
        match = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", text)
        if match:
            d, m, y = match.group(1), match.group(2), match.group(3)
            try:
                dt = datetime(int(y), int(m), int(d), tzinfo=timezone.utc)
                return {
                    "formatted": f"{d}.{m}.{y}",
                    "iso": dt.isoformat(),
                }
            except ValueError:
                pass
        return None

    def _extract_supplier(self, text: str) -> str:
        """Lieferant aus Text extrahieren."""
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if not lines:
            return ""

        # Erste nicht-leere Zeile ist oft der Firmenname
        first_line = lines[0]

        # Bekannter Lieferant?
        text_lower = text.lower()
        known_suppliers = [
            "obi", "hornbach", "bauhaus", "pagro", "mediamarkt",
            "amazon", "ikea", "hofer", "billa", "spar", "lidl",
            "a1", "magenta", "drei", "post", "öbb",
        ]
        for supplier in known_suppliers:
            if supplier in text_lower:
                return supplier.title()

        # Fallback: erste Zeile (max 40 Zeichen)
        return first_line[:40]

    def _suggest_category(self, text: str, supplier: str) -> str:
        """Kategorie basierend auf Brain-Mustern und Keywords vorschlagen."""
        text_lower = (text + " " + supplier).lower()

        for category, keywords in _CATEGORY_KEYWORDS.items():
            for kw in keywords:
                if kw in text_lower:
                    return category

        return "Sonstige Betriebsausgaben"
