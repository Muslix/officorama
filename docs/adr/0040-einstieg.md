# ADR 0040: Ein kurzer Einstieg vom Board, und Übergaben an der Karte

- Status: angenommen
- Datum: 2026-12-29
- Geändert am 2026-12-31: Berichtigen nach dem Abgeben, und die Rolle ausdrücklich meinen (TB-139)
- Ergänzt durch: [ADR 0066](0066-dem-hauptbranch-folgen.md) (Aufholen als erster Schritt), [ADR 0070](0070-von-selbst-weitermachen.md) (von selbst weitermachen), [ADR 0072](0072-uebergaben-nur-am-board.md) (Übergaben gibt es nur am Board), [ADR 0074](0074-rollen-am-board.md) (er nennt auch das Team), [ADR 0078](0078-arbeitsregeln-am-board.md) (Arbeitsregeln haben eigenen Platz danach)

## Kontext

Eine Sitzung las zum Anfangen Team-Dateien, die mit jeder Aufgabe wuchsen: 57.000 bis 77.000 Tokens, bevor sie etwas tat, und danach bei jedem Schritt wieder. Was sie wirklich braucht, steht seit [ADR 0033](0033-board-fuer-sitzungen.md)
am Board. Nur die Übergabe lag noch in `UEBERGABE.md`, eine je Rolle, in der sich alles sammelte.

**Was immer gilt:** Der Einstieg entsteht aus Daten, ohne KI. Gekürzt wird sichtbar („… mehr mit Karte 12“), nie still.

## Entscheidung

- **Eine Übergabe ist ein Eintrag im Verlauf der Karte** (`uebergabe`), höchstens 1.500 Zeichen, geschrieben mit `melden` und `uebergabe`. Die neueste gilt, ältere bleiben im Verlauf. So wächst nichts, `board.db` bleibt, wie sie ist, und
  Sicherung und Zurückholen ([ADR 0034](0034-sicherung.md)) gelten schon. Schreiben darf sie nur, wer die Karte hat.
- **Unter „Prüfen“ berichtigt, wer sie zuletzt gebaut hat.** Ein Irrtum fällt oft erst nach dem Abgeben auf, und ein Kommentar daneben hilft nicht, denn der Einstieg zeigt die Übergabe. Ist die Karte wieder offen, bei jemand anderem oder fertig, geht es nicht mehr: Dann schreibt an ihr, wer sie als Nächstes nimmt, und eine
  späte Berichtigung verdeckte dessen Stand.
- **Ohne Karte gilt sie für die Rolle** und steht unter der Nummer 0. Die vergibt das Board nie, denn es zählt ab 1. Mit mehreren Karten muss die Sitzung sagen, für welche. Wer eine Karte hat und trotzdem die Rolle meint, gibt
  diese 0 als `nummer` an: Eine neue Angabe hätte jede Sitzung Tokens gekostet, und laufende kennten sie nicht.
- **Der Einstieg hat höchstens 2.700 Zeichen,** gemessen sind das 1.410 Tokens. Das halten Tests mit beliebigen Karten und mit den Höchstwerten fest. Die Übergabe bleibt immer ganz: Wo es weitergeht, steht in ihr. Wird es eng, weicht zuerst die
  Beschreibung der Karte bis auf 300 Zeichen, dann fehlen Zeilen der Listen, zuletzt die Antworten des Nutzers. Eine Zeile sagt dann, womit man sie liest. Listen haben höchstens drei Zeilen und nennen den Rest als Zahl.
- **Er kommt über einen Hook** (`SessionStart` beim Start, Fortsetzen, nach `/clear` und nach einer Zusammenfassung). Der Text des MCP-Servers taugt dafür nicht: Den liest Claude Code nur einmal je Gespräch. Dort steht jetzt nur noch, was
  immer gilt. Dasselbe liefert jederzeit das Werkzeug `einstieg`, auch in Sitzungen aus dem Terminal, die keine Hooks haben.
- **Der Hook stört nie.** Ist das Board leer oder nicht zu lesen, sagt er nichts. Fehlt das Programm, geschieht nichts. Nach 30 Sekunden beginnt die Sitzung ohne ihn.
- **Was die Rolle macht,** weiß nur das Büro. Es schreibt es beim Start in `board\<Person>.rolle.json` neben den Zugang. Hat die Person inzwischen eine andere Rolle, gilt es nicht mehr.
- **„An denselben Dateien“** heißt: Eine andere Karte in Arbeit nennt dieselbe Datei oder einen Ordner darüber. Mehr weiß das Board nicht. Was Git dazu sieht ([ADR 0030](0030-ueberschneidungen.md)), zeigt das Büro dem Nutzer, der Einstieg
  muss auch ohne laufendes Büro stimmen.
- **Ampel und Ablösung fragen nur das Board.** Ein Commit nach der Übergabe macht sie alt. Dazu braucht jede Karte in Arbeit eine Übergabe von dem, der sie hat. Wer gegangen ist, hält damit die Ampel nicht auf,
  denn er schreibt keine mehr. Auch Rollen, die nur das Büro kennt, schulden eine. Karte und Ampel fragen dafür dieselbe Funktion (`by_role`).
- **Zum Ablösen muss die Übergabe an jeder Karte jünger sein als die Bitte.** Sonst verdeckte die neueste an einer Karte eine alte an einer anderen, und die frische Sitzung läse einen überholten Stand. Ist die alte Sitzung schon gegangen,
  gilt, was dasteht: Eine neuere kommt nicht mehr. Die Ampel prüft je Karte nur, ob eine dasteht: Welche Commits zu welcher Karte gehören, weiß Git nicht sicher.
- **Beim Ablösen gehen die Karten mit,** noch bevor die frische Sitzung startet, denn gleich danach liest sie ihren Einstieg. Startet sie nicht, gehen sie zurück. Lässt sich das Board nicht schreiben, startet niemand.

- **Gemessen wird am Protokoll,** was jede Sitzung bis zur ersten Arbeit liest (Spec 3.7). Wie viele Tokens eine Datei kostet, steht dort nicht. Geschätzt wird es aus dem, was der Kontext von einer Antwort zur nächsten wächst, verteilt
  nach der Länge der Ergebnisse dazwischen. Das ist genau genug, um die größte zu finden, und braucht keine Anfrage an einen Zähler.
- **Gegen das Zuwachsen hilft eine Warnung** ab 10 KB mit einer vorbereiteten Nachricht an die Leitung (Spec 11). Sie ist zugleich der Weg, Vorhandenes zu entflechten. Das Büro teilt nichts selbst auf: Was davon noch gilt, weiß nur das
  Team. Eine Datei, die nur eine Sitzung las, zählt nicht, außer sie gehört dem Team: Sonst mahnte es jede lange Doku an, die zu einer Aufgabe gehört.

Verworfen: ein Einstieg, den eine KI zusammenfasst (kostet jedes Mal und kann falsch sein), und eine eigene Tabelle für Übergaben (ein Umbau der Datenbank für etwas, das der Verlauf schon kann).

## Folgen

- **Eine laufende Sitzung kennt den Befehl des Hooks von ihrem Start.** `officorama.board.adapters.entry_call` und seine drei Angaben bleiben darum, wie sie sind; wer vor der Umbenennung begann, kommt über `teambuero.board.adapters.entry_call` ([ADR 0088](0088-bruecke-vom-alten-namen.md)). Sitzungen von vor diesem Update haben den Hook erst nach dem Fortsetzen.
- Eine Übergabe ohne Karte nimmt auch ein leeres Board an ([ADR 0072](0072-uebergaben-nur-am-board.md)).
- Das Büro kann auch Rollen ablösen, die nicht zu denen des Büros gehören.
- Bricht das Programm genau zwischen „Karten weitergeben“ und „Starten“ ab, hat die Karten jemand, der nie kam. Leitung oder Nutzer legen sie dann zurück.
- Seit es das Wissen gibt ([ADR 0052](0052-wissen.md)), nennt die Nachricht zum Aufteilen auch das als Ziel, und der Einstieg nennt passende Titel daraus, innerhalb derselben Länge.
