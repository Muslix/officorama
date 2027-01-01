# ADR 0004: Der Stand entsteht aus Quellen, jede in ihrem eigenen Takt

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Personen, Last, Team-Dateien, Git und Limit kommen aus ganz verschiedenen Orten, sind verschieden schnell und können einzeln ausfallen. Die Formate von Claude Code
sind nicht dokumentiert. Ein Ausfall darf nie das ganze Büro anhalten.

## Entscheidung

- Jede Quelle steht hinter dem Port `Source` (`buero/ports/sources.py`): Name, Takt, `read()`. `Building` liest jede in einer eigenen Schleife und in einem eigenen Thread.
  Wirft sie, liefert sie einen Hinweis oder antwortet sie 30 Sekunden nicht, bleibt ihre letzte Angabe stehen und der Hinweis erscheint unter `quellen`.
- Ein Thread lässt sich nicht abbrechen, und das Beenden wartet auf ihn. Jede Quelle begrenzt deshalb ihre Zugriffe selbst, auf höchstens 10 Sekunden.
- Die Feierabend-Ampel ist nur grün, wenn alle Quellen lesbar sind, auf die sie sich stützt: Büros, Personen, Last, Team und Git. `Building` sorgt dafür, nicht die Quelle.
- `assemble` setzt daraus den Stand zusammen, als reine Funktion ohne Uhr und System. Auch die Ampel rechnet es dort aus, immer mit der neuesten Angabe jeder Quelle.
- Der Strom schickt immer den ganzen Stand, keine Unterschiede: Er hat wenige Kilobyte, und eine Seite kann nie auf einem falschen Zwischenstand stehen bleiben.
- Echte Quellen sind Adapter in `buero/adapters/`, die `application` der anderen Pakete nutzen. Bis es sie gibt, steht dort `not_connected`.
- Die Vorführung rechnet aus `vorfuehrung/arbeitstag.json` für jede Sekunde dasselbe aus und liefert über dieselben Ports. pydantic (kommt mit FastAPI) prüft die Datei.

## Folgen

Zwei Quellen können bis zu einer Sekunde auseinanderliegen: Jemand testet schon, der Godot-Platz erscheint einen Augenblick später.
Neues im Stand braucht den Typ, `wire.py`, die Vorführung und das Beispiel in `docs/spec.md`; ein Test vergleicht die Ausgabe mit dem Beispiel.
