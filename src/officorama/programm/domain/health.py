"""Woran ein zweiter Start erkennt, dass das Büro schon läuft."""

HEALTHY = {"status": "ok", "programm": "teambuero"}
"""Antwort von `/health`. Der Name sagt, dass dort kein fremdes Programm antwortet. Es ist der alte,
denn eine Fassung von vor der Umbenennung vergleicht Wort für Wort (ADR 0088)."""
OURS = (HEALTHY, HEALTHY | {"programm": "officorama"})
"""So antwortet ein Büro. Den neuen Namen kennt schon diese Fassung, damit ihn eine spätere sagen
kann."""
