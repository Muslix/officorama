# ADR 0021: Sitzungen starten, fortsetzen und ihr Fenster holen

- Status: angenommen
- Datum: 2026-12-28
- Ergänzt durch [ADR 0037](0037-terminals-im-hintergrund.md): Voreingestellt öffnet eine eigene, versteckte Konsole das Startskript, nicht Windows Terminal. Was hier über Windows Terminal steht, gilt für „mit Fenster“.

## Kontext

Der Nutzer will vom leeren Tisch aus jemanden starten oder ein beendetes Gespräch fortsetzen (Spec 8). Zwischen Knopf und Sitzung liegen drei Programme, die eine Befehlszeile je nach eigenen Regeln lesen: Windows
Terminal trennt an `;`, `cmd.exe` deutet `"`, `&` und `%`, falls `claude` eine `.cmd` ist, und Python setzt Listen wieder zu einer Zeile zusammen. Setzt man eine laufende Sitzung ein zweites Mal fort, schreiben
zwei Prozesse in dasselbe Protokoll. Und eine Sitzung, die `CLAUDE_CODE_*` von einer anderen erbt, hält sich für deren Helfer.

## Entscheidung

- **Ein Startskript statt einer langen Zeile.** Windows Terminal bekommt nur Ordner, Titel und `python start.py <Datei>`. Was zu starten ist, steht als `start.json` im neuen Briefkasten (ADR 0003). Das Skript nimmt
  `CLAUDECODE` und alle `CLAUDE_CODE_*` aus der Umgebung und startet `claude` mit einer Liste von Argumenten. Ist es eine `.cmd`, baut es die Zeile für `cmd.exe` nach den Regeln der Rust-Standardbibliothek. Wie der
  Hook braucht es nur die Standardbibliothek.
- **Ohne Windows Terminal eine gewöhnliche Konsole.** Dasselbe Startskript läuft dann in `conhost`. Anders als Windows Terminal schließt es sich mit seinem Programm; darum wartet das Skript dort nach einem Fehler auf die Eingabetaste.
- **`claude.cmd` startet nicht auf `\\server\…`.** `cmd.exe` kennt dort kein Arbeitsverzeichnis und wechselt still in den Windows-Ordner. Das Büro sagt vorher ab und rät zum Laufwerksbuchstaben. `claude.exe` darf.
- **Kein ungeprüfter Text im Befehl.** Gestartet wird nur mit den Rollen, die das Büro anbietet: seinen eigenen ([ADR 0074](0074-rollen-am-board.md)), sonst den zum Projekt vorgeschlagenen ([ADR 0029](0029-team-einrichten.md)) und denen, die es überall erkennt, dazu die drei festen der fertigen Vorlagen ([ADR 0043](0043-vorlagen-fuer-den-ersten-auftrag.md)). Die Datei schreiben auch Sitzungen. Darum zählt aus ihr nur,
  was `roles_from` bei „Team einrichten“ annähme: Buchstaben, Ziffern, Leerzeichen und Bindestriche, höchstens 40 Zeichen und zwölf Rollen. Alles andere fehlt in der Auswahl, und der Server lehnt es ab. Er prüft bei jedem
  Start neu gegen denselben Stand, den die Seite zeigt. Was die Rolle macht, steht nur auf der Seite, nie im Befehl. Das Projekt im Namen ist der Name des Ordners, nicht der des Büros, und verliert alles, was eine Shell deuten könnte. Eine
  Kennung zum Fortsetzen gilt nur, wenn ihr Protokoll im Ordner dieses Büros oder einem seiner Worktrees liegt.
- **Wer kommt, steht vorher fest.** Ein neues Gespräch bekommt seine Kennung vom Büro (`--session-id`), und jeder Start den Zugang zum Board (`--mcp-config`), siehe [ADR 0033](0033-board-fuer-sitzungen.md). In beiden steht nichts, was jemand
  geschrieben hat.
- **Nie zweimal dasselbe Gespräch.** Drei Dinge verhindern es: die Sitzungsliste, ein Schloss je Kennung (`%LOCALAPPDATA%\Officorama\start\<Kennung>.schloss`), das das Startskript hält, solange `claude` läuft, und 30 Sekunden
  Gedächtnis nach dem Knopfdruck. Das Schloss gilt auch nach einem Neustart des Büros und solange Claude noch fragt, ob es dem Ordner trauen darf; dann steht die Sitzung noch in keiner Liste.
- **Wer nicht sicher ist, setzt nichts fort.** Ist ein Eintrag der Sitzungsliste nicht zu verstehen, etwa nach einem Update von Claude Code, fehlt vielleicht eine laufende Sitzung. Das Büro bietet dann keine frühere an und
  sagt, warum; neu beginnen geht weiter. Ob jemand fehlt, zeigt der Dateiname: Er ist die Nummer des Prozesses. Ist der zu Ende, oder begann er erst nach dem letzten Schreiben, ist der Eintrag nur liegen geblieben, etwa nach
  einem Absturz des PCs. Wer schon einmal zu lesen war, gilt weiter als da. Deshalb gibt es nur eine `RunningSessions` für das ganze Büro.
- **Eine besetzte Rolle ist eine Frage, keine Absage.** Der Server antwortet mit 428, die Seite fragt nach und schickt es mit `trotzdem` noch einmal. Dasselbe gilt 30 Sekunden lang, wenn jemand mit dieser Rolle gerade startet.
- **Ein Fenster je Sitzung.** So bringt „Fenster nach vorn“ genau eine. Sein Titel ist fest der Name, den das Büro vergibt. Vergibt es keinen, bestimmt ihn Claude Code. Das Fenster findet ein kurzer eigener Prozess,
  der sich an die Konsole der Sitzung hängt; das Büro gäbe dafür seine eigene her. Im Terminal von VS Code hilft der Baum der Prozesse. Laufen mehrere in einem Fenster, nennt die Seite den Reiter, denn umschalten kann
  ihn von außen niemand.
- **Frühere Sitzungen** liest das Büro aus den Protokollen: höchstens 40 je Büro, je Datei 1 MB vom Anfang und 256 KB vom Ende, und nur so viele, bis fünf zur Rolle passen. Die Rolle weiß das Büro, sonst sagen sie der Name
  oder die ersten Sätze. Angeboten wird nur, wessen Ordner noch da ist, denn Claude Code findet ein Gespräch nur dort wieder.
- **„Meeting“ ist ein Entwurf.** Er steht im Feld der Leitung, der Nutzer liest ihn und schickt ihn selbst ab. Einen angefangenen Entwurf ergänzt er, statt ihn zu ersetzen. „Feierabend“ geht an alle ([ADR 0049](0049-feierabend.md)).

## Folgen

- Scheitert ein Start, verschwindet sein Briefkasten gleich wieder. Scheitert erst `claude`, bleibt das Fenster mit der Meldung offen.
- Eine Rolle, die der Nutzer nur in der Karte vergeben hat, lässt sich nicht neu starten. Wer sie hat und gegangen ist, lässt sich fortsetzen und behält seinen alten Namen. Startbar wird sie mit einer Zeile in `ABLAUF.md`.
- Ändert sich `ABLAUF.md`, während das Startfenster offen ist, verschwindet eine Rolle dort. Kommt der Klick zuvor, sagt der Server ab, und niemand startet.
- Nach `/clear` bleibt das Schloss bei der alten Kennung, bis das Fenster zu ist. So lange lässt sich das alte Gespräch nicht fortsetzen, und die Absage nennt das offene Fenster.
- Auch `CLAUDE_CODE_*`, die der Nutzer selbst in Windows gesetzt hat, fehlen der neuen Sitzung, etwa `CLAUDE_CODE_GIT_BASH_PATH`. In der `settings.json` von Claude Code unter `env` gelten sie weiter.
- Modell und Aufwand stehen immer als eigene Argumente dabei ([ADR 0025](0025-modell-und-aufwand.md)). Beim Ablösen kommt ein fester erster Auftrag dazu, in dem nur die geprüfte Rolle wechselt ([ADR 0035](0035-uebergeben-und-abloesen.md)).
- Sitzungen, die der Nutzer selbst im Terminal startet, kennt nur die Sitzungsliste. Startet er eine genau in dem Augenblick, in dem er sie auch im Büro fortsetzt, laufen zwei.
