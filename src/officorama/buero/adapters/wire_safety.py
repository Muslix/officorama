"""Sicherungen als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from collections.abc import Callable, Mapping

from officorama.board.application.safekeeping import Preview, Whole
from officorama.board.domain.backups import Backup, Change
from officorama.board.domain.card import Card, Item, Question
from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.securing import Vaults
from officorama.shared.language import Say, Sentence


def vaults_as_json(vaults: Vaults, say: Say) -> Json:
    def said(problem: Sentence | None) -> str | None:
        return say(problem) if problem else None

    last = vaults.standing.last
    return {
        "ordner": vaults.folder,
        "gewaehlt": vaults.chosen,
        "selbes_laufwerk": vaults.same_drive,
        "zuletzt": last.isoformat() if last else None,
        "hinweis": said(vaults.standing.problem),
        "sicherungen": [_backup(backup) for backup in vaults.kept],
        "kopie": vaults.copy,
        "kopie_hinweis": said(vaults.copy_problem),
    }


def preview_as_json(preview: Preview, name_of: Callable[[str], str | None]) -> Json:
    return _backup(preview.backup) | {
        "aenderung": preview.change,
        "aendert": [_change(change) for change in preview.back.changes],
        "bleibt": list(preview.back.left_out),
        "verlauf": preview.back.added,
        "datei_gilt": preview.back.to_file,
        "danach_leer": not preview.back.in_sight,
        "bueros": _offices(preview.everything, name_of),
    }


def _backup(backup: Backup) -> Json:
    return {
        "name": backup.name,
        "zeit": backup.at.isoformat(),
        "anlass": backup.occasion.value,
        "beiseite": backup.aside,
    }


def _change(change: Change) -> Json:
    then, columns = change.then, change.columns
    kind, title = _kind_and_title(then)
    return {
        "nummer": then.number,
        "art": kind,
        "titel": title,
        "was": change.fate.value,
        "worin": [aspect.value for aspect in change.aspects],
        "von": columns[0].value if columns else None,
        "nach": columns[1].value if columns else None,
    }


def _kind_and_title(item: Item) -> tuple[str, str]:
    if isinstance(item, Card):
        return "karte", item.texts.title
    if isinstance(item, Question):
        return "frage", item.text  # kein Text: ein Wert der Schnittstelle.
    return "wissen", item.title


def _offices(
    everything: Mapping[str, Whole] | None, name_of: Callable[[str], str | None]
) -> list[Json] | None:
    if everything is None:
        return None
    return [
        {
            "id": office,
            "name": name_of(office),
            "karten": sum(not card.hidden for card in whole.contents.cards.values()),
            "fragen": sum(not question.hidden for question in whole.contents.questions.values()),
            "wissen": sum(not insight.hidden for insight in whole.contents.insights.values()),
            "uebergaben": whole.handovers,
        }
        for office, whole in everything.items()
    ]
