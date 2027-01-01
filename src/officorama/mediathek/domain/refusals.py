"""Was die Mediathek ablehnt oder gerade nicht kann."""


class UnknownMediumError(Exception):
    """Diese Kennung steht nicht in der Liste."""


class GoneError(Exception):
    """Diese Datei ist nicht mehr da, oder sie führt aus dem Ordner hinaus."""


class NoPreviewError(Exception):
    """Aus dieser Datei wird kein Vorschaubild: beschädigt, zu groß oder gar kein Bild."""


class NoExplorerError(Exception):
    """Hier gibt es keinen Explorer, oder er ging nicht auf."""


class UnreadableError(Exception):
    """Git ist da, sagt aber gerade nicht, was zum Projekt gehört."""


class FolderRefusedError(Exception):
    """Diesen Ordner nimmt die Mediathek nicht dazu."""
