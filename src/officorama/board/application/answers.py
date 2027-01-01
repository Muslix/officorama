"""Was eine Sitzung von der Antwort des Nutzers liest."""

from officorama.board.domain.card import Card, Question
from officorama.board.domain.commission import Commission
from officorama.board.domain.delivery import Stand
from officorama.board.domain.replies import Reply
from officorama.shared.language import Sentence, Value, sentence

IN_A_LETTER = 2_000
"""So viele Zeichen einer Antwort stehen im Brief. Mehr als 8.000 trüge der Briefkasten nicht."""
FIRST = 2
"""Die Fassung einer Frage nach der ersten Antwort."""


def letter(reply: Reply) -> Sentence:
    """Für die Sitzung, die damit weiterarbeitet. Nichts darin geht über seine Antwort hinaus."""
    question = reply.question
    key = "answers.letter_changed" if question.version > FIRST else "answers.letter"
    reason = sentence("answers.reason", reason=reply.reason) if reply.reason else ""
    return sentence(key, **_asked(reply), answer=_said(question), reason=reason)


def note_to_asker(reply: Reply) -> Sentence:
    """Ein Hinweis für jemanden, der für andere gefragt hat. Ihn soll er nicht wecken."""
    delivery = reply.delivery
    who = delivery.to.role or delivery.to.name if delivery.to else reply.wanted.name
    where = {
        Stand.WAITING: "answers.waits_for",
        Stand.BLOCKED: "answers.cannot_reach",
    }.get(delivery.stand, "answers.has_it")
    return sentence(
        "answers.to_asker",
        **_asked(reply),
        answer=_said(reply.question),
        where=sentence(where, who=who),
    )


def _asked(reply: Reply) -> dict[str, Value]:
    question = reply.question
    card = (
        sentence("answers.about_card", card=str(question.card), title=reply.title)
        if question.card is not None
        else ""
    )
    return {"number": str(question.number), "card": card, "question": question.text}


def _said(question: Question) -> Sentence:
    """Ob er etwas ausgewählt oder selbst geschrieben hat."""
    chosen = question.answer in question.answers
    answer = shortened(question, IN_A_LETTER)
    return sentence("answers.chosen" if chosen else "answers.own_words", answer=answer)


def idea_letter(card: Card, remark: str) -> Sentence:
    """Für die Leitung, wenn der Nutzer aus einer Idee eine Aufgabe macht."""
    number, title, remark = str(card.number), card.texts.title, " ".join(remark.split())
    if not remark:
        return sentence("ideas.letter", number=number, title=title)
    said = remark
    if len(remark) > IN_A_LETTER:
        cut = remark[:IN_A_LETTER].rstrip()
        said = sentence("answers.cut", answer=cut, number=number)
    return sentence("ideas.letter_remark", number=number, title=title, remark=said)


def idea_back_letter(card: Card) -> Sentence:
    return sentence("ideas.letter_back", number=str(card.number), title=card.texts.title)


def commission_letter(commission: Commission) -> Sentence:
    """Für die Leitung, wenn der Nutzer etwas in Auftrag gibt."""
    number, text = str(commission.number), commission.text
    said: str | Sentence = text
    if len(text) > IN_A_LETTER:
        said = sentence("commissions.cut", text=text[:IN_A_LETTER].rstrip(), number=number)
    return sentence("commissions.letter", number=number, text=said)


def commission_back_letter(number: int) -> Sentence:
    return sentence("commissions.letter_back", number=str(number))


def shortened(question: Question, limit: int) -> str | Sentence:
    """Gekürzt wird sichtbar: Dann steht dabei, wo die Antwort ganz steht."""
    answer = question.answer or ""
    if len(answer) <= limit:
        return answer
    cut = answer[:limit].rstrip()
    return sentence("answers.cut", answer=cut, number=str(question.number))
