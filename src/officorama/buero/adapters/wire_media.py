"""Die Mediathek als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from collections.abc import Iterable
from datetime import UTC, datetime

from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.showing import Former, Look
from officorama.mediathek.domain.bundles import LAYERS, Entry, Member
from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.glance import Glance
from officorama.mediathek.domain.library import Library, Shelf
from officorama.mediathek.domain.media import identifier
from officorama.mediathek.domain.order import Group
from officorama.mediathek.domain.scenes import Part, Scenes
from officorama.mediathek.domain.sprites import Flaw, Sheet, Sprite, Trouble
from officorama.mediathek.domain.verdicts import Memo, Note, Verdict, stamp_of
from officorama.shared.language import Say, Sentence, sentence
from officorama.shared.texts import mended


def mark_of(library: Library, memo: Memo) -> str:
    """Auch ein Urteil aus einem anderen Fenster ändert, was die Seite zeigt."""
    return f"{library.mark}-{memo.mark}"


def library_as_json(library: Library, memo: Memo, say: Say) -> Json:
    return {
        "stand": mark_of(library, memo),
        "vollstaendig": library.complete,
        "gruppen": [_shelf(shelf, memo, say) for shelf in library.shelves],
        "ausgeblendet": [_group(group, say) for group in library.hidden],
        "fehlt": [_group(group, say) for group in library.missing],
    }


def glance_as_json(glance: Glance) -> Json:
    return {
        "bilder": glance.pictures,
        "klaenge": glance.sounds,
        "filme": glance.films,
        "neueste": [
            {
                "id": entry.id,
                "name": mended(entry.name),
                "art": entry.kind.value,
                "geaendert": _time(entry.changed_ns),
                "beschrieben": _described(entry),
                "datei": _member(entry.members[0]),
            }
            for entry in glance.newest
        ],
    }


def look_as_json(look: Look, earlier: Iterable[Verdict], say: Say) -> Json:
    details = look.details
    entry, made, credit = details.entry, details.made, details.credit
    return {
        "id": entry.id,
        "name": mended(entry.name),
        "art": entry.kind.value,
        "gruppe": _name(look.group, say),
        "dateien": [
            {"id": file.id, "pfad": mended(file.path)}
            | _measure(details.measures.get(file.id, Measure()))
            for file in (member.file for member in entry.members)
        ],
        "commit": made
        and {
            "id": made.commit,
            "titel": mended(made.title),
            "zeit": _moment(made.at),
            "person": look.person and look.person.id,
            "rolle": look.role and look.role.name,
        },
        "uncommittet": details.uncommitted,
        "quelle": credit and credit.source,
        "lizenz": credit and credit.licence,
        "frueher": [_verdict(each) for each in earlier],
    }


def sprite_as_json(sprite: Sprite, say: Say, own: Iterable[Member] = ()) -> Json:
    """`own` sind Dateien, die die Seite noch nicht aus der Liste kennt."""
    return {
        "grund": sprite.trouble and say(_why(sprite.trouble)),
        "hinweis": say(sentence("media.sprite_without_rest", name=mended(sprite.rest.name)))
        if sprite.rest and sprite.without_rest
        else None,
        "boegen": [_sheet(sheet, say) for sheet in sprite.sheets],
        "dateien": [
            _member(member) for member in (*own, *(sprite.rest.members if sprite.rest else ()))
        ],
    }


def former_as_json(former: Former) -> Json:
    version = former.version
    return {
        "id": version.commit,
        "branch": version.branch and mended(version.branch),
        "datei": identifier(version.path),
        "titel": mended(version.made.title),
        "zeit": _moment(version.made.at),
        "person": former.person and former.person.id,
        "rolle": former.role and former.role.name,
    }


def _sheet(sheet: Sheet, say: Say) -> Json:
    return _drawn(sheet) | {
        "name": mended(sheet.name),
        "grund": sheet.trouble and say(_why(sheet.trouble)),
        "darueber": sheet.on_top,
        "szenen": sheet.scenes and _scenes(sheet.scenes, sheet.states),
    }


def _drawn(sheet: Sheet) -> Json:
    return {
        "ebenen": {
            layer: file.id if (file := sheet.layers.get(layer)) else None for layer in LAYERS
        },
        "zelle": list(sheet.cell),
        "fuss": list(sheet.pivot),
        "achsen": [
            {"name": mended(axis.name), "bilder": list(axis.offsets)} for axis in sheet.axes
        ],
        "ablauf": sheet.flow
        and {
            "bilder": list(sheet.flow.offsets),
            "fps": sheet.flow.fps,
            "schleife": sheet.flow.loop,
        },
        "bilder": [[list(cell) for cell in picture] for picture in sheet.pictures],
    }


def _scenes(scenes: Scenes, states: Sheet | None) -> Json:
    return {
        "leerlauf": [_part(part) for part in scenes.clips],
        "stufen": [
            {
                "ab": stage.at,
                "einstieg": stage.intro and _part(stage.intro),
                "schleifen": [_part(part) for part in stage.loops],
                "szenen": [_part(part) for part in stage.scenes],
                "einlagen": [_part(part) for part in stage.gags],
            }
            for stage in scenes.stages
        ],
        "zustaende": states and _drawn(states),
    }


def _part(part: Part) -> Json:
    return {
        "von": part.start,
        "bilder": part.frames,
        "zustand": part.state,
        "gewicht": part.weight,
        "wiederholen": part.repeat,
        "pause": list(part.hold),
        "klaenge": [{"bild": frame, "name": mended(name)} for frame, name in part.sounds],
    }


_REASONS = {
    Flaw.UNREADABLE: "media.sprite_unreadable",
    Flaw.NO_SHEETS: "media.sprite_no_sheets",
    Flaw.SCENES: "media.sprite_scenes",
    Flaw.UNCLEAR: "media.sprite_unclear",
    Flaw.NO_PICTURE: "media.sprite_no_picture",
    Flaw.MISMATCH: "media.sprite_mismatch",
}


def _why(trouble: Trouble) -> Sentence:
    return sentence(
        _REASONS[trouble.flaw],
        file=mended(trouble.file),
        width=trouble.actual[0],
        height=trouble.actual[1],
        wanted_width=trouble.wanted[0],
        wanted_height=trouble.wanted[1],
    )


def _shelf(shelf: Shelf, memo: Memo, say: Say) -> Json:
    return _group(shelf.group, say) | {
        "eintraege": [_entry(entry, shelf.group, memo) for entry in shelf.entries]
    }


def _group(group: Group, say: Say) -> Json:
    return {
        "id": group.id,
        "name": _name(group, say),
        "ordner": mended(group.folder),
        "dazu": group.added,
    }


def _name(group: Group, say: Say) -> str:
    return mended(group.name) or say(sentence("media.root"))


def _entry(entry: Entry, group: Group, memo: Memo) -> Json:
    note = memo.notes.get(entry.id) or Note(stamp_of(entry))
    return {
        "id": entry.id,
        "name": mended(entry.name),
        "art": entry.kind.value,
        "ordner": mended(entry.folder[len(group.folder) :].strip("/")),
        "neben": entry.belongs_to,
        "groesse": entry.size,
        "geaendert": _time(entry.changed_ns),
        "beschreibung": entry.description and entry.description.id,
        "beschrieben": _described(entry),
        "dateien": [_member(member) for member in entry.members],
        "stempel": note.stamp,
        "neu": note.novelty and note.novelty.news.value,
        "urteil": note.verdict and _verdict(note.verdict),
    }


def _verdict(verdict: Verdict) -> Json:
    spot = verdict.spot
    return {
        "art": verdict.opinion.value,
        "text": mended(verdict.words),
        "stelle": spot and {"datei": spot.file, "x": spot.x, "y": spot.y},
        "zeit": _moment(verdict.at),
        "marke": verdict.mark,
        "abgeschickt": verdict.sent and _moment(verdict.sent),
    }


def _described(entry: Entry) -> str | None:
    at = entry.described_ns
    return None if at is None else _time(at)


def _member(member: Member) -> Json:
    return {
        "id": member.file.id,
        "name": mended(member.file.name),
        "bogen": mended(member.sheet),
        "ebene": member.layer,
        "variante": member.variant,
        "groesse": member.file.size,
        "geaendert": _time(member.file.changed_ns),
    }


def _measure(measure: Measure) -> Json:
    return {"breite": measure.width, "hoehe": measure.height, "dauer": measure.seconds}


def _time(nanoseconds: int) -> str:
    return _moment(datetime.fromtimestamp(nanoseconds / 1e9, UTC))


def _moment(at: datetime) -> str:
    return at.astimezone().isoformat(timespec="seconds")
