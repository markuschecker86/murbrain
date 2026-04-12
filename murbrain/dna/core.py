"""Core DNA — AT-Steuerrecht, SVS, DSGVO, RKSV.

Angeborenes Wissen das jedes MurBrain bei Erstinitialisierung bekommt.
"""

VERSION = "1.0.0"

NEURONS = [
    # Steuern
    {"name": "Einkommensteuer", "type": "entity", "entity_type": "regulatory",
     "summary": "Einkommensteuer für Einzelunternehmer in Österreich (ESt). Progressive Steuersätze.",
     "aliases": ["ESt", "Einkommensteuer", "Lohnsteuer"]},
    {"name": "Umsatzsteuer", "type": "entity", "entity_type": "regulatory",
     "summary": "Umsatzsteuer (USt) in Österreich. Normalsteuersatz 20%, ermäßigt 10%/13%.",
     "aliases": ["USt", "Mehrwertsteuer", "MwSt"]},
    {"name": "Kleinunternehmerregelung", "type": "entity", "entity_type": "regulatory",
     "summary": "Umsatzsteuerbefreiung bis zur Kleinunternehmergrenze. Keine USt auf Rechnungen, kein Vorsteuerabzug.",
     "aliases": ["KUR", "Kleinunternehmer"]},
    # SVS
    {"name": "SVS", "type": "entity", "entity_type": "regulatory",
     "summary": "Sozialversicherung der Selbständigen. Pflichtversicherung für EPU/Selbständige in AT.",
     "aliases": ["Sozialversicherung", "SVA", "Sozialversicherung der Selbständigen"]},
    {"name": "SVS-Mindestbeitrag", "type": "entity", "entity_type": "regulatory",
     "summary": "Vierteljährlicher Mindestbeitrag an die SVS.",
     "aliases": ["SVS Minimum", "Mindestbeitragsgrundlage"]},
    # Buchhaltung
    {"name": "EAR", "type": "entity", "entity_type": "regulatory",
     "summary": "Einnahmen-Ausgaben-Rechnung. Vereinfachte Buchführung für Kleinunternehmer.",
     "aliases": ["Einnahmen-Ausgaben-Rechnung", "E/A-Rechnung"]},
    # Behörden/Plattformen
    {"name": "FinanzOnline", "type": "entity", "entity_type": "regulatory",
     "summary": "Online-Portal des BMF für Steuererklärungen, UVA, etc.",
     "aliases": ["FON", "Finanzonline"]},
    {"name": "WKO", "type": "entity", "entity_type": "organization",
     "summary": "Wirtschaftskammer Österreich. Pflichtmitgliedschaft für Gewerbetreibende.",
     "aliases": ["Wirtschaftskammer", "WKÖ"]},
    # DSGVO
    {"name": "DSGVO", "type": "entity", "entity_type": "regulatory",
     "summary": "Datenschutz-Grundverordnung. Gilt für alle Unternehmen die personenbezogene Daten verarbeiten.",
     "aliases": ["Datenschutz", "GDPR", "Datenschutzgrundverordnung"]},
    # Kassa
    {"name": "RKSV", "type": "entity", "entity_type": "regulatory",
     "summary": "Registrierkassensicherheitsverordnung. Pflicht ab bestimmter Barumsatzgrenze.",
     "aliases": ["Registrierkasse", "Registrierkassenpflicht"]},
    # Fristen/Patterns
    {"name": "UVA-Frist", "type": "pattern", "entity_type": "regulatory",
     "summary": "Umsatzsteuervoranmeldung. Monatlich oder vierteljährlich je nach Umsatz.",
     "aliases": ["UVA", "Umsatzsteuervoranmeldung"]},
    {"name": "SVS-Quartal", "type": "pattern", "entity_type": "regulatory",
     "summary": "SVS-Beiträge werden vierteljährlich fällig.",
     "aliases": ["SVS-Quartalsbeitrag", "SVS Q1", "SVS Q2", "SVS Q3", "SVS Q4"]},
    {"name": "E1-Frist", "type": "pattern", "entity_type": "regulatory",
     "summary": "Einkommensteuererklärung E1. Frist: 30. April (Papier) bzw. 30. Juni (FinanzOnline).",
     "aliases": ["E1", "Steuererklärung", "Einkommensteuererklärung"]},
    {"name": "Jahresabschluss", "type": "pattern", "entity_type": "regulatory",
     "summary": "Jahresabschluss/EAR-Abschluss zum 31.12.",
     "aliases": ["Jahresende", "Bilanzstichtag"]},
]

SYNAPSES = [
    # ESt ↔ Verbindungen
    ("Einkommensteuer", "FinanzOnline", "nutzt", True),
    ("Einkommensteuer", "E1-Frist", "fuehrt_zu", True),
    ("Einkommensteuer", "EAR", "nutzt", True),
    # USt ↔ Verbindungen
    ("Umsatzsteuer", "UVA-Frist", "fuehrt_zu", True),
    ("Umsatzsteuer", "FinanzOnline", "nutzt", True),
    ("Umsatzsteuer", "Kleinunternehmerregelung", "associated", True),
    # SVS
    ("SVS", "SVS-Mindestbeitrag", "teil_von", True),
    ("SVS", "SVS-Quartal", "fuehrt_zu", True),
    # EAR
    ("EAR", "Jahresabschluss", "fuehrt_zu", True),
    ("EAR", "FinanzOnline", "nutzt", True),
    # WKO
    ("WKO", "SVS", "associated", True),
    # RKSV
    ("RKSV", "Umsatzsteuer", "associated", True),
    ("RKSV", "FinanzOnline", "nutzt", True),
    # DSGVO
    ("DSGVO", "WKO", "associated", True),
    # Fristen
    ("UVA-Frist", "FinanzOnline", "nutzt", True),
    ("SVS-Quartal", "SVS-Mindestbeitrag", "fuehrt_zu", True),
    ("E1-Frist", "FinanzOnline", "nutzt", True),
    ("Jahresabschluss", "E1-Frist", "fuehrt_zu", True),
]

FACTS = [
    # Kleinunternehmergrenze
    ("Kleinunternehmerregelung", "grenze_netto", "42.000 EUR", "metric"),
    ("Kleinunternehmerregelung", "toleranz", "Einmalige Überschreitung bis 15% in 5 Jahren", "attribute"),
    # SVS 2026
    ("SVS", "pv_satz", "18,50%", "metric"),
    ("SVS", "kv_satz", "6,80%", "metric"),
    ("SVS", "uv_satz", "1,20%", "metric"),
    ("SVS-Mindestbeitrag", "quartal_2026", "1.847,50 EUR", "metric"),
    ("SVS-Mindestbeitrag", "mindestbeitragsgrundlage", "537,78 EUR/Monat", "metric"),
    # RKSV
    ("RKSV", "barumsatzgrenze", "7.500 EUR/Jahr", "metric"),
    ("RKSV", "einzelumsatzgrenze", "Keine Registrierkassenpflicht unter Barumsatzgrenze", "attribute"),
    # USt
    ("Umsatzsteuer", "normalsatz", "20%", "metric"),
    ("Umsatzsteuer", "ermaessigt_10", "10%", "metric"),
    ("Umsatzsteuer", "ermaessigt_13", "13%", "metric"),
    # EAR
    ("EAR", "pflicht_bis", "Umsatz bis 700.000 EUR (2 Jahre) bzw. 1.000.000 EUR (1 Jahr)", "metric"),
    # Fristen
    ("UVA-Frist", "monatlich", "Ab 100.000 EUR Vorjahresumsatz: monatlich bis 15. des Zweitfolgemonats", "attribute"),
    ("UVA-Frist", "vierteljaehrlich", "Unter 100.000 EUR: vierteljährlich", "attribute"),
    ("E1-Frist", "papier", "30. April", "attribute"),
    ("E1-Frist", "finanzonline", "30. Juni", "attribute"),
    ("Jahresabschluss", "stichtag", "31. Dezember", "attribute"),
    # GWG
    ("EAR", "gwg_grenze", "1.000 EUR netto (ab 2023)", "metric"),
]

PATTERNS = [
    {"name": "SVS-Quartale", "schedule": "Q1=Feb, Q2=Mai, Q3=Aug, Q4=Nov",
     "description": "SVS-Beiträge quartalsweise fällig"},
    {"name": "UVA-Monatlich", "schedule": "15. des Zweitfolgemonats",
     "description": "UVA bei >100k Umsatz monatlich"},
    {"name": "E1-Jahresfrist", "schedule": "30. April (Papier) / 30. Juni (FON)",
     "description": "Einkommensteuererklärung jährlich"},
]
