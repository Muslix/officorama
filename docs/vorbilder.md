# Vorbilder: was wir von anderen übernehmen

Am 28.12.2026 im Quelltext bzw. in der Doku nachgesehen. Wo nichts anderes steht, gilt die MIT-Lizenz: Code darf übernommen werden, dann mit Hinweis in `docs/lizenzen/`. Meist
reicht die Methode, denn unser Aufbau ist ein anderer.

## Pixel Agents ([pixel-agents-hq/pixel-agents](https://github.com/pixel-agents-hq/pixel-agents))

Das bekannteste Büro für Claude Code. Die Lehren stehen dort in `CLAUDE.md`, „Condensed Lessons“.

| Methode | Bei uns |
| --- | --- |
| Hooks sind verlässlich, das Protokoll ist der Rückfall: Zeitgeber für „wartet wohl auf Freigabe“ (7 s ohne neue Zeile) gelten nur, solange keine Hooks kommen | TB-3, TB-19 |
| Meldungen von Windows über Dateiänderungen sind unzuverlässig, immer zusätzlich abfragen | TB-2 |
| Nicht jede `user`-Zeile ist eine Eingabe: `isCompactSummary`, `isVisibleInTranscriptOnly`, `<local-command-…>` und `<command-name>` beginnen keinen Zug | TB-2 |
| `[Request interrupted by user]` beendet einen Zug, ohne dass `turn_duration` oder ein Hook kommt | TB-2 |
| Wird eine Sitzung fortgesetzt, geht das alte Protokoll weiter: am Ende einsteigen, sonst spielt das Büro die Vergangenheit noch einmal ab | TB-2 |
| Wechselt eine Sitzung in einen Worktree, zieht die ganze Protokolldatei in den anderen Ordner um; Stelle behalten | TB-2 |
| Kontext ist eine Momentaufnahme der letzten Antwort, keine Summe; Zeilen von Helfern (`isSidechain`) zählen nicht mit | TB-23 |
| Kurze Zustände mindestens 300 ms zeigen, sonst flackert die Figur | TB-8 |
| Wer auf eine Antwort wartet, bleibt sitzen, sein Zug ist nicht vorbei | TB-8 |
| Blinzeln und Pausen mit zufälligen, meist kurzen und selten langen Abständen, bei Arbeit seltener: wirkt lebendig, kostet nichts | TB-8 |
| Besorgungen als Stapel über dem Grundzustand: hingehen, freien Platz neben dem Ziel suchen, verweilen, zurück; Unterbrechen und Wiederaufnehmen fällt damit ab | TB-9 |
| Sprechblase bleibt acht Sekunden und solange der Zeiger darauf steht | TB-9 |
| Nach einem Abbruch gilt der neue Stand als ganze Wahrheit, verpasste Ereignisse werden nicht nachgespielt | TB-1 |
| Drehbuch für Tests: ein nachgemachtes Claude schreibt zu festen Zeiten Protokollzeilen und Hook-Meldungen in einen Testordner | TB-2, TB-3, TB-19 |

Nicht übernommen: Möbel-Editor, Figuren-Editor, Musik, Haustiere, Pixel-Grafik. Einen eigenen MCP-Server für die Sitzungen haben wir seit TB-52 doch, mit gemessenen Tokens ([ADR 0033](adr/0033-board-fuer-sitzungen.md)).

## agentsview ([kenn-io/agentsview](https://github.com/kenn-io/agentsview), `docs/session-intelligence.md`)

Bewertet Sitzungen nur aus dem Protokoll, ohne KI. Für den Prüfer übernehmen wir die **Signale**, nicht die Note: Eine Schulnote verdeckt, was sich geändert hat.

- Gescheiterte Werkzeugaufrufe und die längste Reihe davon.
- Wiederholungen: derselbe Aufruf mit derselben Eingabe dreimal oder öfter nacheinander.
- Hin und Her: dieselbe Datei dreimal oder öfter kurz nacheinander geändert.
- Zusammenfassungen **mitten in einer Aufgabe** getrennt von denen an einer sauberen Stelle. Nur die ersten kosten etwas. Die Schwelle steht unten in der zweiten Durchsicht.

## ccusage ([ccusage/ccusage](https://github.com/ccusage/ccusage), `rust/adapters/claude/src/dedupe.rs`)

- Eine Antwort erscheint mehrfach, auch über Dateien hinweg: beim Fortsetzen, bei Abzweigungen (`forkedFrom`) und bei `/btw`, dort mit neuer Anfrage-Nummer. Deshalb über alle Dateien nur nach `message.id`
  zählen und bei Kopien die Zeile der Hauptsitzung behalten.
- Zeilen mit dem Modell `<synthetic>` sind Fehlermeldungen ohne Verbrauch, überspringen.

## claude-view ([tombelieber/claude-view](https://github.com/tombelieber/claude-view))

- Zeigt, ob der Cache einer Sitzung noch warm ist. Bei uns an einer angehaltenen oder freien Sitzung: „Weiterlaufen kostet nach 14:20 einmal den vollen Kontext“ (TB-23). Die Dauer (5 Minuten oder 1 Stunde)
  kommt aus `usage.cache_creation` der letzten Antwort.

## werkbuch (Projektmanagement für Menschen und Agenten, MIT)

- Ein Posteingang für alles, was auf einen Menschen wartet (TB-24).
- Ein Kommentar am laufenden Auftrag wird der Sitzung zugestellt und bestätigt; daher „wartet“ und „zugestellt um …“ (TB-20).
- Grenze, wie viele zugleich arbeiten, und nach wenigen vergeblichen Runden entscheidet ein Mensch: daher die Warnungen „mehr als vier“ und „hängt“ (TB-24).
- Gezielt ein Item lesen statt aller, Fragen mit Antworten zur Auswahl und einer Empfehlung, Items, die auf andere warten, und ein Verlauf je Item: daher das Board (TB-51, ADR 0026).

## Zweite Durchsicht, ganze Funktionslisten (28.12.2026)

Pixel Agents 1.7.0, agentsview, claude-view, agents-observe, claude-session-dashboard und ccusage noch einmal gegen den ganzen Bauplan gehalten, dazu weitere Werkzeuge für mehrere Sitzungen.

| Von | Methode | Bei uns |
| --- | --- | --- |
| Pixel Agents (`subagentWatch.ts`) | Helfer schreiben in eigene Dateien | Spec 3.2 |
| Pixel Agents (`autoResume.ts`) | abgerissene Antwort erkennen und fortsetzen. Bei uns nie von selbst, sondern als Warnung mit Knopf | Spec 11 |
| Pixel Agents (`terminal/fileUploads.ts`) | Bild oder Datei einfügen, der Pfad landet in der Nachricht; Ablage räumt sich auf | Spec 8 |
| Pixel Agents (`conversations.ts`) | beim Fortsetzen die fünf neuesten Gespräche mit Titel zeigen; der Platz im Büro bleibt | Spec 8 |
| Pixel Agents (`sessionEnv.ts`) | geerbte `CLAUDE_CODE_*` vor dem Start entfernen, sonst schreibt die neue Sitzung womöglich kein Protokoll | Spec 8 |
| Pixel Agents (`agentDiagnostics.ts`) | „Datei hat Daten, aber 0 Zeilen gelesen“ verrät ein geändertes Format | Spec 3 |
| claude-code-kanban ([NikiforovAll](https://github.com/NikiforovAll/claude-code-kanban), `docs/ui-approvals.md`) | Rückfragen in der Oberfläche beantworten, das Terminal bleibt offen, die erste Antwort gilt | Spec 8, ADR 0003 |
| Gas Town ([gastownhall](https://github.com/gastownhall/gastown), „Problems View“) | „hat Arbeit, kommt aber nicht voran“ als eigene Liste, mit Anstupsen und Übergeben | Spec 8 und 11 |
| agentsview (`internal/signals/heuristics.go`) | Schleifen erkennen, die zwischendurch etwas anderes tun: 6 Fehler in 12 Aufrufen | Spec 11 |
| agentsview (`internal/signals/context.go`) | „mitten in der Aufgabe“: mindestens zwei verschiedene Werkzeuge kommen sowohl in den 10 Aufrufen vor als auch in den 5 nach der Zusammenfassung vor | Spec 7 |
| agentsview (`internal/friction/error_group.go`) | gleiche Fehlertexte bekommen einen Schlüssel: neu, wieder da, weg | Spec 7 |
| claude-view (`insights/handler_benchmarks.rs`) | Quoten statt Summen. Dort überlappen sich die Zeiträume und „vorher 0“ wird „0 % Änderung“; beides bei uns anders | Spec 7 |
| ccusage (`blocks/projection.rs`) | Vorhersage aus dem Tempo. Dort fehlt die Pause seit der letzten Antwort, das schätzt zu hoch; wir rechnen mit den gespeicherten Ständen des Limits | Spec 3.7 |

**Angesehen und nicht übernommen:**

- **Dateien vorher reservieren** (mcp_agent_mail): kostet die Sitzungen Tokens. Git zeigt dieselbe Gefahr ohne sie (Spec 3.4).
- **Hin und Her an derselben Datei** (agentsview): zählt Aufrufe von `Edit`, unsere Sitzungen schreiben über die Kommandozeile.
- **Freigaben im Büro erteilen** (claude-code-kanban): Die Sitzungen laufen im Auto-Modus und fragen fast nie. Freigaben bleiben im Terminal.
- KI-Aufseher, die andere Sitzungen beobachten (Gas Town), Schulnoten, KI-Berichte, Terminal im Browser: kosten Tokens oder bringen dem einen Nutzer nichts.

## An den eigenen Protokollen geprüft (27.12.2026, sieben Sitzungen, 2.956 Antworten)

Keine Antwort stand in zwei Dateien, `<synthetic>` kam nicht vor, viermal wurde unterbrochen, 42 Zusammenfassungen standen als `user`-Zeile da. Die längste Reihe gescheiterter Aufrufe war 4, die Warnung ab
5 hätte also nie falsch gemeldet. Einmal änderten zwei Sitzungen innerhalb von 30 Minuten dieselbe Datei.

Nachtrag 28.12.2026 (1.558 Antworten aus fünf Sitzungen): Vom gewichteten Verbrauch entfielen 38 % auf das Schreiben in den Cache, 35 % auf das Lesen daraus und 26 % auf die Ausgabe. Nach 30 Zusammenfassungen wurde der
Kontext neu eingelesen, das waren 10 %; nach Pausen über eine Stunde nur einmal. Eine Übergabe an einer guten Stelle lohnt sich also eher als eine Warnung vor dem kalten Cache.
