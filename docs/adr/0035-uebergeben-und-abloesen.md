# ADR 0035: Übergeben und mit einer frischen Sitzung weitermachen

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Ein voller Kontext macht jede Antwort teuer, und eine Zusammenfassung mitten in der Arbeit verliert Einzelheiten. Besser schreibt die Sitzung ihre Übergabe, und eine frische macht damit weiter (Spec 8). Dazwischen liegen
Minuten, in denen der Nutzer woanders ist, das Büro neu startet oder die Sitzung etwas fragt. Und nie dürfen zwei Sitzungen dieselbe Rolle haben, ohne dass er es bestätigt hat.

## Entscheidung

- **Gemerkt wird nur der Wunsch:** wann gebeten wurde, mit welcher Nachricht, für welche Rolle und ob schon abgelöst ist (`Relief`, bei der Person in `personen.json`). Was fehlt, leitet `progress_of` bei jedem Blick neu aus
  dem Stand ab. So gibt es keinen Ablauf, der hängen bleibt: Nach einem Neustart steht dasselbe da wie vorher.
- **„Frei“ zählt erst nach der Nachricht.** Eine Sitzung, die beim Bitten schon frei war, hat damit noch nichts übergeben. Wer gegangen ist, muss nicht frei sein; was dann fehlt, sagt Git.
- **Geteilter Ordner:** Arbeitet dort noch jemand, hält nur auf, was im Ordner ihrer Rolle liegt. Alles andere kann von den anderen sein und steht als Hinweis da, sonst wartete die Ablösung auf fremde Arbeit.
  Die Kopie des Boards, die das Büro selbst dort ablegt ([ADR 0034](0034-sicherung.md)), zählt wie bei der Ampel nie.
- **Nicht Gepushtes hält nicht auf.** Die frische Sitzung arbeitet im selben Ordner und sieht den Commit. Der Text bittet darum, die Feierabend-Ampel achtet darauf.
- **Erst die Rolle abgeben, dann starten.** Die alte Sitzung verliert die Rolle, bevor es die neue gibt, und das ist gespeichert. Startet niemand, bekommt sie sie zurück. Ein Schloss reiht gleichzeitige Klicks, und gefragt
  wird, was jetzt gilt, nicht der Stand, der eine Sekunde alt sein kann.
- **Ihr Name nennt die Rolle weiter,** denn den vergibt der Start. Das Büro lässt ihn bei einer Abgelösten nicht gelten, auch nicht mit „Von selbst bestimmen“ und nach `/clear`, und am Board ([ADR 0033](0033-board-fuer-sitzungen.md)) ebenso:
  Eine abgelöste Leitung verteilt dort nichts mehr. Eine Rolle, die der Nutzer ihr ausdrücklich gibt, beendet die Ablösung.
- **Die neue startet im Worktree der alten,** sonst im Ordner des Büros. Dort liegt die angefangene Arbeit, solange sie nicht übernommen ist. Fragt Claude beim Schließen der alten, ob der Worktree weg soll, wäre sonst der Boden weg;
  darum steht „behalte ihn“ dabei.
- **Modell und Aufwand** sind die, mit denen die alte laut Protokoll läuft, wie bestellt. Hat der Nutzer für die Rolle etwas anderes gewählt ([ADR 0025](0025-modell-und-aufwand.md)), bietet die Karte es mit einem Haken an. Beides ändert die Wahl nicht.
- **Der erste Auftrag ist ein fester Satz** als letztes Argument von `claude`. Nur die Rolle wechselt darin, und die ist geprüft wie jede ([ADR 0021](0021-sitzungen-starten.md)).
- **Das Büro beendet die alte Sitzung nicht** und tippt nichts in ihr Fenster. Es sagt nur, dass es zu kann. (Ein `/clear` nach einer fertigen Karte tippt seit [ADR 0042](0042-frisch-weitermachen.md) das Startskript, nie bei einer Ablösung.)

## Folgen

- Bricht das Programm genau zwischen „Rolle abgeben“ und „Starten“ ab, hat niemand die Rolle. Der Nutzer startet dann vom leeren Tisch aus oder gibt sie in der Karte zurück. Umgekehrt hätten sie zwei.
- Wird die alte Sitzung fortgesetzt, ist sie ein neuer Prozess und hat ihre Rolle wieder. Im Büro fragt es vorher nach. Setzt der Nutzer sie im Terminal fort, sieht das Büro nur zu, und beide haben sie.
- Angeboten wird es nur, wo das Büro prüfen kann, ob übergeben ist: mit Git und einer Rolle ([ADR 0072](0072-uebergaben-nur-am-board.md)). Anderswo bleibt „Nachricht schreiben“ und ein Start vom leeren Tisch.
- Bis das alte Fenster zu ist, heißen zwei Sitzungen fast gleich. Nachrichten anderer Sitzungen an den Namen können bei der alten ankommen.
- Beantwortet der Nutzer am Board eine Frage der alten, geht die Nachricht an die frische. Ist die noch nicht da, steht sie in deren erster Nachricht ([ADR 0071](0071-antworten-zustellen.md)).
- Karten am Board ([ADR 0026](0026-board.md)) gehen mit der Rolle an die frische Sitzung, und die Übergabe hängt daran ([ADR 0040](0040-einstieg.md)). Nach jeder Karte frisch weiterzumachen (TB-78) baut auf dem hier auf.
