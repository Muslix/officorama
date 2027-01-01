# ADR 0069: Meeting zum Feierabend, Tagesabschluss und Weitermachen

- Status: angenommen
- Datum: 2026-12-29
- Ergänzt durch: [ADR 0072](0072-uebergaben-nur-am-board.md) (Übergaben stehen nur am Board), [ADR 0077](0077-meeting-mit-moderator.md) (der Prüfer hält das Meeting allein)

## Kontext

Das Meeting fand statt, wenn jemand daran dachte. Und wer am nächsten Tag weitermachen wollte, musste sich aus Übergaben, Board und Verlauf zusammensuchen, wo jeder stand. Der Feierabend ([ADR 0049](0049-feierabend.md)) ist der Punkt,
an dem alle Übergaben da sind.

**Was immer gilt:** Kein Meeting ohne den Klick auf „Feierabend“ oder „Meeting einberufen“. Der Tagesabschluss nennt nur, was belegt ist; was fehlt, steht als fehlend da.

## Entscheidung

- **Das Meeting ist eine Stufe des Feierabends** (`Evening.meeting`), kein eigener Ablauf: `wartet`, `prueft`, `rueckblick`, dann `gehalten`, `ausgefallen` oder `gescheitert`. Solange es offen ist, geht niemand von selbst nach Hause.
  Danach geht je Runde einer, damit man im Raum sieht, wie sich das Büro leert.
- **Der Prüfer ist eine frische Sitzung,** gestartet wie jede andere ([ADR 0021](0021-sitzungen-starten.md)). Er soll nicht beurteilen, was er selbst mitbeschlossen hat. Ist schon einer da, fragt das Büro ihn. Kennt das Büro keine solche Rolle, misst die Leitung.
  Dass er startet, wird vorher gemerkt: Nach einem Abbruch kommt kein zweiter.
- **Gehalten ist es, wenn in `RUECKBLICK.md` eine neue Runde steht.** Dann spielt es die Seite vor ([ADR 0022](0022-meeting.md)), und das Büro wartet so lange mit dem Heimweg. Was die Leitung dazu meldet, zählt nicht.
- **Nach dem Rückblick übergibt die Leitung noch einmal.** Ihr Commit dazu ist jünger als die Übergabe von vorhin, und wer beim Klick schon fertig war, hat heute noch gar keine geschrieben. Beides hielte sie sonst für immer im Büro fest, deshalb bittet der Auftrag zum Rückblick ausdrücklich darum.
  Ein Commit nach der Übergabe macht sie alt. Darum sagen die Aufträge an Prüfer und Leitung: erst committen und pushen, dann übergeben.
- **Scheitern hält nichts auf.** Prüfer nicht gestartet (3 Minuten), Prüfer oder Leitung nicht fertig (je 30 Minuten), weg, am Limit oder abgerissen: Das Meeting endet mit dem Grund, der Feierabend geht weiter. Bei wem es hing, der bleibt sitzen.
- **Der bestellte Prüfer geht auch dann nach Hause, wenn er zu spät kommt.** Eine Sitzung, die schon startet, lässt sich nicht mehr abbestellen. Kommt er nach dem Ausfallen oder Scheitern, zieht das Büro seinen Auftrag zurück, wenn er ihn noch nicht las, und der Feierabend gilt auch für ihn. War er schon
  vorbei, geht er dafür noch einmal weiter. Erkannt wird er an genau diesem Auftrag im Briefkasten: Wen der Nutzer selbst startet, der bleibt.
- **Was zum Meeting gehört, steht an der Nachricht** (`Told.for_meeting`). Fällt es aus, kommt nur das zurück, nie der Bescheid zum Feierabend.
- **Der Rhythmus je Büro ist nur ein Vorschlag:** Er setzt den Haken „Vorher Meeting“ vor dem Klick auf „Feierabend“ und nennt den Grund. Unter drei fertigen Aufgaben seit dem letzten rät er ab. Es entscheidet der Nutzer.
- **Der Tagesabschluss wird mitgeschrieben,** solange Feierabend ist, nach `tagesabschluss.json`, je Büro und Tag einer, 100 Tage. Nicht in `einstellungen.json`: Der Feierabend verschwindet nach 16 Stunden, der Abschluss soll bleiben. Nicht erst am Ende: Schließt
  der Nutzer das Büro vorher, steht da, was bis dahin bekannt war, als „nicht bis zum Ende“. Vollständig ist er erst, wenn alle weg sind; „fertig“ genügt nur, wenn niemand gehen sollte. Ein Tag geht bis 5 Uhr. Ein zweiter Feierabend am selben Tag ergänzt den ersten: Rollen, die nicht mehr dabei waren, behalten ihren Schritt, auch wenn das Büro für das Meeting einen eigenen Prüfer holte, und die Änderung gilt, bis ein neues Meeting gehalten ist. Sonst käme am nächsten Tag nur, wer zuletzt noch da war.
- **Der nächste Schritt kommt aus der Übergabe** am Board. Fehlt die von heute, steht das dabei, auch wenn eine ältere einen Schritt nennt.
- **„Weitermachen“ ist ein Teamstart** ([ADR 0039](0039-feste-teams.md)) mit den Rollen aus dem letzten Tagesabschluss: frische Sitzungen, einer nach dem anderen, ohne die Rollen, die schon da sind, und ohne den Prüfer, den das Büro nur für das Meeting holte.
  Im ersten Auftrag stehen Rolle, Aufgabe, nächster Schritt und die neue Regel. Jeder löst die Sitzung von gestern ab: Deren Karten und Übergaben gehören jetzt ihm. Erst wenn der Start angenommen ist, endet die Anzeige des Feierabends, und das Zustellen läuft wieder.
- **„Weitermachen“ behält Modell und Aufwand vom Abend,** wie „Ablösen“. Der Abschluss merkt sich je Person beides aus dem Protokoll und dazu, was beim Klick auf „Feierabend“ für ihre Rolle gewählt war. Steht dort heute etwas anderes, hat der Nutzer danach neu gewählt, und das gilt. So braucht es keine Uhrzeit an jeder Wahl,
  die Einstellungen kennen keine. Ist nichts gemerkt, gilt das Modell der Rolle. Beides steht als bloßer Text in der Datei: Kennt eine andere Fassung einen Namen nicht, bleibt der Abschluss lesbar.

## Folgen

- Bricht das Programm mitten im Meeting ab, macht es nach dem Neustart an derselben Stufe weiter. Zweimal „Weitermachen“ startet niemanden doppelt: Der zweite Klick wird abgelehnt.
- „PC kann aus“ in einem alten Tagesabschluss sagt, wie es damals war. Nur solange der Feierabend noch angezeigt wird, gilt die Ampel von jetzt.
- Seit [ADR 0077](0077-meeting-mit-moderator.md) hält der Prüfer das Meeting allein. Die Stufe `rueckblick` und die zweite Übergabe der Leitung gibt es nicht mehr, gehalten ist es, wenn das Ergebnis am Board steht.
