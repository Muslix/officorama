"""Was die Sitzungen der Vorführung laden könnten und was sie davon benutzt haben, aus dem
Drehbuch."""

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta

from officorama.buero.adapters.demo_script import Script, ScriptGear
from officorama.buero.adapters.extras_json import extras_from
from officorama.buero.domain.spending import Former
from officorama.buero.ports.slimming import Calls, Slimmer
from officorama.steuerung.domain.slim import Call, Stock

COUNTED = timedelta(days=6)


def demo_slimmer(script: Script, now: Callable[[], datetime]) -> Slimmer:
    gear = _DemoGear(script, now)
    return Slimmer(shelf=gear, usage=gear)


class _DemoGear:
    def __init__(self, script: Script, now: Callable[[], datetime]) -> None:
        self._now = now
        self._shelves = {office.folder: office.gear for office in script.offices}
        self._gear = {office.id: office.gear for office in script.offices}
        self._known = {
            f"{office.id}-{key}": Former(f"{office.id}-{key}", person.name, person.role)
            for office in script.offices
            for key, person in office.people.items()
        }

    def look(self, folder: str) -> Stock:
        gear = self._shelves.get(folder, ScriptGear())
        return Stock(extras_from({kind: list(names) for kind, names in gear.there.items()}))

    def calls(self, office: str) -> Calls:
        """In einem Büro ohne Drehbuch hat noch niemand etwas benutzt."""
        sessions = {
            f"{office}-{who}": {_call(name): count for name, count in counted.items()}
            for who, counted in self._gear.get(office, ScriptGear()).calls.items()
        }
        return Calls(self._now().replace(hour=0, minute=0, second=0) - COUNTED, sessions)

    def known(self) -> Mapping[str, Former]:
        return self._known


def _call(name: str) -> Call:
    tool, _, which = name.partition(" ")
    return Call(tool, which)
