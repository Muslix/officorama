# ADR 0036: Geänderte Rollen sind Wünsche, bis sie in ABLAUF.md stehen

- Status: abgelöst durch [ADR 0074](0074-rollen-am-board.md)
- Datum: 2026-12-29

## Kontext

Ein Team ändert sich: Eine Rolle fehlt, eine heißt falsch, eine braucht niemand mehr. Die Rollen stehen in `docs/team/ABLAUF.md`, und nach der lesen sich auch die Sitzungen ihr Team zusammen. In vorhandene Dateien schreibt das Büro nie
([ADR 0029](0029-team-einrichten.md)). Eine zweite Liste im Büro, die der Datei widerspricht, wäre schlimmer als keine.

## Entscheidung

- **Steht eine Rolle in `ABLAUF.md`, gilt, was dort steht.** Was der Nutzer ändert, merkt sich das Büro in `einstellungen.json` als Wunsch und bereitet die Nachricht an die Leitung vor. Ein Wunsch ist offen, solange die Datei noch sagt, was sie sagte,
  als er entstand. Trägt die Leitung ihn ein oder schreibt etwas Drittes hin, ist er erledigt. Niemand muss etwas abhaken.
- **Eine neue Rolle gilt sofort,** auch wenn sie noch nicht in der Datei steht: Der Nutzer will jemanden damit starten, und es gibt nichts, dem sie widerspräche. Die Nachricht, sie einzutragen, bleibt, bis sie dort steht.
- **Ohne `ABLAUF.md` ist die Liste des Büros die einzige** und jede Änderung gilt sofort.
- **Ausblenden ist nur Ansicht.** Darum steht es nie in der Nachricht, und die Datei hebt es nicht auf.
- **Ein alter Name bleibt ein Name der Rolle.** Das Büro merkt sich, wie sie früher hieß, und erkennt so Sitzungen, Modell und ausgeblendete Rollen wieder. Eine laufende Sitzung heißt weiter wie bisher, umbenennen kann das Büro sie nicht. Vergibt der
  Nutzer den alten Namen neu, zählt die Erinnerung nicht mehr. Auch wer gerade übergibt oder abgelöst ist ([ADR 0035](0035-uebergeben-und-abloesen.md)), wird so nachgetragen.
- **Modell und Aufwand** stehen bei offenem Umbenennen unter beiden Namen, damit sie in dem Augenblick stimmen, in dem die Datei sich ändert.
- **Eine neue Rolle entsteht mit Modell, Aufwand und Tisch in einem Schritt.** Früher kam der Tisch in einem zweiten Aufruf. Bricht es ab, gibt es sie jetzt gar nicht, statt mit der falschen Wahl zu starten. Das Formular schließt erst, wenn der Stand sie kennt: Vorher ließe sie sich nicht wählen.
- **Der Tisch gehört nicht zu den Wünschen.** Welchen Platz eine Rolle hat und was darauf steht, weiß nur das Büro ([ADR 0048](0048-plaetze-und-rollen.md)), keine Datei des Projekts sagt etwas dazu. Eine Ausstattung gilt darum sofort und kommt nie in die Nachricht.
  Beim Umbenennen geht sie mit wie Modell und Aufwand. Der Platz wechselt den Namen erst, wenn der neue gilt: So sitzt niemand um, der gerade arbeitet.
- **Karten und Wissen am Board** benennt das Büro nur um, wenn der neue Name sofort gilt. Mit der Datei täte es das zu früh, darum steht es in der Nachricht. Karten, die bis zum Übernehmen
  ausgeblendet sind ([ADR 0073](0073-jedes-buero-am-board.md)), ziehen mit.
- **Geprüft wird unter der Sperre von `einstellungen.json`.** Zwei gleichzeitige Anfragen sehen einander, die zweite gleiche Rolle bekommt 409. Karten kommen vor dem Speichern: Bricht es dazwischen ab, fehlt nur der
  Eintrag, und der nächste Versuch findet sie schon umbenannt vor.
- **„Leitung“ behält ihren Namen.** An ihm hängen das Board, das Meeting und wem das Büro schreibt.

## Folgen

- Was offen ist, sagt der Vergleich mit der Datei, kein Zustand, der veralten kann. Dafür verschwindet ein Wunsch auch, wenn jemand den Satz in der Datei anders ändert.
- Ein Knopf zum Verwerfen fehlt mit Absicht: Wer zurückändert, was in der Datei steht, hat keinen Wunsch mehr. Eine neue Rolle blendet man aus, dann steht sie auch nicht mehr in der Nachricht.
- Im Projekt legt das Büro für eine Rolle nichts an: Übergaben stehen am Board ([ADR 0072](0072-uebergaben-nur-am-board.md)).
- Richtet der Nutzer in einem Büro mit eigener Liste später ein Team ein, gelten die Rollen, die er dort wählt. Dafür löscht das Büro im selben Schritt, was vorher nur bei ihm galt, sonst wäre eine eben gewählte Rolle noch ausgeblendet oder
  sollte gleich wieder umbenannt werden. Übrig bleibt nur, wie eine gewählte Rolle früher hieß. Die Dateien entstehen unter der Sperre der Einstellungen: Sind die nicht lesbar, entsteht nichts. Lassen sie sich danach nicht schreiben, sagt das Büro es,
  und die Ansicht „Team“ bringt es in Ordnung.
