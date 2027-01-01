# ADR 0026: Aufgaben und Fragen liegen im Büro, nicht im Projekt

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Aufgaben, Fragen, Entscheidungen und Übergaben standen in Markdown-Dateien im Projekt. Was das kostet, ließ sich am 28.12.2026 an einem Projekt mit fünf Arbeitskopien messen: Darin lagen drei verschiedene Stände
der Aufgaben, wer in einem Worktree arbeitet, liest also leicht einen alten. Nur die Leitung darf die Datei ändern, sie trägt jeden Schritt nach und ist der Engpass. Und das Büro muss Text deuten: Einmal stand
„In Arbeit 0“ an der Wand, obwohl alle arbeiteten (TB-34). Der Nutzer will außerdem mehrere Projekte so führen.

## Entscheidung

- **Was den Code beschreibt, bleibt beim Code. Was die Arbeit beschreibt, liegt im Büro:** Aufgaben, Fragen, Entscheidungen und Übergaben. Das Büro schreibt von selbst weiter nichts ins Projekt; eine Kopie zum Lesen legt es nur auf Wunsch dorthin ([ADR 0034](0034-sicherung.md)).
- **Nicht werkbuch selbst:** Es braucht einen Server und das Netz, das Büro läuft nur auf diesem Rechner (ADR 0002). Übernommen ist, was sich dort bewährt hat: gezielt eine Karte lesen statt alles, Fragen mit
  Antworten zur Auswahl und einer Empfehlung, Karten, die auf andere warten, und ein Verlauf, der sagt, wer was wann getan hat.
- **SQLite statt PostgreSQL:** ein PC, ein Nutzer, nichts zu installieren, und die Sicherung ist eine Datei. PostgreSQL lohnt sich erst, wenn mehrere Rechner oder Menschen zugleich daran arbeiten. Damit der
  Wechsel dann klein bleibt, liegt alles SQL in `board/adapters/`, und keine Regel steht in der Datenbank.
- **Die Regeln sind reine Funktionen** in `board/domain/rules.py`: alte Karte hinein, neue heraus oder ein Satz, warum nicht. Seite und Sitzungen gehen durch dieselben. Eine
  Absage nennt nur Schlüssel und Werte (`refusals.py`), die Sätze stehen in beiden Katalogen (ADR 0024). Der Nutzer heißt am Board `du`: Auf der Seite ist er „Du“, für eine Sitzung „der Nutzer“.
- **Lesen, prüfen und schreiben in einer Transaktion, die sofort sperrt** (`BEGIN IMMEDIATE`). Sonst sähen zwei Programme zugleich, dass eine Karte frei ist. Bricht etwas ab, gilt nichts davon.
- **Eine Fassung schützt die Texte.** Wer auf einer alten schreibt, bekommt die neue zurück, statt sie zu überschreiben. Steht schon da, was jemand schreiben will, ist es gut: Dann kam nur die Antwort auf
  denselben Schritt nicht an. Verschieben, Verteilen und Kommentieren ändern die Fassung nicht, sie stören niemanden beim Schreiben.
- **Nicht `shared/database.py`:** Das legt eine beschädigte Datei beiseite und beginnt neu, weil sich `verlauf.db` und `verbrauch.db` entbehren oder nachlesen lassen. Was am Board steht, gibt es nirgends sonst.
  Eine beschädigte oder neuere `board.db` bleibt darum unberührt, und das Büro sagt, was los ist. Zurück geht es nur über eine Sicherung, die der Nutzer wählt.
- **WAL, und jeder wartet bis zu fünf Sekunden.** Nur beim Umschalten auf WAL wartet SQLite nicht von selbst: Legten sechs Programme die Datei zugleich an, bekam in 8 von 15 Versuchen mindestens
  eines sofort „gesperrt“. Darum versucht `BoardFile` es in dieser Zeit selbst noch einmal; danach ging es 60-mal hintereinander gut.
- **Der Aufbau wächst Schritt für Schritt** (`STEPS`, gezählt in `PRAGMA user_version`). Ein Schritt, den es einmal gab, ändert sich nie mehr. Bricht ein Umstieg ab, ist die Datei wie zuvor.
- **Nichts wird gelöscht, nur ausgeblendet.** Karten, Fragen und Wissen ([ADR 0052](0052-wissen.md)) teilen sich deshalb je Büro eine Nummernfolge ohne Lücken und Wiederholungen, und „braucht 12“ kann beides meinen.
- **Verlauf und Kommentare sind eine Tabelle.** Ihre höchste Nummer je Büro ist `aenderung` im Stand: Daran sieht die Seite, dass sie das Board neu holen muss, und das Büro, ob es neu zählen muss.
- **Wer die Karte je hatte, prüft sie nicht.** Ausgenommen ist der Nutzer, er hat das letzte Wort. Eine Karte, die niemandem zugeteilt ist, nehmen nur er und die Leitung, sonst verteilte sich das Team selbst.

## Folgen

- Der Wechsel geschieht in Schritten. Die Sitzungen erreichen das Board über eigene Werkzeuge ([ADR 0033](0033-board-fuer-sitzungen.md)), der Nutzer in der großen Ansicht ([ADR 0038](0038-board-ansicht.md)).
- Neue Regeln gehören in `rules.py` und bekommen einen Test, nicht in die Seite und nicht in den MCP-Server.
- Das Board hängt an der Kennung des Büros, und die kommt vom Ordner. Zieht ein Projekt um, beginnt dort ein leeres Board; das alte steht noch in der Datei.
- Gesichert wird sie jeden Tag und vor jedem Umstieg des Aufbaus: [ADR 0034](0034-sicherung.md).
- Fehlt die Datei, sind alle Boards leer. Angelegt wird sie erst mit der ersten Karte oder Frage.
