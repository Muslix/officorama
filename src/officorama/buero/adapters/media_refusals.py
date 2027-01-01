"""Absagen der Mediathek: jede ein ganzer Satz, den die Seite so zeigt."""

from collections.abc import Generator
from contextlib import contextmanager

from fastapi import HTTPException

from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.ports.sources import SourceError
from officorama.mediathek.domain.refusals import (
    FolderRefusedError,
    GoneError,
    NoExplorerError,
    NoPreviewError,
    UnknownMediumError,
    UnreadableError,
)
from officorama.shared.language import Say, sentence


@contextmanager
def refusals(say: Say) -> Generator[None]:
    try:
        yield
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("media.no_office"))) from None
    except UnknownMediumError, GoneError, OSError:
        raise HTTPException(404, say(sentence("media.gone"))) from None
    except NoFolderError:
        raise HTTPException(409, say(sentence("media.no_folder"))) from None
    except NoPreviewError:
        raise HTTPException(422, say(sentence("media.no_preview"))) from None
    except NoExplorerError:
        raise HTTPException(503, say(sentence("media.no_explorer"))) from None
    except FolderRefusedError:
        raise HTTPException(422, say(sentence("media.folder_refused"))) from None
    except UnreadableError:
        raise HTTPException(503, say(sentence("media.unreadable"))) from None


@contextmanager
def kept(say: Say) -> Generator[None]:
    with refusals(say):
        try:
            yield
        except OSError, SourceError:
            raise HTTPException(503, say(sentence("media.not_saved"))) from None
