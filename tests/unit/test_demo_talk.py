"""Die Gespräche der Vorführung verhalten sich wie die am echten PC (tests/unit/test_talk.py)."""

import pytest

from officorama.buero.adapters.demo import SCRIPT, Day, demo
from officorama.buero.adapters.demo_script import load_script
from officorama.buero.adapters.demo_talk import ON_A_PAGE, REPLY
from officorama.buero.domain.events import USER
from officorama.buero.domain.readings import Person
from officorama.buero.ports.talks import Talks
from officorama.sitzungen.domain.talk import PartKind, TalkPage
from tests.unit.language import said

LEAD, TESTER = "mondhafen-leitung", "mondhafen-tester"


class Office:
    """Die laufende Vorführung mit gestellter Uhr."""

    def __init__(self, second: float) -> None:
        self.second = second
        self.sources, _ = demo(clock=lambda: self.second - 0.0)
        self.start, self.second = second, second

    @property
    def talks(self) -> Talks:
        assert self.sources.talks
        return self.sources.talks

    def person(self, wanted: str = LEAD) -> Person:
        return next(each for each in self.sources.people.read().value if each.id == wanted)


@pytest.fixture
def office() -> Office:
    office = Office(0)
    office.second = 60
    return office


def words(page: TalkPage) -> list[str]:
    return [said(part.text) for part in page.parts if part.kind is not PartKind.STEPS]


def test_the_talk_of_the_day_before_is_there_to_scroll_back_to(office: Office) -> None:
    person = office.person()
    page = office.talks.latest(person)
    parts = list(page.parts)
    assert len(parts) == ON_A_PAGE
    pages = 1
    while page.older:
        page = office.talks.before(person, page.older)
        parts, pages = [*page.parts, *parts], pages + 1
    assert pages >= 3
    assert len({part.id for part in parts}) == len(parts)
    [fresh] = [index for index, part in enumerate(parts) if part.kind is PartKind.AFRESH]
    assert parts[0].at is not None
    assert parts[-1].at is not None
    assert parts[0].at.date() < parts[-1].at.date()
    assert parts[fresh + 1].kind is PartKind.USER


def test_whom_the_user_writes_answers_a_little_later(office: Office) -> None:
    before = office.talks.latest(office.person())
    assert office.sources.controls
    office.sources.controls.write(LEAD, "Der Leuchtturm soll leuchten")
    heard = office.person()
    assert heard.answered is None  # Wer schreibt, hat die Antwort davor gelesen.
    news = office.talks.after(heard, before.newer)
    assert (words(news), news.afresh) == (["Der Leuchtturm soll leuchten"], False)
    office.second += REPLY
    person = office.person()
    answer = office.talks.after(person, news.newer)
    assert [part.kind for part in answer.parts] == [PartKind.SESSION]
    assert person.answered == answer.parts[0].at


def test_what_the_user_says_in_the_script_is_part_of_the_talk() -> None:
    day = Day(load_script(SCRIPT))
    texts = [said(part.text) for part in day.talk("mondhafen-industrie", 70).parts]
    assert "Ja, die alte Halle kann weg." in texts


def test_a_new_day_begins_a_new_talk(office: Office) -> None:
    place = office.talks.latest(office.person()).newer
    office.second += 180
    page = office.talks.after(office.person(), place)
    assert page.afresh
    assert page.parts == office.talks.latest(office.person()).parts
    for wrong in ("", "0", "1:9999", "x:1"):
        assert office.talks.after(office.person(), wrong).afresh


def test_nobody_has_said_anything_before_coming() -> None:
    day = Day(load_script(SCRIPT))
    assert day.talk("niemand", 60).parts == ()
    assert day.talk("niemand", 400).day == 2


def test_an_answer_stays_new_while_the_person_goes_on_working() -> None:
    day = Day(load_script(SCRIPT))
    people = {second: {each.id: each for each in day.people(second)} for second in (59, 60, 90)}
    assert people[59][LEAD].answered is None
    assert people[60][LEAD].answered == people[90][LEAD].answered == day.time(60)
    assert people[60][TESTER].answered is None


def test_every_kind_of_part_is_shown_at_some_time() -> None:
    day = Day(load_script(SCRIPT))
    shown = {part.kind for person in day.people(179) for part in day.talk(person.id, 179).parts}
    assert shown == set(PartKind) - {PartKind.INTERRUPTED, PartKind.BROKEN}
    assert PartKind.USER.value == USER
