"""Wo ein Projekt liegt, gelesen aus der Adresse von `origin` (docs/spec.md, 3.16)."""

import re
from dataclasses import dataclass, replace
from enum import StrEnum
from urllib.parse import SplitResult, quote, urlsplit

GITHUB = "https://github.com"
_GITHUB_HOSTS = frozenset({"github.com", "www.github.com", "ssh.github.com"})
_WEB = ("http", "https")
_SSH = ("ssh", "git+ssh", "ssh+git")
_SHORT = re.compile(
    r"(?:[^@/\\:]+@)?(?P<host>\[[0-9A-Fa-f:.]+\]|[^@/\\:\[\]]{2,}):(?!//)(?P<path>.+)"
)
"""`git@host:besitzer/projekt.git`. Ein einzelner Buchstabe wäre ein Laufwerk."""
_HOST = re.compile(r"[a-z0-9]([a-z0-9._-]*[a-z0-9])?|[0-9a-f:.]*:[0-9a-f:.]*")
_NAME = re.compile(r"[\w.-]+", re.ASCII)
_TOKEN = re.compile(r"[\x21-\x7e]{1,512}")


def is_token(text: str) -> bool:
    """Ein Zeichen, das nicht in eine Kopfzeile darf, stünde sonst samt Token in einem Fehler."""
    return _TOKEN.fullmatch(text) is not None


class Service(StrEnum):
    GITHUB = "github"
    FORGEJO = "forgejo"


@dataclass(frozen=True, slots=True)
class Remote:
    service: Service
    server: str
    """Schema, Rechner und Anschluss, dazu der Ordner, unter dem Forgejo dort liegt."""
    owner: str
    name: str
    certain: bool
    """Ob `origin` die Adresse der Webseite nennt. Bei SSH kennen wir nur den Rechner."""

    @property
    def host(self) -> str:
        return urlsplit(self.server).hostname or ""

    @property
    def encrypted(self) -> bool:
        return self.server.startswith("https:")

    @property
    def page(self) -> str:
        return f"{self.server}/{self.owner}/{self.name}"

    def compare(self, main: str, branch: str) -> str:
        """Die Seite, auf der sich ein Pull Request öffnen lässt."""
        asks = "?expand=1" if self.service is Service.GITHUB else ""
        return f"{self.page}/compare/{quote(main)}...{quote(branch)}{asks}"

    def on(self, address: str) -> Remote | None:
        """Dasselbe Projekt unter der Adresse, die der Nutzer bestätigt hat. `None`, wenn das ein
        anderer Server ist als der aus `origin`."""
        server = _server(address)
        if server is None:
            return None
        if self.certain:
            return self if server == self.server else None
        there = replace(self, server=server)
        return there if there.host == self.host else None


def remote_of(origin: str) -> Remote | None:
    """`None`, wenn dort kein Projekt auf einem Server steht, etwa bei einem Ordner. Ein Name oder
    Kennwort in der Adresse kommt nie mit."""
    try:
        parts = urlsplit(origin.strip())
        found = _of_address(parts) if parts.scheme.lower() in (*_WEB, *_SSH) else _of_short(origin)
    except ValueError:  # etwa ein Anschluss, der keine Zahl ist
        return None
    if found is None:
        return None
    server, path, certain = found
    *below, owner, name = ["", "", *(each for each in path.split("/") if each)]
    folder = [each for each in below if each]
    name = name.removesuffix(".git")
    if not all(_fits(each) for each in (*folder, owner, name)):
        return None
    if urlsplit(server).hostname in _GITHUB_HOSTS:
        return Remote(Service.GITHUB, GITHUB, owner, name, certain=True)
    if folder and certain:
        server = "/".join((server, *folder))
    return Remote(Service.FORGEJO, server, owner, name, certain)


def _of_address(parts: SplitResult) -> tuple[str, str, bool] | None:
    certain = parts.scheme.lower() in _WEB
    # Der Anschluss von SSH ist nicht der der Webseite.
    server = _origin(parts) if certain else _origin(urlsplit(f"https://{_bare(parts)}"))
    return (server, parts.path, certain) if server else None


def _of_short(origin: str) -> tuple[str, str, bool] | None:
    found = _SHORT.fullmatch(origin.strip())
    if found is None:
        return None
    server = _origin(urlsplit(f"https://{found['host']}"))
    return (server, found["path"], False) if server else None


def _server(address: str) -> str | None:
    try:
        parts = urlsplit(address.strip())
        server = _origin(parts)
    except ValueError:
        return None
    folder = [each for each in parts.path.split("/") if each]
    plain = not (parts.query or parts.fragment or parts.username or parts.password)
    if server is None or not plain or not all(map(_fits, folder)):
        return None
    return "/".join((server, *folder))


def _origin(parts: SplitResult) -> str | None:
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    if scheme not in _WEB or not _HOST.fullmatch(host):
        return None
    port = parts.port
    usual = port in (None, 443 if scheme == "https" else 80)
    return f"{scheme}://{_bracketed(host)}" + ("" if usual else f":{port}")


def _bare(parts: SplitResult) -> str:
    return _bracketed(parts.hostname or "")


def _bracketed(host: str) -> str:
    return f"[{host}]" if ":" in host else host


def _fits(name: str) -> bool:
    return bool(_NAME.fullmatch(name)) and name.strip(".") != ""
