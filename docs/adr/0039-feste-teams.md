# ADR 0039: Ein festes Team startet nacheinander, und nichts geht von selbst weiter

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Der Nutzer will sein Team mit einem Klick ins Büro holen, wie er es vorher zusammengestellt hat. Dabei darf nie eine Rolle doppelt kommen, nie dasselbe Gespräch zweimal laufen und nie etwas ohne seinen Klick starten. Mehrere Sitzungen auf
einmal zu öffnen, belastet den PC, und wer sich in einem Fenster meldet, das niemand sieht, geht unter.

## Entscheidung

- **Ein Team steht beim Büro in `einstellungen.json`** und nennt Rollen beim Namen. Benennt der Nutzer eine Rolle um, stehen die Teams vor der Änderung auf den Namen von heute und folgen dann derselben Kette wie die Sitzungen ([ADR 0074](0074-rollen-am-board.md)).
  Eine gelöschte oder ausgeblendete Rolle bleibt im Team: Das Büro sagt es, statt still jemanden wegzulassen.
- **Das Standardteam ist das erste in der Liste.** So gibt es immer genau eines, ohne ein Feld, das auf nichts zeigen kann.
- **Gestartet wird über denselben Weg wie einzeln** ([ADR 0021](0021-sitzungen-starten.md)), nur ohne „trotzdem“. Damit gelten Sperre, Rückfrage und schlanke Sitzungen auch hier. Ist die Rolle vergeben oder unterwegs, heißt das „war schon da“.
- **Der Ablauf steht nur im Speicher.** Schließt das Büro mittendrin, geht nichts weiter, denn ein Start ohne Klick wäre das Gegenteil von dem, was gelten soll. Damit ein zweiter Klick danach niemanden doppelt startet, steht in `personen.json`, wann das Büro jemanden
  startete; 30 Sekunden lang gilt die Rolle als unterwegs. Scheitert der Start, wird das zurückgenommen.
- **Der Nächste wartet auf ein Lebenszeichen, höchstens 15 Sekunden.** Gemessen wird mit einer Uhr, die niemand stellt und die auch in der Vorführung normal geht.
- **Ein Start kann auch scheitern, wenn das Fenster schon bestellt ist:** Claude Code endet mit einem Fehler, oder das Terminal geht nicht auf. Dann läuft nichts, also ist die Rolle frei, für „Noch einmal“ wie für jeden anderen Start. Es zählt nur der
  jüngste Start einer Rolle, denn das Fenster mit dem alten Fehler kann noch offen sein. Wer nur schweigt, hat die Rolle weiter: Dort läuft Claude Code und fragt vielleicht etwas.
- **Der erste Auftrag ist ein Brief** ([ADR 0003](0003-briefkasten.md)), kein Teil des Befehls. Im Befehl steht nur ein fester Satz, damit die Sitzung überhaupt einen Schritt macht und den Brief bekommt.
- **Der Bedarf ist gemessen:** der Schnitt des Arbeitsspeichers je Rolle aus dem Verlauf der letzten 7 Tage, nach Zeit gewichtet; hat eine Rolle keinen Wert, gilt der Schnitt des Büros. Reicht es nicht, warnt das Büro und verbietet nichts.

## Folgen

- Öffnet der Nutzer sichtbare Fenster und eine Sitzung meldet sich länger als 30 Sekunden nicht, etwa wegen der Frage, ob dem Ordner zu trauen ist, kennt das Büro sie noch nicht. Ein neuer Klick startete die Rolle dann noch einmal, wie beim einzelnen Start.
  Voreingestellt laufen Terminals im Hintergrund ([ADR 0037](0037-terminals-im-hintergrund.md)); dort sieht das Büro sie spätestens nach 15 Sekunden, auch wenn sie sich nicht meldet.
- Ginge ein Terminal, das nach 15 Sekunden noch fehlte, danach doch noch auf, liefen nach „Noch einmal“ zwei mit derselben Rolle. Dasselbe Gespräch liefe trotzdem nur einmal, dafür sorgt sein Schloss.
- Der Schnitt kennt keine Spitzen: Rendert die Grafik gerade, braucht sie mehr, als vorher dasteht.
- Wer ein Team kopiert, bekommt eine Kopie. Spätere Änderungen gehen nicht mit.
