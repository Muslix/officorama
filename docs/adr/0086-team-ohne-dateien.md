# ADR 0086: Ein Team braucht keine Datei im Projekt

- Status: angenommen
- Datum: 2026-12-31
- Löst ab: [ADR 0029](0029-team-einrichten.md) im Anlegen von Dateien, [ADR 0079](0079-regeln-aus-den-dateien.md) darin, woran ein Team zu erkennen ist, [ADR 0061](0061-sprache-je-buero.md) darin, dass `ABLAUF.md` die Sprache verrät
- Ergänzt: [ADR 0007](0007-team-dateien.md), [ADR 0053](0053-zahlen-und-aenderungen.md) (was beim Übernehmen als dieselbe Änderung gilt), [ADR 0074](0074-rollen-am-board.md), [ADR 0077](0077-meeting-mit-moderator.md)

## Kontext

Rollen, Regeln, Aufgaben, Übergaben und Meetings stehen am Board. Trotzdem legte „Team einrichten“ noch eine `ABLAUF.md` an, die der Nutzer gleich danach wieder aufs Board holen sollte, und ob es ein Meeting gab, hing daran, ob diese Datei dalag. Fast jede Stelle fragte darum „mit oder ohne Datei“.

**Was immer gilt:** Ein Büro, das schon übernommen hat, merkt nichts. Eines aus einer älteren Version verliert nichts, auch wenn es erst später übernimmt.

## Entscheidung

- **Ein Team gibt es, wenn die Rollen des Büros am Board stehen** (`founded`). Das ist eine einzige Frage an einer Stelle. Ein Projekt mit alten Dateien, aus denen noch keine Rolle kam, hat keines.
- **„Team einrichten“ schreibt Rollen und erste Regeln in einer Transaktion** ans Board, danach die Kopie der Rollen in die Einstellungen. Misslingt nur die, holt der nächste Blick sie nach, wie bei jeder Änderung der Rollen (ADR 0074).
- **Die Regeln zum Anfangen sind gewöhnliche Arbeitsregeln** ([ADR 0078](0078-arbeitsregeln-am-board.md)), wenige und nur zu dem, was das Büro nicht selbst regelt. Der Server schlägt sie passend zu den Rollen vor und nimmt, was der Nutzer daraus macht.
- **Nach wie vielen Aufgaben ein Meeting fällig ist, steht in den Einstellungen** (`meeting_ab`). Nannte `ABLAUF.md` eine andere Zahl als fünf, kommt sie einmal dorthin, solange dort nichts gewählt ist. Hat ein Büro seine Regeln schon mit einer älteren Version übernommen, kommt sie aus dem Verlauf des Boards, und die Datei zählt nicht mehr.
- **Frühere Meetings werden Zeilen in derselben Tabelle** wie die vom Board, gehalten und ohne jemanden, der sie leitete. So braucht das Board kein neues Schema und die Seite keine zweite Liste. Sie behalten ihre Nummer, solange dort kein anderes so heißt, und liegen zeitlich vor den eigenen, sonst zählten Fristen und „seit dem letzten Meeting“ falsch. Vorgespielt werden sie nicht von selbst.
- **Die Leser bleiben, aber sie haben nur noch einen Zweck.** Nach den Dateien sieht das Büro höchstens einmal je Minute. Eine neue Runde in `RUECKBLICK.md` löst nichts mehr aus.

| Fall | Was geschieht |
| --- | --- |
| Zweimal eingerichtet, auch mit anderen Rollen | Das erste gilt ganz, das zweite bekommt 409 und ändert nichts. |
| Zwei Fenster zugleich | Dasselbe: Die Prüfung läuft in der Transaktion des Boards. |
| Abbruch vor dem Ende der Transaktion | Es steht nichts da, das Büro bietet es weiter an. |
| Abbruch danach, vor den Einstellungen | Das Team steht. Der nächste Blick zieht die Kopie nach. |
| Es liegt noch eine `ABLAUF.md` mit Tabelle da | Das Büro übernimmt sie, einrichten lässt sich daneben nichts. |
| Sie ist nicht zu lesen, oder das Büro hat noch nicht nachgesehen | 409 mit dem Rat, es gleich noch einmal zu versuchen. |
| Frühere Meetings zweimal übernommen | Nichts steht doppelt da; geänderter Text kommt zu demselben Meeting. |
| `RUECKBLICK.md` und `PRUEFUNG.md` nennen zu einer Runde verschiedene Änderungen | Beide kommen aufs Board, das Meeting zeigt auf die aus dem Rückblick. Nur bei gleichem Wortlaut ist es eine. |
| Ein übernommener Beschluss lautet im Rückblick inzwischen anders | Er bekommt den neuen Wortlaut. Hat er schon Zahlen, bleibt er stehen und der neue kommt dazu: Gemessen wurde der alte. |
| Erst ein Meeting am Board, dann die alten übernommen | Die alten stehen davor. Trägt eines eine Nummer, die es am Board schon gibt, bekommt es die nächste freie. Der Verlauf des Boards merkt sich, welche Runde es war: Auch geänderter Text findet es wieder. |

Verworfen: die Vorlage als Text am Board weiterzuführen (sie wiederholte, was der Einstieg jeder Sitzung ohnehin sagt) und alte Dateien von selbst ganz zu übernehmen (was davon noch gilt, weiß nur der Nutzer).

## Folgen

- „Team einrichten“ ist keine Stelle mehr, an der das Programm ins Projekt schreibt.
- Wer in einem Büro ohne Team eine Rolle dazunimmt, hat damit eines. Die Regeln legt er dann in der Ansicht „Team“ an.
- Fällt eines Tages auch die Übernahme weg, sind es nur noch die Leser in `team/`, `buero/domain/former.py` und `board/domain/former.py`.
