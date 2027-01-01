"""Die Merge-Schlange, wie sie im Stand steht (docs/spec.md, Abschnitt 5)."""

from typing import Any

from officorama.buero.domain.merging import Stop
from officorama.buero.domain.queue import Queue, Running
from officorama.shared.language import Say, Sentence, in_words, sentence


def queue_as_json(queue: Queue, say: Say) -> dict[str, Any]:
    return {
        "von_selbst": queue.on,
        "halt": queue.stop.value if queue.stop else None,
        "satz": say(_why(queue.stop, queue.stopped_at)) if queue.stop else None,
        "bei": queue.stopped_at,
        "laeuft": _running(queue.running) if queue.running else None,
        "wartet": [
            {
                "karte": each.number,
                "titel": each.title,
                "branch": each.branch,
                "fehlt": in_words(each.missing, say) if each.missing else None,
            }
            for each in queue.waiting
        ],
        "dauerte": None if queue.lasted is None else round(queue.lasted),
    }


def _running(running: Running) -> dict[str, Any]:
    return {
        "karte": running.number,
        "titel": running.title,
        "branch": running.branch,
        "schritt": running.stage.value,
        "seit": running.since.isoformat(),
        "von_selbst": running.alone,
    }


def _why(stop: Stop, card: int | None) -> Sentence:
    match stop:
        case Stop.BY_HAND:
            return sentence("queue.halt_by_hand")
        case Stop.MAIN_RED:
            return sentence("queue.halt_main_red", number=str(card))
        case Stop.REFUSED:
            return sentence("queue.halt_refused", number=str(card))
        case Stop.PROTECTED:
            return sentence("queue.halt_protected")
        case Stop.EVENING:
            return sentence("queue.halt_evening")
        case _:  # Hold
            return sentence("queue.halt_hold")
