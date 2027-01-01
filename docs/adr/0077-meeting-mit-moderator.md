# ADR 0077: Einer wertet aus, der Nutzer entscheidet, das Büro sagt es weiter

- Status: angenommen; im Einstieg haben Regeln seit [ADR 0078](0078-arbeitsregeln-am-board.md) eigenen Platz
- Datum: 2026-12-31
- Ergänzt: [ADR 0022](0022-meeting.md) (vorgespielt wird, was am Board steht), [ADR 0053](0053-zahlen-und-aenderungen.md) (Änderungen lassen sich beenden), [ADR 0057](0057-beitraege.md) (wer das Meeting leitet, schließt Beiträge), [ADR 0069](0069-meeting-und-tagesabschluss.md) (die Leitung schreibt keinen Rückblick mehr)

## Kontext

Der zweite Rückblick dauerte knapp fünf Minuten und las 3,8 Mio. Tokens. Er beschloss zwei Änderungen auf einmal, eine davon ohne Messung, und die neue Regel kam bei niemandem an. Ein Gespräch reihum wäre noch teurer: Die Kontexte von sieben Sitzungen waren zusammen etwa 1,9 Mio. Tokens groß, und jede Wortmeldung liest den eigenen ganz.

**Was immer gilt:** Je Meeting höchstens eine Änderung, nie eine ohne Wert davor, und keine gilt ohne ein Ja des Nutzers oder, wo er es ihr überlässt, der Leitung. Wer das Meeting leitet, ändert keine Projektdateien und gibt niemandem Aufträge. Vorgaben des Nutzers und Berechtigungen ändert nur er, auch wenn die Leitung über Änderungen entscheidet. Für Büros ohne Board gibt es das nicht.

## Entscheidung

- **Niemand redet reihum.** Beiträge stehen seit [ADR 0057](0057-beitraege.md) am Board. Der Prüfer leitet als frische Sitzung und liest nur sie, die Zahlen und die laufende Änderung, alles mit einem Aufruf von `meeting`. Fehlt seine Rolle, leitet es die Leitung.
- **Das Ergebnis ist ein einziger Schreibvorgang:** Urteil, Zusammenfassung, Widersprüche, geschlossene Beiträge und höchstens ein Vorschlag, ganz oder gar nicht. So hinterlässt ein Abbruch nichts Halbes. Tabelle `meeting` in `board.db`, die Nummer setzt die aus `RUECKBLICK.md` fort.
- **Eine Regel ist eine Änderung mit mehr Angaben** (`Reform.rule`), kein eigenes Ding: Messung, Fälle und Urteil gibt es seit [ADR 0053](0053-zahlen-und-aenderungen.md). Dazu kommt, ob sie vorgeschlagen ist, gilt, feststeht, abgelehnt oder verworfen ist, für wen sie gilt und wer sie kennt.
- **Das Board zählt, nicht der Moderator.** Ob eine Änderung half, folgt aus den Fällen. Half sie nicht, fällt sie im selben Schritt weg. Bewährt hat sie sich nur, wenn seit dem letzten Mal genug neue Fälle dazukamen; zweimal, und sie steht fest.
- **Eine nebenbei eingetragene Änderung zählt mit.** Solange eine auf die Entscheidung wartet oder seit dem letzten Meeting eine dazukam, nimmt das Board keine weitere an. Sonst weiß niemand, welche geholfen hat.
- **Weitergesagt wird leise** wie jeder Hinweis: ohne Kennwort, ohne jemanden zu wecken. Eingetragen, dass jemand sie kennt, wird erst, wenn er sie gelesen hat, und erst ab dem Ersten wird gemessen. Im Einstieg zählt nur, was nach dem Kürzen wirklich darin steht; den Rest bringt der Briefkasten. Beginnt sein Gespräch neu und fehlt sie dort, kennt er sie nicht mehr und hört sie noch einmal; gemessen wird weiter ab dem ersten Mal. Einen Hinweis, den der Nutzer zurückzog, merkt sich das Board, damit er nach einem Neustart nicht wiederkommt. Fällt sie weg, hören es genau die, die sie kannten. Darum steht sie nirgends sonst, auch nicht im Auftrag von „Weitermachen“: Dort gälte sie für alle und auch dann noch, wenn sie beendet ist.
- **Je Büro kann der Nutzer die Entscheidung der Leitung überlassen** (`meeting_entscheidet`, voreingestellt: er selbst). Mit `regel_entscheiden` bestätigt oder ändert sie den Vorschlag oder lehnt ihn mit Grund ab. Beenden kann sie keine Regel, und an seine Arbeitsregeln ([ADR 0078](0078-arbeitsregeln-am-board.md)) kommt sie damit nicht. Was sie bestätigt, geht wie sonst als Hinweis des Büros hinaus und sagt, dass es niemandes Rechte ändert. Den Inhalt eines Satzes kann das Board nicht prüfen; darum liest sie vor der Entscheidung, dass sie einen ablehnen muss, der an Vorgaben oder Rechte geht.
- **Niemand entscheidet über den eigenen Vorschlag.** Leitete die Leitung das Meeting, entscheidet der Nutzer. Es zählt, wer den Vorschlag eintrug, auch wenn inzwischen eine andere Sitzung die Rolle hat.
- **Ob sie darf, steht am Board** (Tabelle `entrusted`) und zählt in dem Augenblick, in dem sie entscheidet, im selben Schreibvorgang. Die Einstellung bringt das Büro dorthin, bevor es sie speichert: Sagt die Seite „ich“, entscheidet die Leitung nichts mehr. Bringt eine eingelesene Datei sie mit, zieht das Board gleich danach nach. Ist das Büro zu, gilt, was zuletzt eingestellt war. Das Werkzeug sieht sie immer, denn eine laufende Sitzung liest die Liste nur beim Start.
- **Vorgespielt** wird das Ergebnis vom Board ([ADR 0022](0022-meeting.md)). `RUECKBLICK.md` gilt nur bis zum ersten Meeting am Board.
- **Ob es sich lohnt, rechnet das Büro bei jedem Blick neu aus** und speichert es nicht: Die Urteile ändern sich mit jedem Fall. Am Meeting steht nur, was sonst verloren ginge: der Rhythmus von damals, der Verbrauch (das Kassenbuch vergisst ihn nach 30 Tagen) und ob der Nutzer danach nicht seltener tagen wollte.
- **Den Rhythmus ändert nur der Nutzer.** Das Büro schlägt nur vor, und der Knopf ist dieselbe Einstellung wie in „Einstellungen“ ([ADR 0046](0046-einstellungen-an-einem-ort.md)), kein eigener Weg. Verglichen werden nur drei Meetings im heutigen Rhythmus: Sonst käme nach einem Ja gleich der nächste Vorschlag, für einen Rhythmus, in dem noch keines war.

| Fall | Was geschieht |
| --- | --- |
| Zweimal einberufen, auch zugleich | Eines beginnt, das zweite bekommt 409. Der Feierabend schließt sich einem laufenden an, und eines, das seit dem Klick auf „Feierabend“ gehalten wurde, ist das von heute. |
| Zweimal bestätigt | Das zweite Mal sagt, dass darüber schon entschieden ist. |
| Nutzer und Leitung entscheiden zugleich | Es gilt, wer zuerst schreibt. Der andere hört, dass schon entschieden ist. |
| Umgestellt, während ein Vorschlag wartet | Es zählt, was im Augenblick der Entscheidung eingestellt ist, nicht, als sie ihn las. |
| Umstellen bricht mittendrin ab | Ist das Board nicht zu ändern, bleibt auch die Einstellung. Ist sie nicht zu speichern, nimmt das Büro es am Board zurück; ging auch das nicht, gleicht es ab, sobald es wieder geht. |
| Vertauschte Reihenfolge | Ein Ergebnis ohne laufendes Meeting nimmt das Board nicht an. Liest jemand eine Regel, die eben verworfen wurde, hört er danach auch das. |
| Prüfer bricht ab, geht oder trägt nichts ein | Geändert ist nichts. Am Feierabend endet das Meeting sofort, und alle gehen weiter nach Hause. Sonst endet es, sobald er geht, und nach drei Minuten, wenn er gar nicht kommt. Ist er noch da und trägt nichts ein, wartet das Büro bis zur Frist in der nächsten Zeile, denn er darf eine Sitzung etwas fragen. „Abbrechen“ geht immer. |
| Programm endet mittendrin | Das Meeting läuft weiter. Bringt es niemand zu Ende, räumt das Büro es nach 33 Minuten weg. |
| Abbruch beim Umbau der Datei | SQLite nimmt alles zurück, davor entsteht eine Sicherung ([ADR 0034](0034-sicherung.md)). |
| Zweimal „So lassen“ oder zweimal umgestellt | Das zweite Mal ändert nichts. |
| „So lassen“ aus einem alten Fenster, nach drei weiteren Meetings | Es gilt für die drei von damals. Der neue Vorschlag bleibt stehen. |
| Messen und „So lassen“ im selben Augenblick | Beides bleibt, denn jedes liest und schreibt in einem Schritt. |
| Programm endet vor dem Messen | Es misst nach dem nächsten Start, sobald es einmal nachgesehen hat, wer da ist. Reicht das Kassenbuch dann nicht mehr so weit zurück, es vergisst nach 30 Tagen, ist es nicht messbar. |
| Protokoll der leitenden Sitzung gerade nicht lesbar | Es misst noch nicht, denn die Zahl wäre zu klein und gälte für immer. Dasselbe gilt für eines, von dem niemand weiß, wem es gehört. Protokolle anderer halten es nicht auf. Bleibt es dabei, ist es nicht messbar, sobald das Kassenbuch nicht mehr so weit zurückreicht. |
| Währenddessen antwortete eine Sitzung, die niemandem gehört | Der Verbrauch ist nicht messbar, denn vielleicht war es die leitende nach einem `/clear`. Die Regel steht in [ADR 0053](0053-zahlen-und-aenderungen.md). |
| Frühere Runden aus der Datei übernommen ([ADR 0086](0086-team-ohne-dateien.md)), auch zwischendurch | Sie zählen nicht mit und werden nicht gemessen. Satz, Vorschlag und ein „So lassen“ bleiben, wie sie waren. |
| Meetings von vor dem Umbau | Ihr Verbrauch wird nachgeholt, solange das Kassenbuch ihn kennt. Ihr Rhythmus ist unbekannt, darum folgt aus ihnen kein Vorschlag. |
| Sicherung zurückgeholt | Meetings, Regeln und Beiträge, die fehlen, kommen dazu, keine doppelt. Ein neues Board zählt wieder von vorn, darum erkennt das Büro ein Meeting an seinem Beginn und eine Regel an ihrem Meeting, nie an der Nummer. Ist die vergeben, bekommt das von damals die nächste freie, und alles zeigt auf sie: das Meeting und seine Beiträge auf die Regel, die Regel auf Meeting und Beiträge. Welches Meeting das letzte war, sagt sein Beginn. |

Verworfen: ein Gespräch der Sitzungen (teuer, und wer zuletzt spricht, gewinnt), die Regel in `ABLAUF.md` zu schreiben (das Büro ändert keine Projektdateien, und laufende Sitzungen lesen sie nicht noch einmal) und mehrere Änderungen je Meeting.

## Folgen

- Dass Sonnet mit Aufwand `medium` für den Moderator reicht, ist nicht geprüft. Voreingestellt bleibt, was für das Team gilt, bis ein Vergleich an denselben Beiträgen es zeigt.
- Eine Änderung, die beim Rückblick noch nicht messbar war und später hilft, ändert den Satz über diese drei nachträglich, auch der Vorschlag verschwindet dann.
- Von einem wartenden Vorschlag erfährt die Leitung mit `einstieg` und `aufgaben`, nicht von selbst: Geweckt wird dafür niemand, denn der Nutzer kann ihr jederzeit zuvorkommen.
- Eine Entscheidung ersetzt an der Regel die davor. Wer eine beendete einst bestätigte, steht nur noch im Verlauf des Boards.
- Neue Teams bekommen `RUECKBLICK.md` und `PRUEFUNG.md` nicht mehr, und auch keine `ABLAUF.md` ([ADR 0086](0086-team-ohne-dateien.md)). In einem älteren Team steht in `ABLAUF.md` noch der alte Rückblick, denn daran ändert das Büro nichts. Der Auftrag fürs Meeting sagt darum, dass er vorgeht.
- Schreibt jemand nach dem ersten Meeting am Board noch in `RUECKBLICK.md`, spielt das Büro es nicht mehr vor. Es lässt sich in „Zahlen“ übernehmen ([ADR 0086](0086-team-ohne-dateien.md)).
