"""Büros eröffnen, umbenennen und schließen (docs/spec.md, Abschnitt 10)."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from threading import Lock, Thread

from officorama.buero.domain.offices import folder_from
from officorama.buero.domain.outfits import Outfit
from officorama.buero.ports.attachments import Attachments, FolderDialog
from officorama.sitzungen.domain.places import Place
from officorama.steuerung.domain.models import ModelChoice


class NoDialogError(Exception):
    """Hier gibt es keinen Ordnerdialog."""


class DialogOpenError(Exception):
    """Der Ordnerdialog steht schon da."""


class Attaching:
    def __init__(
        self,
        attachments: Attachments,
        changed: Callable[[], None],
        closed: Callable[[str], None],
    ) -> None:
        self._attachments = attachments
        self._changed = changed
        """Damit der Stand es gleich zeigt und nicht erst nach der nächsten Lesung."""
        self._closed = closed
        """Dasselbe Büro kann gleich wieder eröffnet werden, dann fängt es neu an."""
        self._choosing = Lock()

    @property
    def has_dialog(self) -> bool:
        return self._attachments.dialog is not None

    async def open(self, folder: str) -> str:
        office = await asyncio.to_thread(self._attachments.open, folder_from(folder))
        self._changed()
        return office

    async def rename(self, office: str, name: str) -> None:
        await asyncio.to_thread(self._attachments.rename, office, name)
        self._changed()

    async def choose_model(self, office: str, role: str | None, choice: ModelChoice) -> None:
        await asyncio.to_thread(self._attachments.choose_model, office, role, choice)
        self._changed()

    async def choose_outfit(self, office: str, role: str, outfit: Outfit | None) -> None:
        await asyncio.to_thread(self._attachments.choose_outfit, office, role, outfit)
        self._changed()

    async def close(self, office: str) -> None:
        await asyncio.to_thread(self._close, office)
        self._changed()

    def _close(self, office: str) -> None:
        self._attachments.close(office)
        self._closed(office)

    async def recent(self) -> tuple[Place, ...]:
        return await asyncio.to_thread(self._attachments.recent)

    async def choose(self) -> str | None:
        """Der Dialog steht da, solange der Nutzer will. Ein eigener Thread, auf den niemand wartet:
        In denen von asyncio hielte ein vergessener Dialog das Beenden auf."""
        dialog = self._attachments.dialog
        if dialog is None:
            raise NoDialogError
        if not self._choosing.acquire(blocking=False):
            raise DialogOpenError
        answer: Future[str | None] = Future()
        answer.set_running_or_notify_cancel()
        Thread(target=self._show, args=(dialog, answer), name="ordner", daemon=True).start()
        return await asyncio.wrap_future(answer)

    def _show(self, dialog: FolderDialog, answer: Future[str | None]) -> None:
        try:
            folder = dialog.choose()
        except Exception as error:
            self._choosing.release()
            answer.set_exception(error)
        else:
            self._choosing.release()
            answer.set_result(folder)
