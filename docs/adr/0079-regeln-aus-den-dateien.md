# ADR 0079: Die Regeln aus den Dateien holt der Nutzer einmal, und danach zählt keine mehr

- Status: angenommen
- Datum: 2026-12-31
- Ergänzt: [ADR 0078](0078-arbeitsregeln-am-board.md) (woher die ersten Regeln kommen), [ADR 0073](0073-jedes-buero-am-board.md) (derselbe Weg wie für Aufgaben)
- Löst ab: [ADR 0074](0074-rollen-am-board.md) und [ADR 0029](0029-team-einrichten.md) darin, dass ein Team an `ABLAUF.md` zu erkennen ist

## Kontext

Ältere Projekte haben ihre Regeln in `ABLAUF.md`, `LEITUNG.md` und unter „Regeln für alle“ in `AUFGABEN.md`. Vieles darin regelt inzwischen das Büro. Solange beides gilt, liest jede Sitzung doppelt, und niemand weiß, was zählt.

**Was immer gilt:** Kein Text geht verloren, und keine Datei im Projekt wird vom Büro geändert.

## Entscheidung

- **Der Nutzer wählt aus, das Büro schlägt nur vor.** Es zerlegt die Dateien in Absätze, Punkte und Zeilen und lässt keinen Text weg, auch keinen Kommentar, wo immer er steht, und keine Überschrift, unter der nichts steht. Nicht angehakt ist, was es selbst regelt, erkannt an Überschriften und festen Wörtern. Irrt es sich, kostet das einen Klick.
- **Dass übernommen ist, steht im Verlauf des Boards** (`arbeitsregeln_uebernommen`), nicht in den Einstellungen und nicht in einer neuen Tabelle. Es zieht so mit jeder Sicherung um, und das Board behält sein Schema. Der Eintrag nennt, welche Absätze der Nutzer sah. Daran erkennt das Büro, was später neu ist. Es zählt nur der Text: Eine andere Überschrift oder ein anderer Umbruch macht nichts neu.
- **Im Zweifel ist es eine Regel.** Der Name einer ganzen Datei („Übergabe: Leitung“) wählt nichts darin ab, nur ein Abschnitt tut das. „Höchstens zwei gleichzeitig“ regelt das Büro nur, wenn Sitzungen, Rollen oder Personen gemeint sind. Aus dem Kopf von `AUFGABEN.md` kommt, was sich selbst eine Regel nennt; was dort sonst noch steht, nennt ein Satz. Umgekehrt ist nicht angehakt, was unter „Offene Absprachen“ steht und sich nicht selbst eine Regel nennt: Das sind oft Notizen für den Tag, und eine veraltete Notiz bekäme sonst jede Sitzung bei jedem Start.
- **Der Eintrag nennt auch die Lesart,** mit der das Büro die Dateien zerlegte. Findet eine spätere darin mehr, weiß das Büro nicht, ob es neu ist oder immer dastand. Es meldet sich deswegen nicht, zeigt es erst in der nächsten Vorschau, nicht angehakt, und bittet die Leitung, es beim Wegräumen stehen zu lassen und dem Nutzer zu nennen. Der Preis: Was so ein Büro nach dem Übernehmen neu in den Kopf von `AUFGABEN.md` schreibt, fällt bis dahin nicht auf.
- **Ab da ist die Datei für das Büro keine Quelle mehr.** Ein Team ist eines, wenn seine Rollen am Board stehen ([ADR 0086](0086-team-ohne-dateien.md)); wer hier übernimmt, bekommt sie dabei, auch ohne Tabelle. Die Zahl der Aufgaben bis zum Rückblick steht seitdem in den Einstellungen des Büros.
- **Texte des Büros nennen `ABLAUF.md` nur, solange sie gilt.** Nachrichten, die davor und danach passen müssen, sprechen von den Regeldateien des Teams.
- **Wegräumen darf nur eine Sitzung,** auf Wunsch des Nutzers. Die Nachricht bittet sie, vorher noch einmal durchzusehen, was liegen blieb. Sie kommt erst, wenn dort nichts Neues wartet und keine alte Übergabe mehr daliegt, denn deren Ordner nennt vielleicht nur die Tabelle in `ABLAUF.md`. `AUFGABEN.md` nennt sie nie zum Löschen.

| Fall | Was geschieht |
| --- | --- |
| Zweimal übernommen | Was schon gilt, wird übersprungen. Nichts steht doppelt da. |
| Zwei Fenster zugleich | Das Board schreibt nacheinander. Die zweite Übernahme findet alles schon vor. |
| Abbruch mittendrin, oder eine Regel geht nicht | Alles läuft in einer Transaktion: Es gilt keine, und die Dateien zählen weiter. |
| Die Datei ändert sich nach der Vorschau | Die Prüfsumme passt nicht, 409. Der Nutzer sieht sie neu, seine Änderungen bleiben. |
| Erst die Datei gelöscht, dann übernommen | Es gibt nichts zu holen, das Büro sagt es. |
| Zurückholen aus einer Sicherung von vorher | Übernommen bleibt übernommen. |
| Zurückholen, nachdem `board.db` weg war | Der Eintrag kommt mit den Regeln zurück. |
| Das Board ist gerade nicht zu lesen | Es gilt, was zuletzt bekannt war, sonst zählten die alten Dateien kurz wieder. |

Verworfen: alles von selbst zu übernehmen (dann stünde am Board, was das Büro längst anders regelt), eine Sitzung die Regeln eintragen zu lassen (sie kürzt, und niemand merkt es) und die Dateien nach dem Übernehmen selbst zu ersetzen (das Büro sieht nur zu).

## Folgen

- Bis der Nutzer übernimmt, steht an der Tafel „Arbeitsregeln“, dass die Dateien noch gelten.
- Neue Teams haben keine `ABLAUF.md` und sehen den Hinweis nie.
- Erkennt das Büro etwas nicht als geregelt, ist es angehakt. Lieber eine Regel zu viel als eine, die fehlt.
