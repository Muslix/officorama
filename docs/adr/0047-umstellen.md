# ADR 0047: Von `AUFGABEN.md` aufs Board, in einem Schritt und wieder zurück

- Status: abgelöst durch [ADR 0073](0073-jedes-buero-am-board.md)
- Datum: 2026-12-29
- Ergänzt durch: [ADR 0070](0070-von-selbst-weitermachen.md) (Übergaben kommen mit)

## Kontext

Ein Projekt, das länger läuft, hat eine `AUFGABEN.md` mit Aufgaben, Fragen, Entscheidungen, Regeln und langen Texten, von Menschen und Sitzungen geschrieben. Ab der ersten Karte gilt nur noch das Board
([ADR 0038](0038-board-ansicht.md)): Was dann in der Datei steht, sieht niemand mehr. Und ins Projekt schreibt das Büro nicht.

## Entscheidung

- **Alles wird eingelesen, nichts fällt weg.** Neben `read_tasks` steht `take_stock` (`inventory.py`): Es ordnet jeden Absatz einer Karte, einer Frage oder dem Rest zu. Was in keiner Spalte Platz hat, geht als Text mit. Ein Test mit
  zufälligen Dateien prüft, dass jedes Wort danach noch irgendwo steht, ein zweiter dasselbe für den Rückweg, was immer der Nutzer vorher verschob. Zur Sicherheit vergleicht `take_stock` am Ende jede verstandene Zeile Wort für Wort mit dem, was daraus wurde.
- **Vorschau und Umstellen rechnen mit derselben Funktion** (`move`), auf dem Server. Die Seite schickt nur Wünsche. Woran das Büro zweifelt, sagt es als Satz an der Karte, statt still zu raten.
- **Es gilt, was der Nutzer sah.** Prüfsumme der Datei und Stand des Boards kommen mit zurück. Hat sich eines geändert, geschieht nichts.
- **Ein Wunsch hängt am Inhalt, nicht an der Stelle.** Die Kennung einer Aufgabe kommt aus Nummer und Titel. Wäre sie die Stelle in der Liste, hinge nach einer neuen Zeile weiter oben jeder Wunsch an der falschen Aufgabe, und die neue Prüfsumme ließe es durch.
- **Eine Transaktion.** Karten, Fragen, Verlauf und der Vermerk „aufs Board“ stehen zusammen in `board.db` oder gar nicht. Der Vermerk hängt im Verlauf unter der Nummer 0, dem Büro selbst, und enthält den ganzen Text der Datei.
- **Nummern bleiben.** `12` bleibt 12, solange sie frei ist. `5a`, `F2` und doppelte bekommen eine neue, die alte steht in Klammern dahinter (`known_as`). Eigene Nummern mit Buchstaben am Board hätten jede Stelle geändert, an der Karten Zahlen sind.
- **„In Arbeit“ braucht jemanden, der da ist,** sonst liegt die Karte vorn unter „Als Nächstes“. Eine Karte ohne Person unter „In Arbeit“ gibt es am Board nicht ([ADR 0026](0026-board.md)).
- **Ins Projekt schreibt die Leitung.** Das Büro bereitet die Nachricht und die neue Datei vor, der Nutzer schickt beides ab. Bis das geschehen ist, gilt trotzdem schon das Board. Die Nachricht nennt auch, was in `ABLAUF.md` nicht mehr stimmt: Einstieg, Übergaben und Rückblick stehen am Board.
- **Die Übergaben nimmt jede Rolle selbst mit,** aus ihrer `UEBERGABE.md` und auf eine Nachricht hin, die der Nutzer abschickt ([ADR 0070](0070-von-selbst-weitermachen.md)).
- **Zurück geht es in zwei Schritten.** Das Büro gibt das Board als Datei aus, mit dem Stand in der ersten Zeile. Erst wenn sie so im Projekt liegt und sich am Board seitdem nichts geändert hat, darf der Nutzer die Datei wieder gelten lassen.
  Vorher gälte eine alte Datei oder gar keine. „So“ heißt: Alles vom Board steht darin, egal in welchem Abschnitt. Denn sobald sie im Projekt liegt, arbeiten die Sitzungen schon mit ihr, und eine weitergeschobene Aufgabe ist deren neuer Stand.
- **Eine zweite Ausgabe ändert nichts.** Was in der Datei steht und an keiner Karte hängt, gibt das Büro wieder mit aus. Es liest dabei aber nicht alles so zurück, wie es das schrieb: Ein Titel wie „—“ heißt in einer Tabelle, dass dort nichts steht, und „Zu 12: …“
  in der Beschreibung einer anderen Karte zählt zu Karte 12. Darum lässt es weg, was es selbst ausgegeben hat, verglichen mit einer Ausgabe ohne Rest. Jede Überschrift kommt einmal, mit ihrem eigenen Text vor den Unterabschnitten, sonst wanderte er beim nächsten Lesen hinein.
- **Nach dem Zurückgehen bleibt am Board alles liegen,** aber niemand ändert dort noch etwas. Beim nächsten Umstellen findet jede Zeile ihre Karte wieder, mit Kommentaren und Verlauf. Das gilt auch, wenn eine Sicherung sie ausgeblendet hat; dann müssen aber Nummer und Titel stimmen.
- **Nach dem Umstellen meldet das Büro nur neue Zeilen und verschobene Aufgaben.** Was fehlt, soll fehlen. Neues heißt, dass jemand noch in die Datei schreibt; steht eine Aufgabe unverändert in einem anderen Abschnitt, hat jemand ihren Stand geändert. Trägt die Datei den Stempel des Büros, aber einen alten Stand, sind geänderte Zeilen nichts Neues:
  Dann zählt nur, was das Board unter keinem jetzigen oder früheren Titel kennt.
- **Ein Board, das mit einer Karte begann, nimmt die Datei noch auf.** Sonst stünden ihre Aufgaben nirgends mehr. Aus demselben Grund gibt das Büro keine Datei aus, solange in der alten Aufgaben oder Fragen stehen, die das Board nicht kennt.
- **Eine Nummer, von der ein Text noch spricht, bekommt keine andere Karte.** „Zu 12: …“ kann von einer Aufgabe handeln, die lange fertig ist. Nach dem Umstellen meinte es sonst eine falsche.
- **Weggelassen wird nur unser eigener Verweis, Wort für Wort,** und die Zeile, die nichts tut als die fertigen Aufgaben zu zählen. Jeder andere Absatz, der Officorama und Board nennt, kann eine Regel sein und bleibt in der Datei.
- **Neue Teams beginnen am Board.** „Team einrichten“ legt weder `AUFGABEN.md` noch `BRETT.md` an, und der Ablauf verweist auf das Board. Techniken und Stolperfallen kommen ins Wissen ([ADR 0052](0052-wissen.md)). Liegt schon eine `AUFGABEN.md` da, gilt sie weiter, bis der Nutzer umstellt.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal gedrückt | Das zweite Mal wird abgelehnt: Das Büro steht schon am Board. Eine zweite Sicherung entsteht nicht. |
| Vertauschte Reihenfolge | Zurück vor dem Umstellen und Umstellen mit einer alten Vorschau werden abgelehnt. |
| Zwei zugleich | Eines gewinnt ganz, das andere sieht dessen Stand und wird abgelehnt. |
| Abbruch in der Mitte | SQLite nimmt alles zurück, die Datei gilt weiter. |

## Folgen

- Kommentare, Prioritäten, Wissen und Verlauf stehen nicht in der ausgegebenen Datei. Sie bleiben in `board.db` und sind nach dem nächsten Umstellen wieder da.
- Rückblick und Prüfung bleiben Dateien. Änderungen und ihr Urteil gibt es seit [ADR 0053](0053-zahlen-und-aenderungen.md) auch am Board. `officorama pruefen` (Spec 7.2) liest fertige Aufgaben weiter aus Git und findet nach dem Umstellen keine neuen.
- Eine Sicherung zurückzuholen heißt auch, dass wieder gilt, was damals galt: die Datei oder ein Board, das mit einer Karte begann. Die Vorschau sagt es, wenn es die Datei ist.
- Die Zeile „In Arbeit“ mit „Pause“ statt einer Nummer gehört zu keiner Aufgabe und bleibt in der Datei.
