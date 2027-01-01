# 0003: Nachrichten und Hold laufen über Hooks und einen Briefkasten

Stand: 28.12.2026, angenommen

## Kontext

Der Nutzer will Sitzungen aus dem Büro heraus anschreiben und anhalten. Tastendrücke in fremde Fenster zu schicken ist unzuverlässig. Die interne Verbindung zwischen Sitzungen braucht Schlüssel
aus `~/.claude/sessions/*.key`, die uns nichts angehen. Channels verlangen ein installiertes Plugin und sind eine Vorschau.

## Entscheidung

Das Büro startet eine Sitzung mit `claude --name <Rolle> --settings <Datei> --append-system-prompt <Text>` (wie, steht in [ADR 0021](0021-sitzungen-starten.md)). Die Datei bringt nur Hooks, bei schlanken Sitzungen ([ADR 0038](0038-schlanke-sitzungen.md)) was sie nicht laden, und die Freigabe für die Werkzeuge am Board mit ([ADR 0033](0033-board-fuer-sitzungen.md)); die Hooks des Nutzers laufen weiter. Je Start gibt es eine
eigene Kennung und einen Ordner `%LOCALAPPDATA%\Officorama\post\<Kennung>\`. Die Kennung bleibt über `/clear` gleich, die `session_id` nicht.

| Hook | Aufgabe |
| --- | --- |
| `PreToolUse`, `timeout` 43200, `onFailure: "block"` | wartet, solange `hold` im Ordner liegt; gibt **keine** Entscheidung zurück, Freigaben laufen also wie immer |
| `PostToolUse`, `PostToolUseFailure` | bringen eine wartende Nachricht als `additionalContext` mit. Steht `agent_id` in der Eingabe, meldet sich ein Helfer der Sitzung: nichts zustellen |
| `UserPromptSubmit`, `Stop`, `SessionStart` (nur `startup`, `resume`, `clear`), je `asyncRewake: true`, `timeout` 43200 | Wächter im Hintergrund. Er nimmt eine Nachricht nur, solange die Marke `frei` im Ordner liegt, schreibt sie auf stderr und endet mit 2, das weckt die Sitzung. Ein neuer Wächter löst den alten ab |
| `SessionStart` (nur `resume`, `clear`, `compact`) | sagt der Sitzung als `additionalContext`, welches Kennwort gilt |
| `SessionStart` (`startup`, `resume`, `clear`, `compact`), `timeout` 30 | bringt den Einstieg vom Board mit, aus einem eigenen Programm und nicht aus `hook.py` ([ADR 0040](0040-einstieg.md)) |
| `UserPromptSubmit`, `PreToolUse` | löschen die Marke `frei`: Die Sitzung arbeitet |
| `Stop`, `Interrupt`, `StopFailure` | setzen die Marke `frei`. Nach Esc und nach einem API-Fehler kommt **kein** `Stop`; `StopFailure` nennt den Grund (`rate_limit`, `server_error` …) |
| `PermissionRequest`, nur für `AskUserQuestion` | legt die Rückfrage in den Ordner und wartet auf die Antwort des Nutzers aus dem Büro. Sie geht als `allow` mit `updatedInput.answers` zurück. `timeout` 43200, `onFailure: "continue"`: Fällt er aus, bleibt die Frage im Terminal |
| `Notification` | nur `permission_prompt` und `elicitation_dialog` heißen „wartet auf dich“. `idle_prompt` kommt rund eine Minute nach jedem fertigen Zug und wird übergangen |

Der Hook ist ein einzelnes Skript nur mit Standardbibliothek, als `python.exe` mit `args` gestartet (ohne Shell). Er läuft vor und nach jedem Werkzeug und muss deshalb schnell starten.
Er funktioniert auch, wenn das Büro nicht läuft. Weil er eine einzelne Datei sein muss, steht sein Windows-Teil (das Schloss mit `msvcrt`) in `hook.py` und nicht wie sonst in `windows*.py`; der CI-Job
`windows` prüft ihn mit dem echten Skript.

**Kennwort:** Der Text beim Start sagt der Sitzung, dass Nachrichten mit `[Büro <Kennwort>]` vom Nutzer kommen und wie seine Eingaben im Terminal gelten. Das Kennwort ist je Start zufällig. So kann kein
Text aus einer Datei oder Webseite sich als Nutzer ausgeben. Ohne diesen Hinweis hat die Testsitzung eine Nachricht
während der Arbeit übergangen, mit ihm sofort befolgt.
Claude Code liest `--append-system-prompt` nur beim ersten Start eines Gesprächs (geprüft mit 2.1.354). Eine fortgesetzte Sitzung hielt darum das neue Kennwort für falsch und die Nachricht für gefälscht. Sie
erfährt es jetzt vom Hook, aus der Datei `vorstellung` in ihrem Ordner. Weil das beim Zusammenfassen verloren ginge, sagt er es danach noch einmal.

## Umsetzung

- **Der Ordner** gehört beiden Seiten, aber jede Datei schreibt nur eine: das Büro `hold`, die Nachrichten und `rueckfrage-antwort`, der Hook `rueckfrage`, `frei`, `angehalten`, `abgerissen` (die Fehlerart aus `StopFailure`, bis der nächste Zug beginnt oder gelingt), `freigabe`, `antwort`, `sitzung` (die jetzige Kennung) und `wache`
  (welcher Wächter gilt). Meist zählt nur, ob es die Datei gibt und seit wann. Was in `nachrichten/` nicht wie eine Nachricht heißt, stellt der Hook nicht zu: Mit dem Kennwort davor gälte es als Anweisung des Nutzers. `frei` legt das Büro beim Start hin, sonst bliebe eine Nachricht vor der ersten Eingabe liegen.
- **Genau einmal, der Reihe nach:** Nachrichten sind nummerierte Dateien. Zugestellt wird durch Umbenennen nach `zugestellt/`, zurückgezogen durch Löschen, beides gelingt nur einem. Was an einer Nachricht hängt, liegt woanders ([ADR 0027](0027-anhaenge.md)). Ein Schloss auf einer Datei
  lässt immer nur einen Hook zustellen, denn zwei Werkzeuge können zugleich fertig werden. Er nimmt alles, was wartet, bis 9.500 Zeichen: Ab 10.000 reicht Claude Code nur den Anfang weiter. Lässt sich
  nichts mehr sagen, legt er die Nachrichten zurück.
- **Ein Fehler hält niemanden auf:** Das Skript endet immer mit 0, außer der Wächter beim Wecken. Es startet über eine Zeile, die erst nachsieht, ob es da ist: Python endet sonst mit 2, und das heißt „nicht
  weiter“. Übrig bleibt Python selbst: Startet es nicht, hält `onFailure: "block"` das Werkzeug an, auch ohne Hold. Ohne diese Angabe liefe eine angehaltene Sitzung nach zwölf Stunden von selbst
  weiter, auch wenn der PC dazwischen schlief.
- **Leise Hinweise** ([ADR 0057](0057-beitraege.md)) sind Nachrichten, deren Datei auf `-hinweis.txt` endet. Vor ihnen steht kein Kennwort, denn sie kommen aus dem Team und nicht vom Nutzer. Der Wächter nimmt sie nur mit, wenn auch
  eine Nachricht wartet; allein wecken sie niemanden.
- **Abgeholt heißt nicht gelesen** (Nachtrag vom 31.12.2026, TB-173). Der Wächter holt eine Nachricht nur ab, solange `frei` liegt, und jeder Zug nimmt `frei` weg oder schreibt es an seinem Ende neu. Ist eine zugestellte Nachricht jünger als `frei`, hat sie noch keinen Zug ausgelöst. Nach zwei Minuten sagt das Büro das, statt „zugestellt“ zu zeigen.
  Es rechnet nur mit den Zeiten der Dateien und dem letzten Zugende im Protokoll, merkt sich also nichts, und nach einem Neustart gilt dasselbe. Noch einmal geschickt wird nichts, und solange bleibt auch eine Karte bei der Sitzung, die sie abgeholt hat: Sobald sie weiterläuft, liest sie alles.
- **Hold gilt auch für Helfer** der Sitzung, sonst verbrauchten sie weiter. Sie melden aber nichts: Wartet nur ein Helfer, steht weiter „hält an“ da. Während Hold wird nichts zugestellt.
- **„Angehalten“ heißt, es läuft nichts mehr.** Das steht erst da, wenn die Sitzung vor einem Schritt wartet, oder wenn ihr Zug zu Ende ist (`frei`) und auch Sitzungsliste und Protokoll nichts Laufendes
  mehr nennen. `frei` allein genügt nicht: Ein Test im Hintergrund oder ein Helfer rechnet dann vielleicht weiter.
- **Nach Esc** bringt `PostToolUseFailure` mit `is_interrupt` keine Nachricht mit, sie bliebe ungelesen im Gespräch. Das übernimmt der Wächter.
- **Zu welcher Sitzung** ein Ordner gehört, sagt zuerst die gemeldete Kennung, danach der Prozess: So stört es nicht, dass Hook und Sitzungsliste zu verschiedenen Zeiten von `/clear` erfahren. Setzt jemand die
  Sitzung von Hand fort, hat sie keine Hooks mehr und ist nicht steuerbar.
- **Rückfrage und Antwort sind zwei Dateien.** Der Hook legt die Fragen mit einer neuen Kennung hin, das Büro nennt sie in seiner Antwort: So gilt eine alte Antwort nie für eine neue Frage. Die erste vollständige Antwort
  zählt, eine zweite lehnt das Büro ab. Was der Hook nicht versteht oder was nicht jede Frage beantwortet, übergeht er und wartet weiter, die Frage steht ja im Terminal. Darum schreibt das Büro die Datei einfach hin,
  statt sie umzubenennen: Das scheitert unter Windows, während der Hook darin liest. Aus demselben Grund leert der Hook seine Datei und löscht sie nicht.
- **Wann eine Rückfrage vorbei ist,** sagt der nächste Hook: `PostToolUse` für `AskUserQuestion` nach der Antwort im Terminal, sonst das Ende des Zuges oder die nächste Eingabe. Er leert `rueckfrage`, und der wartende Hook
  hört innerhalb einer Viertelsekunde von selbst auf. Andere Werkzeuge zählen nicht, sie können nebenher fertig werden. Bleibt die Datei doch liegen, weil der Hook abgewürgt wurde, gilt sie nicht mehr, sobald die
  Sitzungsliste danach `idle` sagt.
- **Nur `AskUserQuestion`:** Das steht als `matcher` in den Einstellungen und noch einmal im Skript. Das Büro soll nie eine Freigabe erteilen, auch nicht durch einen Fehler in einer der beiden Stellen.
- **Aufgeräumt** wird eine Minute, nachdem die Sitzung zu Ende ist, mit allem, was dann noch wartet. Nie, solange in der Sitzungsliste vielleicht eine laufende Sitzung fehlt (ADR 0021). Wer sich nie gemeldet hat, behält seinen Ordner einen Tag.

## Am PC geprüft (Claude Code 2.1.358, Windows, 28.12.2026)

- Hooks aus `--settings` laufen ohne Rückfrage. In einem neuen Ordner fragt Claude Code vorher, ob ihm vertraut wird, und schlägt „No“ vor.
- Hold hielt 17 und 26 Sekunden vor dem ersten Werkzeug, danach lief die Sitzung normal weiter.
- Im Leerlauf weckte eine Nachricht die Sitzung in unter einer Sekunde, sie befolgte sie. Im Terminal steht dabei „Stop hook feedback“.
- Der Wächter darf nur im Leerlauf nehmen. Sonst schnappt er Nachrichten weg, die `PostToolUse` zustellen soll. Dafür gibt es die Marke `frei`, und eine Nachricht wird
  durch Umbenennen der Datei genommen, damit sie genau einmal ankommt.
- **Nach Esc** weckte eine Nachricht die Sitzung sofort, weil der Wächter schon mit der Eingabe gestartet war. Wer ihn erst bei `Stop` startet, lässt sie liegen. Auf das Wecken folgt wieder
  `UserPromptSubmit`, also steht der nächste Wächter bereit.
- **Rückfrage:** Sie stand sofort im Terminal, während der Hook wartete. Einmal kam die Antwort aus der Datei, einmal mit Enter im Terminal, beide Male lief die Sitzung mit der richtigen Antwort weiter.
  Ob Claude Code den wartenden Hook nach einer Antwort im Terminal beendet, ist nicht geprüft: Er muss selbst aufhören, sobald `PostToolUse` für `AskUserQuestion` kommt.
- Nicht geprüft: Wecken nach `StopFailure`.

## Folgen

- Schon laufende Sitzungen sind nicht steuerbar, bis sie über das Büro fortgesetzt werden.
- Hold greift nur zwischen zwei Schritten, nicht mitten im Nachdenken oder in einem laufenden Befehl.
- Wartet die Sitzung vor einem Schritt, sagt die Sitzungsliste nichts über einen Befehl, den sie vorher in den Hintergrund geschickt hat. Er läuft zu Ende, während schon „angehalten“ dasteht; zu sehen ist er
  an ihrer Last.
- Stellt eine Sitzung zwei Rückfragen in zwei Aufrufen im selben Augenblick, zeigt das Büro nur die letzte. Die andere steht im Terminal. Helfer fragen nur dort.
- Stirbt ein Terminal mit offener Rückfrage, während das Büro geschlossen ist, wartet ihr Hook, bis das Büro wieder läuft und aufräumt, höchstens zwölf Stunden.
- Ein Wächter wartet höchstens zwölf Stunden. Liegt eine Sitzung länger still, kommt eine Nachricht erst mit der nächsten Eingabe im Terminal an.
- Nach etwa einer Stunde Hold ist der Cache weg; das Weiterlaufen liest den Kontext einmal neu.
