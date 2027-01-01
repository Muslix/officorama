# ADR 0038: Schlanke Sitzungen laden nur, was an bleibt

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Eine neue Sitzung des Nutzers beginnt mit rund 48.500 Tokens, bevor sie etwas tut: Anleitungen von Plugins, Skills, MCP-Servern und Werkzeugen, die im Team meist niemand braucht. Jede Antwort liest das alles noch einmal aus dem Cache, und der
Kontext ist früher voll. Seine eigenen Sitzungen sollen trotzdem alles behalten, und in `~/.claude` und die Projekte schreibt das Büro nicht.

## Entscheidung

- **Der Weg ist die Datei, die das Büro ohnehin mit `--settings` übergibt** ([ADR 0003](0003-briefkasten.md)). Sie gilt für genau diese Sitzung und geht den Einstellungen von Nutzer und Projekt vor. Abgeschaltet wird mit `enabledPlugins`,
  `deniedMcpServers`, `skillOverrides`, `permissions.deny` mit ganzen Werkzeugnamen und den eigenen Schaltern von Claude Code (Artefakte, Konnektoren, mitgelieferte Skills, Workflows, PowerShell). Hooks und die Freigabe für das Board schreibt das Büro
  danach hinein, sie gewinnen immer.
- **Gespeichert ist, was an bleibt, nicht, was aus ist.** Kommt ein Plugin dazu, ist es in schlanken Sitzungen aus, bis der Nutzer es anhakt. Umgekehrt wüchse die Grundlast mit jedem neuen Plugin von selbst wieder.
- **Was aus ist, ergibt sich erst beim Start:** alles, was dann auf dem PC liegt, ohne das, was an bleibt. Darum bricht kein veralteter Name etwas ab. Kann das Büro eine Datei nicht lesen, bleibt an, was darin steht, und die Ansicht nennt sie.
- **Eine Rolle behält nur mehr als die anderen, nie weniger.** So sagt ein Blick auf „Alle“, was jeder hat, und eine Ausnahme kann niemandem etwas nehmen. Heißt die Rolle anders, geht ihre Ausnahme mit, wie Modell und Aufwand ([ADR 0074](0074-rollen-am-board.md)).
- **Abschalten lässt sich nur, was in einer Liste steht.** Lesen, Schreiben, Befehle, Rückfragen, Nachrichten, die Suche nach Werkzeugen und das Board stehen in keiner. Werkzeuge, die nur zusammen einen Sinn haben, sind eine Gruppe.
- **Skills werden `user-invocable-only`, nicht `off`:** Sie kosten keinen Kontext mehr, und der Nutzer ruft sie im Terminal weiter mit `/` auf. Für die mitgelieferten gibt es nur alles oder nichts.
- **Gezählt wird im Kassenbuch** ([ADR 0019](0019-kassenbuch.md)): Es liest jede Zeile schon. Je Aufruf steht dort Kennung, Zeit, Sitzung und Werkzeug, bei Skill und Helfer auch dessen Name, sonst nichts aus der Eingabe. Die Kennung zählt einmal, auch wenn
  sie in einer Abzweigung wieder vorkommt.
- **Der Vorschlag schaltet nichts ab.** An bleibt, was benutzt wurde; hatte es nur eine Rolle, behält nur sie es, außer bei Werkzeugen. Vor dem ersten Speichern steht er in den Häkchen, der Schalter ist aus. Solange die Protokolle nicht ganz gezählt
  sind, gibt es keinen, denn Ungelesenes sähe aus wie ungenutzt.
- **Grundlast ist der Kontext bei der ersten Antwort,** also gemessen, nicht geschätzt. Abzweigungen beginnen mit einem fremden Gespräch und fehlen darum.

## Geprüft

Mit Claude Code 2.1.354 auf Linux, ohne Anfrage an ein Modell (`claude -p "/context" --settings <Datei>`): 30.800 Tokens ohne und 12.800 mit der Auswahl, wie das Büro
sie schreibt, wenn nur Helfer und Aufgabenliste an bleiben (ohne die Hooks, denn die warten auf Nachrichten). Unbekannte Plugins, Server, Skills und Schlüssel bleiben ohne Meldung,
ein unbekannter Werkzeugname gibt eine Warnung, der Start klappt immer. Einen leeren Servernamen lehnt es ab, darum lässt das Büro ihn weg.

## Folgen

- Wer schon läuft, behält, was er hat. Auch fortgesetzte Sitzungen bekommen beim Start die Auswahl, die dann gilt.
- Das Büro liest die Einstellungen von Claude Code, aus `~/.claude.json` nur die Namen der MCP-Server. Ändert sich dort der Aufbau, findet es weniger und schaltet weniger ab.
- Was der Nutzer selbst mit `/` aufruft, steht nicht als Aufruf im Protokoll und zählt nicht. Die Ansicht sagt es dazu.
- Ohne Git Bash ist PowerShell die einzige Shell. Dann haben die Sitzungen es benutzt und der Vorschlag behält es; wer es von Hand abwählt, liest die Warnung daneben.
- Das Kassenbuch hat zwei Tabellen mehr. Beim ersten Start nach dem Update liest es darum einmal alles neu.
