"""Die Releases des eigenen Repos, über `gh` und mit der Anmeldung, die der Nutzer dort schon hat.

Das Büro kennt so weder Kennwort noch Schlüssel. Hinaus geht nur die Frage nach diesem einen Repo.
"""

import logging
import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, TypeAdapter, ValidationError

from officorama.fassung.domain.release import (
    FIXED,
    NEW,
    Asset,
    Release,
    archives_of,
    checksum_of,
    section,
)
from officorama.fassung.domain.updating import UpdateError
from officorama.fassung.domain.version import Version
from officorama.fassung.ports.shelf import Shelf
from officorama.shared.language import sentence

logger = logging.getLogger(__name__)

REPOSITORIES = ("Muslix/officorama", "Muslix/teambuero")
"""So heißt das Repo, sobald der Nutzer es umbenennt, und so heißt es bis dahin. Beide Namen gehören
ihm. Gibt es den ersten nicht, gilt der zweite."""
HOST = "github.com"
QUICK, SLOW = 30.0, 600.0
"""Sekunden für eine Frage und für eine Datei."""
_NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SIGN_IN = 4
"""Damit endet `gh`, wenn niemand angemeldet ist."""
_ELSEWHERE = frozenset({"GH_HOST", "GH_REPO"})


class _Asset(BaseModel):
    name: str
    size: int


class _Release(BaseModel):
    tag_name: str
    body: str | None
    draft: bool
    prerelease: bool
    published_at: AwareDatetime | None
    assets: tuple[_Asset, ...]


_RELEASES = TypeAdapter(tuple[_Release, ...])


def installed_gh() -> str:
    """Frisch installiert kennt der Explorer den Pfad oft erst nach dem nächsten Anmelden."""
    usual = os.path.join(os.environ.get("PROGRAMFILES", ""), "GitHub CLI")
    return shutil.which("gh") or shutil.which("gh", path=usual) or "gh"


class GitHub(Shelf):
    def __init__(self, program: str | None = None) -> None:
        self._program = program
        self._repository: str | None = None
        """Wo die Releases zuletzt standen."""

    def releases(self) -> Sequence[Release]:
        said = self._listed()
        try:
            found = _RELEASES.validate_json(said)
        except ValidationError:
            logger.warning("Die Antwort von gh ist nicht zu verstehen", exc_info=True)
            raise UpdateError(sentence("update.unclear")) from None
        return [release for each in found if (release := _release(each))]

    def _listed(self) -> bytes:
        name, before = REPOSITORIES
        try:
            return self._listed_in(name)
        except _MissingError:
            return self._listed_in(before)

    def _listed_in(self, repository: str) -> bytes:
        said = self._ask(QUICK, "api", "--hostname", HOST, f"repos/{repository}/releases")
        self._repository = repository
        return said

    def fetch(self, version: Version, name: str, folder: Path) -> None:
        if self._repository is None:
            # Beim Laden sagt `gh` nicht, ob das Repo fehlt oder nur dieses Release.
            self._listed()
        self._ask(
            SLOW,
            *("release", "download", str(version), "--repo", f"{HOST}/{self._repository}"),
            *("--pattern", name, "--dir", str(folder), "--clobber"),
        )

    def _ask(self, patience: float, *arguments: str) -> bytes:
        environment = {key: value for key, value in os.environ.items() if key not in _ELSEWHERE}
        try:
            done = subprocess.run(  # noqa: S603 (feste Befehle, keine Shell)
                [self._program or installed_gh(), *arguments],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=patience,
                creationflags=_NO_WINDOW,
                env=environment | {"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"},
            )
        except OSError:
            raise UpdateError(sentence("update.no_gh")) from None
        except subprocess.TimeoutExpired:
            raise UpdateError(sentence("update.no_answer")) from None
        if done.returncode == 0:
            return done.stdout
        logger.info("gh endete mit %s: %s", done.returncode, done.stderr.decode(errors="replace"))
        raise _refusal(done.returncode, done.stderr)


class _MissingError(UpdateError):
    """Dort gibt es nichts, oder diese Anmeldung darf es nicht sehen."""


def _refusal(code: int, complaint: bytes) -> UpdateError:
    if code == _SIGN_IN or b"HTTP 401" in complaint:
        return UpdateError(sentence("update.sign_in"))
    if b"HTTP 404" in complaint:
        return _MissingError(sentence("update.no_access", repository=REPOSITORIES[0]))
    return UpdateError(sentence("update.no_answer"))


def _release(given: _Release) -> Release | None:
    version = Version.exactly(given.tag_name)
    if version is None or given.draft or given.prerelease or given.published_at is None:
        return None
    sizes = {asset.name: asset.size for asset in given.assets}
    body = given.body or ""
    whole = (name for name in archives_of(version) if {name, checksum_of(name)} <= sizes.keys())
    name = next(whole, None)
    return Release(
        version,
        given.published_at,
        new=section(body, NEW),
        fixed=section(body, FIXED),
        archive=Asset(name, sizes[name]) if name else None,
    )
