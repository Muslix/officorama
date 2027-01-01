# ADR 0088: Das Paket heißt `officorama`, und `teambuero` bleibt als Brücke

- Status: angenommen
- Datum: 2026-12-31
- Ergänzt: [ADR 0058](0058-fassungen.md) (Versionen), [ADR 0085](0085-name-officorama.md) (Name)

## Kontext

Paket, Befehl und MCP-Server hießen `teambuero`. Diesen Namen kennen Dinge, die sich nicht mit umbenennen lassen: die Version, von der jemand aktualisiert oder zu der er zurückgeht, die Startdatei in seinem Ordner und jede Sitzung, die gerade läuft.

**Was immer gilt:** Jede Version startet die andere, vor und zurück, und eine Sitzung von vor dem Wechsel erreicht Hook und Board weiter.

## Entscheidung

- **`src/teambuero` ist nur noch eine Brücke.** Jede Datei darin reicht genau einen Aufruf weiter:

  | Datei | Wer sie aufruft |
  | --- | --- |
  | `__main__.py` | eine ältere Version beim Aktualisieren, die alte Startdatei, der Befehl `teambuero` |
  | `main.py` | niemand; daran erkennt eine ältere Version, dass im Ordner das Programm liegt |
  | `steuerung/adapters/hook.py` | der Hook einer laufenden Sitzung |
  | `board/adapters/entry_call.py`, `mcp_call.py`, `mcp_server.py` | Einstieg und Board einer laufenden Sitzung |

- **Zurück geht es nach dem, was im Ordner liegt.** `package_in` (`shared/pointer.py`) sieht nach, welches Paket eine Version hat, und nimmt zuerst das neue. Danach richten sich Umschalten, Board und Einstieg. Hook und `Officorama starten.bat` sehen selbst nach, denn sie laufen ohne das Paket.
- **Neue Sitzungen bekommen den MCP-Server `officorama`,** mit `mcp__officorama__*` als Freigabe. Laufende behalten `teambuero`: Name und Freigabe stehen in Dateien, die sie beim Start gelesen haben.
- **Was eine ältere Version Wort für Wort vergleicht, bleibt:** die Antwort von `/health`. Die Marken in Dateien und der Ordner zum Zusammenführen heißen seit TB-185 neu, und die alten gelten weiter ([ADR 0085](0085-name-officorama.md)). Bei `/health` versteht diese Version schon beide Namen, damit eine spätere den neuen sagen kann.
- **`scripts/teambuero.ico` bleibt,** denn Verknüpfungen auf dem Desktop zeigen darauf.
- **`scripts/check_name.py` hält den alten Namen draußen.** Jede Ausnahme steht dort mit Grund. Dasselbe Skript benennt um (`--ersetzen`) und merged Branches von vor der Umbenennung (`--mergen origin/main`): Es benennt beide Seiten und ihren gemeinsamen Vorgänger um, bevor es vergleicht. An fünf offenen Branches ausprobiert, blieben genau die Konflikte, die es auch ohne die Umbenennung gab; `git merge` allein hatte bis zu 52.

Verworfen: das alte Paket ganz mitliefern (zwei Programme, die auseinanderlaufen) und beim Aktualisieren die Dateien laufender Sitzungen umschreiben (sie haben sie längst gelesen).

## Was bei Störungen geschieht

| Fall | Folge |
| --- | --- |
| neue Version startet nicht | die alte läuft wieder, unter ihrem alten Namen |
| Strom weg nach dem Zeiger, ohne Büro | Sitzungen erreichen die Version, auf die er zeigt, egal unter welchem Namen sie begannen |
| zweimal gestartet, alt und neu zugleich | wer zu spät kommt, erkennt den anderen an `/health` und geht |
| `git pull`, während eine Sitzung läuft | ihre alten Pfade führen über die Brücke |

`tests/unit/test_bridge.py` spielt das mit echten Prozessen durch. Die Zeilen der alten Version stehen dort wörtlich und ändern sich nicht mehr.

## Wann die Brücke wegfallen darf

Wenn alles drei stimmt:

1. Die laufende und die vorige Version heißen beide `officorama`. Zurück geht es nur eine Version weit.
2. Der eigene Ordner des Nutzers hat die neue Startdatei. Die bringt erst `git pull`, nicht das Aktualisieren.
3. Keine Sitzung von vor der Umbenennung läuft mehr. Nach 30 Tagen ist auch ihr Code weg (ADR 0058).

Mit ihr gehen der Befehl `teambuero`, der alte Name in `package_in`, im Hook und in der Startdatei sowie `--mergen`. Die Marken in Dateien (Einstellungen, Kopie im Projekt) muss das Programm auch danach noch lesen können.

Was mit Datenordner, Schlüsselspeicher, Repo und Zip geschieht, steht in [ADR 0085](0085-name-officorama.md).
