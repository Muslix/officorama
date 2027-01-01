"""Was der Nutzer in der Vorführung einstellt. Gilt, bis das Programm endet."""

from collections.abc import Callable, Mapping
from threading import Lock

from officorama.buero.adapters.demo_offices import DemoOffices
from officorama.buero.domain.known_settings import LANGUAGE, SLOTS
from officorama.buero.domain.readings import Offices
from officorama.buero.domain.settings import Plain, Setting
from officorama.buero.ports.language import LanguageMemory
from officorama.buero.ports.settings import Autostart, SettingsMemory
from officorama.shared.language import Language


class DemoSettings(SettingsMemory):
    def __init__(self, offices: DemoOffices) -> None:
        self._offices = offices
        self._values: dict[str, Plain] = {SLOTS.key: ("Godot: 2", "Blender: 2")}
        self._lock = Lock()
        self._saves = 0

    @property
    def place(self) -> None:
        return None

    @property
    def adopts(self) -> bool:
        return False

    @property
    def saves(self) -> int:
        return self._saves + self._offices.saves

    def offices(self) -> Offices:
        return self._offices.offices()

    def locked(self) -> None:
        return None

    def chosen(self, setting: Setting) -> Plain | None:
        return self._values.get(setting.key)

    def keep(
        self,
        values: Mapping[Setting, Plain | None],
        change: Callable[[Offices], Offices] | None = None,
    ) -> None:
        with self._lock:
            for setting, value in values.items():
                self._values.pop(setting.key, None)
                if value is not None:
                    self._values[setting.key] = value
            self._saves += 1
        if change:
            self._offices.change_all(change)


class DemoLanguage(LanguageMemory):
    def __init__(self, settings: DemoSettings, language: Language) -> None:
        self._settings = settings
        self._first = language

    def language(self) -> Language:
        chosen = self._settings.chosen(LANGUAGE)
        return self._first if chosen is None else Language(str(chosen))

    def at_first(self) -> Language:
        return self._first

    def remember(self, language: Language) -> None:
        self._settings.keep({LANGUAGE: language.value})


class DemoAutostart(Autostart):
    def __init__(self) -> None:
        self._on = False

    def on(self) -> bool:
        return self._on

    def turn(self, on: bool) -> None:
        self._on = on
