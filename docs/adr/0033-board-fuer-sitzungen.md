# ADR 0033: Sitzungen arbeiten über einen kleinen MCP-Server am Board

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Das Board liegt im Büro und nicht im Projekt ([ADR 0026](0026-board.md)). Sitzungen sollen darin selbst ihre Karte nehmen, ihren Stand melden, prüfen und fragen, auch wenn das Büro zu ist. Sie laufen oft tagelang, und das Büro wird
währenddessen erneuert. Jedes Wort, das sie dafür mitbekommen, kostet Tokens, und zwar bei jedem Schritt.

## Entscheidung

- **MCP statt eines Befehls für die Shell.** Unter Windows geht ein Befehl je nach Sitzung durch Git Bash, PowerShell oder `cmd.exe`, und jede deutet `"`, `%`, `$` und Zeilenumbrüche anders; dazu kommt der Zeichensatz der Konsole.
  Ein Stand wie `Tür „Süd“ ist 5" zu schmal` käme verstümmelt an. MCP schickt JSON über stdin, ganz ohne Shell. Der Server liest und schreibt Bytes und antwortet nur mit ASCII (`\u00fc`). Außerdem kennt die Sitzung die
  Werkzeuge vom Start an, ohne eine Anleitung zu lesen, und sie lassen sich alle zusammen freigeben.
- **Der Server ist nur eine Hülle.** `mcp_server.py` läuft so lange wie die Sitzung und weiß nichts vom Board. Jede Nachricht reicht er an einen neuen Prozess (`mcp_call.py`), der den Code der Version nimmt, die gerade gilt ([ADR 0058](0058-fassungen.md)). Ein
  Update, auch eines, das `board.db` umbaut, gilt damit beim nächsten Aufruf. Beide brauchen nur die Standardbibliothek und nicht `.venv`, die bei einem Update gerade neu entsteht. Das kostet je Aufruf etwa 65 ms (unter Linux gemessen)
  und im Leerlauf nichts.
- **Verworfen: ein Server, der bleibt, und in der Datei steht, ab welcher Fassung sie noch lesbar ist.** Dann müsste jeder Umbau für immer zu altem Code passen, oder laufende Sitzungen verlören das Board. Das hinge an der Sorgfalt bei
  jeder Änderung, und ein Fehler fiele erst beim Nutzer auf. Bei der Hülle hängt es an einer kleinen Datei, und ein Test tauscht das Programm unter laufenden Servern aus.
- **Büro und Person stehen fest, seit das Büro den Zugang gab.** Sie stehen in `%LOCALAPPDATA%\Officorama\board\<Person>.json`, die mit `--mcp-config` in den Start geht. Kein Werkzeug nimmt sie als Angabe, und eine unbekannte Angabe wird
  abgelehnt, nicht übergangen. Name und Rolle liest jeder Aufruf aus `personen.json`: Eine neue Rolle gilt sofort, nur die Liste der Werkzeuge ändert sich erst mit dem nächsten Start.
- **Das Büro kennt jemanden, bevor er kommt.** Es trägt die Person ein und gibt einem neuen Gespräch seine Kennung selbst (`--session-id`). Sonst stritten sich Sitzungsliste und Board darum, wer das ist.
- **Es gelten die Regeln aus `rules.py`,** dieselben wie auf der Seite. Beantworten, Ausblenden, Dateien lesen und andere Büros gibt es als Werkzeug nicht. Verteilen steckt in `ordnen`: Jedes Werkzeug kostet schon leer 50 Tokens, und so
  gilt Zurückstellen und Verteilen zusammen oder gar nicht. Über Ideen entscheidet nur der Nutzer ([ADR 0051](0051-ideen-entscheiden.md)); was die Leitung selbst zurückstellte, holt sie auch zurück ([ADR 0064](0064-wer-prueft-und-wer-zurueckholt.md)).
- **Eine Absage ist eine Antwort.** Regel verletzt, Karte vergeben, Datei gesperrt oder beschädigt, Programm nicht da: Die Sitzung liest einen Satz, was los ist, und arbeitet weiter. Nach 30 Sekunden gibt die Hülle auf und sagt, dass die
  Änderung vielleicht doch ankam.
- **Der Text beim Start kommt vom Server** (`instructions`), so gilt er auch für Sitzungen aus dem Terminal. Er nennt das Board auch dann, wenn noch nichts daran hängt ([ADR 0073](0073-jedes-buero-am-board.md)).
- **Antworten des Nutzers kommen in den Briefkasten** ([ADR 0003](0003-briefkasten.md)). Claude Code liest den Text beim Start nur einmal je Gespräch, das zeigte ein Versuch. Setzt das Büro jemanden fort, legt es darum in den neuen Briefkasten,
  was der Nutzer seit dem letzten Schritt dieses Gesprächs geantwortet hat. Kommt der Server erst beim Fortsetzen dazu, liest sie seinen Text; begann sie an einem leeren Board, sagt ihr der Text von damals, dass ab der ersten Karte nur noch
  das Board gilt. Darum steht in diesem Text nichts, was sich ändert: Das bringt der Einstieg ([ADR 0040](0040-einstieg.md)). Ohne Briefkasten nennt `aufgaben` die Antwort, eine Woche lang.
- **Freigegeben sind genau diese Werkzeuge,** mit `mcp__officorama__*` (vor der Umbenennung unter dem alten Namen, [ADR 0088](0088-bruecke-vom-alten-namen.md)) in der Datei für `--settings`. Sie ändern nur das Board, und das hält alles im Verlauf fest.

## Gemessen

Mit Claude Code 2.1.354 und Opus 5.6 am 28. und 29.12.2026, als Unterschied zweier Aufrufe mit und ohne:

| Was | Tokens | Ziel |
| --- | --- | --- |
| alle Werkzeuge der Leitung (12, seit [ADR 0057](0057-beitraege.md)) | gemessen 1.718 ohne `aufgefallen`, damit und mit `braucht` und `grund` in `ordnen` ([ADR 0064](0064-wer-prueft-und-wer-zurueckholt.md)) nach Zeichen hochgerechnet 2.060 | 2.100 |
| alle Werkzeuge der anderen (11) | gemessen 1.461, mit den Angaben zu einer Idee ([ADR 0051](0051-ideen-entscheiden.md)) und `aufgefallen` nach Zeichen hochgerechnet 1.830 | 2.050, siehe unten |
| alle Werkzeuge des Prüfers (14, seit [ADR 0053](0053-zahlen-und-aenderungen.md)) | etwa 2.700, geschätzt | mehr als 1.500, mit Absicht |
| „meine Aufgaben“ mit 30 Karten und langen Titeln | 377 | 400 |
| Text beim Start | 176 | |
| Einstieg, so lang er höchstens wird | 1.410 | 1.500 |

Das Ziel lag bis zu [ADR 0057](0057-beitraege.md) bei 1.750. `aufgefallen` ließ sich nicht in ein anderes Werkzeug legen: `melden` braucht eine Karte, und `wissen` hat andere Angaben. Einen Rest zu kürzen hieße, Angaben wegzunehmen, die laufende Sitzungen schon kennen. Dafür liest niemand mehr erst im Rückblick, was ihn Stunden vorher betraf. Für die Leitung stieg es mit [ADR 0064](0064-wer-prueft-und-wer-zurueckholt.md) auf 2.100: Ohne `braucht` stellte sie Karten zurück, die nur warten sollten. Mit [ADR 0078](0078-arbeitsregeln-am-board.md) kamen `regeln` für alle und `regel_vorschlagen` für die Leitung dazu, ihr Ziel war seitdem 2.350, mit `auftrag` aus [ADR 0082](0082-auftraege.md) waren es 2.400, mit `regel_entscheiden` ([ADR 0077](0077-meeting-mit-moderator.md)) sind es 2.600. Mit [ADR 0087](0087-nur-diese-antwort.md) nennt `braucht` auch die Antwort, die freigibt. Für alle außer der Leitung steigt das Ziel damit auf 2.050. Für den Nachweis beim Abgeben ([ADR 0090](0090-abgeben-mit-nachweis.md)) blieben beide gleich, dafür wurden andere Beschreibungen kürzer.

## Folgen

- **Werkzeuge und ihre Angaben dürfen nur dazukommen.** Eine laufende Sitzung kennt die Liste von ihrem Start. Auch was `mcp_server.py` an `mcp_call.py` übergibt, bleibt, wie es ist.
- Ein Test hält die Länge der Beschreibungen fest. Wer mehr braucht, misst neu und kürzt anderswo.
- Baut ein Aufruf nach einem `git pull` `board.db` um, bevor das Büro neu gestartet ist, meldet das alte Büro bis dahin eine Datei „von einem neueren Officorama“. Verloren geht nichts. Beim Update auf Knopfdruck kommt das nicht vor.
- Zieht ein Update auf ein anderes Python um und entfernt das alte, sagt das Board laufenden Sitzungen ab, bis sie fortgesetzt werden.
- Eine Sitzung aus dem Terminal bekommt das Board erst mit dem Befehl aus ihrer Karte, und Antworten nur über `aufgaben`: Schreiben kann ihr das Büro weiter nicht.
- Wer das Büro umgeht und die Datei unter `board\` von Hand ändert, kann sich als jemand anderes ausgeben. Das kann auf diesem PC jeder, der `board.db` schreiben darf. Die Regeln schützen vor Versehen, nicht vor Angriffen.
