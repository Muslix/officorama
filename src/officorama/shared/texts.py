"""Texte, die aus Protokollen kommen und weitergereicht werden."""


def mended(text: str) -> str:
    """Ein halbes Emoji lässt sich weder speichern noch verschicken, etwa wenn ein Text mitten darin
    abgeschnitten wurde."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
