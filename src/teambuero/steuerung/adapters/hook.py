"""Diesen Pfad ruft eine laufende Sitzung vor und nach jedem Werkzeug auf, und der Hook einer
älteren Fassung liest von hier den, der gilt.

Beide führen nur den Text aus: Wo er liegt, steht in `sys.argv[0]`, ein `__file__` gibt es nicht.
Fehlt der neue Hook, geschieht nichts, denn ein Fehler hielte die Sitzung an.
"""

import os
import sys

if __name__ == "__main__":
    _sources = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), *[os.pardir] * 3)
    _hook = os.path.abspath(
        os.path.join(_sources, "officorama", "steuerung", "adapters", "hook.py")
    )
    if os.path.isfile(_hook):
        sys.argv[0] = _hook
        with open(_hook, "rb") as _file:
            _text = _file.read()
        exec(compile(_text, _hook, "exec"))  # noqa: S102 (ein Skript des Büros selbst)
