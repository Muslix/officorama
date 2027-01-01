"""Welche Ordner sind da? Ohne an einem fehlenden Netzlaufwerk hängen zu bleiben.

Ist der Server dahinter fort, lässt Windows schon diese Frage bis zu einer Minute warten. Darum
stellt sie je Ordner ein eigener Thread. Wer nach zwei Sekunden nicht geantwortet hat, ist nicht da.
"""

import os
from collections.abc import Callable, Iterable
from concurrent.futures import Future, wait
from threading import Lock, Thread


class Folders:
    def __init__(self, patience: float = 2.0, look: Callable[[str], bool] = os.path.isdir) -> None:
        self._patience = patience
        self._look = look
        self._lock = Lock()
        self._asked: dict[str, Future[bool]] = {}
        """Die offenen Fragen: Je Ordner wartet höchstens ein Thread."""

    def there(self, folders: Iterable[str]) -> frozenset[str]:
        answers = {folder: self._ask(folder) for folder in folders}
        wait(answers.values(), self._patience)
        return frozenset(
            folder for folder, answer in answers.items() if answer.done() and answer.result()
        )

    def _ask(self, folder: str) -> Future[bool]:
        with self._lock:
            if waiting := self._asked.get(folder):
                return waiting
            answer = self._asked[folder] = Future[bool]()
        Thread(target=self._answer, args=(folder, answer), name="ordner", daemon=True).start()
        return answer

    def _answer(self, folder: str, answer: Future[bool]) -> None:
        there = self._look(folder)
        with self._lock:
            del self._asked[folder]
        answer.set_result(there)
