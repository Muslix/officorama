"""Namen im Bericht, die niemand vergeben hat: „unbekannt“, „alle“ und ein Fehler ohne Text.

Beim Zählen sind sie Namen wie jeder andere, erst im Bericht heißen sie in seiner Sprache.
"""

from officorama.shared.language import Say, Sentence, in_words, sentence
from officorama.verlauf.domain.directory import ALL, UNKNOWN
from officorama.verlauf.domain.failures import NO_TEXT
from officorama.verlauf.domain.report import ARROW, PAIR, SESSION

_OWN = {UNKNOWN: sentence("numbers.unknown"), ALL: sentence("numbers.everyone")}


def called(name: str, split_by: Sentence, say: Say) -> str:
    """Nur bei Sitzungen: Ein Branch darf „alle“ heißen."""
    if split_by not in (SESSION, PAIR):
        return name
    each = name.split(ARROW) if split_by == PAIR else [name]
    return ARROW.join(in_words(_OWN.get(one, one), say) for one in each)


def failure(text: str) -> str | Sentence:
    return sentence("numbers.no_text") if text == NO_TEXT else text
