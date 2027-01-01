"""Schreibt am Board mit, wer schon weiß, dass seine Karte nicht mehr oder wieder freigegeben ist
(docs/adr/0087-nur-diese-antwort.md)."""

from collections.abc import Sequence
from datetime import datetime

from officorama.board.domain.gate_notices import TELLS, Notice, notices_in
from officorama.board.domain.gates import answers_in
from officorama.board.domain.history import Entry, What
from officorama.board.ports.store import Store
from officorama.shared.language import Sentence, sentence

IN_A_LETTER = 2_000


class Gating:
    def __init__(self, store: Store) -> None:
        self._store = store

    def pending(self, office: str) -> Sequence[Notice]:
        with self._store.reading(office) as sheet:
            return tuple(notices_in(sheet.contents(), sheet.every(TELLS)))

    def told(self, office: str, notice: Notice, at: datetime) -> None:
        """`at` ist, wann die Nachricht hinausging. Eingetragen wird sie auch, wenn inzwischen
        etwas anderes gilt: Nur so erfährt er danach auch das."""
        what, about = What.GRANTED, ""
        if notice.refusal:
            what, about = What.REVOKED, str(notice.refusal.question)
        with self._store.changing(office) as sheet:
            sheet.add(Entry(notice.number, at, notice.to, what, about))


def notice_letter(notice: Notice) -> Sentence:
    """Für die Sitzung, die daran arbeitet. Was sie daraus macht, entscheidet sie: Die Karte behält
    sie."""
    number, refusal = str(notice.number), notice.refusal
    if refusal is None:
        # Ohne die Antwort: Vielleicht steht sie noch da, und nur die Bedingung ist weg.
        return sentence("answers.granted_again", number=number, title=notice.title)
    answer = refusal.answer
    if len(answer) > IN_A_LETTER:
        cut = answer[:IN_A_LETTER].rstrip()
        answer = sentence("answers.cut", answer=cut, number=str(refusal.question))
    return sentence(
        "answers.revoked",
        number=number,
        title=notice.title,
        question=str(refusal.question),
        asks=refusal.asks,
        answer=sentence("answers.chosen" if refusal.chosen else "answers.own_words", answer=answer),
        only=answers_in(refusal.only),
    )
