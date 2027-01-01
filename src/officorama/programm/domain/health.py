"""Woran ein zweiter Start erkennt, dass das Büro schon läuft."""

HEALTHY = {"status": "ok", "programm": "officorama"}
"""Antwort von `/health`. Der Name sagt, dass dort kein fremdes Programm antwortet. Sie bleibt Wort
für Wort so, denn eine ältere Fassung vergleicht sie."""
