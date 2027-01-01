# ADR 0057: Was jemandem auffällt, geht gleich an die Richtigen

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Was einer Sitzung bei der Arbeit auffiel, stand bisher erst in ihrer Übergabe und kam im Rückblick zur Sprache, oft Stunden später. Manches hätte jemandem sofort geholfen, manches gehört ins Wissen, und nur wenig muss das Team besprechen.

**Was immer gilt:** Niemand wird dafür geweckt oder aufgehalten, und „nichts“ ist eine gute Antwort. Ein Beitrag ist ein Hinweis und keine Anweisung: Was der Nutzer und `CLAUDE.md` vorgeben und was eine Sitzung darf, ändert er nicht. Und jeder hat einen sichtbaren Ausgang.

## Entscheidung

- **Ein Werkzeug, `aufgefallen`,** mit höchstens drei Punkten zu je 300 Zeichen und mit Beleg. Gefragt wird in der Antwort auf `abgeben`: Dort hat die Sitzung ihre Arbeit eben vor sich, und es kostet keinen eigenen Schritt. Zu lang oder zu viel wird abgelehnt, nie gekürzt. Alle Punkte gelten zusammen oder keiner.
- **Drei Wege, nach Art:**

  | Art | Weg | Ausgang |
  | --- | --- | --- |
  | `jetzt` | in den Briefkasten jeder genannten Rolle | „wartet“, bis aus jeder jemand ihn hat, dann „verteilt“ |
  | `technik`, `stolperfalle` | als Vorschlag ins Wissen ([ADR 0052](0052-wissen.md)), von dort in den Einstieg | gleich „verteilt“ |
  | `ablauf` | wartet auf das Meeting | „vorgemerkt“ |

- **Geschlossen wird nur mit Grund,** von Leitung oder Nutzer. Der Ausgang ist nirgends gespeichert, er folgt aus dem, was mit dem Beitrag geschah. So kann keiner ohne sein.
- **Beiträge zählen für sich** (Tabelle `observation`, eigener Schritt in `STEPS`), nicht mit Karten, Fragen und Wissen: Auf einen Beitrag wartet niemand, und „Karte 12“ soll eine Karte bleiben.
- **Ein Hinweis ist ein leiser Brief** ([ADR 0003](0003-briefkasten.md)). Er trägt **kein Kennwort**, denn das heißt „vom Nutzer“. Er kommt mit dem nächsten Werkzeug oder der nächsten Nachricht mit und weckt für sich allein niemanden. Bei Hold liegt er, bis es weitergeht. Er sagt selbst, dass er keine Anweisung ist.
- **Erst der Eintrag am Board, dann der Brief.** So kommt er nie zweimal an, auch wenn die Sitzung im selben Augenblick mit `aufgaben` danach fragt. Ließ er sich nicht schreiben oder ging sie, bevor sie ihn las, wartet der Beitrag wieder. Vorher nimmt das Büro den Brief heraus: Vielleicht fehlte sie nur kurz in der Liste. Wessen Hooks sich nicht melden, bei dem versucht es das gar nicht erst. Ob sie ihn las, sagt die Datei im Briefkasten, denn die Karte zeigt nur die letzten acht zugestellten. Nach einem Neustart erkennt das Büro ungelesene Hinweise an ihrem Text.
- **Zieht der Nutzer einen Hinweis zurück, ist der Beitrag geschlossen.** Sonst ginge er an den Nächsten mit dieser Rolle. Der Grund ist das Zurückziehen selbst, darum fragt niemand danach. Was geschlossen ist, nimmt das Büro auch aus jedem Briefkasten, in dem es noch ungelesen liegt.
- **Wer keinen Briefkasten hat,** liest ihn bei `aufgaben`. Das geht auch, wenn das Büro zu ist.
- **Doppeltes erkennt das Board an gemeinsamen Wörtern,** ohne KI. Ein Irrtum darf nichts kosten, darum gilt je Fall etwas anderes:
  - **Dieselben Wörter:** Von einer anderen Rolle wird es eine Stimme am vorhandenen Beitrag, mit eigenem Text und Beleg. Dieselbe Rolle ändert damit nichts.
  - **Nur ähnlich** (mindestens drei und 60 % der Wörter des kürzeren Textes, je Wort zählt der Anfang): eine Stimme, wenn es eine andere Rolle meldet. Von derselben Rolle ist es ein eigener Beitrag, denn als unabhängig zählte er nicht.
  - **„Betrifft jemanden jetzt“** wird nie aus Ähnlichkeit zusammengelegt: Als Stimme käme es bei niemandem mehr an. Zwei Hinweise zur selben Sache kosten weniger als einer, der fehlt. Nach einem Tag ist es eine neue Sache.
  - **Andere Zahlen oder nur einer verneint:** Es sind zwei. „Testrechner 1“ ist nicht „Testrechner 2“.

  Was mehreren Rollen auffiel, steht im Einstieg weiter vorn.
- **Beim Zusammenlegen gilt es für alle Rollen, die einer von beiden nannte,** am Beitrag und am Eintrag im Wissen; „für alle“ gewinnt. Das gilt auch, wenn dieselbe Rolle es noch einmal meldet oder der Nutzer den Eintrag schon bestätigt hat: Sein Text bleibt, wie er ist, und wer es braucht, soll es im Einstieg finden. Der Verlauf nennt, wer das war und für wen er vorher galt. Ein zweiter Eintrag mit demselben Text stünde bei manchen doppelt.
- **Ein Vorschlag im Wissen gilt wie jeder Eintrag,** nur steht „Vorschlag“ dabei, bis der Nutzer „Gilt noch“ sagt. Müsste er ihn erst freigeben, hülfe er heute niemandem.

Verworfen: Beiträge als Karten (sie werden nie fertig), eine Frage bei jedem Schritt (die kostet jedes Mal Tokens und verführt zum Erfinden), und Hinweise als Nachricht des Nutzers (dann wären sie Anweisungen).

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal gemeldet | Mit denselben Wörtern ändert dieselbe Rolle höchstens, für wen es ist, eine andere wird zur Stimme. |
| Zurückgezogen | Der Beitrag ist geschlossen, auch nach einem Neustart. Las sie ihn eben doch, sagt das Büro, dass es zu spät ist, und er bleibt „verteilt“. |
| Vertauschte Reihenfolge | Ein geschlossener Beitrag geht an niemanden mehr. Meldet es danach wieder jemand, ist es ein neuer. |
| Zwei zugleich | `board.db` sperrt beim Schreiben. Melden zwei dasselbe, ist der zweite die Stimme; fragen zwei Wege nach demselben Hinweis, bekommt ihn einer. |
| Das Board ist gerade gesperrt | Was dort noch fehlt (zurückgezogen, doch nicht angekommen), merkt sich das Büro und trägt es in der nächsten Runde ein. Endet es vorher, bleibt der Beitrag „verteilt“. |
| Abbruch in der Mitte | SQLite nimmt alles zurück, auch den neuen Aufbau der Datei; davor entsteht eine Sicherung ([ADR 0034](0034-sicherung.md)). Stürzt das Büro zwischen Eintrag und Brief ab, gilt der Beitrag als verteilt, ohne dass ihn jemand las. Er bleibt in der Ansicht. |

## Folgen

- Das Werkzeug kostet etwa 270 Tokens je Sitzung. Das Ziel steigt darum auf 2.000 ([ADR 0033](0033-board-fuer-sitzungen.md)).
- „So arbeiten wir“ sagen die Rollen seit [ADR 0070](0070-von-selbst-weitermachen.md) im Meeting. Geschlossen ist es damit nicht.
- Geschlossen wird vom Nutzer in der Ansicht oder von dem, der das Meeting leitet ([ADR 0077](0077-meeting-mit-moderator.md)).
- Geht eine Sitzung, während das Büro zu ist, bleibt ein Beitrag „verteilt“, den sie nicht mehr las.
