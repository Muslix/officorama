"""Was in der Mediathek neu ist und was von einem Urteil bleibt, wenn sich die Datei ändert."""

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from officorama.mediathek.adapters.appraisal_files import AppraisalFiles
from officorama.mediathek.application.appraising import Appraisals
from officorama.mediathek.domain.library import Library, arranged
from officorama.mediathek.domain.media import Kind
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.verdicts import (
    MOST_EARLIER,
    REMEMBERED,
    Memo,
    News,
    NotOpenError,
    Opinion,
    Posted,
    Spot,
    StaleError,
    UnfitVerdictError,
    Verdict,
    Waiting,
    caught_up,
    delivered,
    file_stamp,
    first_look,
    judged,
    open_ones,
    returned,
    seen,
    sent,
    stamp_of,
    waiting,
)
from tests.unit.media import file
from tests.unit.offices import NOON

LIKED = Verdict(Opinion.LIKED, NOON)
CRANE = file("bilder/kran.png", 1)
CHANGE = Verdict(Opinion.CHANGE, NOON, "Dunkler", Spot(CRANE.id, 3, 4, b"png", file_stamp(CRANE)))
PLACE = "D:/Hafen"


def there(order: Order | None = None, *, complete: bool = True, **sizes: int) -> Library:
    """Je Name eine Datei in `bilder`; `tor__wav` heißt `tor.wav`. Verschiedene Größen sind
    verschiedene Fassungen."""
    files = [
        file(f"bilder/{name.replace('__', '.') if '__' in name else name + '.png'}", size)
        for name, size in sizes.items()
    ]
    return arranged(files, (), order or Order(), complete=complete)


def key(library: Library, name: str) -> str:
    return next(entry.id for entry in library.entries.values() if entry.name == name)


def news(memo: Memo, library: Library) -> dict[str, News]:
    notes = {entry.name: memo.notes[entry.id].novelty for entry in library.entries.values()}
    return {name: novelty.news for name, novelty in notes.items() if novelty}


def after(memo: Memo, library: Library, days: float = 0, order: Order | None = None) -> Memo:
    return caught_up(memo, library, order or Order(), NOON + timedelta(days=days))


def judge(memo: Memo, library: Library, name: str, verdict: Verdict | None) -> Memo:
    entry = library.entries[key(library, name)]
    return judged(memo, entry.id, stamp_of(entry), verdict)


def marks(memo: Memo, *keys: str) -> dict[str, str]:
    """Was die Seite mitschickt, die genau das zeigt."""
    verdicts = {each: memo.notes[each].verdict for each in keys}
    return {each: verdict.mark if verdict else "" for each, verdict in verdicts.items()}


def test_nothing_is_new_the_first_time() -> None:
    library = there(kran=1, tor=2)
    memo = first_look(library, Order())
    assert news(memo, library) == {}
    assert waiting(memo) is None
    assert after(memo, library) == memo


def test_what_came_or_changed_is_new_until_he_saw_exactly_that() -> None:
    memo = first_look(there(kran=1, tor=2), Order())
    library = there(kran=5, tor=2, mast=3)
    memo = after(memo, library)
    assert news(memo, library) == {"kran": News.CHANGED, "mast": News.NEW}
    crane, mast = key(library, "kran"), key(library, "mast")
    # Er sah noch die alte Fassung, während die neue schon da war.
    assert seen(memo, {crane: "alt"}) == memo
    looked = seen(memo, {crane: stamp_of(library.entries[crane])})
    assert news(looked, library) == {"mast": News.NEW}
    # Was er noch nie sah, bleibt neu, auch wenn es sich weiter ändert, und seit damals.
    again = there(kran=5, tor=2, mast=4)
    later = after(looked, again, 1)
    assert news(later, again) == {"mast": News.NEW}
    novelty = later.notes[mast].novelty
    assert novelty
    assert novelty.since == NOON


def test_the_line_counts_by_kind_and_says_since_when() -> None:
    memo = first_look(there(kran=1), Order())
    memo = after(memo, there(kran=1, mast=2, tor__wav=3), 1)
    memo = after(memo, there(kran=1, mast=2, tor__wav=3, fahrt__mp4=4), 2)
    assert waiting(memo) == Waiting(1, 1, 1, NOON + timedelta(days=1))


def test_a_change_opens_the_verdict_again_and_keeps_the_old_one() -> None:
    library = there(kran=1)
    memo = judge(first_look(library, Order()), library, "kran", CHANGE)
    crane = key(library, "kran")
    memo = sent(memo, open_ones(memo, marks(memo, crane)), NOON)
    changed = there(kran=2)
    note = after(memo, changed).notes[crane]
    assert note.verdict is None
    [old] = note.earlier
    assert (old.words, old.sent) == ("Dunkler", NOON)
    assert old.spot
    assert old.spot.picture == b""


def test_a_verdict_never_sent_stays_as_history_too() -> None:
    library = there(kran=1)
    memo = judge(first_look(library, Order()), library, "kran", LIKED)
    note = after(memo, there(kran=2)).notes[key(library, "kran")]
    assert (note.verdict, note.earlier) == (None, (LIKED,))


def test_history_does_not_grow_forever() -> None:
    memo = first_look(there(kran=0), Order())
    for size in range(MOST_EARLIER + 3):
        library = there(kran=size)
        memo = judge(after(memo, library), library, "kran", LIKED)
    assert len(memo.notes[key(there(kran=0), "kran")].earlier) == MOST_EARLIER


def test_a_renamed_file_brings_its_verdict_along() -> None:
    library = there(kran=1, tor=2)
    memo = judge(first_look(library, Order()), library, "kran", LIKED)
    renamed = there(portalkran=1, tor=2)
    memo = after(memo, renamed)
    assert news(memo, renamed) == {}
    assert memo.notes[key(renamed, "portalkran")].verdict == LIKED
    assert key(library, "kran") not in memo.notes


def rover(*names: str, sizes: tuple[int, ...] = (1, 2)) -> Library:
    """Ein Sprite aus mehreren Bildern."""
    pairs = zip(names, sizes, strict=True)
    files = [file(f"bilder/rover/{name}.png", size) for name, size in pairs]
    return arranged(files, [file("bilder/rover/rover.json", 9)], Order())


def spotted(library: Library, name: str) -> tuple[Memo, Verdict]:
    """Der Nutzer zeigt auf eine Stelle in dieser Datei."""
    [entry] = library.entries.values()
    [shown] = [each.file for each in entry.members if each.file.name == f"{name}.png"]
    wish = replace(CHANGE, spot=Spot(shown.id, 3, 4, b"png", file_stamp(shown)))
    return judge(first_look(library, Order()), library, entry.name, wish), wish


def test_the_spot_follows_its_file_to_a_new_name() -> None:
    memo, wish = spotted(rover("body_color", "walk_color"), "walk_color")
    renamed = rover("body_color", "run_color")
    [entry] = renamed.entries.values()
    memo = after(memo, renamed)
    now = memo.notes[entry.id].verdict
    assert now
    assert now.spot
    assert renamed.files[now.spot.file].name == "run_color.png"
    # Umbenannt ist nicht neu beurteilt: Was er kopiert hat, darf er noch abhaken.
    assert open_ones(memo, {entry.id: wish.mark}) == {entry.id: now}
    # Nur andere Worte: Der Ausschnitt bleibt.
    other = replace(now, words="Heller", spot=replace(now.spot, picture=b""))
    changed = judge(memo, renamed, "rover", other).notes[entry.id].verdict
    assert changed
    assert changed.spot == now.spot


def test_two_files_that_swap_their_names_keep_the_spot_on_the_right_one() -> None:
    memo, _ = spotted(rover("body_color", "walk_color"), "walk_color")
    swapped = rover("body_color", "walk_color", sizes=(2, 1))
    [entry] = swapped.entries.values()
    now = after(memo, swapped).notes[entry.id].verdict
    assert now
    assert now.spot
    assert swapped.files[now.spot.file].name == "body_color.png"


def test_a_spot_that_could_be_on_either_file_is_open_again() -> None:
    memo, _ = spotted(rover("body_color", "walk_color", sizes=(1, 1)), "walk_color")
    renamed = rover("body_color", "run_color", sizes=(1, 1))
    memo = after(memo, renamed)
    [entry] = renamed.entries.values()
    note = memo.notes[entry.id]
    assert (note.verdict, news(memo, renamed)) == (None, {"rover": News.CHANGED})
    [old] = note.earlier
    assert old.words == "Dunkler"


def test_two_that_look_alike_are_not_guessed_at() -> None:
    memo = first_look(there(kran=1), Order())
    copies = there(mast=1, bug=1)
    assert news(after(memo, copies), copies) == {"mast": News.NEW, "bug": News.NEW}


def test_a_deleted_file_no_longer_counts_and_is_forgotten_after_a_month() -> None:
    old = there(kran=1, tor=2)
    memo = after(first_look(there(tor=2), Order()), old)
    memo = judge(memo, old, "kran", LIKED)
    crane = key(old, "kran")
    gone = after(memo, there(tor=2), 1)
    assert waiting(gone) is None
    assert not gone.notes[crane].open
    with pytest.raises(NotOpenError):
        open_ones(gone, marks(gone, crane))
    with pytest.raises(StaleError):
        judge(gone, old, "kran", None)
    back = after(gone, old, 2)
    assert back.notes[crane].open
    assert back.notes[crane].gone is None
    month = 1 + REMEMBERED.days
    assert crane in after(gone, there(tor=2), month - 0.1).notes
    assert crane not in after(gone, there(tor=2), month).notes


def test_an_incomplete_list_proves_nothing_gone() -> None:
    memo = first_look(there(kran=1, tor=2), Order())
    some = there(tor=2, complete=False)
    assert after(memo, some).notes[key(there(kran=1), "kran")].gone is None


def test_a_folder_he_just_took_in_or_shows_again_is_not_news() -> None:
    start, order = there(kran=1), Order()
    memo = first_look(start, order)
    files = [file("bilder/kran.png", 1), file("D:/Filme/fahrt.mp4", 2)]
    wider = order.add("D:/Filme")
    away = arranged(files[:1], (), wider, missing=["D:/Filme"])
    memo = after(memo, away, order=wider)
    assert memo.added == ()
    library = arranged(files, (), wider)
    memo = after(memo, library, order=wider)
    assert news(memo, library) == {}
    # Ab jetzt schon.
    more = arranged([*files, file("D:/Filme/ende.mp4", 3)], (), wider)
    assert news(after(memo, more, order=wider), more) == {"ende": News.NEW}

    hiding = order.hide("bilder")
    hidden = after(first_look(arranged((), (), hiding), hiding), start, order=order)
    assert news(hidden, start) == {}


def test_the_same_verdict_again_changes_nothing() -> None:
    library = there(kran=1)
    memo = judge(first_look(library, Order()), library, "kran", CHANGE)
    assert judge(memo, library, "kran", replace(CHANGE, at=NOON + timedelta(1))) == memo
    crane = key(library, "kran")
    done = sent(memo, open_ones(memo, marks(memo, crane)), NOON)
    assert judge(done, library, "kran", CHANGE) == done
    with pytest.raises(NotOpenError):
        open_ones(done, marks(done, crane))


def test_a_new_mind_replaces_what_nobody_saw_and_keeps_what_was_sent() -> None:
    library = there(kran=1)
    crane = key(library, "kran")
    memo = judge(first_look(library, Order()), library, "kran", CHANGE)
    other = judge(memo, library, "kran", LIKED)
    assert (other.notes[crane].verdict, other.notes[crane].earlier) == (LIKED, ())
    assert judge(other, library, "kran", None).notes[crane].verdict is None
    done = sent(other, open_ones(other, marks(other, crane)), NOON)
    back = judge(done, library, "kran", None).notes[crane]
    assert (back.verdict, len(back.earlier)) == (None, 1)


def test_a_wish_needs_words_or_a_spot() -> None:
    library = there(kran=1)
    memo = first_look(library, Order())
    for fits in (replace(CHANGE, words=""), replace(CHANGE, spot=None)):
        assert judge(memo, library, "kran", fits).notes[key(library, "kran")].open
    with pytest.raises(UnfitVerdictError):
        judge(memo, library, "kran", replace(CHANGE, words="", spot=None))


def test_what_went_out_is_noted_even_if_he_changed_his_mind_meanwhile() -> None:
    library = there(kran=1)
    crane = key(library, "kran")
    memo = judge(first_look(library, Order()), library, "kran", CHANGE)
    going = open_ones(memo, marks(memo, crane))
    memo = sent(judge(memo, library, "kran", LIKED), going, NOON)
    note = memo.notes[crane]
    assert note.verdict == LIKED
    assert [each.sent for each in note.earlier] == [NOON]


def test_only_the_verdict_he_has_before_him_goes_out() -> None:
    library = there(kran=1)
    memo = judge(first_look(library, Order()), library, "kran", LIKED)
    copied = marks(memo, key(library, "kran"))
    memo = judge(memo, library, "kran", CHANGE)
    with pytest.raises(NotOpenError):
        open_ones(memo, copied)
    # Auch wer zu demselben Urteil zurückkehrt, hat neu geurteilt.
    memo = judge(memo, library, "kran", replace(LIKED, at=NOON + timedelta(seconds=1)))
    with pytest.raises(NotOpenError):
        open_ones(memo, copied)


def test_only_open_ones_go_out() -> None:
    library = there(kran=1, tor=2)
    memo = judge(first_look(library, Order()), library, "kran", LIKED)
    crane, gate = key(library, "kran"), key(library, "tor")
    good = marks(memo, crane)
    assert open_ones(memo, good) == {crane: LIKED}
    for wanted in ({}, {gate: ""}, good | {gate: ""}, {"fremd": LIKED.mark}):
        with pytest.raises(NotOpenError):
            open_ones(memo, wanted)


BY_POST = Posted("k-1", "7")


def on_its_way(verdict: Verdict = CHANGE) -> tuple[Memo, Library, str]:
    """Ein Urteil, dessen Nachricht noch im Briefkasten wartet."""
    library = there(kran=1)
    crane = key(library, "kran")
    memo = judge(first_look(library, Order()), library, "kran", verdict)
    return sent(memo, open_ones(memo, marks(memo, crane)), NOON, BY_POST), library, crane


def test_a_letter_nobody_got_opens_its_verdict_again_with_the_picture() -> None:
    memo, _, crane = on_its_way()
    assert memo.awaited == {BY_POST}
    assert not memo.notes[crane].open
    assert returned(memo, {Posted("k-1", "8"), Posted("k-2", "7")}) == memo
    back = returned(memo, {BY_POST})
    assert back.notes[crane].verdict == CHANGE
    assert back.notes[crane].open
    assert back.awaited == frozenset()


def test_a_letter_that_arrived_never_opens_anything_again() -> None:
    memo, _, crane = on_its_way()
    there_now = delivered(memo, {BY_POST})
    verdict = there_now.notes[crane].verdict
    assert verdict
    assert verdict.spot
    assert (verdict.sent, verdict.spot.picture) == (NOON, b"")
    assert returned(there_now, {BY_POST}) == there_now
    # Für den Nutzer sieht beides gleich aus.
    assert there_now.mark == memo.mark


def test_a_newer_verdict_stays_when_the_old_letter_comes_back() -> None:
    memo, library, crane = on_its_way()
    memo = returned(judge(memo, library, "kran", LIKED), {BY_POST})
    note = memo.notes[crane]
    assert note.verdict == LIKED
    # Den alten Wunsch hat niemand bekommen, und das steht auch da.
    assert [(each.words, each.sent) for each in note.earlier] == [("Dunkler", None)]


def test_a_changed_file_stays_open_when_its_letter_comes_back() -> None:
    memo, _, crane = on_its_way()
    note = returned(after(memo, there(kran=2)), {BY_POST}).notes[crane]
    assert (note.verdict, [each.sent for each in note.earlier]) == (None, [None])


def test_the_mark_changes_only_with_what_the_page_shows() -> None:
    library = there(kran=1)
    memo = first_look(library, Order())
    assert first_look(there(tor=2), Order()).mark == memo.mark
    assert judge(memo, library, "kran", LIKED).mark != memo.mark


class Shelf:
    """Eine Mediathek, deren Urteile in einer echten Datei stehen."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.works = True
        self.library = there(kran=1)
        self.fresh()

    def fresh(self) -> None:
        """Wie nach einem Neustart."""
        self.appraisals = Appraisals(AppraisalFiles(self.folder, self.replace), lambda: NOON)

    def replace(self, one: Path, other: Path) -> None:
        if not self.works:
            raise PermissionError
        one.replace(other)

    def look(self, *, opened: bool = True) -> Memo | None:
        return self.appraisals.look(PLACE, lambda: self.library, Order(), opened=opened)[1]

    def judge(self, verdict: Verdict | None) -> None:
        entry = next(iter(self.library.entries.values()))
        self.appraisals.judge(PLACE, entry.id, stamp_of(entry), verdict)

    @property
    def path(self) -> Path:
        [path] = self.folder.glob("*.json")
        return path


@pytest.fixture
def shelf(tmp_path: Path) -> Shelf:
    return Shelf(tmp_path / "ansehen")


def test_nothing_is_remembered_before_he_looks(shelf: Shelf) -> None:
    assert shelf.look(opened=False) is None
    assert not shelf.appraisals.known(PLACE)
    assert shelf.appraisals.waiting(PLACE) is None
    assert not shelf.folder.exists()
    shelf.look()
    assert shelf.appraisals.known(PLACE)


def test_everything_survives_a_restart(shelf: Shelf) -> None:
    shelf.look()
    shelf.library = there(kran=1, mast=2)
    shelf.look()
    shelf.judge(CHANGE)
    before = shelf.appraisals.memo(PLACE)
    shelf.appraisals.sent(
        PLACE, open_ones(before, marks(before, key(shelf.library, "kran"))), BY_POST
    )
    shelf.judge(LIKED)
    shelf.library = there(mast=2)
    shelf.look()
    before = shelf.appraisals.memo(PLACE)
    shelf.fresh()
    assert shelf.appraisals.memo(PLACE) == before
    assert shelf.appraisals.awaited() == {BY_POST}
    assert shelf.appraisals.waiting(PLACE) == Waiting(1, 0, 0, NOON)
    shelf.fresh()
    assert shelf.appraisals.known("d:\\hafen")


def test_the_picture_of_an_open_spot_survives_too(shelf: Shelf) -> None:
    shelf.look()
    shelf.judge(CHANGE)
    shelf.fresh()
    [note] = shelf.appraisals.memo(PLACE).notes.values()
    assert note.verdict == CHANGE


def test_what_cannot_be_saved_is_refused_or_tried_again(
    shelf: Shelf, caplog: pytest.LogCaptureFixture
) -> None:
    shelf.look()
    before = shelf.appraisals.memo(PLACE)
    shelf.works = False
    with pytest.raises(PermissionError):
        shelf.judge(LIKED)
    assert shelf.appraisals.memo(PLACE) == before
    shelf.library = there(kran=1, mast=2)
    with caplog.at_level(logging.WARNING):
        shelf.look()
        shelf.appraisals.seen(PLACE, {key: note.stamp for key, note in before.notes.items()})
        shelf.look()
    assert len(caplog.records) == 1
    shelf.works = True
    shelf.look()
    after = shelf.appraisals.memo(PLACE)
    shelf.fresh()
    assert shelf.appraisals.memo(PLACE) == after
    new = {key: note.stamp for key, note in after.notes.items()}
    shelf.appraisals.seen(PLACE, new)
    assert shelf.appraisals.waiting(PLACE) is None


def test_a_broken_file_is_kept_aside(shelf: Shelf) -> None:
    shelf.look()
    path = shelf.path
    path.write_text("{", encoding="utf-8")
    shelf.fresh()
    assert not shelf.appraisals.known(PLACE)
    assert path.with_suffix(".defekt.json").read_text(encoding="utf-8") == "{"


def test_as_long_as_the_file_is_unreadable_nothing_is_news(
    shelf: Shelf, monkeypatch: pytest.MonkeyPatch
) -> None:
    shelf.look()
    shelf.fresh()
    read: Callable[[Path], bytes] = Path.read_bytes

    def locked(_: Path) -> bytes:
        raise PermissionError

    monkeypatch.setattr(Path, "read_bytes", locked)
    assert shelf.look() is None
    monkeypatch.setattr(Path, "read_bytes", read)
    assert shelf.look() is not None


def test_a_picture_that_turns_out_to_move_keeps_its_verdict_and_stays_seen() -> None:
    still = there(kran=1)
    memo = judge(first_look(still, Order()), still, "kran", CHANGE)
    moving = still.with_moving({CRANE})
    [entry] = moving.entries.values()
    assert entry.kind is Kind.FILM
    assert after(memo, moving) == memo


def test_news_count_as_what_they_are_now() -> None:
    still = there(kran=1)
    memo = after(first_look(Library(), Order()), still)
    assert waiting(memo) == Waiting(1, 0, 0, NOON)
    memo = after(memo, still.with_moving({CRANE}), 1)
    assert waiting(memo) == Waiting(0, 0, 1, NOON)


def test_a_sprite_counts_as_a_picture() -> None:
    files = [file("bilder/rover_color.png")]
    library = arranged(files, [file("bilder/rover.json")], Order())
    [entry] = library.entries.values()
    assert entry.kind is Kind.SPRITE
    memo = after(first_look(Library(), Order()), library)
    assert waiting(memo) == Waiting(1, 0, 0, NOON)
