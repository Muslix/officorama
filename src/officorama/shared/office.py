"""Die Kennung eines Büros. Das Büro braucht sie und das Board, wenn es seinen Ordner sucht."""

import hashlib
from pathlib import PureWindowsPath


def office_id(folder: str) -> str:
    """Ein Büro ist sein Ordner, also kommt auch die Kennung daher.

    Schließen und wieder eröffnen ergibt dasselbe Büro, `e:` und `E:` ebenso.
    """
    same = str(PureWindowsPath(folder)).casefold()
    return hashlib.sha256(same.encode()).hexdigest()[:12]
