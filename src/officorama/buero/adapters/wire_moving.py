"""Die Vorschau beim Übernehmen als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from collections.abc import Iterable

from officorama.board.domain.card import Card, Question
from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.moving import MovedIn, MovePreview, Prepared
from officorama.buero.domain.moving import Doubt, Moved
from officorama.shared.language import Say
from officorama.team.domain.inventory import Passage


def move_as_json(preview: MovePreview, say: Say) -> Json:
    move = preview.move
    return {
        "pruefsumme": preview.seen.checksum,
        "aenderung": preview.seen.change,
        "karten": [_card(each, say) for each in move.cards],
        "fragen": [_question(each, say) for each in move.questions],
        "wissen": [
            {"art": each.draft.kind.value, "titel": each.draft.title} for each in preview.insights
        ],
        "bleibt": [_passage(each) for each in move.stays],
        "gezaehlt": move.counted or None,
        "faellt_weg": [
            {
                "nummer": item.number,
                "bisher": item.known_as or None,
                "titel": item.texts.title if isinstance(item, Card) else item.text,
            }
            for item in move.leaves
        ],
    }


def moved_in_as_json(moved: MovedIn, say: Say) -> Json:
    letter = prepared_as_json(moved.letter) if moved.letter else {"nachricht": None, "datei": None}
    return {**letter, "hinweis": say(moved.missing) if moved.missing else None}


def prepared_as_json(prepared: Prepared) -> Json:
    return {"nachricht": prepared.letter, "datei": prepared.sheet}


def _card(moved: Moved[Card], say: Say) -> Json:
    card = moved.item
    return _moved(moved, say) | {
        "titel": card.texts.title,
        "beschreibung": card.texts.description,
        "fertig_wenn": card.texts.done_when,
        "spalte": card.column.value,
        "fuer": card.meant_for.name if card.meant_for else None,
        "hat": card.holder.name if card.holder else None,
        "braucht": moved.needs,
    }


def _question(moved: Moved[Question], say: Say) -> Json:
    question = moved.item
    return _moved(moved, say) | {
        "titel": question.text,
        "beschreibung": question.background,
        "antworten": list(question.answers),
        "empfehlung": question.recommendation or None,
    }


def _moved(moved: Moved[Card] | Moved[Question], say: Say) -> Json:
    return {
        "kennung": moved.key,
        "nummer": moved.item.number,
        "bisher": moved.item.known_as or None,
        "neu": moved.is_new,
        "zweifel": _doubts(moved.doubts, say),
        "absaetze": [_passage(each) for each in moved.passages],
    }


def _doubts(doubts: Iterable[Doubt], say: Say) -> list[Json]:
    return [{"an": aspect.value, "text": say(words)} for aspect, words in doubts]


def _passage(passage: Passage) -> Json:
    return {
        "id": passage.key,
        "text": passage.text or passage.title,
        "unter": list(passage.under),
        "sicher": passage.sure,
    }
