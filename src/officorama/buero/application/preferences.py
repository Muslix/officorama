"""Die Ansicht „Einstellungen“: alles sehen, ändern, zurücksetzen und mitnehmen (ADR 0046).

Gespeichert wird, was in `known_settings.py` angemeldet ist, von selbst. Nur wo ein neuer Wert mehr
auslöst als ein Speichern, steht das hier in `_carry_out`.
"""

import asyncio
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

from officorama.buero.application.entrusting import Entrusting
from officorama.buero.application.securing import Securing
from officorama.buero.application.speech import Speech
from officorama.buero.domain.known_settings import (
    AUTOSTART,
    BACKUPS,
    BRIGHTNESS,
    COPY,
    GENERAL,
    LANGUAGE,
    MEETING_DECIDES,
    MOTION,
    NOTICES,
    OF_DISPATCH,
    OF_MERGING,
    OF_OFFICE,
    SLOTS,
    SOUND,
    VOLUME,
)
from officorama.buero.domain.offices import FolderRefusedError, folder_from
from officorama.buero.domain.readings import Office, Offices
from officorama.buero.domain.settings import (
    Brought,
    Elsewhere,
    Held,
    LeftOut,
    OfficeSetting,
    Plain,
    Setting,
    UnfitValueError,
    UnknownSettingError,
    taken_over,
)
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.safety import SafeFolderError
from officorama.buero.ports.settings import Autostart, SettingsMemory
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Sentence, sentence
from officorama.shared.office import office_id

_AFTERWARDS = (BACKUPS, AUTOSTART)
"""Die löst mehr aus als ein Speichern und kann einzeln scheitern."""


@dataclass(frozen=True, slots=True)
class Look:
    """Was jedes offene Fenster sofort wissen muss."""

    change: int
    """Steigt mit jeder Änderung."""
    language: str
    brightness: Plain
    motion: Plain
    sound: Plain
    volume: Plain
    notices: Plain


@dataclass(frozen=True, slots=True)
class Overview:
    locked: str | Sentence | None
    """Warum sich gerade nichts ändern lässt."""
    place: str | None
    version: str
    general: tuple[Held, ...]
    offices: tuple[tuple[Office, tuple[Held, ...]], ...]


class Preferences:
    def __init__(
        self,
        memory: SettingsMemory,
        attachments: Attachments,
        securing: Securing,
        speech: Speech,
        *,
        autostart: Autostart | None,
        dispatch: Callable[[str, Callable[[Office], Office]], None] | None = None,
        merging: Callable[[str, Callable[[Office], Office]], None] | None = None,
        entrusting: Entrusting | None = None,
        proposal: Callable[[], Sentence | None] = lambda: None,
        version: Callable[[], str],
        offices: Callable[[], Offices],
        changed: Callable[[], None],
        shown: Callable[[], None],
    ) -> None:
        self._memory = memory
        self._attachments = attachments
        self._securing = securing
        self._speech = speech
        self._autostart = autostart
        self._dispatch = dispatch or attachments.change
        self._merging = merging or attachments.change
        self._entrusting = entrusting
        self._proposal = proposal
        """Was sich nach dem, was läuft, zu begrenzen lohnt."""
        self._version = version
        self._offices = offices
        self._changed = changed
        """Damit die Quellen gleich nachsehen, was für die Büros jetzt gilt."""
        self._shown = shown
        """Damit jedes offene Fenster es gleich erfährt."""
        self._change = 0
        self._under_way = 0
        self._saves = memory.saves
        self._values = self._read()

    @property
    def adopts(self) -> bool:
        return self._memory.adopts

    @property
    def look(self) -> Look:
        return Look(self._change, self._speech.language.value, *self._values)

    def look_again(self) -> None:
        """Wer die Datei von Hand ändert, sieht es, sobald er die Seite neu lädt."""
        self._values = self._read()

    def spoken(self) -> None:
        """Die Sprache ist eine andere."""
        self._change += 1

    def catch_up(self) -> bool:
        """Für jeden Takt: ob anderswo etwas gespeichert wurde, etwa die Terminals in der Leiste
        oder ein Modell in der Karte einer Person. Offene Einstellungen lesen dann neu."""
        if self._under_way or self._memory.saves == self._saves:
            return False
        self._saves = self._memory.saves
        self._change += 1
        return True

    @contextmanager
    def _changing(self) -> Generator[None]:
        """Bis dahin meldet `catch_up` nichts: Es wüsste noch nicht, was jetzt gilt."""
        self._under_way += 1
        try:
            yield
        finally:
            self._under_way -= 1

    async def overview(self) -> Overview:
        return await asyncio.to_thread(self._overview)

    async def choose(self, key: str, value: object) -> int:
        """`None` heißt: zurück zur Voreinstellung. Liefert `Look.change`.

        Wirft `UnknownSettingError`, `UnfitValueError`, `SafeFolderError`, und wenn es sich nicht
        speichern lässt, `OSError` oder `SourceError`. Dann gilt es nicht.
        """
        setting = self._settable().get(key)
        if setting is None:
            raise UnknownSettingError
        plain = None if value is None else setting.kind.check(value)
        with self._changing():
            await self._carry_out(setting, plain)
            return await self._noticed()

    async def choose_for(self, office: str, key: str, value: object) -> int:
        """Wie `choose`, für ein Büro. Wirft dazu `UnknownOfficeError`, `NoFolderError` und
        `BoardError`."""
        chosen = next((each for each in OF_OFFICE if each.key == key), None)
        if chosen is None or isinstance(chosen.setting.kind, Elsewhere):
            raise UnknownSettingError
        plain = None if value is None else chosen.setting.kind.check(value)
        with self._changing():
            if chosen is COPY:
                await self._securing.want_copy(office, plain is True)
            else:
                await asyncio.to_thread(self._by(chosen), office, _writes(chosen, plain))
            self._changed()
            return await self._noticed()

    def _by(self, chosen: OfficeSetting) -> Callable[[str, Callable[[Office], Office]], None]:
        if chosen in OF_DISPATCH:
            return self._dispatch
        if chosen is MEETING_DECIDES and self._entrusting:
            return self._entrusting.change
        return self._merging if chosen in OF_MERGING else self._attachments.change

    async def values(self) -> Mapping[str, Plain | None]:
        """Alles aus „Allgemein“ und „Daten“ zum Mitnehmen."""
        held = await asyncio.to_thread(self._general)
        return {
            each.setting.key: each.value
            for each in held
            if not isinstance(each.setting.kind, Elsewhere)
        }

    def offices(self) -> Offices:
        """Zum Mitnehmen. Wirft `SourceError`: Eine halbe Datei wäre schlimmer als keine."""
        return self._memory.offices()

    def _now(self) -> Offices:
        """Gleich nach einer Änderung hat die Quelle der Büros noch nicht wieder gelesen."""
        try:
            return self._memory.offices()
        except SourceError:
            return self._offices()

    async def read_in(
        self, values: Mapping[str, object], offices: Sequence[Brought]
    ) -> tuple[LeftOut, ...]:
        """Was in der Datei steht, gilt danach; was fehlt, bleibt, wie es ist, auch in einem Büro.
        Ein einzelner falscher Wert hält die anderen nicht auf. Noch einmal eingelesen ändert sich
        nichts mehr.

        Wirft `OSError` oder `SourceError`, wenn sich die Einstellungen nicht speichern lassen.
        """
        with self._changing():
            return await self._take_in(values, offices)

    async def _take_in(
        self, values: Mapping[str, object], offices: Sequence[Brought]
    ) -> tuple[LeftOut, ...]:
        taken, left = self._understood(values)
        known = {office_id(office.folder) for office in self._memory.offices()}
        fresh = [office for office in offices if office_id(office.folder) not in known]
        for office in fresh:
            try:
                await asyncio.to_thread(self._attachments.open, folder_from(office.folder))
            except FolderRefusedError as error:
                left.append(LeftOut(office.name, error.why))
        at_once = {key: value for key, value in taken.items() if key not in _AFTERWARDS}
        new = {office_id(office.folder) for office in fresh}
        refused: list[LeftOut] = []

        def take(now: Offices) -> Offices:
            taken_in, refused[:] = taken_over(now, offices, new)
            return taken_in

        await asyncio.to_thread(self._memory.keep, at_once, take)
        if self._entrusting:
            await asyncio.to_thread(self._entrusting.read_in, self._now())
        left += refused
        if LANGUAGE in at_once:
            await self._speech.look_again()
        for setting in _AFTERWARDS:
            if setting in taken:
                left += await self._try(setting, taken[setting])
        self._changed()
        await self._noticed()
        return tuple(left)

    def _understood(
        self, values: Mapping[str, object]
    ) -> tuple[dict[Setting, Plain | None], list[LeftOut]]:
        taken: dict[Setting, Plain | None] = {}
        left: list[LeftOut] = []
        known = self._settable()
        for key, value in values.items():
            setting = known.get(key)
            if setting is None:
                left.append(LeftOut(key, sentence("setting.not_here")))
                continue
            try:
                taken[setting] = None if value is None else setting.kind.check(value)
            except UnfitValueError as error:
                left.append(LeftOut(setting.name, error.why))
        return taken, left

    async def _try(self, setting: Setting, value: Plain | None) -> list[LeftOut]:
        try:
            await self._carry_out(setting, value)
        except SafeFolderError as error:
            return [LeftOut(setting.name, error.why)]
        except OSError, SourceError:
            return [LeftOut(setting.name, sentence("backup.not_saved"))]
        return []

    async def _carry_out(self, setting: Setting, value: Plain | None) -> None:
        if setting is BACKUPS:
            await self._securing.choose_folder(None if value is None else str(value))
        elif setting is AUTOSTART and self._autostart:
            await asyncio.to_thread(self._autostart.turn, value is True)
        else:
            await asyncio.to_thread(self._memory.keep, {setting: value})
        if setting is LANGUAGE:
            await self._speech.look_again()

    async def _noticed(self) -> int:
        self._saves = self._memory.saves
        self._values = await asyncio.to_thread(self._read)
        self._change += 1
        self._shown()
        return self._change

    def _read(self) -> tuple[Plain, ...]:
        return tuple(map(self._value, (BRIGHTNESS, MOTION, SOUND, VOLUME, NOTICES)))

    def _value(self, setting: Setting) -> Plain:
        chosen = self._memory.chosen(setting)
        if chosen is not None:
            return chosen
        return False if setting.default is None else setting.default

    def _settable(self) -> dict[str, Setting]:
        return {
            setting.key: setting
            for setting in self._here()
            if not isinstance(setting.kind, Elsewhere)
        }

    def _here(self) -> tuple[Setting, ...]:
        """Mit Windows starten kann das Büro nur unter Windows."""
        return tuple(each for each in GENERAL if self._autostart or each is not AUTOSTART)

    def _overview(self) -> Overview:
        return Overview(
            locked=self._memory.locked(),
            place=self._memory.place,
            version=self._version(),
            general=self._general(),
            offices=tuple(
                (
                    office,
                    tuple(
                        Held(
                            each.setting, each.read(office), each.default(office), each.note(office)
                        )
                        for each in OF_OFFICE
                    ),
                )
                for office in self._now()
            ),
        )

    def _general(self) -> tuple[Held, ...]:
        return tuple(self._held(setting) for setting in self._here())

    def _held(self, setting: Setting) -> Held:
        if setting is LANGUAGE:
            speech = self._speech
            return Held(setting, speech.language.value, speech.at_first().value)
        if setting is BACKUPS:
            now = sentence("setting.backups_now", folder=self._securing.folder)
            return Held(setting, self._memory.chosen(setting), None, now)
        if setting is AUTOSTART and self._autostart:
            return Held(setting, self._autostart.on(), setting.default)
        if isinstance(setting.kind, Elsewhere):
            return Held(setting, None, None)
        note = self._proposal() if setting is SLOTS else None
        return Held(setting, self._value(setting), setting.default, note)


def _writes(chosen: OfficeSetting, value: Plain | None) -> Callable[[Office], Office]:
    def change(office: Office) -> Office:
        wanted = chosen.default(office) if value is None else value
        if wanted is None:
            raise UnfitValueError(sentence("setting.no_default"))
        return chosen.write(office, wanted)

    return change
