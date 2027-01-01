"""Ansehen, beurteilen, abschicken: über echtes HTTP, mit echten Dateien und Briefkästen im
Speicher."""

import asyncio
import time
from base64 import b64encode
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.__main__ import with_demo_media
from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.commands import Commands
from officorama.buero.application.judging import GONE_AFTER, Judging
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.domain.verdict_letters import Judgement, letter, parcels
from officorama.buero.ports.roles import UnknownPersonError
from officorama.mediathek.adapters.appraisal_files import AppraisalFiles
from officorama.mediathek.application.appraising import Appraisals
from officorama.mediathek.domain.details import Made
from officorama.mediathek.domain.verdicts import NotOpenError, Opinion, Spot, Verdict, Waiting
from officorama.shared.language import Language, speaking
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.post import LONGEST_TEXT, Post, text_length
from officorama.team.domain.team import Role, Team
from tests.unit.media import picture
from tests.unit.offices import NOON, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.test_app import Office, running
from tests.unit.test_media_web import Pc, entries

LEAD = {"role": "Leitung", "mailbox": "k-1", "steerable": True}
ART = {"role": "Grafik", "mailbox": "k-2", "steerable": True}
PNG = b64encode(picture()).decode()


class Desk(Pc):
    """Der Schreibtisch des Nutzers: ein Projekt mit zwei Bildern und jemand, der sie bekommt."""

    office: Office

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.post, self.enclosures = FakeMailboxes(), FakeEnclosures()
        self.repo.commit("bilder/kran.png", picture(), 0)
        self.repo.commit("bilder/tor.png", picture(9), 1)
        self.world.teams.answer = {self.id: Team(roles=(Role("Grafik", "grafik"),))}
        for box in ("k-1", "k-2"):
            self.post.reports(box, session=box)
        self.staff(lead=LEAD)

    def staff(self, **people: dict[str, Any]) -> None:
        self.world.people.answer = tuple(
            person(name, self.id, **values) for name, values in people.items()
        )

    @contextmanager
    def opened(self) -> Generator[Office]:
        numbers = iter(range(1000))
        sources = replace(
            self.world.sources(),
            offices=self.offices,
            attachments=self.attachments,
            media=self.browsing,
            appraisals=self.appraisals,
            controls=Steering(
                self.post, self.enclosures, lambda: NOON, lambda: f"a{next(numbers)}"
            ),
        )
        building = Building(sources, lambda: NOON, Pace(publish=0.01, media=0.01))
        with running(building) as (client, _, _):
            self.office = Office(client, self.post)
            yield self.office

    @property
    def things(self) -> dict[str, Any]:
        return entries(self.list(self.office))

    def say(self, path: str, **body: object) -> tuple[int, Any]:
        return self.office.says(f"{self.path}/{path}", **body)

    def judge(self, name: str, art: str = "gefaellt", **more: object) -> tuple[int, Any]:
        entry = self.things[name]
        body = {"stempel": entry["stempel"], "art": art, **more}
        return self.say(f"eintraege/{entry['id']}/urteil", **body)

    def ids(self, *names: str) -> list[str]:
        things = self.things
        return [things[name]["id"] for name in names]

    def marks(self, *names: str) -> dict[str, str]:
        """Was die Seite mitschickt: je Eintrag die Marke des Urteils, das sie gerade zeigt."""
        things = self.things
        shown = [things[name] for name in names]
        return {each["id"]: (each["urteil"] or {"marke": ""})["marke"] for each in shown}

    def send(self, *names: str) -> tuple[int, Any]:
        return self.say("urteile/abschicken", eintraege=self.marks(*names))

    def letters(self, box: str = "k-1") -> list[str]:
        return [each.text for each in self.post.boxes[box].letters]

    def for_you(self, count: int) -> list[Any]:
        """Die Zeilen unter „Für dich“, sobald es so viele sind."""
        end = time.monotonic() + 5
        while len(found := self.office.client.get("/api/stand").json()["fuer_dich"]) != count:
            assert time.monotonic() < end, found
            time.sleep(0.005)
        return found


@pytest.fixture
def desk(own_settings: Path) -> Generator[Desk]:
    desk = Desk(own_settings)
    with desk.opened():
        yield desk


def test_two_verdicts_go_to_the_lead_in_one_letter(desk: Desk) -> None:
    commit = desk.repo.head()[:8]
    crane = desk.things["kran"]
    spot = {"datei": crane["dateien"][0]["id"], "x": 3, "y": 4, "bild": PNG}
    assert desk.judge("kran", "aendern", text=" Dunkler \ud83d", stelle=spot) == (204, None)
    assert desk.judge("tor") == desk.judge("tor") == (204, None)
    seen = desk.things["kran"]["urteil"]
    assert (seen["text"], seen["stelle"]["x"], seen["abgeschickt"]) == ("Dunkler \ufffd", 3, None)
    assert desk.letters() == []  # Ohne Klick geht nichts hinaus.

    status, said = desk.send("kran", "tor")
    assert (status, said) == (200, {"abgeschickt": desk.ids("kran", "tor"), "offen": []})
    [sent] = desk.letters()
    assert "- „kran“: bitte ändern\n  Dunkler \ufffd\n" in sent
    assert "  Stelle: 3 Pixel von links, 4 von oben in kran.png, im Anhang 1 eingekreist\n" in sent
    assert "  Datei: bilder/kran.png\n  Stand: Commit " in sent
    assert f"- „tor“: gefällt mir\n  Datei: bilder/tor.png\n  Stand: Commit {commit} „" in sent
    assert "Gib bitte weiter" in sent
    assert "Angehängt, bitte ansehen:" in sent
    assert list(desk.enclosures.files.values()) == [picture()]
    assert {each["urteil"]["abgeschickt"] is not None for each in desk.things.values()} == {True}


def test_the_second_click_sends_nothing(desk: Desk) -> None:
    desk.judge("kran")
    assert desk.send("kran")[0] == 200
    status, said = desk.send("kran")
    assert (status, said["detail"][:30]) == (409, "Eines dieser Urteile ist nicht")
    assert len(desk.letters()) == 1


def test_two_clicks_at_once_send_one_letter(desk: Desk) -> None:
    desk.judge("kran")
    judging = _judging(desk)

    async def twice() -> list[object]:
        sending = [judging.send(desk.id, desk.marks("kran")) for _ in range(2)]
        return list(await asyncio.gather(*sending, return_exceptions=True))

    results = asyncio.run(twice())
    assert sum(isinstance(each, NotOpenError) for each in results) == 1
    assert len(desk.letters()) == 1


def _judging(
    desk: Desk, controls: Steering | None = None, now: Callable[[], datetime] = lambda: NOON
) -> Judging:
    """Dieselbe Mediathek ohne HTTP, damit wirklich beide zugleich ankommen."""
    sources = replace(
        desk.world.sources(),
        offices=desk.offices,
        attachments=desk.attachments,
        media=desk.browsing,
        appraisals=desk.appraisals,
        controls=controls or Steering(desk.post, desk.enclosures, lambda: NOON, lambda: "a0"),
    )
    building = Building(sources, now)

    async def read() -> None:
        async with building.open():
            pass

    asyncio.run(read())
    assert building.judging
    return building.judging


def test_a_changed_file_is_open_again_and_nothing_old_goes_out(desk: Desk) -> None:
    desk.judge("kran", "aendern", text="Dunkler")
    old = desk.things["kran"]
    desk.repo.commit("bilder/kran.png", picture(20), 2)
    chosen = {"eintraege": {old["id"]: old["urteil"]["marke"]}}
    assert desk.say("urteile/abschicken", **chosen)[0] == 409
    assert desk.letters() == []
    new = desk.things["kran"]
    assert (new["neu"], new["urteil"]) == ("geaendert", None)
    look = desk.ask(desk.office, f"/eintraege/{new['id']}").json()
    assert [(each["text"], each["abgeschickt"]) for each in look["frueher"]] == [("Dunkler", None)]
    body = {"stempel": old["stempel"], "art": "gefaellt"}
    status, said = desk.say(f"eintraege/{old['id']}/urteil", **body)
    assert (status, said["detail"][:28]) == (409, "Die Datei hat sich inzwische")


def test_a_verdict_can_be_taken_back(desk: Desk) -> None:
    desk.judge("kran")
    assert desk.judge("kran", "offen") == (204, None)
    assert desk.things["kran"]["urteil"] is None
    assert desk.send("kran")[0] == 409
    assert desk.say("urteile/abschicken", eintraege={"fremd": ""})[0] == 409


def test_other_words_keep_the_picture_of_the_spot(desk: Desk) -> None:
    crane = desk.things["kran"]
    spot = {"datei": crane["dateien"][0]["id"], "x": 3, "y": 4}
    assert desk.judge("kran", "aendern", text="Dunkler", stelle=spot | {"bild": PNG})[0] == 204
    assert desk.judge("kran", "aendern", text="Heller", stelle=spot)[0] == 204
    assert desk.send("kran")[0] == 200
    [sent] = desk.letters()
    assert "Heller" in sent
    assert "3 Pixel von links, 4 von oben in kran.png, im Anhang 1 eingekreist" in sent


def test_a_spot_elsewhere_does_not_keep_the_old_picture(desk: Desk) -> None:
    crane = desk.things["kran"]
    spot = {"datei": crane["dateien"][0]["id"], "x": 3, "y": 4}
    assert desk.judge("kran", "aendern", stelle=spot | {"bild": PNG})[0] == 204
    assert desk.judge("kran", "aendern", stelle=spot | {"x": 5})[0] == 204
    assert desk.send("kran")[0] == 200
    [sent] = desk.letters()
    assert "5 Pixel von links, 4 von oben in kran.png\n" in sent


def test_what_does_not_fit_is_refused(desk: Desk) -> None:
    [crane, gate] = [desk.things[name]["dateien"][0]["id"] for name in ("kran", "tor")]
    assert desk.judge("kran", "aendern")[0] == 422
    spot = {"datei": gate, "x": 1, "y": 1, "bild": PNG}
    assert desk.judge("kran", "aendern", stelle=spot)[0] == 422
    for bad in ("kein base64!", b64encode(b"GIF8").decode()):
        assert desk.judge("kran", "aendern", stelle=spot | {"datei": crane, "bild": bad})[0] == 422
    assert desk.judge("kran", "aendern", text="x" * 2001)[0] == 422
    spot = spot | {"datei": crane}
    assert desk.say("eintraege/fremd/urteil", stempel="", art="aendern", stelle=spot)[0] == 404
    assert desk.say("eintraege/fremd/urteil", stempel="", art="gefaellt")[0] == 409
    # Eine Stelle gehört nur zu einem Wunsch.
    assert desk.judge("kran", stelle=spot)[0] == 204
    assert desk.things["kran"]["urteil"]["stelle"] is None


def test_without_a_lead_it_goes_to_whoever_made_it(desk: Desk) -> None:
    desk.repo.commit("docs/grafik/kran.md", b"x", 3)
    desk.repo.git("add", ".")
    (desk.project / "bilder/mast.png").write_bytes(picture(11))
    (desk.project / "docs/grafik/mast.md").write_text("x", encoding="utf-8")
    desk.repo.git("add", ".")
    desk.repo.git("commit", "-q", "-m", "Ein Mast")
    desk.staff(art=ART)
    desk.until(desk.office, lambda _: _people(desk) == {"art"})
    desk.judge("mast")
    desk.judge("kran", "aendern", text="Dunkler")
    mast, crane = desk.ids("mast", "kran")
    assert desk.say("urteile/text", eintraege=desk.marks("mast"))[1]["person"] == "art"
    assert desk.send("mast", "kran") == (200, {"abgeschickt": [mast], "offen": [crane]})
    [sent] = desk.letters("k-2")
    assert "„mast“" in sent
    assert "„kran“" not in sent
    assert "Bitte ändere" in sent
    # Von wem der Kran ist, weiß niemand.
    assert desk.say("urteile/text", eintraege=desk.marks("kran"))[1]["person"] is None


def _spotted(desk: Desk) -> None:
    """Der Nutzer wünscht am Kran eine Änderung an einer Stelle."""
    spot = {"datei": desk.things["kran"]["dateien"][0]["id"], "x": 3, "y": 4, "bild": PNG}
    assert desk.judge("kran", "aendern", text="Dunkler", stelle=spot)[0] == 204


def test_a_letter_he_takes_back_opens_its_verdicts_again(desk: Desk) -> None:
    _spotted(desk)
    desk.judge("tor")
    assert desk.send("kran")[0] == 200
    assert desk.send("tor")[0] == 200
    first, _ = desk.post.boxes["k-1"].letters
    assert desk.office.says(f"personen/lead/nachrichten/{first.id}/zurueckziehen") == (204, None)
    things = desk.things
    assert things["kran"]["urteil"]["abgeschickt"] is None
    assert things["tor"]["urteil"]["abgeschickt"] is not None
    # Und es geht noch einmal hinaus, mit dem Ausschnitt.
    assert desk.send("kran")[1]["offen"] == []
    assert "Dunkler" in desk.letters()[-1]
    assert "im Anhang 1 eingekreist" in desk.letters()[-1]


class Courier(Steering):
    """Weiß ohne Sitzungsliste, was in den Briefkästen liegt."""

    readable = True

    def post(self) -> Post | None:
        assert isinstance(self._mailboxes, FakeMailboxes)
        boxes = self._mailboxes.boxes.values()
        return {each.id: each.letters for each in boxes} if self.readable else None


class Underway:
    """Ein abgeschicktes Urteil, dessen Nachricht noch wartet, und eine Uhr, die der Test stellt."""

    def __init__(self, desk: Desk) -> None:
        self.desk = desk
        self.now = NOON
        self.open()
        _spotted(desk)
        assert desk.send("kran")[0] == 200

    def open(self) -> None:
        self.controls = Courier(self.desk.post, self.desk.enclosures, lambda: NOON, lambda: "a0")
        self.judging = _judging(self.desk, self.controls, lambda: self.now)

    def still_sent(self, after: timedelta = timedelta(0)) -> bool:
        """Sieht nach dieser Zeit noch einmal nach."""
        self.now += after
        self.judging.follow()
        return self.desk.things["kran"]["urteil"]["abgeschickt"] is not None

    def deliver(self) -> None:
        box = self.desk.post.boxes["k-1"]
        letters = tuple(replace(each, delivered=NOON) for each in box.letters)
        self.desk.post.boxes["k-1"] = replace(box, letters=letters)


@pytest.fixture
def underway(desk: Desk) -> Underway:
    return Underway(desk)


def test_a_lead_who_goes_before_the_letter_arrived_opens_the_verdict_again(
    underway: Underway,
) -> None:
    assert underway.still_sent(GONE_AFTER * 10), "sie wartet noch"
    underway.desk.post.remove("k-1")
    assert underway.still_sent()
    assert not underway.still_sent(GONE_AFTER)
    # Kommt eine neue Leitung, geht es noch einmal hinaus, mit dem Ausschnitt.
    underway.desk.post.reports("k-1", session="k-1")
    assert underway.desk.send("kran")[0] == 200
    [again] = underway.desk.letters()
    assert "im Anhang 1 eingekreist" in again


def test_a_letter_that_arrived_stays_sent_when_the_lead_goes(underway: Underway) -> None:
    underway.deliver()
    assert underway.still_sent()
    underway.desk.post.remove("k-1")
    assert underway.still_sent()
    assert underway.still_sent(GONE_AFTER)


def test_a_mailbox_missing_for_a_moment_opens_nothing_again(underway: Underway) -> None:
    box = underway.desk.post.boxes.pop("k-1")
    assert underway.still_sent()
    underway.desk.post.boxes["k-1"] = box
    assert underway.still_sent(GONE_AFTER)
    underway.controls.readable = False
    underway.desk.post.remove("k-1")
    assert underway.still_sent(GONE_AFTER)
    assert underway.still_sent(GONE_AFTER)


def test_an_old_letter_the_mailbox_no_longer_shows_has_arrived(underway: Underway) -> None:
    box = underway.desk.post.boxes["k-1"]
    underway.desk.post.boxes["k-1"] = replace(box, letters=())
    assert underway.still_sent()
    assert underway.still_sent(GONE_AFTER)
    underway.desk.post.remove("k-1")
    underway.still_sent()
    assert underway.still_sent(GONE_AFTER)


def test_after_a_restart_the_office_still_waits_for_the_letter(underway: Underway) -> None:
    desk = underway.desk
    desk.appraisals = Appraisals(AppraisalFiles(desk.saved), lambda: NOON)
    underway.open()
    desk.post.remove("k-1")
    underway.judging.follow()
    underway.now += GONE_AFTER
    underway.judging.follow()
    with desk.opened():
        assert desk.things["kran"]["urteil"]["abgeschickt"] is None


def test_verdicts_nobody_can_read_do_not_stop_the_withdrawal(
    underway: Underway, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_: str) -> bool:
        raise PermissionError

    monkeypatch.setattr(underway.desk.appraisals, "known", broken)
    [letter] = underway.desk.post.boxes["k-1"].letters
    path = f"personen/lead/nachrichten/{letter.id}/zurueckziehen"
    assert underway.desk.office.says(path) == (204, None)
    assert underway.desk.things["kran"]["urteil"]["abgeschickt"] is None


def _people(desk: Desk) -> set[str]:
    state = desk.office.client.get("/api/stand").json()
    return {each["id"] for office in state["bueros"] for each in office["personen"]}


def test_a_lead_the_office_cannot_write_to_gets_it_by_hand(desk: Desk) -> None:
    desk.staff(chef={"role": "Leitung"})
    desk.until(desk.office, lambda _: _people(desk) == {"chef"})
    desk.judge("kran", "aendern", text="Dunkler")
    status, said = desk.send("kran")
    assert (status, said["detail"][:12]) == (409, "Die Leitung ")
    status, said = desk.say("urteile/text", eintraege=desk.marks("kran"))
    assert (status, said["person"]) == (200, "chef")
    assert "Dunkler" in said["text"]
    assert desk.things["kran"]["urteil"]["abgeschickt"] is None
    assert desk.say("urteile/abhaken", eintraege=desk.marks("kran")) == (204, None)
    assert desk.things["kran"]["urteil"]["abgeschickt"] is not None
    assert desk.say("urteile/abhaken", eintraege=desk.marks("kran"))[0] == 409


def test_a_verdict_he_changed_after_copying_is_neither_ticked_off_nor_sent(desk: Desk) -> None:
    desk.judge("kran")
    copied = {"eintraege": desk.marks("kran")}
    assert "gefällt mir" in desk.say("urteile/text", **copied)[1]["text"]
    desk.judge("kran", "aendern", text="Dunkler")
    for path in ("abhaken", "text", "abschicken"):
        assert desk.say(f"urteile/{path}", **copied)[0] == 409
    assert desk.letters() == []
    now = desk.things["kran"]["urteil"]
    assert (now["text"], now["abgeschickt"]) == ("Dunkler", None)


def test_the_letter_names_the_new_name_of_the_file_with_the_spot(desk: Desk) -> None:
    crane = desk.things["kran"]
    spot = {"datei": crane["dateien"][0]["id"], "x": 3, "y": 4, "bild": PNG}
    desk.judge("kran", "aendern", text="Dunkler", stelle=spot)
    (desk.project / "bilder/kran.png").rename(desk.project / "bilder/portalkran.png")
    renamed = desk.things["portalkran"]
    where = {"datei": renamed["dateien"][0]["id"], "x": 3, "y": 4}
    assert renamed["urteil"]["stelle"] == where
    # Er ändert danach nur die Worte.
    assert desk.judge("portalkran", "aendern", text="Heller", stelle=where)[0] == 204
    assert desk.send("portalkran")[0] == 200
    [sent] = desk.letters()
    assert "Heller" in sent
    assert "4 von oben in portalkran.png, im Anhang 1 eingekreist" in sent


def test_a_lead_who_just_left_is_no_failure_of_the_program(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.judge("kran")

    def gone(*_: object) -> str:
        raise UnknownPersonError

    monkeypatch.setattr(Commands, "write", gone)
    status, said = desk.send("kran")
    assert (status, said["detail"][:33]) == (409, "In diesem Büro läuft gerade keine")
    assert desk.things["kran"]["urteil"]["abgeschickt"] is None


def test_without_a_lead_a_broken_mailbox_is_not_nobody(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    (desk.project / "docs/grafik").mkdir(parents=True)
    (desk.project / "docs/grafik/mast.md").write_text("x", encoding="utf-8")
    desk.repo.commit("bilder/mast.png", picture(11), 3)
    desk.staff(art=ART)
    desk.until(desk.office, lambda _: _people(desk) == {"art"})
    desk.judge("mast")
    desk.post.broken.add("k-2")
    status, said = desk.send("mast")
    assert (status, said["detail"]) == (503, "Die Urteile ließen sich gerade nicht schicken.")
    assert desk.things["mast"]["urteil"]["abgeschickt"] is None

    def gone(*_: object) -> str:
        raise UnknownPersonError

    # Ist die Person eben gegangen, ist wirklich niemand zu erreichen.
    monkeypatch.setattr(Commands, "write", gone)
    assert desk.send("mast") == (200, {"abgeschickt": [], "offen": desk.ids("mast")})


def test_a_letter_that_cannot_be_written_leaves_everything_open(desk: Desk) -> None:
    desk.judge("kran")
    desk.post.broken.add("k-1")
    status, said = desk.send("kran")
    assert (status, said["detail"]) == (503, "Die Urteile ließen sich gerade nicht schicken.")
    assert desk.things["kran"]["urteil"]["abgeschickt"] is None


def test_when_it_breaks_off_in_between_only_the_rest_stays_open(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = [f"bild{number}" for number in "abcdef"]
    for number, name in enumerate(names, start=30):
        desk.repo.commit(f"bilder/{name}.png", picture(number), 2)
    for name in names:
        spot = {"datei": desk.things[name]["dateien"][0]["id"], "x": 1, "y": 1, "bild": PNG}
        assert desk.judge(name, "aendern", stelle=spot)[0] == 204
    write = desk.post.write

    def once(mailbox: str, text: str, at: datetime) -> str:
        if desk.letters():
            raise PermissionError
        return write(mailbox, text, at)

    monkeypatch.setattr(desk.post, "write", once)
    status, said = desk.send(*names)
    assert (status, len(said["abgeschickt"]), len(said["offen"])) == (200, 5, 1)
    monkeypatch.setattr(desk.post, "write", write)
    [left] = [name for name in names if desk.ids(name) == said["offen"]]
    assert desk.send(left)[1]["abgeschickt"] == said["offen"]
    assert len(desk.letters()) == 2


def test_for_you_has_one_line_per_office_until_he_looked(desk: Desk) -> None:
    desk.for_you(0)  # Vor dem ersten Öffnen ist nichts neu.
    assert {each["neu"] for each in desk.things.values()} == {None}
    desk.repo.commit("bilder/mast.png", picture(30), 2)
    desk.repo.commit("bilder/kran.png", picture(31), 2)
    end = time.monotonic() + 5
    while (line := desk.for_you(1)[0])["text"] != "2 neue Bilder zum Ansehen":
        assert time.monotonic() < end
    assert (line["art"], line["buero"], line["person"]) == ("mediathek", desk.id, None)
    things = desk.things
    stamps = {each["id"]: each["stempel"] for each in things.values()}
    assert desk.say("gesehen", eintraege=stamps | {things["kran"]["id"]: "alt"}) == (204, None)
    assert {name: each["neu"] for name, each in desk.things.items() if each["neu"]} == {
        "kran": "geaendert"
    }
    assert desk.say("gesehen", eintraege=stamps) == (204, None)
    desk.for_you(0)


def test_he_can_switch_the_line_off(desk: Desk) -> None:
    desk.list(desk.office)
    desk.repo.commit("bilder/mast.png", picture(30), 2)
    desk.for_you(1)
    desk.attachments.change(desk.id, lambda office: replace(office, media_news=False))
    [group] = desk.list(desk.office)["gruppen"]
    # Danach liest das Büro seine Einstellungen neu.
    assert desk.say(f"gruppen/{group['id']}/name", name="Hafen") == (204, None)
    desk.for_you(0)
    # In der Mediathek selbst bleibt die Marke.
    assert desk.things["mast"]["neu"] == "neu"


def test_sounds_and_films_have_their_own_words() -> None:
    def words(pictures: int, sounds: int, films: int) -> str:
        office = demo(standing_at=0)[0].offices.read().value[0]
        readings = Readings(
            offices=(office,), media={office.id: Waiting(pictures, sounds, films, NOON)}
        )
        [notice] = assemble(NOON, readings, ()).for_you
        return getattr(notice.text, "key", "")

    assert [words(1, 0, 0), words(0, 2, 0), words(0, 0, 1), words(1, 1, 0)] == [
        "media.new_pictures",
        "media.new_sounds",
        "media.new_films",
        "media.new_things",
    ]


def test_an_unreadable_mediathek_stops_nobody(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    desk.list(desk.office)
    judging = _judging(desk)

    def broken(_: Path) -> None:
        raise PermissionError

    monkeypatch.setattr(desk.appraisals, "known", broken)
    judging.refresh()
    monkeypatch.setattr(desk.appraisals, "memo", broken)
    assert asyncio.run(judging.earlier(desk.id, "x")) == ()


def test_an_unexpected_failure_is_logged_once_and_the_watch_goes_on(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[str] = []
    known: Callable[[str], bool] = desk.appraisals.known

    def odd(place: str) -> bool:
        calls.append(place)
        if len(calls) < 4:
            raise RuntimeError
        return known(place)

    monkeypatch.setattr(desk.appraisals, "known", odd)
    end = time.monotonic() + 5
    while len(calls) < 6:
        assert time.monotonic() < end
        time.sleep(0.005)
    assert [each.message for each in caplog.records if "Mediathek" in each.message] == [
        "Neues in der Mediathek"
    ]


SAY = speaking(Language.GERMAN)


def judgement(number: int, words: str = "", *, marked: bool = False) -> Judgement:
    spot = Spot("f", 1, 2, b"png") if marked else None
    verdict = Verdict(Opinion.CHANGE, NOON, words, spot)
    made = Made("0123456789", NOON, "Ein Kran")
    return Judgement(f"e{number}", f"kran {number}", "a/kran.png", 3, made, True, verdict, "k.png")


def test_letters_stay_short_enough_and_carry_few_enclosures() -> None:
    long = [judgement(number, "ä" * 2000) for number in range(9)]
    packed = parcels(long, SAY, to_lead=True)
    assert [each.entry for parcel in packed for each in parcel.judgements] == [
        each.entry for each in long
    ]
    assert all(text_length(parcel.text) <= LONGEST_TEXT for parcel in packed)
    marked = parcels([judgement(number, marked=True) for number in range(7)], SAY, to_lead=True)
    assert [len(parcel.pictures) for parcel in marked] == [5, 2]
    assert "im Anhang 1 eingekreist" in marked[1].text
    assert parcels([], SAY, to_lead=True) == []


def test_a_letter_names_the_state_he_saw() -> None:
    text = letter([judgement(1, marked=True)], SAY, to_lead=False, attached=False)
    assert "Datei: a/kran.png und 2 weitere\n" in text
    assert "Stand: Commit 01234567 „Ein Kran“, danach noch geändert\n" in text
    assert "Anhang" not in text
    fresh = replace(judgement(1), made=None, path="p" * 400)
    text = letter([fresh], SAY, to_lead=False)
    assert "Stand: noch nicht committet\n" in text
    # Ohne Git weiß das Büro nicht, ob es committet ist.
    unknown = letter([replace(fresh, uncommitted=False)], SAY, to_lead=False)
    assert "Stand: nicht bekannt\n" in unknown
    assert "Datei: …" + "p" * 299 + " und" in text


def test_an_english_office_gets_the_letter_in_english() -> None:
    say = speaking(Language.ENGLISH)
    lead = letter([judgement(1, "Darker", marked=True)], say, to_lead=True)
    assert lead.startswith("I looked at some things in the media library:\n\n- “kran 1”: please")
    assert (
        "  Spot: 1 pixels from the left, 2 from the top in k.png, circled in attachment 1" in lead
    )
    assert "  File: a/kran.png and 2 more\n  As of: commit 01234567 “Ein Kran”, changed" in lead
    assert "Please pass on" in lead
    fresh = [replace(judgement(1), made=None)]
    assert "As of: not committed yet\n\nPlease change" in letter(fresh, say, to_lead=False)


def test_in_the_demo_two_pictures_and_a_film_are_new() -> None:
    sources, clock = demo(standing_at=62)
    building = Building(with_demo_media(sources, clock), clock, Pace(publish=0.01))
    with running(building) as (client, _, _):
        things = entries(client.get("/api/bueros/mondhafen/mediathek").json())
        new = {name: each["neu"] for name, each in things.items() if each["neu"]}
        assert new == {"hafen_bei_nacht": "neu", "rover_faehrt": "neu", "rover": "geaendert"}
        assert things["kuppel"]["urteil"]["art"] == "gefaellt"
        lines = client.get("/api/stand").json()["fuer_dich"]
        assert "3 neue Einträge in der Mediathek" in [each["text"] for each in lines]


def test_the_first_state_already_knows_what_is_new(
    own_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sonst käme die Zeile erst nach, und die Seite meldete sie als eben passiert."""
    desk = Desk(own_settings)
    with desk.opened():
        assert desk.things
    desk.repo.commit("bilder/mast.png", picture(30), 2)
    follow = desk.browsing.follow

    def slowly(folder: str, order: Any) -> Any:
        time.sleep(0.2)
        return follow(folder, order)

    monkeypatch.setattr(desk.browsing, "follow", slowly)
    with desk.opened() as office:
        [line] = office.client.get("/api/stand").json()["fuer_dich"]
    assert (line["art"], line["text"]) == ("mediathek", "Ein neues Bild zum Ansehen")
