"""DNA Pack: Finance Tools — Betriebsausgaben, Abschreibung, Pauschalierung, etc."""

VERSION = "1.0.0"

NEURONS = [
    {"name": "Betriebsausgabe", "type": "entity", "entity_type": "regulatory",
     "summary": "Aufwendungen die betrieblich veranlasst sind und den Gewinn mindern.",
     "aliases": ["BA", "Betriebsausgaben", "Betriebskosten"]},
    {"name": "Abschreibung", "type": "entity", "entity_type": "regulatory",
     "summary": "AfA — Absetzung für Abnutzung. Verteilung der Anschaffungskosten über die Nutzungsdauer.",
     "aliases": ["AfA", "Absetzung für Abnutzung", "Afa"]},
    {"name": "Pauschalierung", "type": "entity", "entity_type": "regulatory",
     "summary": "Vereinfachte Gewinnermittlung mit pauschalen Betriebsausgaben.",
     "aliases": ["Basispauschalierung", "Branchenpauschalierung"]},
    {"name": "Vorauszahlung-ESt", "type": "entity", "entity_type": "regulatory",
     "summary": "Vierteljährliche Einkommensteuer-Vorauszahlungen ans Finanzamt.",
     "aliases": ["ESt-Vorauszahlung", "Steuervorauszahlung"]},
    {"name": "Gewinnfreibetrag", "type": "entity", "entity_type": "regulatory",
     "summary": "GFB — Freibetrag auf den Gewinn natürlicher Personen mit betrieblichen Einkünften.",
     "aliases": ["GFB", "Freibetrag"]},
]

SYNAPSES = [
    ("Betriebsausgabe", "EAR", "teil_von", True),
    ("Betriebsausgabe", "Abschreibung", "associated", True),
    ("Abschreibung", "EAR", "teil_von", True),
    ("Pauschalierung", "EAR", "associated", True),
    ("Pauschalierung", "Betriebsausgabe", "associated", True),
    ("Vorauszahlung-ESt", "Einkommensteuer", "teil_von", True),
    ("Vorauszahlung-ESt", "FinanzOnline", "nutzt", True),
    ("Gewinnfreibetrag", "Einkommensteuer", "associated", True),
]

FACTS = [
    # GFB Stufen 2026
    ("Gewinnfreibetrag", "grundfreibetrag", "15% bis 33.000 EUR Gewinn", "metric"),
    ("Gewinnfreibetrag", "stufe_1", "13% von 33.000–175.000 EUR", "metric"),
    ("Gewinnfreibetrag", "stufe_2", "7% von 175.000–350.000 EUR", "metric"),
    ("Gewinnfreibetrag", "stufe_3", "4,5% von 350.000–580.000 EUR", "metric"),
    ("Gewinnfreibetrag", "max_grundfreibetrag", "4.950 EUR", "metric"),
    # Pauschale Sätze
    ("Pauschalierung", "basis_satz", "12% der Betriebseinnahmen (max 26.400 EUR)", "metric"),
    ("Pauschalierung", "basis_grenze", "Umsatz bis 220.000 EUR", "metric"),
    ("Pauschalierung", "schriftsteller", "12% (max 26.400 EUR)", "metric"),
    # GWG
    ("Betriebsausgabe", "gwg_grenze", "1.000 EUR netto sofort absetzbar", "metric"),
    ("Abschreibung", "nutzungsdauer_pc", "3 Jahre", "metric"),
    ("Abschreibung", "nutzungsdauer_kfz", "8 Jahre", "metric"),
    ("Abschreibung", "nutzungsdauer_buero", "10 Jahre", "metric"),
    # ESt-Vorauszahlung
    ("Vorauszahlung-ESt", "termine", "15.2., 15.5., 15.8., 15.11.", "attribute"),
    ("Vorauszahlung-ESt", "herabsetzung", "Antrag auf Herabsetzung jederzeit möglich", "attribute"),
]
