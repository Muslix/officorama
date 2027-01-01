# Spec: Officorama

Verbindlich. Wer etwas davon ändert, ändert diese Datei im selben Pull Request.

## 1. Wozu

Der Nutzer lässt mehrere Claude-Sitzungen gleichzeitig an einem Projekt arbeiten (zuerst ein Spiel mit Godot und Blender auf einem Windows-PC; später weitere). In
Textfenstern sieht er nicht, wer was macht. Das Büro zeigt es so, wie Menschen es sofort verstehen. **Das Bild ist nur für ihn.** Die Sitzungen wissen nichts davon, es
kostet sie keine Tokens.

Sechs Fragen beantwortet ein Blick, ohne Klick:

1. Wer arbeitet gerade woran?
2. Wer wartet auf mich?
3. Wer spricht mit wem?
4. Was lastet den Rechner aus, und welche Sitzung ist schuld?
5. Was hat das Team verbraucht, und reicht das Limit?
6. Kann ich den PC ausmachen?

## 2. Was man sieht

**Ein Büro je Projekt.** Ein Büro ist ein angehängter Ordner, wie in VS Code (Abschnitt 10). Der Name des Projekts steht auf einem großen Schild an der Wand. Oben
stehen alle Büros als Reiter, mit der Zahl der Arbeitenden und bernsteinfarben, wenn dort jemand wartet; `0` zeigt das ganze Gebäude mit allen Büros klein
nebeneinander.

- **Das Gebäude** zeigt je Büro den Raum, seinen Namen, wie viele arbeiten und wer wartet; ein Klick führt hinein. `0` oder `Esc` führt zurück. Passen nicht alle in lesbarer Größe hinein, rollt es.
- **Büros, die man nicht sieht, laufen weiter:** Zustände, Verbrauch und „wartet auf dich“ stimmen auch dort. Gezeichnet wird nur, was zu sehen ist. Wer ein Büro betritt, findet alle an ihrem Platz.
- **Nach einem Neustart** ist wieder das Büro zu sehen, in dem der Nutzer zuletzt war.
- **Ein sehr langer Name** wird auf dem Schild kleiner, dann mehrzeilig und endet zuletzt mit „…“. Ganz steht er im Tooltip.
- **Ohne Büro** steht dort ein leerer Raum und daneben der Weg zum ersten Ordner (10), beim allerersten Mal mit allem, was vorher zu wissen ist (12.2). Ist die Liste der Büros nicht lesbar, sagt die Seite das, statt ein erstes anzubieten.

**Raum:** neun Tische, einer davon für die Leitung, ein Besprechungstisch, die Aufgabenwand, das schwarze Brett, die Tafel mit den Arbeitsregeln, Kaffeeecke, Tür. Über der Kaffeeecke hängt ein Bildschirm mit der Zahl der offenen Branches, ein Klick öffnet die Git-Ansicht (3.4); ohne Git ist er nicht da. Unter den Fenstern steht ein Bücherregal, das zur Mediathek führt, sobald das Projekt Bilder, Klänge oder Filme hat (3.11). Welche Rolle an welchem Tisch sitzt, kommt aus dem Team des Projekts (4). Zwei Testrechner
(die zwei Godot-Plätze) stehen nur in Projekten mit Godot, sonst steht dort ein Sofa; den Renderplatz gibt es in Projekten mit Godot oder Blender und überall, wo gerade jemand rendert. Blender erkennt das Büro an einer `.blend`-Datei in den oberen drei Ebenen des
Ordners oder daran, dass eine Sitzung des Büros es laufen ließ. Gesucht wird einmal je Programmstart. Aufgabenwand, Brett und Arbeitsregeln hängen in jedem Büro, auch wenn am Board noch nichts steht. Nur solange sich das Board noch nie lesen ließ und es dort kein Team gibt, hängen dort Bilder. Sind alle Tische besetzt, sitzen weitere Sitzungen am Besprechungstisch. Die Wandfarbe gehört zum Büro.

**Auf dem Tisch** steht, was zur Rolle gehört. Ein Tisch, der keiner Rolle gehört, ist grau und leer, bis jemand daran sitzt.

| Rolle | Ausstattung |
| --- | --- |
| Leitung, Spiel, Grafik, Industrie, Performance | Papiere und Stifte; Kranmodell und Gamepad; Zeichentablett und Stifte; Schutzhelm und Förderband; Messkurve und Stoppuhr |
| Tester, Test | Prüfliste und Lupe |
| Programmierung | zweiter Bildschirm mit Code, Tastatur |
| Gestaltung | Farbfächer und Skizzen |
| Texte | Bücher und Manuskript |
| Recherche | Ordner und Lupe |
| Ton | Kopfhörer und Mischpult |
| Putzen | Wischmopp und Eimer: Wer sie hat, sitzt nicht, sondern putzt den Raum (siehe unten) |
| eigene Rolle | nichts, oder was der Nutzer unter „Team einrichten“ oder in der Ansicht „Team“ (10) aussucht |

| Was passiert | Was man sieht |
| --- | --- |
| niemand sitzt an einem Tisch | ein leiser Kreis mit einem Plus darüber; Kreis und Tisch starten dort jemanden (Abschnitt 8) |
| Sitzung beginnt / endet | kommt zur Tür herein, geht zum Platz / räumt auf und geht hinaus |
| liest, sucht | blättert am Platz |
| schreibt, ändert Dateien | tippt |
| Godot läuft für diese Sitzung | steht am Testrechner, auf dem Schirm bewegt sich etwas |
| Blender oder ffmpeg rendert | am Renderplatz glüht der Schirm; wer nur darauf wartet, steht davor und sieht zu, sonst arbeitet die Person am Tisch weiter |
| denkt lange (Zug läuft, kein Werkzeug) | lehnt sich zurück |
| Kontext wird voller | der Papierstapel auf dem Tisch wächst, in sechs Stufen |
| Kontext wird zusammengefasst | sortiert den Papierstapel, der danach kleiner ist |
| Kontext wurde nach der Karte geleert (8) | räumt die Papiere weg, holt einen Kaffee, setzt sich an denselben Tisch |
| Nachricht an eine andere Sitzung | **steht auf, geht zu deren Tisch**, Sprechblase mit den ersten Worten, geht zurück |
| Rückfrage oder Freigabe nötig | hebt die Hand, bernsteinfarbene Marke, auch im Fenstertitel („● 2 warten auf dich, 1 Warnung“, siehe 11) und als Zahl im Symbol des Fensters. Lässt sich die Rückfrage im Büro beantworten (8), sagt die Person sie in einer Sprechblase |
| auf „Hold“ gestellt | lehnt sich zurück, Pausenschild auf dem Tisch |
| Nachricht vom Nutzer | seine eigene Figur („Du“) kommt herein und geht zum Tisch, Sprechblase |
| Zug beendet, nichts zu tun | sitzt still; nach 5 Minuten Kaffeeecke |
| neuer Eintrag im Wissen (3.9) | wer ihn schrieb, geht zum schwarzen Brett und hängt ihn auf |
| jemand meldet, was ihm auffiel (3.9) | geht zum schwarzen Brett und steckt einen Zettel in den Kasten darunter |
| Aufgabe rückt weiter oder wird fertig | ihre Karte wandert an der Aufgabenwand in die andere Spalte |
| schickt einen Helfer los (3.12) | der Helfer kommt mit einem Zettel zur Tür herein, setzt sich auf einen Hocker an ihren Tisch und arbeitet mit dem Laptop auf den Knien |
| Helfer ist fertig / bricht ab | legt das Ergebnis auf den Tisch und geht / klappt den Laptop zu und geht |
| wartet nur noch auf ihren Helfer | sieht ihm zu, statt sich zurückzulehnen |
| Ergebnis eines Meetings am Board | Meeting: alle gehen zum Besprechungstisch und sprechen der Reihe nach (Abschnitt 6) |

Schreibt jemand mehrere Nachrichten kurz hintereinander, geht die Person einen Rundweg statt mehrfach hin und her. Ist der Empfänger unterwegs, wartet sie an
dessen Tisch. Ist der Empfänger nicht da, legt sie einen Zettel auf den Tisch. Rückstand holt die Anzeige auf: höchstens drei Gänge je Person in der Schlange,
ältere erscheinen nur unter „Nachrichten“ in ihrer Karte. Unter dem Raum steht in einer Zeile das letzte Ereignis.

- **Der Gang zeigt die Nachricht nur.** Stand, Karte und letztes Ereignis stimmen sofort, auch wenn die Person noch unterwegs ist. Endet ihre Sitzung, geht sie gleich zur Tür.
- **Besucht wird, wo der Empfänger gerade ist,** auch am Testrechner oder in der Kaffeeecke. Er schaut auf und bleibt, bis das Gespräch vorbei ist. Wer auf den Nutzer wartet, hebt die Hand weiter.
- **Die Sprechblase** steht acht Sekunden, und solange der Zeiger darauf ist. Warten schon weitere Gänge, sind es fünf. Die mit einer Rückfrage bleibt, bis sie beantwortet ist, und lässt die Tafeln frei; ein Klick öffnet die Karte. Im Meeting ruht sie.
- **Zettel** liegen dort, bis der Empfänger wieder sitzt. Es sind seine Nachrichten seit dem Weggehen, dazu jede, mit der noch jemand zu ihm unterwegs war, als er ging. Nach dem Neuladen der Seite
  liegen nur die seit dem Weggehen da.
- **„Du“** kommt für jede Nachricht des Nutzers zur Tür herein, ob er sie im Büro oder im Terminal schrieb, und geht wieder, sobald alles gesagt ist. Aus dem Büro kommt er erst, wenn die Nachricht
  zugestellt ist: Was noch wartet oder zurückgezogen wurde, spricht niemand aus. Bekommen mehrere dasselbe zur selben Zeit, geht er zu einem, und die anderen schauen mit auf.
- **Niemand geht los** für jemanden in einem anderen Büro oder ohne Platz, und wenn „Bewegung“ aus ist. Dann steht die Nachricht nur unter dem Raum und in der Karte.

**Wer putzt,** ist an der Ausstattung „Wischmopp und Eimer“ zu erkennen, nicht am Namen der Rolle. Statt am Tisch zu sitzen, zieht die Person durch den Raum ([ADR 0068](adr/0068-putzkraft.md)):

- **Arbeitet:** Sie wischt in Bahnen, der Boden glänzt hinter ihr kurz, ab und zu drückt sie den Mopp im Eimer aus. Danach zieht sie ein Stück weiter. Gewischt wird nur, wo niemand sitzt oder steht und wo sie keine Tafel und kein Schild verdeckt.
- **Hat sie Dateien gelöscht oder Branches und Worktrees weggeräumt,** trägt sie danach einen Müllsack zur Tür hinaus und kommt zurück, höchstens alle 45 Sekunden.
- **Frei:** Sie lehnt neben der Tür an der Wand, auf den Mopp gestützt, nach 5 Minuten geht sie zur Kaffeeecke. **Auf „Hold“** steht sie still, der Eimer neben ihr.
- **Wartet sie auf den Nutzer,** geht sie an ihren Tisch, lehnt den Mopp daran und hebt die Hand.
- **Alles andere gilt auch für sie:** Zu Gängen, zum Meeting und in die Kaffeeecke geht sie ohne Mopp und Eimer. Beides bleibt so lange stehen, danach holt sie es wieder. Im Meeting wischt niemand.
- **Ein Klick auf sie** öffnet ihre Karte, auch unterwegs. Ist „Bewegung“ aus, steht sie mit dem Mopp an ihrem Tisch.

**Helfer** sind Codex und die Unteragenten von Claude (3.12). Sie gehören nicht zum Team ([ADR 0056](adr/0056-helfer-im-raum.md)):

- **Platz:** bis zu drei Hocker vor dem Tisch der Person, für die sie arbeiten. Sind es mehr, steht dort „+2“, ein Klick öffnet die Karte der Person. Wer sitzt, rückt nicht. Hat die Person keinen eigenen Tisch, sitzen sie in der vorderen Ecke des Raums.
- **Einem Tisch des Teams nimmt ein Helfer nie den Platz weg.** Weiß niemand, wer ihn geschickt hat, sitzt er als Gast an einem Tisch, der keiner Rolle und keiner Sitzung gehört. Das „+“ steht solange neben dem Tisch. Setzt sich dort jemand vom Team hin, zieht er um; ist keiner frei, sitzt er in der Ecke.
- **Zu unterscheiden** sind sie an Gestalt, Größe und Schild: Darauf steht „Codex“ oder die Art des Helfers.
- **Wer unter zehn Sekunden arbeitet,** erscheint nur in der Karte der Person. Sonst wäre an der Tür ständig Betrieb.
- **Geht die Person vor ihrem Helfer,** bleibt er sitzen, bis er fertig ist. Im Meeting bleibt er auf seinem Hocker.
- **Klick auf einen Helfer** öffnet seine Karte: was er tut und seit wann, den ganzen Auftrag, das Ergebnis, Modell und Aufwand, Tokens, Last und einen Knopf zu seiner Person. Codex zeigt die Last, die bei ihrer Sitzung unter „Codex“ steht (3.5); laufen mehrere, ist es ihre Summe, und das steht dabei. Ein Unteragent läuft in der
  Sitzung mit und ist nicht einzeln zu messen. Schreiben und „Hold“ gibt es nicht, und es steht da, warum.
- **Bei der Person** steht in der Karte je Helfer eine Zeile („Codex arbeitet seit 12 min: Leuchtturm“), auch für die letzten fertigen, und in der Leiste unten sein Name neben ihrem, in schmalen Spalten nur die Zahl. Einen eigenen Kasten hat er dort nicht.

**Aufgabenwand, Brett und Testrechner** zeigen, was am Board (3.9) steht und wer gerade Godot nutzt (3.6):

- **Aufgabenwand:** Daran hängt, was am Board steht, in sechs Spalten: Fragen, Ideen, Als Nächstes, In Arbeit, Prüfen, Fertig. Steht im Projekt noch etwas in `AUFGABEN.md` oder `BRETT.md`, das niemand geholt hat, gibt es darüber den Knopf „Aufs Board holen …“ (3.13). Daneben führt „Wiederkehrende Karten …“ zu denen, die nach einem Zeitplan kommen (3.9);
  ist das Board leer, sagt die Wand, warum. Jede Karte hat die Tischfarbe dessen, der sie macht. Offene Fragen sind
  bernsteinfarben und stehen zusätzlich als „2 Fragen an dich“ über der Wand. Groß gelesen haben sie ihre Antworten als Knöpfe (11). Eine beantwortete geht gleich weg; wo die Antwort ist, steht am großen Board (3.9).
- **Groß lesen:** Ein Klick auf eine Tafel, bei den Aufgaben auch `A`, legt sie mit vollem Text über den Raum; von einer Karte führt ein Klick zur Person, am Board zuerst in die Karte. Am Brett hängt ganz vorn als
  petrolfarbene Karte, was der letzte Rückblick beschlossen hat, dann das Wissen des Büros (3.9); darüber steht, was gerade auffiel. Im Raum haben je Spalte 32 Karten und am Brett 40 Zettel Platz, groß stehen alle da.
  Ist eine Tafel leer oder hat das Büro kein Team, sagt die Ansicht das.
  Vor dem Gebäude zeigt `A` die Aufgaben des Büros, in dem der Nutzer zuletzt war; sein Name steht neben der Überschrift. Es ist immer nur eine große Ansicht offen, eine andere löst sie ab.
- **Wissen am Brett:** Oben Suche, Filter nach Art und Rolle, „Auch Überholtes“ und „Neuer Eintrag“. Darunter steht nur bei Bedarf, wie viele Einträge noch in den Team-Dateien liegen, mit „Übernehmen“, und wie viele seit 60 Tagen
  niemand gelesen hat, mit „Zum Prüfen zeigen“. An jedem Zettel kann der Nutzer ihn ersetzen oder für überholt erklären, an ungelesenen und an Vorschlägen auch „Gilt noch“ sagen.
- **Aufgefallen** steht zwischen Suche und Wissen: alles Offene mit Art, Beleg, für wen, wem es auch auffiel und was daraus wurde, dazu wie viele es sind. „Auch Erledigtes“ zeigt Verteiltes und Geschlossenes, „Etwas dazulegen“ nimmt auf, was dem Nutzer auffiel, und „Schließen“ fragt nach dem Grund.
- **Kasten am Brett:** Unter dem Brett hängt ein Kasten mit Schlitz. Je offenem Beitrag schaut ein Zettel heraus, höchstens so viele, wie hineinpassen. Ein Klick darauf öffnet das Brett.
- **Arbeitsregeln:** Zwischen Brett und Tür hängt eine Tafel „Regeln“. Je geltender Arbeitsregel (6) steht dort ein Strich, höchstens 30, je Vorschlag der Leitung hängt ein bernsteinfarbener Zettel daran, höchstens drei, bis der Nutzer entschieden hat. Neben den Zetteln stehen nur so viele Striche, wie noch Platz haben.
  Text steht dort keiner. Ein Klick legt die **Ansicht „Arbeitsregeln“** über den Raum, auch wenn es noch keine gibt. Ganz oben stehen die Vorschläge der Leitung, mit „So machen“, „Ändern“ und „Nicht“, darunter, was gilt, geordnet danach, für wen: zuerst „Für alle“, dann je Rolle, dann für mehrere („Leitung und Prüfer“). Jede Regel steht genau einmal da, mit Text, von wem und seit wann, und Verlauf. Am Ende steht, was nicht mehr gilt.
  „Neue Regel“ steht oben neben der Überschrift. ↑ und ↓ verschieben innerhalb der Gruppe; was in anderen Gruppen steht, behält seinen Platz in der Reihenfolge (6). Passen für eine Rolle nicht alle in den Einstieg, steht das über den Gruppen.
  Stehen in den Dateien des Teams noch Regeln, sagt es ein Kasten: „Noch gilt auch docs/team/ABLAUF.md …“, mit „Aufs Board holen …“ (3.13). Nach dem Übernehmen steht der Nutzer wieder hier.
- **Glas mit Zetteln:** Gibt es neue Ideen, steht auf dem Besprechungstisch ein Glas, je Idee mit einem Zettel, höchstens sieben. Darüber steht, wie viele es sind. Ein Klick öffnet sie. Sind alle entschieden, ist es weg.
- **Aufhängen** ist ein Gang wie der zu einem Kollegen und zählt zu den dreien. Der Zettel hängt, sobald die Person ihn loslässt. Ist sie nicht da, fällt der Gang weg oder ist „Bewegung“ aus, hängt er
  sofort. In der großen Ansicht steht er in jedem Fall gleich. Neu ist ein Zettel nur, wenn mehr dastehen als vorher: Ein verbessertes Wort schickt niemanden los.
- **Testrechner:** Über jedem steht, wer ihn gerade nutzt, oder „frei“. Steht jemand an, steht „Jemand wartet auf einen Testrechner“ oder „auf beide“ über der Wand. Wer es ist, weiß niemand (3.6).

**Das Board groß** (3.9). Hat ein Büro noch nichts am Board, beginnt es hier mit der ersten Karte.

- **Karte:** Nummer, wer sie hat, sonst wer sie baute oder für wen sie ist, in dessen Farbe, Priorität (außer „Normal“), Titel, „Wartet auf 12“, „Kam schon einmal vom Prüfen zurück“ und, nur wenn sie wirklich unter „Fertig“ lag, „War schon einmal fertig“.
- **Neue Karte:** ein Satz und die Eingabetaste, die Einzelheiten später. Sie kommt unter „Als Nächstes“, mit „Als Idee“ unter „Ideen“. Ohne Rolle steht „Leitung verteilt“ darauf.
- **Auftrag** (3.9): „Auftrag …“ daneben öffnet ein großes Feld für mehrere Wünsche auf einmal, `Strg` und Eingabetaste schicken ihn ab. Darüber steht danach, ob die Leitung davon weiß. Was er anfing, bleibt je Büro stehen, bis die Seite neu lädt.
  Über den Spalten steht je Auftrag eine Zeile: Nummer, erste Zeile, „2 von 5 fertig“ und, wo der Nutzer dran ist, „Wartet auf dich“ mit dem Weg zur Frage oder Idee. Diese stehen zuerst, Fertiges zuletzt. Aufgeklappt zeigt sie den ganzen Text und seine Karten.
  „Zurückziehen“ geht, solange keine Karte daraus zu sehen ist, „Ablegen“, wenn er fertig ist. Solange die Leitung ihn nicht ganz aufgeteilt hat, steht auch das da, danach, welcher Wunsch welche Karte ist. Neben einer Idee, die auf ihn wartet, gibt „Machen“ sie gleich frei. Beides lässt sich gleich danach rückgängig machen. An einer offenen Karte steht, aus welchem Auftrag sie kommt.
- **Ziehen** in eine andere Spalte oder an einen anderen Platz. Geht es nicht, sagt das Board schon beim Ziehen, warum („Karte 17 wartet noch auf 13“). Was es noch nicht wissen kann, etwa dass sie eben jemand nahm, sagt es beim
  Loslassen. Wer etwas zurück nach „Als Nächstes“ zieht, das geprüft wird oder fertig war, schreibt dazu, warum.
- **Tastatur:** Pfeiltasten gehen von Karte zu Karte, mit Umschalt verschieben sie die Karte, die Eingabetaste öffnet sie, `Esc` schließt erst die Karte, dann die Ansicht. Der Fokus geht mit der Karte.
- **Ideen durchgehen:** eine nach der anderen groß über dem Raum, mit Nutzen, Aufwand, erstem Schritt und wer sie hatte. „Machen“, „Später“ und „Nein“ gehen auch mit `M`, `S` und `N`, `Z` nimmt die letzte Entscheidung zurück. Ein Satz dazu geht immer, `Tab` oder ein Klick führt ins Feld.
  Zuerst kommen die neuen, danach auf Wunsch die, die schon einmal „Später“ hießen. Dorthin führen das Glas auf dem Besprechungstisch, die Zeile in „Für dich“ und „Durchgehen“ über der Spalte „Ideen“.
- **Offene Karte,** rechts neben den Spalten: die neueste Übergabe (3.9), Beschreibung, „Fertig, wenn …“, Dateien, Fragen dazu, Kommentare, Commits, die sie nennen (3.9; ein neuer kommt von selbst dazu), und der Verlauf. Ein Knopf führt zur Person, ein anderer in jede Spalte, in die sie von hier aus kann. „Dafür jemanden starten“ steht an freien Karten (8). Priorität und
  „für wen“ sind Auswahllisten, die Texte ändert „Bearbeiten“. Der Prüfer steht dort nie zur Wahl (8). Beschreibung und Kommentare dürfen Markdown sein, gezeichnet wie das Gespräch, nie als HTML.
- **Fragen** beantwortet ein Klick auf eine Antwort oder ein eigener Satz (11).
- **Bilder, Filme und Klänge** (3.9) stehen als Kacheln unter dem Text, der sie nennt, mit Vorschaubild und Namen; in einer Frage über den Antworten. Im Text steht dann nur der Name statt des Pfads; lässt er sich nicht kürzen, steht er da, wie er ist. Ein Klick spielt sie gleich dort ab, mit denselben Knöpfen wie in der Mediathek, oder zeigt das Bild größer. Es läuft immer
  nur eine Kachel, und sie hört auf, sobald sie nicht mehr zu sehen ist. Solange in einer Frage eine offen ist, wird deren Spalte breiter. Hat die Datei sich geändert, seit das dasteht, oder gibt es sie nicht mehr, sagt es die Kachel, auch einer offenen, sobald das Board neu gelesen ist. „In der Mediathek öffnen“ führt zum Eintrag, auch in der Mediathek eines anderen Büros, `Esc` oder „Zurück zur Karte“ wieder her, beim Durchgehen der Ideen zu derselben Idee. Fehlt er dort, steht da
  „Ordner in die Mediathek nehmen“. Was jemand beim Abgeben zum Prüfen anhängt, steht oben in der Karte, ebenso, womit sie zuletzt zurückgegeben oder wieder geöffnet wurde. Auch der Grund unter „Nicht zusammengeführt“ (3.4) hat Kacheln. Alles Ältere steht im aufgeklappten Verlauf unter seiner Zeile. „Für dich“ und die Karte der Person, die fragt, zeigen kleine Vorschaubilder; ein Klick öffnet die Frage am Board mit der ersten Datei.
- **Suche:** Das Textfeld findet alles, was an einer Karte steht: Nummer, Titel, „Fertig, wenn …“, Beschreibung, Dateien, Nutzen, ersten Schritt, Kommentare und die geltende Übergabe, bei Fragen auch Hintergrund und Antworten. Jedes Wort muss vorkommen, groß oder klein, auch jedes an einer anderen Stelle.
  Zeigt die Karte das Wort nicht selbst, steht darunter, wo es steht: „Kommentar von Tester: … die dritte Kiste …“. Stehen zwei Wörter im selben Text weit auseinander, sind es zwei Stellen. Ein Klick öffnet sie bei dem Absatz, der dasteht. Eine Zahl, auch mit `#`, bringt die Karte oder Frage mit genau dieser Nummer in ihrer Spalte nach oben. Liegt sie eigentlich woanders, lässt sich die Spalte so lange nicht ordnen, und das Board sagt es. Nummer, Titel und „Fertig, wenn …“ filtern sofort, alles andere kommt einen Augenblick später dazu;
  antwortet der Server nicht, bleibt es dabei, und das Board sagt es. Wissen und Tagesverlauf haben ihre eigene Suche. Warum so: [ADR 0076](adr/0076-suche-am-board.md).
- **Filter** nach Person und Rolle, auch zusammen mit der Suche. Haben mehrere Büros ein Board, zeigt „Alle Büros“ sie zusammen, mit dem Namen des Projekts auf jeder Karte. Eine neue Karte kommt immer in das Büro, dessen Name oben steht.
- **Nichts springt, nichts geht verloren:** Solange der Nutzer zieht, bleibt alles liegen. Ändert eine Sitzung die Karte, an der er schreibt, bleibt sein Text stehen. Änderte sie etwas anderes, gilt beides. Änderte sie dieselbe
  Stelle, sieht er ihren Text daneben und entscheidet. Was er weiterschreibt, während gespeichert wird, bleibt als neuer Entwurf. Angefangenes bleibt auch, wenn er zwischendurch eine andere Karte öffnet, bis die Seite neu lädt.

**Klick auf eine Person**, auf ihr Schild oder ihren Namen in der Leiste unten öffnet rechts ihre Karte: was sie gerade tut, das Gespräch mit ihr, Aufgabe und was danach kommt, was sie schon fertig hat (Commits und Aufgaben), Nachrichten, Übergabe
(wie alt), Last mit Programmen, Verbrauch, wie voll ihr Kontext ist und darunter „Übergeben und frisch weitermachen“ (8), Feld „Nachricht schreiben“, Knöpfe „Hold“ und „Terminal zeigen“ oder „Fenster nach vorn“ (8). **Leiste unten:** Last des Rechners gesamt und je Sitzung, daneben der
Verbrauch des Teams heute und das Limit. **Leiste oben:** wer wartet, nächstes
Meeting, „Feierabend“ (8) und die Feierabend-Ampel, Schalter für Bewegung, Hell/Dunkel und Sprache, „Büro schließen“ (12).

- **Karte:** Unter der Rolle steht ein Satz, was sie macht (4). Sie lässt sich dort ändern oder wieder von selbst bestimmen. Hat ihre bisherige Rolle danach niemand mehr, steht das vorher da, mit dem Weg, stattdessen eine neue Sitzung zu starten. Die Karte zeigt die letzten acht Nachrichten der Person, die das laufende Büro gesehen hat, und ihre
  fertigen Aufgaben: am Board alle unter „Fertig“, sonst die seit dem letzten Rückblick. Bei der Übergabe steht, wann sie zuletzt am Board geschrieben wurde (3.9), und wie viele Commits ihre Rolle seitdem gemacht hat; hält das die Ampel auf (8), sagt die Karte
  „Vor dem Feierabend fehlt eine neue“. Ohne Team fehlt der Abschnitt. Ändert jemand anderes gerade dieselben Dateien (3.4), steht unter der Aufgabe, wer und welche, höchstens fünf beim Namen. Nachrichtenfeld und „Hold“ stehen unter ihrem rollenden Teil, immer zu sehen, wenn das Büro der Sitzung schreiben kann (8). `Strg+Enter` schickt ab. Ein Entwurf bleibt bei seiner Person, auch wenn
  dazwischen eine andere Karte offen war, und geht erst weg, wenn die Nachricht angenommen ist.
- **Gespräch:** In der Karte steht, was der Nutzer der Sitzung geschrieben hat, im Büro oder im Terminal, und was sie ihm geantwortet hat, das Neueste unten. Es läuft mit. Was sie dazwischen tat, ist eine Zeile („12 Schritte, 3 min“).
  Nachrichten anderer Sitzungen stehen weiter unter „Nachrichten“. Beim Hochblättern kommt Älteres nach, auch von vor `/clear`; dazwischen steht „Neues Gespräch“. Wer weiter oben liest, bleibt dort, wenn unten etwas dazukommt, und kommt
  mit „Zum Neuesten“ zurück. Absätze, Listen, Tabellen, Fettes und Code sehen so aus wie gemeint. Alles andere bleibt Text: kein HTML, kein Bild, und ein Link zeigt nur sein Ziel ([ADR 0031](adr/0031-gespraech.md)).
  Was der Nutzer selbst schrieb, steht genauso formatiert da. Was darin nur zufällig wie Markdown aussieht, bleibt Zeichen für Zeichen stehen: Zeilenumbrüche, Einzüge und Leerzeilen, Pfade, `*.gd`, `__init__.py`, `/clear`, `#34`, die Zahlen vor
  seinen Punkten. Einzelne Sterne, Unterstriche und Links zeichnen bei ihm darum nichts aus. Bei der Sitzung kommt immer an, was er schrieb.
- **Groß stellen** macht die Karte breit: Name, was sie gerade tut, eine offene Rückfrage mit ihren Antworten, Gespräch und Schreibfeld, sonst nichts. Der Raum rückt zur Seite und bleibt zu sehen. Es bleibt groß, auch bei der nächsten Person, bis der Nutzer es klein stellt oder `Esc` drückt.
- **Neue Antwort:** Endet ein Zug mit einem Text, auch wenn danach noch ein Helfer oder ein Befehl im Hintergrund läuft, trägt die Person am Schild und in der Leiste unten einen Punkt, bis der Nutzer das Ende des Gesprächs vor sich hatte oder ihr selbst wieder schreibt. Das merkt sich der Browser. Beim ersten Öffnen gilt
  alles als gesehen. Der Punkt heißt nie „wartet auf dich“, auch wenn die Antwort mit einer Frage endet (3.2): Er zählt nicht im Fenstertitel und nicht in „Für dich“.
- **Braucht die Sitzung eine Freigabe oder eine Antwort im Terminal,** steht das über dem Gespräch, mit „Zum Fenster“, bei einem Terminal im Hintergrund (8) ganz oben mit „Terminal zeigen“. Das Büro gibt nie selbst frei. Lässt sich eine Rückfrage im Büro beantworten (8), stehen dort stattdessen ihre Antworten.
- **Ganz lesen:** Lange Nachrichten, eigene Nachrichten im Fuß und Titel von Commits zeigen in der Karte erst ihren Anfang. Ein Klick oder die Eingabetaste klappt sie ganz auf, mit Absätzen und Listen als Text, nie
  als HTML; noch einmal klappt sie zu. Mehrere dürfen offen sein, jede geöffnete Karte beginnt zugeklappt. Neue Nachrichten verschieben nicht, was gerade gelesen wird, und eine offene bleibt stehen, auch wenn sie nicht mehr
  zu den letzten acht gehört. Ist der Rest nicht mehr zu finden, etwa nach einem Neustart des Büros, sagt die Karte das.
- **Ansicht „Team einrichten“** legt sich über den Raum, wenn der Nutzer oben auf „Team einrichten …“ klickt. Der Knopf steht nur da, solange am Board keine Rollen stehen (10). Links steht, was in dem Projekt
  entsteht und woran das Büro es erkannt hat, darunter die vorgeschlagenen Rollen zum Anhaken, jede mit einem Satz, was sie macht. Rechts stehen die Regeln zum Anfangen, jede mit Haken und änderbar, und für wen sie gilt, wenn nicht für alle. Im Projekt entsteht nichts. Danach steht dort, dass Rollen und Regeln am Board sind und mit welchem Satz eine Sitzung anfängt.
- **Ansicht „Team“** öffnet der Knopf unten links im Raum, zwischen „Tagesverlauf“ und „Schlanke Sitzungen“. Links steht jede Rolle des Büros mit ihrer Aufgabe, wer sie gerade hat oder seit wann niemand mehr, womit sie startet (Modell und Aufwand oder „Wie für alle“, 8), bei einer eigenen, was auf ihrem Tisch steht, beides zum Auswählen, und das Häkchen „Prüft Karten mit, wenn der Tester nicht kann“ (8), das beim Prüfer fest aus ist und beim Tester fehlt; darunter die
  ausgeblendeten. „Neue Rolle“ oben neben der Überschrift öffnet darunter das Formular für eine neue (10). Rechts steht, dass jede Änderung sofort gilt, oder was mit einer Tabelle der Rollen in `ABLAUF.md` zu tun ist (10).
  Unter den Rollen sagt eine Zeile, wie viele Arbeitsregeln (6) gelten, und „Zur Tafel“ öffnet sie.
- **Ansicht „Team starten“** (8): In einem leeren Büro öffnet sie ein großer Knopf mitten im Raum, sonst „Team starten“ in der Leiste oben. Links stehen die festen Teams, rechts wer kommt, jeder mit Haken, womit er beginnt
  und was er braucht, darunter der Knopf zum Starten. Kommt gerade eines, steht dort und in der Leiste, wie weit es ist.
- **Ansicht „Feierabend“** (8) öffnet der Knopf „Feierabend“ in der Leiste oben. Er steht dort, solange jemand da ist, und sagt danach, wie viele fertig sind. Vorher steht links, wer Bescheid bekommt, jeder mit Haken und dem, was er gerade tut,
  darunter, wer im Terminal gestartet ist, mit „Text kopieren“; rechts die beiden Texte, die Minuten, „Vorher Meeting“ mit dem Vorschlag des Büros (8) und „Danach nach Hause schicken“. Läuft er, steht oben, wie weit das Meeting ist, mit „Meeting ausfallen lassen“, und steht dort eine Liste: „Macht fertig“, „Schreibt Übergabe“, „Fertig“, „Geht nach Hause“, „Zu Hause“, und bei jedem, was noch fehlt.
  Wer den Abend aufhält, steht oben, mit dem Grund und dem, was der Nutzer tun kann. Darunter steht, wen der Feierabend nicht betrifft und was der Ampel sonst noch fehlt. Im Raum steht die Stufe auf dem Schild.
- **Ansicht „Tagesabschluss“** (8) öffnet der Knopf unter dem Raum, sobald es einen gibt, und „Tagesabschluss ansehen“ im Feierabend. Eine Seite: oben die Ampel, darunter links, wie es bei jedem weitergeht, rechts, was geschafft ist, die Fragen an den Nutzer, das Meeting und der Verbrauch.
  Frühere Tage stehen zur Auswahl. Unter dem neuesten steht „Weitermachen“, solange jemand fehlt. Ist niemand mehr da, steht „Weitermachen“ groß im Raum, wo sonst „Team starten“ steht.
- **Karte, „Nach Hause“:** Ist jemand frei, steht dort, was vorher noch fehlt, oder der Knopf „Nach Hause schicken“ (8), auch ohne Feierabend.
- **Leiste oben:** Wer am längsten wartet, steht vorn, auch aus anderen Büros, mit seiner Frage; ein Klick führt hin. Ab dem vierten steht nur die Zahl, in einem schmalen Fenster keine. Ist das Fenster schmaler als 1400 Punkte, stehen neben „Team starten“ nur zwei, neben „Feierabend“ nur einer. Davor steht „Für dich“ mit der Zahl
  aller Einträge, ein Klick oder `F` öffnet die Liste (11). Ein Klick auf die Ampel zeigt jeden Grund, einer auf „Meeting …“ das letzte und wann das nächste fällig ist (6).
  Fällt eine Quelle aus, steht das ruhig daneben, und wo ihre letzte Angabe noch zu sehen ist, steht dabei, von wann sie ist. Rechts stehen „An alle im Büro“ (schreiben, dieses Büro anhalten) und
  „Hold für alle“, ein Klick für alle Büros. „Weiter für alle“ steht nur da, solange jemand angehalten ist, mit der Zahl.
- **Sprache:** `DE` und `EN` in der Leiste oben wirken sofort, ohne Neuladen: Offene Karte, Ansicht und Entwürfe bleiben. Die Wahl gilt für diesen PC, auch nach einem Neustart. Beim ersten Start gilt die
  Sprache von Windows, und wenn das nicht Deutsch ist, Englisch. Zahlen, Uhrzeiten und Datum folgen der Sprache, Englisch in britischer Schreibweise. Was Menschen und Sitzungen geschrieben haben, wird nie
  übersetzt. Die ganze Oberfläche gibt es in beiden Sprachen, samt Schildern im Raum, Tooltips und dem, was Bildschirmleser hören. Ihr folgen auch der Titel des
  Ordnerdialogs, die Befehle in der Konsole samt Hilfe, der Bericht von `officorama pruefen` (7) und die Meldungen von `start_officorama.bat`. Namen der Befehle und Schalter, Felder und feste Werte in JSON bleiben. **Was in ein Projekt oder an eine Sitzung geht, folgt nicht der Oberfläche,** sondern der Sprache des Büros (4). Welches Wort wie heißt, steht in DESIGN.md, warum so, in [ADR 0024](adr/0024-zwei-sprachen.md).
- **Leiste unten:** CPU, GPU und RAM als Balken mit Zahl, gemessen am ganzen Rechner. Die Spalten sind der Rechner, jede Person des Büros mit ihrer Taste, jedes andere Büro und was sonst läuft.
  Zusammen ergeben sie den Rechner. Rechts daneben stehen der Verbrauch des Teams heute (vor dem Gebäude der aller Büros) und der Stand beider Limits; ein Klick öffnet die Ansicht „Verbrauch“.
- **Ansicht „Verbrauch“** (`V`), liegt über dem Raum, auch über einer großen Ansicht, und geht mit `V` oder `Esc` wieder zu: oben Woche und 5 Stunden mit Stand, Vorhersage und Neubeginn. Darunter je Büro und über alle Büros der Verbrauch
  heute, seit dem letzten Rückblick und in den letzten 7 Tagen (heute und die sechs Tage davor). Ein Klick auf eine Zahl zeigt sie je Person: Anteil, gewichteter Verbrauch, Antworten, Rohwerte und wie viel davon
  das neue Einlesen nach Zusammenfassungen gekostet hat. Darunter steht, was die Arbeit je Karte in den letzten 7 Tagen kostete, höchstens zehn (3.7), und mit welcher Grundlast die sechs neuesten Sitzungen begannen. Beim Öffnen steht dort das Büro, das man gerade sieht, heute; vor dem Gebäude sind es alle Büros. `0` nimmt die Ansicht weg.
- **Ansicht „Last“** (`L` oder ein Klick auf „Rechner“ in der Leiste unten) legt sich über den Raum: je ein gestapelter Verlauf der letzten 60 Minuten für CPU, RAM, GPU und Kartenspeicher, darunter eine
  Tabelle der Sitzungen mit ihren Programmen, sortierbar nach jeder Spalte. Über jedem Verlauf steht, wie viel es ist, wer am meisten hat und mit welchem Programm. Der Zeiger im Verlauf nennt die Sitzung
  darunter und stellt alles auf diesen Augenblick, ein Klick hält ihn fest, ein Regler tut dasselbe mit der Tastatur. Es zeigt immer alle Büros zusammen, denn sie teilen sich einen Rechner; wer
  im gezeigten Büro keinen Tisch hat, ist gestreift. Wo nicht gemessen wurde, bleibt eine Lücke.
  Sie legt sich ebenso über das Gebäude, dort gilt das Büro, in dem der Nutzer zuletzt war, und steht beim Namen. `0`, ein Reiter oder ein Büro in der Leiste unten führt dorthin und nimmt die Ansicht weg; der
  Klick auf eine Person öffnet ihre Karte daneben.

- **Ansicht „Tagesverlauf“** (`T` oder „Tagesverlauf“ unter dem Raum) und der Streifen **„Während du weg warst“** über dem Raum: Abschnitt 11.
- **Ansicht „Schlanke Sitzungen“** (unter dem Raum, neben „Team“): links der Schalter und für wen die Häkchen gelten, alle oder eine Rolle; rechts alle Plugins, MCP-Server, Skills und Werkzeuge mit einem Häkchen, ob sie an bleiben, und wie oft das Büro
  sie benutzt hat (8).
- **Ansicht „Zahlen“** (unter dem Raum, neben „Schlanke Sitzungen“): links die Änderungen am Ablauf mit ihrem Urteil, rechts eine davon mit Vorher und Nachher, jedem Fall dahinter und was sich sonst geändert hat, oder alle fertigen Karten mit
  allem, was an ihnen gemessen ist (7). Ohne Board sagt sie, dass es noch nichts zu messen gibt.
- **Ansicht „Sicherung“** („Sicherung“ unter dem Raum, neben „Zahlen“): links die Tage, in der Mitte Karte für Karte, was sich beim Zurückholen ändert, rechts der Ordner und die Kopie zum Lesen (3.10). Sie gilt dem Büro, das zu
  sehen ist; vor dem Gebäude fehlt der Knopf.
- **Ansicht „Einstellungen“** (Zahnrad in der Leiste oben oder `E`), auch vor dem Gebäude: alles, was sich einstellen lässt, an einem Ort. Links Suche und Bereiche: Allgemein, je Büro einer, Daten, Über. Rechts je Einstellung eine Zeile mit ihrem Namen,
  einem Satz, was sie bewirkt, und ihrem Schalter, ihrer Auswahl oder ihrem Feld (3.15). Die Suche findet auch, was in den Sätzen und Auswahlen steht, über alle Bereiche. Was geändert ist, gilt sofort; ein Feld speichert, sobald man es
  verlässt. Weicht etwas von der Voreinstellung ab, steht „Geändert“ dabei und ein Knopf zum Zurücksetzen. Rollen, feste Teams, eigene Vorlagen, schlanke Sitzungen, die Mediathek, das Wiederherstellen und die Diagnose haben eigene Ansichten, dorthin führt „Öffnen“. An der gewohnten
  Stelle bleibt alles auch erreichbar.
- **Ansicht „Diagnose“** („Diagnose“ unter dem Raum, neben „Sicherung“, auch vor dem Gebäude): links, ob Claude Code noch passt, ein Absturz beim vorigen Mal, die letzten Fehler und die Quellen; rechts der Bericht mit „Bericht kopieren“ (3.14).
- **Ansicht „Mediathek“** (`M` oder das Bücherregal): die Bilder, Klänge und Filme des Projekts (3.11). Am Regal steht als Tooltip, wie viel es gibt („Mediathek: 312 Bilder, 60 Klänge“), und auf der Fensterbank stehen die drei neuesten Bilder im Rahmen, ein Klick öffnet genau
  dieses. Ohne Medien ist es nur ein Regal; mit `M` sagt die Ansicht dann, dass nichts da ist, und nimmt einen Ordner dazu. Einen Knopf unter dem Raum hat sie nicht, dort ist kein Platz.
  Gibt es Klänge, steht dort auch ein Plattenspieler („8 Klänge anhören“): Er öffnet die Mediathek gleich bei ihnen.
  - **Übersicht:** links die Gruppen mit der Zahl der Treffer, rechts die Kacheln nach Gruppen, darüber Suche (Name, Gruppe, Ordner und Datei, jedes Wort muss passen), Art (Bilder, Klänge, Filme) und Reihenfolge (Name, neueste, größte zuerst). Vorschaubilder lädt sie nur für
    Kacheln, die zu sehen sind. Passt nichts zu Art, Suche oder „Neu“, steht dort, was es ohne diesen Filter gäbe („16 Bilder in dieser Gruppe“), mit einem Knopf, der ihn aufhebt; hilft keiner allein, hebt der Knopf alle auf. „Ordnen“ benennt eine Gruppe um, blendet sie aus und wieder ein und nimmt Ordner dazu oder heraus. Fehlt etwas, weil es zu viel ist oder ein Ordner nicht da ist, steht das über den Kacheln.
  - **Ein Eintrag für sich:** groß, mit Zoom (Mausrad, `+` und `-`, „Einpassen“, „Originalgröße“) und Verschieben (ziehen oder `Umschalt` und Pfeiltasten). Der Hintergrund ist Schachbrett, hell oder dunkel und bleibt gemerkt. Die Pfeiltasten blättern durch das, was die Übersicht gerade
    zeigt, `Esc` führt dorthin zurück. Hat er mehrere Dateien, stehen sie darunter zur Wahl. Daneben stehen die Angaben aus 3.11, „Im Ordner zeigen“ (öffnet den Explorer und markiert die Datei) und „Pfad kopieren“, dazu die Karten und Fragen am Board, die ihn nennen; ein Klick öffnet sie.
  - **Filme und bewegte Bilder** (GIF, WebP, PNG) stehen zusammen unter „Filme“ und lassen sich abspielen und anhalten (Leertaste), Bild für Bild ansehen (`,` und `.`), in Schleife und mit ¼, ½, einfacher und doppelter Geschwindigkeit; Filme haben dazu „Ton“. Ein Film beginnt nie von selbst, ein bewegtes Bild nur, wenn „Bewegung“ an ist.
    Springen geht sofort, denn der Browser holt nur die Stücke, die er braucht. Kann er einen Film nicht, steht das da.
  - **Vergleichen** stellt eine andere Fassung (3.11) neben die jetzige oder legt sie mit einem Schieber darüber. Zur Wahl stehen die früheren Fassungen und neuere aus anderen Branches, je mit Titel, wer es war und wann. Links steht immer das Ältere. Beide liegen gleich und bewegen sich zusammen: Zoom, Verschieben, bei
    Sprites Bewegung, Richtung und Bild, bei Filmen die Stelle. Haben sie andere Maße, steht das darunter. Hat ein Branch eine neuere Fassung, steht das schon vorher unter dem Bild, und „Ansehen“ zeigt sie. `Esc` beendet zuerst den Vergleich. Gibt es keine andere Fassung, fehlt der Knopf.
  - **Neu** oder **Geändert** steht als Marke an jedem Eintrag, den der Nutzer so noch nicht sah. „Neu (4)“ über den Kacheln zeigt nur diese; was er dabei ansieht, verliert die Marke und bleibt stehen, bis er den Filter neu setzt. „Alle als gesehen“ räumt auf.
  - **Dein Urteil** steht neben jedem Bild, Film und Klang: „Gefällt mir“ oder „Bitte ändern“ mit Text. Bei Bildern und Sprites markiert er dazu mit einem Klick eine Stelle, um sie steht dann ein Ring. Bei einem Sprite ist er zu sehen, solange es steht und genau dieses Bild zeigt.
    Darunter stehen frühere Urteile. Was noch niemand bekommen hat, zählt eine Leiste ganz oben, und ihr einer Knopf schickt alles zusammen ab. Danach steht am Eintrag „Gefällt mir, geschickt“. Was damit geschieht, steht in 3.11.
  - **Ein Sprite** ist zusammengesetzt zu sehen: Schatten, Farbe, Teamfarbe (fünf zur Wahl) und nachts das Leuchten, Rumpf, Turm und Ladung übereinander, die sich einzeln weg- und dazunehmen lassen. Jede Bewegung hat einen Knopf mit Namen, Zahl der Bilder und Geschwindigkeit; die erste läuft gleich.
    Leertaste hält an, `,` und `.` gehen ein Bild zurück und vor, dazu eine Leiste zum Anspringen und die Geschwindigkeiten ¼, ½, 1 und 2. Was nur einmal läuft (`die`, `fire`), wartet am Ende kurz und beginnt neu. Ziehen dreht, auch während der Bewegung (verschieben dann mit `Umschalt`), „Alle Richtungen“
    zeigt sie nummeriert nebeneinander. Jede andere Achse der JSON hat einen Regler mit ihrem Namen. Der Fußpunkt bleibt über alle Bewegungen an derselben Stelle, und rendert das Team das Sprite neu, bleiben Bewegung, Richtung und Ausschnitt, und wer sich eine einzelne Datei ansieht, bleibt bei ihr. Darunter stehen weiter die einzelnen Dateien und
    die Vorschaubögen (`preview…`) aus demselben Ordner.
  - **Gebäude:** Ruhe, Bau (`_build`) und Arbeit (`_work`) stehen als Reiter neben dem Namen, wenn es mindestens zwei davon gibt. Die Arbeit läuft über dem ruhenden Gebäude. Ein Regler stellt den **Fortschritt**: Weiter geht es mit dem Einstieg der Stufe, danach läuft ihre Schleife; zurück gleich mit der
    Schleife. „Alles ablaufen lassen“ zeigt den ganzen Vorgang einmal, danach ruht das Gebäude. „Wie im Spiel“ lost Szenen, andere Schleifen und seltene Einlagen aus; jede davon hat auch einen eigenen Knopf und wiederholt sich dann, bis der Nutzer etwas anderes wählt. Darunter steht, was gerade läuft und welche
    Nummer das Bild im Bogen hat, zum Vergleich mit dem Spiel; `.` geht nach dem letzten Bild zu dem, was folgt. Gibt es Klänge dazu, spielt „Mit Klang“ sie mit, höchstens einen zugleich; anfangs ist es aus.
  - **Kacheln von Sprites** zeigen das zusammengesetzte Bild. Ein kleines Dreieck heißt: Es bewegt sich, und zwar, solange die Maus darauf steht.
  - **Von selbst** bewegt sich in der Mediathek nur etwas, wenn „Bewegung“ oben an ist. „Abspielen“ geht immer. Angehalten rechnet die Ansicht nichts, und geschlossen gibt sie den Speicher frei.
  - **Klänge** (Art „Klänge“, oder ein Klick auf einen unter „Alles“) stehen als Liste da, mit einem Abspieler darunter und den Angaben daneben. Die Überschriften kommen aus den Namen: `music_…` ist Musik, `loop_…` sind Schleifen, `ui_…` ist die Oberfläche, danach alle mit
    demselben ersten Wort, am Ende, was allein bliebe. Varianten (`mg_1` bis `mg_4`) sind eine Zeile mit einem Knopf je Variante.
    - **Von selbst spielt nie etwas,** auch nicht der nächste, wenn einer endet. Ein Klick oder die Leertaste spielt ab und hält an. Rechts und links gehen zum nächsten und vorigen Klang, Variante für Variante, auf und ab von Zeile zu Zeile; er spielt gleich. Eine Zeile
      spielt die erste Datei, die der Browser kann. In einem Feld zum Schreiben bleibt die Leertaste ein Zeichen, und in den Angaben rollen auf und ab.
    - **Es läuft höchstens einer.** Mit der Mediathek endet er, auch wenn der Nutzer das Büro oder die Art wechselt, und mit `Esc` immer, wo auch der Fokus steht. Weil die offene Mediathek den Raum verdeckt, dreht sich die Platte im Abspieler und nicht auf der Fensterbank.
    - Der Abspieler zeigt Wellenform (ein Klick springt dorthin, mit Fokus auch die Pfeiltasten), Stelle, Dauer und Lautstärke. Die ist eine Einstellung (3.15) und gilt in jedem Fenster. „Wiederholen“ spielt jeden Klang ohne Lücke von vorn weiter, bis der Nutzer anhält; von selbst ist es auch bei `loop_…` aus.
    - „Vergleichen“ merkt sich den gewählten Klang. Ist ein zweiter gewählt, springt „Umschalten“ zwischen beiden, an derselben Stelle; ist der andere dafür zu kurz, beginnt er vorn. Findet die Suche
      nichts, spielt der gewählte weiter, und der gemerkte bleibt gemerkt.
    - Was der Browser nicht abspielt (aif, aiff, wma) oder ausgepackt über 400 MB bräuchte (gut 17 Minuten, gerechnet aus der Dauer), steht mit einem Hinweis da. Ob er zu lang ist, zeigt sich beim ersten Abspielen.
  - **Aufräumen** (Knopf unter den Gruppen): die Funde aus 3.11 nach Art, jeder mit Bild, Grund und Dateien. Ein Klick auf den Namen zeigt ihn groß, einen Klang spielt er in der Liste der Klänge; `Esc` führt zurück, von den Klängen auch „Aufräumen“. „Aufräumen lassen“ legt der Leitung eine Nachricht mit allem Angekreuzten hin, die der Nutzer liest, ändern
    kann und selbst abschickt; ist die Liste zu lang für eine Nachricht, hängt sie als `aufraeumen.md` daran. „Ist in Ordnung“ nimmt einen Fund für immer aus der Liste, unten lässt er sich wieder hineinnehmen.

Tastatur: `1`–`9` wählt eine Person in der Reihenfolge der Leiste unten, `Esc` schließt, was zuoberst liegt (ein großes Gespräch stellt es erst klein), `L` öffnet die Last, `V` den Verbrauch, `A` die Aufgaben, `T` den Tagesverlauf, `F` „Für dich“, `M` die Mediathek, `E` die Einstellungen, `0` das Gebäude. Eine lange Liste blättern die Pfeiltasten, sobald `Tab` sie erreicht hat.

## 3. Woher die Daten kommen

Alles am 28.12.2026 auf dem PC mit Claude Code 2.1.358 nachgesehen. Die Formate sind nicht dokumentiert und können sich ändern: Unbekanntes überspringen und
zählen, nie abstürzen. Bleibt eine Quelle leer oder unlesbar, sagt die Oberfläche das („Protokolle: seit 3 min nichts lesbar“). Läuft eine neuere Version, prüft das Büro, ob noch alles dasteht (3.14).

**Büros:** Liste der angehängten Ordner in `%LOCALAPPDATA%\Officorama\einstellungen.json`, beim ersten Start leer. Eine Sitzung gehört zu einem Büro, wenn ihr
Ordner der angehängte Ordner oder ein Unterordner ist (auch `.claude\worktrees\…`); bei verschachtelten Ordnern zählt der längste. Andere Sitzungen auf dem PC
erscheinen nur in der Last, unter ihrem Namen. Alles in Abschnitt 3.3 bis 3.6 gilt je Büro und darf fehlen: Ein Projekt ohne `docs/team` oder ohne Git ist ein
ganz normales Büro ohne Aufgabenwand oder ohne Commits.

```json
{"bueros": [{"ordner": "E:/Projekte/Mein Spiel", "name": "Mein Spiel", "wandfarbe": "salbei"}], "sprache": "de"}
```

`name` darf fehlen, dann gilt der Name des Ordners, ebenso `wandfarbe`, dann gilt eine, die noch kein Büro hat. Die Kennung eines Büros ergibt sich aus dem Ordner: Schließen und wieder eröffnen ergibt dasselbe Büro. Versteht das Programm die Datei
nicht, sagt es das, zeigt die zuletzt bekannten Büros und überschreibt sie nicht. Andere Einträge darin bleiben beim Speichern stehen, auch innerhalb eines Büros. Was sonst darin steht: 3.15. `"sprache": "en"` steht bei einem Büro nur, wenn dort nicht Deutsch gilt (4).

`gemeinsame_dateien` darf bei einem Büro dabeistehen und nennt, was dort alle ständig ändern und darum keine Überschneidung ist (3.4) und keine Karte aufhält (8), etwa `["docs/team/", "docs/STATUS.md"]`. Genau das gilt auch, wenn
der Eintrag fehlt oder nicht zu verstehen ist; wer ihn setzt, ersetzt die Liste ganz, `[]` heißt keine Ausnahme. Ein `/` am Ende meint den Ordner mit allem darin, `*` steht für alles, ein Name ohne `/` gilt in jedem Ordner, Groß- und Kleinschreibung ist egal.

Hat der Nutzer Modell und Aufwand gewählt (Abschnitt 4), steht beim Büro zusätzlich `"modelle": {"alle": {"modell": "opus", "aufwand": "high"}, "rollen": {"Spiel": {"modell": "sonnet", "aufwand": "medium"}}}`. Was fehlt oder nicht zu verstehen
ist, gilt als nicht gewählt.

Hat eine eigene Rolle eine Ausstattung bekommen (2), steht dort `"ausstattung": {"Musik": "ton"}`; die Werte nennt Abschnitt 5. Welche Rolle wo sitzt, merkt sich das Büro in `plaetze.json` daneben (4).
Die Rollen eines Büros stehen in `board.db` (3.9). Beim Büro liegt davon eine Kopie, für einen neuen PC oder falls die Datenbank verloren geht: `"rollen": {"in_der_datenbank": true, "eigene": [{"rolle": "Tempo", "aufgabe": "…"}], "geaendert": [{"rolle": "Performance", "neu": "Tempo"}], "ausgeblendet": ["Grafik"]}`.
`geaendert` nennt frühere Namen, `ausgeblendet` gilt nur auf diesem PC und steht nur hier. Fehlt `in_der_datenbank`, sind es Rollen und Wünsche aus einer älteren Version, die das Büro einmal übernimmt (10). Auch hier zählt nicht, was nicht zu verstehen ist.

Hat er unter „Nach jeder Karte“ etwas gewählt (8), steht beim Büro `"nach_der_karte": {"art": "von_selbst", "unter": 80000}`.

Hat er unter „Schlanke Sitzungen“ etwas gespeichert (8), steht beim Büro `"schlank": {"an": true, "bleibt": {"plugins": ["karten@laden"], "server": ["notizen"], "skills": ["kartenstil"], "werkzeuge": ["helfer"]}, "rollen": {"Grafik": {"server": ["blender"]}}}`.
Was an bleibt, steht da, nicht, was aus ist; unter `rollen` nur, was die Rolle zusätzlich behält. Was nicht zu verstehen ist, zählt nicht, und nur `"an": true` schaltet etwas ab.

Hat er für das Meeting einen anderen Rhythmus gewählt als „zum Feierabend“ (6), steht beim Büro `"meeting": "aufgaben | woche | knopf"`. Überlässt er der Leitung, was danach gelten soll (6), steht dort `"meeting_entscheidet": "leitung"`.

Hat er Pull Requests eingeschaltet (3.16), steht beim Büro `"verbindung": {"server": "https://github.com", "melden": false}`. `melden` steht nur da, wenn „Für dich“ nichts davon sagen soll.

Hat er seine Mediathek geordnet (3.11), steht beim Büro `"mediathek": {"ausgeblendet": ["output"], "namen": {"assets/units": "Einheiten"}, "dazu": ["build", "D:/Filme"], "in_ordnung": ["unbenutzt:assets/logo.svg"]}`. Unter `in_ordnung` stehen Funde vom Aufräumen, Art und Dateien. Ordner im Projekt stehen ohne dessen Pfad da, alle mit `/`, und ein leerer Name meint ganz oben im Projekt.

`"neue_medien": false` beim Büro heißt: Neues in seiner Mediathek steht nicht unter „Für dich“ (11). `"macht_weiter": false` heißt: Wer startet, übernimmt nichts von der Sitzung davor und wartet ohne eigenen Auftrag auf ihn (8). `"stupst_an": true` heißt: Das Büro stupst von selbst an, wer hängt (11).

Hat er einen Prüfbefehl eingetragen (3.4), steht beim Büro `"zusammenfuehren": {"pruefbefehl": "scripts\\pruefen.cmd", "minuten": 10}`, höchstens 500 Zeichen und 1 bis 120 Minuten. Führt das Büro Geprüftes von selbst zusammen, steht `"von_selbst": true` dabei, und solange das anhält, bis er „Weiter“ drückt, `"haelt"` mit dem Grund (wie `halt` in 5) und `"haelt_bei"` mit der Karte.

Hat er geändert, wie das Team dem Hauptbranch folgt (3.4, 8), steht beim Büro `"hauptbranch": {"hinweise": true, "aufholen_ab": 30}`, 1 bis 1.000 Commits.

### 3.1 Sitzungsliste `~/.claude/sessions/<pid>.json`

`pid`, `procStart` (FILETIME als Text), `sessionId`, `name`, `cwd`, `status` (`busy`, `idle`, dazu `waiting` mit `waitingFor` und `shell`; Unbekanntes gilt als `busy`), `messagingSocketPath`, `updatedAt` und `promptedAt` (Millisekunden), dazu `version` von Claude Code.
`~/.claude` steht hier für den Ordner von Claude Code. Hat der Nutzer ihn mit `CLAUDE_CONFIG_DIR` verlegt, liest das Büro dort, und ebenso mit `CODEX_HOME` statt `~/.codex` (3.12).
Dateien beendeter Sitzungen bleiben oft liegen: Eine Sitzung läuft nur, wenn der Prozess mit dieser Nummer **und** dieser Startzeit lebt. `sessionId` wechselt nach
`/clear`, der Prozess bleibt. Neben den `.json` liegen `.key`-Dateien: nie lesen.

`waitingFor` ist laut [Doku](https://code.claude.com/docs/en/agent-view) `permission prompt`, `sandbox request` oder `worker request` (Freigabe), `input needed` oder `dialog open` (Antwort im Terminal).
Unbekanntes gilt als Antwort. `shell` steht nicht in der Doku; wir lesen es als „ein Befehl läuft noch“.

**Zustand einer Person,** der erste Treffer zählt. Hat das Büro die Sitzung gestartet, gehen die Meldungen ihrer Hooks vor (ADR 0003): „angehalten“, dann „wartet auf Freigabe“ oder auf eine
Antwort, solange die Liste nichts Neueres sagt. „Angehalten“ ist sie erst, wenn nichts mehr läuft: Ist nur der Zug zu Ende, ein Befehl im Hintergrund oder ein Helfer aber nicht, arbeitet sie und
„hält an“. Das steht dann vor dem Satz. Sonst:

1. `waiting`, oder im Protokoll ist eine Rückfrage offen und die Liste sagt nicht `idle`: wartet auf dich. Steht eine Rückfrage im Protokoll, ist es eine Frage und keine Freigabe.
2. `idle`: frei, außer ein Helfer arbeitet noch.
3. Sonst: arbeitet, mit der Tätigkeit aus dem Protokoll, ohne laufendes Werkzeug `denkt`. Fehlt `status` ganz, entscheidet das Protokoll.

Was im Protokoll vor dem Beginn des Prozesses offen blieb, zählt nicht: Die Sitzung wurde damals mitten im Zug beendet. Aus Stille folgt nie „wartet auf dich“, auch nicht nach Stunden: Ein langer Test in
Godot sähe genauso aus. Warum so: [ADR 0009](adr/0009-personen.md).

### 3.2 Protokolle `~/.claude/projects/<Ordner mit Bindestrichen>/<sessionId>.jsonl`

Aus `E:\Projekte\Mein Spiel` wird `E--Projekte-Mein-Spiel`; ein Worktree bekommt einen eigenen Ordner mit demselben Anfang. Eine JSON-Zeile je
Ereignis, einzelne Zeilen bis 2,5 MB, ganze Dateien bis 724 MB. Nur anhängend. Die letzte Zeile kann halb geschrieben sein.

| Zeile | Bedeutung |
| --- | --- |
| `type: call-started` mit `name`, `input`, `toolUseId`, `timestamp` | Werkzeug beginnt; `input.description` ist oft ein fertiger Satz |
| `type: assistant`, `message.content[]` mit `type: tool_use`, `id`, `name`, `input` | dasselbe Werkzeug beginnt, `id` ist die `toolUseId` |
| `type: user`, `message.content[]` mit `type: tool_result`, `tool_use_id`, `is_error` | Werkzeug fertig |
| `type: assistant`, `message.content[]` mit `type: tool_use`, `name: SendMessage`, `input.to`, `input.summary`, `input.message` | Nachricht an eine andere Sitzung |
| `type: user` mit `origin.kind: peer`, `origin.name`, `origin.from`, `origin.body` | Nachricht angekommen |
| `type: user` mit `origin.kind: human` | der Nutzer hat geschrieben |
| `type: attachment`, `attachment.type: queued_command` mit `prompt`, `origin` | dasselbe während eines laufenden Zuges; ohne `origin` und mit `commandMode: prompt` war es der Nutzer |
| `type: attachment`, `attachment.type: hook_additional_context` mit `content[]` | Nachricht aus dem Büro, zugestellt während der Arbeit: `[Büro <Kennwort>] …`. Beginnt der Text mit „Der Nutzer schreibt dir auch aus seinem Büro.“, sagt er einem fortgesetzten Gespräch nur das neue Kennwort |
| `type: user` mit `origin.kind: task-notification` und „Stop hook feedback“ im Text | Nachricht aus dem Büro, die die Sitzung geweckt hat. Sie steht hinter `Stop hook blocking error from command …:` (beides geprüft mit 2.1.354) |
| `type: assistant`, `message.content[]` mit `type: text` | die Sitzung spricht zum Nutzer; eine Antwort steht oft in mehreren Zeilen |
| `type: system`, `subtype: compact_boundary` | Kontext zusammengefasst |
| `type: system`, `subtype: turn_duration` | Zug beendet |
| `type: ai-title`, `aiTitle`; `type: custom-title`, `customTitle` | Titel der Sitzung; der zweite kommt vom Nutzer und geht vor |

`input.to` ist ein Name („Weiter am Spiel“) oder eine Adresse (`uds:\\.\pipe\LOCAL\cc-msg-…`). Die Adresse steht als `messagingSocketPath` in der Sitzungsliste,
bei älteren Nachrichten in `origin.from` und `origin.name` der Gegenseite. `to` kann auch `*`, einen Helfer oder niemanden Bekannten meinen: dann geht niemand los. Alle anderen Arten
überspringen, ohne sie ganz zu zerlegen.

**Ein Aufruf, zwei Zeilen:** `call-started` fehlt bei vielen Aufrufen, vor allem bei kurzen Lesebefehlen, und steht manchmal vor der Antwort (gesehen mit 2.1.354). Ein Werkzeug beginnt mit
der ersten der beiden Zeilen, je Kennung einmal. Eine neue Antwort (`message.id`) gibt es erst, wenn alle Aufrufe der vorigen ein Ergebnis haben: Eine ältere offene Rückfrage stammt
dann aus einer abgebrochenen Sitzung und wartet auf niemanden mehr.

**Helfer** (Unteragenten) schreiben nicht ins Protokoll ihrer Sitzung, sondern nach `<sessionId>/subagents/agent-*.jsonl`, Zeilen dort mit `isSidechain: true`. Ihr Verbrauch zählt zur Sitzung.
Wer sie sind und was sie gerade tun, steht in 3.12.
`turn_duration` mit `pendingBackgroundAgentCount` größer 0 heißt: Der Zug ist zu Ende, die Arbeit nicht. Die Sitzung gilt weiter als arbeitend.

**Zugende ohne `turn_duration`:** `[Request interrupted by user]` und eine Antwort vom Modell `<synthetic>` (Fehlermeldung der API). Ein vom Nutzer abgebrochenes Werkzeug
(`toolDenialKind: user-rejected`, `toolUseResult.interrupted` oder der Text „The user doesn't want to …“) ist kein Fehlschlag.

**Pfade:** `e:\` und `E:\` sind derselbe Ordner. Im Namen des Protokollordners wird jedes Zeichen außer `A–Z`, `a–z`, `0–9` und `-` zu `-`. Ein Worktree des Projekts ist nur, was mit
`<Projektordner>--claude-worktrees-` beginnt; „Mein Spiel 2“ ist ein anderes Projekt.

**Dateiänderungen stehen kaum im Protokoll:** Die Sitzungen schreiben fast immer über die Kommandozeile (gezählt am 28.12.2026: 19 Aufrufe von `Edit` und `Write`, grob gezählt rund 700 Befehle, die Dateien schreiben). Wer welche
Datei geändert hat, sagt deshalb nur Git (3.4).

Beim ersten Start die letzten 8 MB je Datei lesen, danach nur Neues (Stelle merken). Ist die Datei größer, dazu einmal das erste MB: Dort steht „Du bist …“ (Abschnitt 4).
Was vor dem Zusehen geschah, bestimmt den Stand, wird aber nie als Ereignis gemeldet, auch nicht bei einer fortgesetzten Sitzung. Ein `AskUserQuestion` ohne Ergebnis heißt „wartet auf dich“; ein Text, der mit einer Frage endet, heißt es nicht. Wie gelesen wird: [ADR 0005](adr/0005-protokolle-mitlesen.md).

Das Gespräch (2) liest das Büro erst, wenn eine Karte offen ist, in Stücken von 512 KB vom Ende her (mehr nur, wenn eine Zeile länger ist), zusammen höchstens 8 MB je Anfrage: [ADR 0031](adr/0031-gespraech.md).

### 3.3 Team-Dateien aus älteren Projekten, Ordner `docs/team/`

Ein neues Team steht ganz am Board (3.9) und braucht keine Datei im Projekt: Rollen, Regeln, Aufgaben, Übergaben, Meetings und Änderungen. Ob es ein Team gibt, sagen nur die Rollen am Board. Ältere Projekte haben noch die Dateien hier. Das Büro liest sie allein, um ihren Inhalt aufs Board zu holen: die Rollen von selbst beim ersten Blick (10), Aufgaben und Regeln auf Knopfdruck (3.13), Meetings und Änderungen auch (7.1).
`ABLAUF.md` gilt für die Sitzungen, bis der Nutzer ihre Regeln aufs Board geholt hat (3.13). Danach zählt daraus nichts mehr, das Büro schickt niemanden mehr hinein, und sie darf weg. Verloren geht nichts, auch wenn ein Büro erst viel später übernimmt.

- `AUFGABEN.md`: Tabellen „Fragen an den Nutzer“ (`Nr. | Frage | Antworten | Empfehlung | Steht in`), „Als Nächstes“ und „In Arbeit“ (`Nr. | Aufgabe | Wer | Fertig, wenn … | Braucht`),
  „Fertig seit dem letzten Rückblick“; im Kopf „Fertige Aufgaben seit dem letzten Rückblick: **n**“; Zusatz „wieder offen (n)“ an einer Aufgabe.
  „In Arbeit“ darf stattdessen je Person eine Zeile haben, `Wer | Läuft | Danach`; die Aufgaben selbst bleiben dann in „Als Nächstes“.
- `BRETT.md`: `Datum | Von | Technik | Beleg | Für wen`. Am schwarzen Brett hängt das Wissen vom Board (3.9).
- „Entschieden“ in `AUFGABEN.md`, als Abschnitt („Schon beantwortet“, „Entscheidungen“ …) oder als einzelner Satz „Entschieden: …“. Das Büro liest es nur, um es ins Wissen zu übernehmen.
- `RUECKBLICK.md`: je Runde eine Überschrift `## Nummer n, Datum`, darunter „Lief gut“, „Lief schlecht“, „Änderung für die nächste Runde“. Steht eine Nummer zweimal da, gilt die untere.
- `PRUEFUNG.md`: `Rückblick | Änderung | Woran gemessen | Vorher | Nachher | Urteil`. „Rückblick“ ist die Nummer, in der die Änderung beschlossen wurde. Die Zeilen holt der Nutzer zu den Änderungen am Board (7.1).
- `ABLAUF.md`: Tabelle der Rollen (`Rolle`) und, wofür jede da ist (`Aufgabe`, `Zuständig`, `Macht`, `Was` oder `Wofür`); gibt es mehrere solche, gilt die erste. Eine Spalte `Übergabe` oder `Ordner` aus älteren Projekten darf bleiben und hilft nur noch, alte Dateien zu finden. Allein macht sie eine Tabelle nur dann zu der der Rollen, wenn keine sagt, wofür jede da ist.
  Diese Tabelle gilt nur, bis das Büro sie einmal übernommen hat (10); danach stehen die Rollen am Board (3.9). Dazu ein Satz wie „Nach drei fertigen Aufgaben gibt es einen Rückblick“: Steht dort eine andere Zahl als fünf, kommt sie einmal in die Einstellungen des Büros (`meeting_ab`, 3.15), und danach gilt nur noch die.
- `LEITUNG.md`, wo es sie gibt: Regeln nur für die Leitung. Das Büro liest sie allein, um sie aufs Board zu holen (3.13).
- `docs/<ordner>/UEBERGABE.md` aus älteren Projekten gilt nicht mehr. Das Büro sieht nur nach, ob noch welche daliegen, und bietet einmal an, sie mitzunehmen und wegzuräumen (3.13). Sie gehören der Rolle von heute, auch wenn sie in der Tabelle noch heißt wie früher. Warum so: [ADR 0072](adr/0072-uebergaben-nur-am-board.md).

Überschriften und Spalten liest das Büro auf Deutsch und Englisch, auch gemischt: „In progress“, „Done when …“, `## Number 3, 2026-12-28`, „Went well“. Menschen schreiben diese Dateien: Spalten nach Überschrift suchen, Fehlendes auslassen. Fett, Links, Zeilenenden von Windows, „keine“ statt einer Tabelle oder ein Strich in einer Zelle sind
normal und nie eine Warnung. Durchgestrichenes gilt nicht mehr, Beispiele in Codeblöcken und Kommentaren zählen nicht. Was unter den Fragen als „Beantwortet“ oder „Erledigt“ steht, ist
nicht mehr offen. Welche Freiheiten das Büro versteht, zeigen `tests/team_files/ordentlich` und `unordentlich`: Beide ergeben dasselbe. Warum so: [ADR 0007](adr/0007-team-dateien.md).

- Nach allen diesen Dateien sieht das Büro beim Start und danach höchstens einmal je Minute, und es öffnet nur, was sich geändert hat. Die Aufgaben für Vorschau und Übernehmen (3.13) liest es frisch; ein Zettel, der gerade erst dazukam, ist darin nach spätestens einer Minute. Unlesbar heißt: gesperrt, größer als 1 MB oder kein Text in UTF-8 (UTF-16 aus der PowerShell geht). Dann gilt,
  was zuletzt darin stand, und die Datei steht mit ihrem Büro unter `quellen`.
- **„Antworten“** (auch „Antwortmöglichkeiten“) nennt, was der Nutzer zu einer Frage anklicken kann, sobald sie am Board hängt, getrennt durch einen Schrägstrich mit Leerzeichen: `Ja, löschen / Nein, behalten`. Ohne Leerzeichen gehört er zum Text („und/oder“).
  Ein Strich oder „keine“ allein heißt: keine Auswahl, ebenso bei „Empfehlung“. Die Spalte darf fehlen. Aus dem Text der Frage rät das Büro keine Antworten.
- „Wer“ nennt eine Rolle, den Namen einer Sitzung oder mehrere davon („Spiel, Grafik“).
- **`Wer | Läuft | Danach`:** „Läuft“ beginnt mit der Nummer einer Aufgabe oder mehreren („1 und 3“), danach darf Text stehen. Diese Aufgabe gehört dann unter „In Arbeit“, zur Person aus „Wer“.
  Beginnt „Läuft“ mit keiner bekannten Nummer („Pause, weil …“), gehört der Text zu keiner Aufgabe und bleibt beim Übernehmen in der Datei.
  Was unter „Fertig …“ steht, bleibt dort, auch wenn „Läuft“ es nennt. Ein Beispiel ist `tests/team_files/verteilt`.
- **Nicht verstanden:** Steht in `AUFGABEN.md` unter einem der vier Titel eine gefüllte Tabelle, aus der das Büro keine Zeile lesen kann, etwa weil keine Spalte „Aufgabe“ heißt, nennt es Abschnitt und Büro
  unter `quellen`. Leere Zeilen, Striche, „keine“ und Durchgestrichenes sind verstanden.

### 3.4 Git

`git log` aller Branches seit gestern, `git worktree list`, `git status --porcelain` und Abstand zu `origin` je Worktree. Nur lesend, mit `--no-optional-locks`,
höchstens alle 30 Sekunden. Kein Aufruf dauert länger als 10 Sekunden; nur das Auszählen einer Runde (7) und `officorama pruefen` dürfen 30 brauchen. Ein Ordner ohne Git ist normal, ein beschädigtes Repo nicht.

**Wem gehört ein Commit?** ([ADR 0012](adr/0012-git-lesen.md)) Entstand er in einem Worktree, der Person, die dort arbeitet. Sonst entscheidet der Ordner der Rolle: Ändert er etwas in genau einem
`docs/<Rolle>/`, gehört er der Person mit dieser Rolle. Was danach nicht eindeutig ist, gehört dem Team. Zusammenführungen zählen nicht, ein übernommener Commit nur einmal, bei dem, der ihn geschrieben hat.

**Überschneidungen** ([ADR 0030](adr/0030-ueberschneidungen.md)): je Branch, der noch nicht in `main` ist, die geänderten Dateien (`git diff --name-only main...<branch>`), dazu Uncommittetes je Worktree. Steht eine Datei in zweien davon, kommt
es darauf an, ob sie committet ist:

- **Auf beiden Seiten committet:** Es zählt erst, wenn Git beim Zusammenführen dieser beiden wirklich einen Konflikt meldet (`git merge-tree --write-tree`, ab Git 2.38). Genannt sind die Dateien mit Konflikt. Git schreibt dabei nur in einen eigenen
  Ordner außerhalb des Projekts, den es danach nicht mehr gibt. Kann Git es nicht sagen, zählt die gemeinsame Datei.
- **Mindestens auf einer Seite uncommittet:** Es zählt dieselbe Datei, aber nur, solange auf beiden Seiten eine Sitzung läuft, im Worktree oder im Hauptordner.

Karten an denselben Dateien stellt das Büro von selbst nacheinander zu (8). Umbenanntes zählt mit altem und neuem Namen. Nicht zählt, was in `main` schon genauso dasteht, was ein Branch von dem hat, auf dem er aufbaut, was alle ständig ändern (`gemeinsame_dateien`, 3) und
was außerhalb des Ordners des Büros liegt. Heißt der Hauptbranch `master`, gilt der; gibt es keinen von beiden, zählt nur Uncommittetes. Am 28.12.2026 traf das in einem echten Projekt auf zwei Branches zu, mit fünf Dateien.

**Die Git-Ansicht** ([ADR 0041](adr/0041-git-ansicht.md)) zeigt links die Branches dieses Rechners, rechts den Verlauf. Sie fragt Git erst, wenn der Nutzer sie öffnet, und wieder, wenn sich dort etwas bewegt hat; geschlossen
kostet sie nichts. Auch hier nur lesend, ohne Sperre, ohne `fetch` und ohne ein neues Objekt im Repo: Was `origin` hat, ist der Stand vom letzten `fetch` oder `push`.

- **Drei Gruppen.** *In Arbeit:* Im Worktree läuft eine Sitzung, oder dort ist etwas nicht committet; auch der Hauptordner, wenn dort kein Branch ausgecheckt ist, denn er kann nie weg. *Wartet aufs Zusammenführen:* nichts davon, und im Hauptbranch fehlt noch etwas. *Kann weg:* nichts davon, und alles ist im
  Hauptbranch. Die Zahl an der Wand sind die ersten beiden. Ein Worktree ohne Branch steht als eigene Zeile da.
- **Alles im Hauptbranch** heißt: Jeder Commit ist dort (`git branch --merged`), oder nach einem Squash steht jede Änderung dort. Hat der Hauptbranch dieselben Stellen danach weiter geändert, zählt, ob jede Datei des Branches dort schon
  einmal genau so stand und seitdem nichts daran zurückgenommen wurde: weder steht eine der Dateien danach wieder da wie vor dem Branch, noch heißt ein Commit an ihr „Revert …“. Im Zweifel wartet der Branch. Das prüft nur die offene Ansicht; die Wand übernimmt es.
- **Je Branch:** wem er gehört (die Person in seinem Worktree, sonst wer den letzten Commit schrieb, wie oben), sein letzter Commit, wie viele er vor und hinter dem Hauptbranch ist, was nicht gepusht oder nicht committet ist, sein Worktree
  oder dass dessen Ordner fehlt. Dazu, ob er sich jetzt glatt zusammenführen ließe oder in welchen Dateien es Konflikte gibt. Hat er mit dem Hauptbranch keinen gemeinsamen Anfang (`gh-pages`), steht das da.
- **Verlauf:** die letzten 200 Commits aller Branches und Worktrees, auf Knopfdruck je 200 mehr bis höchstens 5.000, der Hauptbranch als linke Linie. Nennt ein Commit („Karte 12“) oder ein Branch (`karte-12-kran`) eine Karte, die es am Board gibt, steht sie dabei.
- **Ein Commit** zeigt seinen Text, die Dateien und je Datei die Änderung, höchstens 1.500 Zeilen. Ein Bild (png, jpg, webp, gif, bmp, bis 30 MB) zeigt er, wie es nach dem Commit aussieht, auch wenn der Branch noch nicht zusammengeführt ist. Was sonst kein Text ist, auch Text über 4 MB, steht nur mit Namen da.
- **Auftrag statt Eingriff:** „Zusammenführen lassen“ und „Aufräumen lassen“ legen der Leitung eine Nachricht hin, die der Nutzer liest und selbst abschickt. Das Büro selbst ändert in Git nur etwas, wenn der Nutzer „Dafür jemanden starten“ (8) oder „Zusammenführen“ drückt oder „Geprüftes von selbst zusammenführen“ einschaltet.

**Zusammenführen** ([ADR 0063](adr/0063-das-buero-fuehrt-zusammen.md)) bringt den Branch einer geprüften Karte mit einem Klick auf den Hauptbranch, ohne die Leitung. Der Knopf steht an der Karte und an jedem wartenden Branch, der eine Karte nennt.

- **Was da sein muss:** Die Karte liegt mit „gut“ unter „Fertig“, genau ein offener Branch nennt sie (`karte-12-kran`), dort ist alles committet und gepusht, seit dem „gut“ kam kein Commit dazu und keiner wurde geändert, niemand arbeitet gerade dort, und es gibt `origin`. Sonst steht da, was fehlt.
- **Pull Requests gehen vor.** Ist beim verbundenen Dienst (3.16) einer offen oder verlangt der Hauptbranch einen, führt das Büro nicht selbst zusammen, und „Pull Request öffnen“ führt auf die Seite dort. Der Klick fragt den Dienst immer frisch. Antwortet er nicht oder sind dort mehr offen, als er aufzählt, geschieht nichts.
- **Der Ablauf:** den neuesten Stand von `origin` holen, in einem eigenen Worktree außerhalb des Projekts zusammenführen, prüfen, pushen. Jeder Schritt ist zu sehen, ebenso die Ausgabe des Prüfbefehls, höchstens ihre letzten 20.000 Zeichen. Bis zum Push geht „Abbrechen“, und es bleibt keine Spur.
- **Prüfbefehl:** je Büro einer, in den Einstellungen (3.15). Er läuft über das Ergebnis, im selben Unterordner wie das Projekt des Büros. Nur bei Rückgabewert 0 wird gepusht. Nach dem Zeitlimit endet er samt allem, was er gestartet hat. Ohne Prüfbefehl fragt der Knopf, ob es ohne gehen soll.
- **Nie `--force`.** Kam bei `origin` inzwischen etwas dazu, beginnt es von vorn, höchstens dreimal. Einen Konflikt löst das Büro nie, es nennt die Dateien. Einen Branch löscht es nie.
- **Danach** steht der Commit im Verlauf der Karte (3.9), und wer sie braucht, wird frei. Endet das Büro genau dazwischen, holt es das beim nächsten Start oder beim nächsten Klick nach.
- **Der Hauptordner** kommt nur nach, wenn dort der Hauptbranch ausgecheckt und nichts geändert ist und niemand dort arbeitet, und nur vorwärts. Sonst steht da, dass er zurückliegt, und warum.
- **Je Büro eines zugleich.** Wird das Büro beendet, bricht es ab, was noch nicht pusht.

**Geprüftes von selbst zusammenführen** ([ADR 0065](adr/0065-merge-schlange.md)) ist ein Schalter je Büro (3.15), ab Werk aus und nur mit Prüfbefehl einzuschalten. Dann geht jede geprüfte Karte ohne Klick denselben Weg. Alles von oben gilt auch dann.

- **Die Schlange:** eine Karte nach der anderen, erst nach Priorität, dann nach dem Alter des „gut“. Fehlt bei einer etwas, steht es dabei, und die nächste kommt dran.
- **Zu sehen** ist sie über den Spalten des Boards und in der Git-Ansicht: welche Karte läuft, welcher Schritt und seit wann, welche warten, wie lange das letzte dauerte und warum sie hält. Dort stehen auch „Anhalten“ und „Weiter“.
- **Konflikt:** Die Karte geht nach „Als Nächstes“ zurück an die Rolle, die gebaut hat, mit den Dateien und den Commits der anderen Seite: „Hol main herein und löse den Konflikt.“ Gibt es die Rolle nicht mehr, bekommt sie die Leitung. An der Karte steht der Grund unter „Nicht zusammengeführt“.
- **Prüfbefehl rot oder zu langsam:** ebenso, mit dem Ende der Ausgabe. Vorher läuft er über den Hauptbranch allein. Ist der auch rot, ist niemand schuld: Die Karte bleibt, und die Schlange hält an.
- **Kommt sie zurück,** gilt das „gut“ weiter, wenn nur der Hauptbranch hereinkam und die Änderung der Karte an jeder ihrer Dateien gleich blieb. Sonst wird sie neu geprüft. Das gilt auch, wenn nach dem „gut“ noch etwas dazukam, ohne dass sie zurückging: Dann legt das Büro sie wieder unter „Prüfen“.
- **Beim zweiten Fehlschlag** derselben Karte geht sie an die Leitung. Danach führt nur noch der Nutzer sie zusammen, an der Karte.
- **Sie hält an** bei „Anhalten“, nach „Abbrechen“, bei rotem Hauptbranch und wenn `origin` den Push ablehnt, jeweils bis „Weiter“, auch nach einem Neustart; dazu bei Feierabend und „Hold“ für alle, solange das gilt. Was schon läuft, geht zu Ende.
- **Andere Störungen** zählen nicht als Fehlschlag. Die Karte wartet fünf Minuten, solange kommen die anderen dran.

**Aufholen** ([ADR 0066](adr/0066-dem-hauptbranch-folgen.md)). Kein Branch soll unbemerkt weit zurückliegen. **Das Büro holt den Hauptbranch nie selbst in einen Branch des Teams,** das tut immer die Sitzung, der er gehört.

- **Der neueste Stand** ist `origin/main`, wenn der lokale Hauptbranch nur hinterherhinkt, sonst der lokale. So, wie dieser Rechner ihn kennt, ohne `fetch`. Der Text an die Sitzung nennt, welcher es ist. Danach richtet sich auch, wo „Aufholen lassen“ steht; „dahinter“ zählt in der Ansicht weiter gegen den lokalen.
- **Es ist nötig,** wenn einem Branch mehr als 30 Commits fehlen (`aufholen_ab`, 3.15) oder er mit dem Hauptbranch zusammenstößt.
- **„Aufholen lassen“** steht an jedem wartenden Branch, dem etwas fehlt, außer er hat mit dem Hauptbranch keinen gemeinsamen Anfang oder ist dort schon angekommen. Oben an der Gruppe steht es für alle, bei denen es nötig ist. Von selbst beginnt das nie.
- **Einer nach dem anderen,** je Büro: zuerst der, auf dessen Karte die meisten offenen Karten warten, auch über andere hinweg, dann der, der am weitesten zurückliegt. Der nächste kommt dran, wenn der Hauptbranch, wie er bei der Bitte war, im Branch ist.
- **Gebeten wird,** wer den Branch gemacht hat, sonst jemand mit der Rolle, die seine Karte baute oder für die sie bestimmt ist. Die Person muss frei sein und darf nicht stillstehen (8); eine eigene Karte in Arbeit stört nicht. Sie bekommt eine Nachricht, die der Nutzer bis zum Lesen zurückziehen kann.
- **Geht es bei einem nicht,** steht dort, warum: Niemand weiß, wem er gehört, niemand mit der Rolle ist da, oder sie hat keine Zeit. Die anderen kommen trotzdem dran. Ist sie danach zwei Minuten am Stück frei oder steht still, ohne dass er aufgeholt hat, oder sitzt sie dann schon an einer neuen Karte, steht auch das da, und der Nutzer kann noch einmal bitten.
- **„Aufholen beenden“** leert die Reihe und nimmt eine ungelesene Bitte zurück. Beim Feierabend beginnt keiner mehr. Die Reihe steht nur im Speicher: Nach einem Neustart des Büros beginnt sie mit einem neuen Klick.

### 3.5 Last

Eine Aufnahme aller Prozesse kostet 9 ms (am PC gemessen bei 563 Prozessen), alle 2 Sekunden kommt eine. CPU und GPU sind der Mittelwert über drei Messungen, RAM und Kartenspeicher der
letzte Wert. Warum so gerechnet wird: [ADR 0006](adr/0006-summe-der-last.md).

**Die Summe aller Zeilen ist die Last des Rechners.** Kein Prozess zählt doppelt oder fehlt. Die Zeilen:

- **Je Sitzung eine**, auch für Sitzungen ohne Büro. Zuordnung erst über den Prozessbaum, dann über die geerbte Variable `CLAUDE_CODE_SESSION_ID`: So bleibt Godot zugeordnet, auch wenn Git
  Bash den Zwischenprozess schon beendet hat, und auch nach `/clear` und dem Fortsetzen, wenn das Büro die alte Kennung noch erlebt hat. Eine
  Sitzung in zwei Terminals ist eine Zeile. Was eine beendete Sitzung laufen lässt, steht unter „<Name> (beendet)“, eine
  nie gesehene Kennung unter „Unbekannte Session …“.
- **„WSL“** ist alles, was in Linux auf diesem PC läuft, und so steht es im Tooltip. Windows zeigt es nur als einen Prozess, `vmmemWSL`: Was darin läuft und für wen, ist nicht zu sehen, also gehört es keiner Sitzung.
- **Codex** läuft unter Windows (`codex exec`) und hat keine eigene Zeile. Es zählt wie jedes Programm zu der Sitzung, die es gestartet hat, und heißt dort „Codex“. Ohne Sitzung, etwa im eigenen Terminal
  oder in VS Code, steht es unter „Übriges“. Woran es arbeitet, steht in 3.12.
- **„Übriges“** ist alles andere und wird gezeigt, nicht verschwiegen: die acht Programme mit dem größten Anteil an CPU, GPU oder RAM, der Rest als „Weitere Programme“, dazu „Windows“ für das, was keinem laufenden Prozess gehört
  (Kern, Treiber, gemeinsamer Speicher, eben Beendetes; `anzahl` ist dort 0).

**Der Rechner** wird im Ganzen gemessen, wie im Task-Manager: CPU aus der Zeit im Leerlauf, belegter Arbeitsspeicher und Kartenspeicher samt ihrer Größe aus Windows, GPU als die am stärksten
belegte Einheit einer Karte (zwei Karten werden dabei nie addiert). Unter 256 MB ist es kein eigener Kartenspeicher, dann steht „Keine Karte mit eigenem Speicher“ da. Diese GPU-Zahl teilt sich nach dem auf, was jeder Prozess auf allen Einheiten braucht. Der Speicherwert von `dwm.exe` ist unsinnig hoch: Speicher der Karte gesamt nie über die Größe
der Karte anzeigen. Was die Prozesse zu viel melden, geht bei „Übriges“ ab, nicht bei einer Sitzung.

**Programme** heißen, wie der Nutzer sie nennt („Godot“, „Blender“, „Python“, „Node“, „Claude“, „Codex“, „Git“), je Zeile zusammengefasst; Shells, `conhost.exe` und Ähnliches sind „Hilfsprogramme“.
Unbekannte heißen wie ihre Datei. Die Namen stehen in `last/domain/programs.py`.

### 3.6 Godot-Plätze

Zwei je Büro, wenn in dessen Ordner oder eine Ebene darunter eine `project.godot` liegt. Belegt ist ein Platz, solange ein Prozess `Godot_v…_win64.exe` (auch `win32`, `windows_arm64` und `godot.windows.…exe` aus Steam) einer Sitzung des Büros läuft (die
`_console.exe` daneben zählt nicht, ein bloßes `godot.exe` auch nicht). Wer sitzt, behält seinen Platz. Ein Godot ohne Sitzung, etwa vom Nutzer selbst gestartet, belegt keinen und steht nur in der Last.
`officorama messen` kennt keine Büros und zeigt die Plätze des ganzen PCs.

Warteschlange: Ordner `tor` und `beide` unter `%LOCALAPPDATA%\Temp\wc_godot_sperre`. „beide“ heißt: Jemand wartet auf beide Plätze. `tor` zählt nur, wenn auf dem PC beide Plätze belegt sind,
`beide`, wenn mindestens einer belegt ist; sonst ist der Ordner nur liegen geblieben. Wer wartet, steht dort nicht. Die Sperre gilt für den ganzen PC, also zeigt sie jedes Büro mit Godot-Plätzen.

### 3.7 Verbrauch und Limit

Jede Antwort steht im Protokoll als `type: assistant` mit `message.id`, `message.model` und `message.usage` (`input_tokens`, `cache_creation_input_tokens`,
`cache_read_input_tokens`, `output_tokens`). **Eine Antwort steht dort mehrfach** (eine Zeile je Block, am 27.12.2026 waren zwei Drittel der Zeilen Wiederholungen):
je `message.id` nur einmal zählen, die Zeile mit der größten Summe gilt. Dazu kommen die Antworten der Helfer (3.2).

- **Verbrauch** zum Vergleichen: eine Zahl, die Tokens gewichtet nach der [Preisliste](https://platform.claude.com/docs/en/about-claude/pricing), bezogen auf die Eingabe von
  Opus 5.6. Stand 28.12.2026, in dieser Reihenfolge Eingabe / Cache schreiben 5 min / Cache schreiben 1 h / Cache lesen / Ausgabe: Opus 5.6 `1 / 1,25 / 2 / 0,05 / 5`, Sonnet
  5.6 `0,5 / 0,625 / 1 / 0,025 / 2,5`, Fable 5.2 `2 / 2,5 / 4 / 0,05 / 10`. Haiku 5.5 kostet je nach Länge des Prompts verschieden, siehe Liste. Die Tabelle steht an einer Stelle im
  Code; ein unbekanntes Modell zählt wie Opus 5.6 und wird genannt. Wie viel 5 Minuten und wie viel 1 Stunde ist, steht in `usage.cache_creation`. Die Rohwerte zeigt die Ansicht mit.
- **Jede Antwort zählt genau einmal,** auch nach einem Neustart des Büros und wenn eine fortgesetzte oder abgezweigte Sitzung alte Zeilen übernimmt. Dann gehört sie der Sitzung, die sie bekommen hat. Helfer zählen
  zu ihrer Sitzung, alle Sitzungen einer Person zu ihr, auch die vor einem `/clear`. Wer keinen Tisch mehr hat, steht mit dem letzten Namen da, und was sich niemandem zuordnen lässt, unter „Frühere Sitzungen“.
  Wird ein Unterordner ein eigenes Büro, zieht der Verbrauch seiner Sitzungen mit um, und beim Schließen wieder zurück. Ausgenommen ist, wer dann nicht mehr im Büro ist: Sein Verbrauch fehlt, bis er zurückkommt oder das
  Unterordner-Büro wieder offen ist.
  Das Büro führt dafür ein Kassenbuch (3.8). Beim ersten Mal liest es die Protokolle in Stücken nach; solange steht unter `quellen`, dass die Zahlen noch steigen.
- **Neu eingelesen** ist, was die erste Antwort nach einer Zusammenfassung an Eingabe und Cache-Schreiben kostet, gewichtet wie der Verbrauch.
- **Je Karte** zählt, was ihre Person zwischen Nehmen und Abgeben (oder Zurückgeben) verbraucht, über ein `/clear` hinweg und mit jeder weiteren Runde, auch wenn jemand anderes sie macht. Hat jemand mehrere Karten, zählt eine
  Antwort zu der, die er zuletzt nahm: So zählt keine doppelt. Was vor den 7 Tagen lag oder zwischen zwei Karten, fehlt.
- **Bis zur ersten Arbeit** steht je Person, was ihre jetzige Sitzung zum Anfangen brauchte: **Grundlast** ist der Kontext ihrer ersten Antwort (Claude Code selbst, seine Werkzeuge, `CLAUDE.md`, die erste Nachricht), **Gelesen** ist,
  was danach dazukam, bis sie das erste Mal eine Datei ändert oder etwas ausführt. Lesen, Suchen, Nachrichten, das Board und Git allein sind noch keine Arbeit; bis dahin steht „bisher“ davor. Die drei größten Dateien stehen mit Namen
  da. Ihr Anteil ist nach der Länge dessen geschätzt, was die Werkzeuge lieferten; las ein Befehl mehrere zusammen, stehen sie zusammen. Was Helfer lesen, zählt nicht. Gelesen wird nur der Anfang des Protokolls, höchstens 16 MB.
- **Seit dem letzten Rückblick** heißt: seit das letzte Meeting am Board gehalten war. Gab es dort noch keines, zählt es seit der letzten Runde in `RUECKBLICK.md`: seit die Datei zuletzt geändert wurde, und war das erst an einem späteren Tag, als über der Runde steht, ab dem Beginn jenes Tages. Weiter als 30 Tage reicht das
  Kassenbuch nicht zurück. Der Beginn steht immer dabei. „Alle Büros“ zählt jedes seit seinem eigenen Rückblick und lässt Büros ohne Rückblick weg.
- **Kontext einer Sitzung:** Eingabe, Cache schreiben und Cache lesen der letzten Antwort zusammen. Voll ist er dort, wo die letzte Zusammenfassung begann
  (`compactMetadata.preTokens`), vorher unbekannt: Dann steht auf der Karte nur die Zahl, und der Papierstapel misst sich an 350.000. Helfer haben ihren eigenen Kontext, er zählt hier nicht mit.
  Über 80 % sagt die Karte „Gute Stelle für eine Übergabe und eine frische Sitzung“, und der Knopf dafür gleich darunter tritt hervor (8).
- **Grundlast einer Sitzung:** ihr Kontext bei der ersten Antwort, also was sie lädt, bevor sie etwas tut (Einstellungen, Werkzeuge, Skills, `CLAUDE.md`, der erste Auftrag). Zu sehen sind die neuesten der letzten sieben Tage. Abzweigungen fehlen, denn
  sie beginnen mit dem Gespräch einer anderen Sitzung. Wie sie kleiner wird, steht in Abschnitt 8.
- **Cache:** Claude vergisst den Kontext nach 5 Minuten oder 1 Stunde ohne Antwort, je nachdem, womit die Sitzung zuletzt geschrieben hat. Bei einer freien oder angehaltenen Sitzung sagt die Karte:
  „Weiterlaufen kostet nach 14:20 einmal den vollen Kontext“, danach „… kostet jetzt …“.
- **Limit:** `%LOCALAPPDATA%\ClaudeDeck\usage.json`, geschrieben von der Statuszeile des Nutzers: `seven_day` und manchmal `five_hour`, je `used_percentage` und
  `resets_at` (Sekunden), dazu `ts` (Millisekunden). Ist `resets_at` vorbei, ist der Stand unbekannt, nicht der alte. Der Wert gilt für das ganze Konto, also auch für Arbeit außerhalb dieses PCs. Das steht dabei. Der Anteil einer
  Sitzung am Limit lässt sich nicht messen und wird nicht behauptet. Gab es die Datei nie, ist das kein Ausfall: „Verbrauch“ sagt, dass das Limit unbekannt ist und dass es mit einem API-Schlüssel keins gibt.
- **Reicht das Limit?** Das Büro merkt sich jeden neuen Stand (sonst alle 10 Minuten einen) und rechnet das Tempo der letzten 24 Stunden bis zum Neubeginn weiter, Pausen und Nacht eingeschlossen: „Reicht bei diesem Tempo“ oder
  „Bei diesem Tempo Donnerstag gegen 14 Uhr aufgebraucht“. Nichts sagt es voraus unter drei Messpunkten, bei weniger als 3 Stunden (Woche) oder 20 Minuten (5 Stunden) seit dem ersten und wenn der Stand über eine Stunde alt ist.
  Ein anderer Neubeginn oder ein Stand, der um mehr als 5 Punkte fällt, fängt neu an.

- **Codex zählt für sich,** denn es läuft mit einem anderen Abo (3.12). Die Ansicht zeigt darunter sein Limit, wie viele Aufträge es heute waren und wie viele Tokens sie brauchten, dazu wie viele davon aus dem Cache kamen.
  In „Verbrauch“ und „Limit“ oben steckt davon nichts. Gewichtet wird nicht, und eine Vorhersage gibt es nicht. Hat der PC kein Codex, fehlt der Abschnitt.

Zur Kontrolle, Zeitraum 27.12.2026 00:00 UTC bis 28.12.2026 00:18 UTC: 1.457 Antworten in fünf Sitzungen, 2,6 Mio. Tokens Ausgabe, 9,4 Mio. in den Cache geschrieben,
351 Mio. aus dem Cache gelesen.

### 3.8 Der eigene Verlauf

Was in keiner anderen Quelle steht, schreibt das laufende Büro selbst mit, nach `%LOCALAPPDATA%\Officorama\verlauf.db` (SQLite): je Person ihre Zustände, je Minute die Last jeder Sitzung und ihrer Programme, von jeder
Nachricht die ersten 140 Zeichen (den ganzen Text sucht es erst, wenn der Nutzer ihn aufklappt, siehe 5). Dazu kommen **Marken** für den Tagesverlauf (11): Commits, Zusammenfassungen, Meetings, fertige Aufgaben, Fragen an den Nutzer und Warnungen, je mit Zeit, Person und Titel. Fertiges, Fragen
und Warnungen gelten ab dem Augenblick, in dem das Büro sie zum ersten Mal sah. Wem etwas einmal gehörte, dem gehört es weiter, auch wenn die Person geht und jemand anderes in ihrem Worktree arbeitet. Das alles bleibt 30 Tage, nur Fertiges und Fragen bleiben, damit nichts davon ein zweites Mal als neu gilt. Die Zahlen der Runden (7) bleiben für immer. Warum so: [ADR 0028](adr/0028-tagesverlauf.md). Ist die Datei beschädigt, liegt sie danach als `verlauf.defekt.db` daneben, und eine neue beginnt.

Daneben liegt `verbrauch.db`, das Kassenbuch (3.7): je Antwort Kennung, Zeit, Sitzung, Modell und Tokens, je Sitzung ihre erste Antwort, je Aufruf eines Werkzeugs Kennung, Zeit, Sitzung und Name (bei Skill und Helfer auch deren Name, sonst nichts aus der Eingabe), dazu, bis wohin jedes Protokoll gelesen ist, die Stände des Limits und je Sitzung, wann ihr zuletzt Tokens fehlten (3.14). Es bleibt 30 Tage, die Stände 8. Außer den beiden letzten
steht alles auch in den Protokollen: Ändern sich Preisliste, Aufbau oder die geprüfte Version von Claude Code, liest das Büro es neu ein. Warum so: [ADR 0019](adr/0019-kassenbuch.md).

### 3.9 Das Board

Aufgaben und Fragen eines Büros, in `%LOCALAPPDATA%\Officorama\board.db` (SQLite). Was die Arbeit beschreibt, liegt hier; was den Code beschreibt, bleibt beim Code. Warum so: [ADR 0026](adr/0026-board.md).
Jedes Büro hat ein Board, auch wenn noch nichts daran hängt. Sitzungen arbeiten über eigene Werkzeuge daran (8), der Nutzer in der großen Ansicht (2). Aufgabenwand, schwarzes Brett, „Für dich“,
Aufgabe und Fertiges einer Person und „Während du weg warst“ (11) kommen nur von dort, auch wenn es im Projekt noch eine `AUFGABEN.md` (3.3) gibt. Ließ sich das Board noch nie lesen, zeigt das Büro keine Aufgaben und sagt, warum. Der Rückblick bleibt in seiner Datei. Wann ein
Meeting fällig ist, zählt das Board: Karten, die seit dem letzten Rückblick fertig wurden. Warum so: [ADR 0038](adr/0038-board-ansicht.md). Wie Aufgaben aus der Datei dorthin kommen, steht in 3.13, warum jedes Büro eines hat, in [ADR 0073](adr/0073-jedes-buero-am-board.md).

- **Karte:** Nummer, Titel, Beschreibung, „Fertig, wenn …“, berührte Dateien, für wen (eine Rolle oder eine Person), Priorität (dringend, hoch, normal, niedrig), was sie braucht (andere Karten oder Fragen),
  Kommentare und Verlauf: wer, wann, was, und bei geänderten Texten, was vorher dastand. Von den genannten Dateien zeigt das Büro nur Bilder, Filme und Klänge.
- **Bilder, Filme und Klänge im Text** erkennt das Büro in Beschreibung, „Fertig, wenn …“, Nutzen, erstem Schritt, Dateien, Kommentaren, Übergaben, Bemerkungen und Fragen samt Hintergrund: ganze Pfade und solche vom Projekt aus, mit `\` oder `/`, auch mit Leerzeichen, Bindestrich und anderen Sonderzeichen. Erkannt wird nur, was es als Datei gibt, im Projektordner des Büros
  oder in einem Ordner, den der Nutzer dazunahm (3.11), auch wenn Git es ignoriert. Führt der Pfad oder eine Verknüpfung hinaus, bleibt er Text. Je Text zählen höchstens 20. Sitzungen können Dateien auch ausdrücklich nennen (8). Warum so: [ADR 0067](adr/0067-dateien-am-board.md).
- **Nummern** zählen je Büro, für Karten, Fragen und Wissen gemeinsam: „wartet auf 12“ ist eindeutig. Keine wird noch einmal vergeben. Hieß eine Karte oder Frage in `AUFGABEN.md` anders, steht das dahinter: „23 (5a)“.
- **Spalten:** Ideen, Als Nächstes, In Arbeit, Prüfen, Fertig. Eine Karte geht immer nur einen Schritt: einplanen oder zurückstellen, nehmen oder zurückgeben, zum Prüfen geben, dann „gut“ oder „wieder offen“. Wieder offen
  braucht einen Grund, geht auch aus „Fertig“, zählt an der Karte mit und legt sie zurück unter „Als Nächstes“.
- **Eine Karte hat höchstens einer,** und nur unter „In Arbeit“. Nehmen zwei sie zugleich, bekommt sie einer, der andere erfährt, wer. Zurückholen können sie auch Leitung und Nutzer.
- **Eine verwaiste Karte** liegt unter „In Arbeit“ bei einer Sitzung, die nicht mehr da ist. Startet ihre Rolle neu, geht sie mit (8). Ist schon jemand mit der Rolle da, steht an der Karte „Hängt noch bei Spiel, und die Sitzung ist nicht mehr da“, mit dem Knopf „An … geben“ für jeden, der sie übernehmen kann, zuerst, wer keine Karte hat. Der Neue bekommt eine Nachricht.
  Der Knopf gilt nur, solange die Karte noch bei derselben Sitzung liegt. Wer da ist, verliert nie eine. In den 30 Sekunden nach einem Start mit der Rolle gibt es ihn nicht: Vielleicht gehört die Karte dem, der gerade kommt. Warum so: [ADR 0070](adr/0070-von-selbst-weitermachen.md).
- **Was auf etwas wartet, nimmt niemand,** auch der Nutzer nicht. Gewartet wird, bis die Frage beantwortet oder die Karte fertig und ihr abgegebener Stand im Hauptbranch ist; auf Ausgeblendetes wartet niemand. Im Kreis warten geht nicht. Dazuschreiben, was eine Karte
  braucht, kann jeder, es wegnehmen nur Leitung und Nutzer.
- **Nur bei dieser Antwort:** Zu einer Frage, die eine Karte braucht, lässt sich sagen, welche der Antworten freigeben, eine oder mehrere. Ohne Angabe gibt jede frei. Bei einer anderen Antwort bleibt die Karte liegen und sagt es: „Wartet auf 12: beantwortet mit ‚Nein‘, frei nur bei ‚Ja‘“.
  Freier Text gibt sie nie frei, eine ausgeblendete Frage auch nicht. Weiter geht es, wenn der Nutzer seine Antwort ändert oder Leitung oder Nutzer die Voraussetzung oder die Bedingung wegnehmen. Arbeitet schon jemand daran, behält er die Karte und bekommt eine Nachricht (8). Warum so: [ADR 0087](adr/0087-nur-diese-antwort.md).
- **Der abgegebene Stand:** Gibt eine Sitzung eine Karte zum Prüfen, merkt sich das Büro den Branch und den letzten Commit, den sie dafür gemacht hat; bei neuer Abgabe zählt der neueste. Er steht oben an der Karte, solange sie unter „Prüfen“ liegt oder andere noch auf den Hauptbranch warten, und in dem, was der Prüfer bekommt.
  „Im Hauptbranch“ heißt dasselbe wie in 3.4, egal, wer zusammenführte. Ohne eigenen Commit genügt „Fertig“. Ebenso, wenn den Stand niemand mehr zusammenführt, etwa weil es seinen Branch nicht mehr gibt. Warum so: [ADR 0075](adr/0075-abgegebener-stand.md).
- **An der wartenden Karte steht der Grund:** „Wartet auf 8: geprüft, aber noch nicht im Hauptbranch“, bei einem Konflikt mit den Dateien, und die Nummer führt zu Karte 8. Sagt Git länger als zwei Minuten nichts, genügt „Fertig“, und es steht dabei. Eine schon begonnene Karte nimmt das Büro niemandem weg.
- **Kommt an, worauf andere warteten,** steht bei jeder, die jetzt auf nichts mehr wartet, einmal „Frei: 12 ist fertig“, und in ihrem Verlauf, wann.
- **Priorität, Reihenfolge und Verteilen** gehören Leitung und Nutzer. Andere Sitzungen legen Karten unter „Ideen“ an und nehmen, was für ihre Rolle oder sie selbst bestimmt ist. Eine Karte ohne „für wen“ verteilt
  erst die Leitung. An den Prüfer verteilt niemand eine (8).
- **Aus einer Idee macht nur der Nutzer eine Aufgabe,** auch nicht die Leitung, und auch dann nicht, wenn sich jeder die nächste Aufgabe von selbst nimmt. Die Leitung kann neue Aufgaben weiter gleich unter „Als Nächstes“ anlegen, aber keine, die es als Idee schon gibt.
- **Angaben zu einer Idee:** Nutzen, Aufwand (klein, mittel, groß) und erster Schritt. Fehlen darf jede.
- **Entscheiden:** „Machen“ legt sie unter „Als Nächstes“, „Später“ lässt sie liegen, „Nein“ blendet sie aus. Ein Satz dazu bleibt im Verlauf, bei „Nein“ als Grund. Jede Entscheidung lässt sich zurücknehmen, „Machen“ nur, solange niemand
  an der Karte arbeitet. Neu ist eine Idee, bis er entschieden hat. Was er selbst aufschrieb, zurückstellte oder aus `AUFGABEN.md` mitbrachte, ist es nicht.
- **Zurückstellen darf auch die Leitung,** mit einem Grund. Solche Karten zählen nicht als neue Ideen; unter „Ideen“ steht an ihnen „Von der Leitung zurückgestellt“ und warum. Wieder einplanen darf sie die Leitung selbst, denn es waren schon Aufgaben. Hat der Nutzer sie zurückgestellt
  oder „Später“ oder „Nein“ gesagt, bleibt es bei ihm. Warum so: [ADR 0064](adr/0064-wer-prueft-und-wer-zurueckholt.md).
- **Was eine Karte braucht,** ändern Leitung und Nutzer auch später. Es gilt dasselbe wie beim Anlegen: Die Nummer gibt es, und niemand wartet auf sich selbst. Es steht im Verlauf.
- **Die Leitung erfährt von „Machen“** durch eine Nachricht mit seinem Satz. Sie arbeitet die Karte aus und verteilt sie. Nimmt er es zurück, bevor sie die Nachricht liest, zieht das Büro sie zurück, sonst schreibt es ihr noch einmal. Ist keine Leitung da, gilt die Entscheidung
  trotzdem, und die Karte steht bei ihr später unter „Noch nicht verteilt“.
- **Aufträge:** Der Nutzer schreibt mehrere Wünsche in einen Text, und die Leitung macht daraus Karten. Nur er schreibt sie und legt sie ab, sein Text ändert sich nie. Sie haben eigene Nummern, wie die Beiträge. Warum so: [ADR 0082](adr/0082-auftraege.md).
  - **Wie weit einer ist,** folgt jedes Mal aus seinen Karten: neu, solange es nie eine gab, fertig, wenn die Leitung ihn aufgeteilt gemeldet hat und alle fertig sind, die nicht ausgeblendet wurden, sonst läuft er.
  - **Auf den Nutzer wartet er,** wenn eine Frage an einer seiner Karten hängt, eine unfertige davon eine offene Frage braucht oder eine davon eine Idee ist, die nur er einplanen kann, auch eine, zu der er schon „Später“ sagte.
  - **Die Leitung** bekommt den Text als Nachricht. Bis sie mit `melden` sagt, dass jeder Wunsch darin eine Karte hat, nennen ihn auch `aufgaben` und der Einstieg. So geht nichts verloren, wenn keine Leitung da ist, das Büro ihr nicht schreiben kann oder sie mittendrin aufhört. Verliert er danach eine Karte an einen anderen Auftrag oder beim Zurückholen einer Sicherung, ist er wieder offen, und die Leitung sieht noch einmal nach. Ihre Karten daraus kommen gleich unter „Als Nächstes“,
    denn verlangt hat er sie schon. Gab es eine Karte schon, ordnet sie die Leitung dem Auftrag zu. Eine Idee bleibt dabei eine, bis der Nutzer entscheidet. Was er ablehnte, bevor er den Auftrag schrieb, darf daraus wieder eine Karte werden. Was er aus dem Auftrag selbst ablehnt oder ausblendet, nennt `aufgaben` mit `auftrag` der Leitung als nicht gewollt.
  - **Zurückziehen und Ablegen** blenden ihn nur aus, seine Karten bleiben, wie sie sind. Solange Karten daraus laufen, lehnt das Büro beides ab, auch wenn ein Fenster noch einen älteren Stand zeigt. Hat die Leitung ihn noch nicht aufgeteilt, zieht das Büro die ungelesene Nachricht zurück, eine gelesene widerruft es mit einer zweiten.
- **Nichts kommt doppelt:** Eine Sitzung kann keine Idee anlegen, deren Titel eine Idee, eine offene Aufgabe oder etwas Abgelehntes schon hat; Groß und Klein und Satzzeichen zählen nicht. Die abgelehnten Titel mit Grund liest sie bei den Ideen am Board, die Rolle „Ideen“
  schon im Einstieg. Warum so: [ADR 0051](adr/0051-ideen-entscheiden.md).
- **Wer gebaut hat, prüft nicht selbst.** Gebaut hat jeder, der die Karte je in Arbeit hatte. Nur der Nutzer darf immer: Er hat das letzte Wort.
- **An einer Karte unter „Prüfen“ steht, wer sie prüft** oder auf wen sie wartet: „Prüft: Tester“, „Wartet auf den Tester, er arbeitet noch“, „Der Tester hat selbst daran gebaut, es prüft: Industrie“ oder dass niemand da ist, der es kann. Wer als Nächstes dran ist, sagt 8.
- **Reihenfolge:** Eine Karte kommt hinter alles, was mindestens so dringend ist, und liegt danach dort, wohin Leitung oder Nutzer sie ziehen, auch ganz am Ende. „Fertig“ hat die Reihenfolge, in der etwas fertig wurde.
- **Frage an den Nutzer:** Text, Hintergrund, zwei bis vier Antworten, eine davon empfohlen, wahlweise an einer Karte. Nur er beantwortet sie, eine eigene Antwort geht immer, und er kann sie ändern. Zurückziehen kann sie auch,
  wer gefragt hat. Es fragt, wer die Antwort braucht. Fragt jemand für andere, bekommt sie trotzdem, wer die Karte hat, oder die Rolle, die er mit `fuer` nennt (8).
  - **An der Frage steht, wohin die Antwort geht:** vorher „Antwort geht an Grafik“, danach „Zugestellt an Grafik, 19:43“, „Wartet auf Grafik“ oder dass das Büro dort nicht schreiben kann. Hängt sie an einer Karte, steht es dort auch später noch. Unter den offenen Fragen
    stehen „Zuletzt beantwortet“ die der letzten Stunde und jede, die noch niemand hat, höchstens fünf.
- **Wissen:** was alle wiederfinden sollen, als Entscheidung, Technik oder Stolperfalle, mit Titel, Text bis 600 Zeichen, Beleg, für welche Rollen, wann und von wem. Warum so: [ADR 0052](adr/0052-wissen.md).
  - **Entscheidungen** trifft und ändert nur der Nutzer. Kreuzt er beim Antworten „Als Entscheidung festhalten“ an, wird aus Frage, Antwort und Grund eine. Ändert er die Antwort später, ersetzt die neue sie. Eine Sitzung, die es anders sieht, stellt
    ihm eine neue Frage.
  - **Techniken und Stolperfallen** trägt jeder ein. Ändern können sie, wer sie schrieb, dieselbe Rolle, die Leitung und der Nutzer. Nur für weitere Rollen gelten sie auch, sobald jemand dasselbe für diese meldet (unten).
  - **Der Text eines Eintrags ändert sich nie:** Ein neuer ersetzt ihn, oder er gilt als überholt. Lesbar bleibt er, gesucht wird er nicht mehr.
  - **Aktuell bleiben:** Was 60 Tage keine Sitzung gelesen hat, schlägt das Büro dem Nutzer zum Prüfen vor. Es ändert nichts selbst.
  - **Übernehmen** holt auf Knopfdruck, was in `BRETT.md` steht und in `AUFGABEN.md` entschieden ist; „Aufs Board holen“ (3.13) bringt es gleich mit. Die Dateien bleiben, wie sie sind, nichts kommt doppelt, und was zu lang ist, nennt das Büro.
  - **Vorschläge** kommen aus dem, was Sitzungen auffiel (unten). Sie gelten gleich, heißen aber „Vorschlag“, bis der Nutzer „Gilt noch“ sagt.
  - Architektur und Anleitungen gehören weiter in die Doku des Projekts. Eintragen geht in jedem Büro, auch am leeren Board.
- **Beiträge:** was jemandem auffiel und anderen hilft, bis 300 Zeichen und mit Beleg (Zeit, Fehler, Messwert, Commit), höchstens drei auf einmal. Es ist freiwillig, und „nichts“ ist eine gute Antwort. Warum so: [ADR 0057](adr/0057-beitraege.md).
  - **„Betrifft jemanden jetzt“** geht sofort an die genannten Rollen (8). Ist aus einer niemand da, wartet es auf sie. Der Nutzer kann es auch an alle geben, die gerade da sind.
  - **„Technik“ und „Stolperfalle“** werden ein Vorschlag im Wissen und stehen damit im Einstieg der passenden Rollen.
  - **„So arbeiten wir“** ist für das nächste Meeting vorgemerkt. Dort sagt es die Rolle, die es gemeldet hat (6), und die Leitung liest die Liste mit `aufgefallen` ohne `punkte`.
  - **Doppeltes** legt das Board zum vorhandenen Beitrag oder Eintrag: „Auch Industrie“, mit deren Worten und Beleg. Fiel etwas mehreren Rollen auf, steht es im Einstieg weiter vorn. Nennt der Zweite andere Rollen, gilt beides danach auch für sie; „für alle“ gewinnt. Meldet dieselbe Rolle es noch einmal, ändert sich sonst nichts. Was nur ähnlich klingt, geht nie verloren: Von derselben Rolle, mit einer anderen Zahl und immer bei „Betrifft jemanden jetzt“ ist es ein eigener Beitrag.
  - **Jeder hat einen Ausgang:** wartet, vorgemerkt, verteilt, beschlossen (daraus wurde eine Änderung) oder mit Grund geschlossen. Schließen können der Nutzer und, wer ein Meeting leitet (6). Melden kann auch der Nutzer.
  - **Es sind Hinweise, keine Anweisungen.** Was der Nutzer und `CLAUDE.md` vorgeben und was eine Sitzung darf, ändern sie nicht, und so steht es an jedem, der zugestellt wird.
  - Sie haben eigene Nummern, getrennt von Karten, Fragen und Wissen.
- **Gleichzeitig geändert:** Die Texte einer Karte haben zusammen eine Fassung, eine Frage ebenso. Wer auf einer alten schreibt, bekommt die neue zurück. Ziehen, Verteilen und Kommentieren ändern die Fassung nicht.
- **Nichts geht verloren:** Löschen gibt es nicht, nur Ausblenden, und das nehmen Leitung und Nutzer wieder zurück. Ist `board.db` beschädigt oder von einem neueren Officorama, bleibt sie liegen, wie sie ist: Das Board steht dann
  als ausgefallen unter `quellen`, und niemand kann etwas daran ändern, bis die Datei wieder in Ordnung ist oder der Nutzer eine Sicherung zurückholt (3.10).
- **Übergabe:** was fertig ist, was fehlt, worauf zu achten ist, für die nächste Sitzung. Sie steht nur am Board: an der Karte, schreiben darf sie, wer die Karte hat. Liegt sie unter „Prüfen“, berichtigt sie noch, wer die Karte zuletzt gebaut hat, bis sie weitergeht. Die neueste gilt, ältere bleiben im Verlauf. Wer keine Karte hat oder es ausdrücklich sagt, übergibt für seine
  Rolle. Das geht in jedem Büro, auch am leeren Board. Beim Ablösen (8) gehen alle Karten der alten Sitzung an die frische. Warum so: [ADR 0040](adr/0040-einstieg.md), [ADR 0072](adr/0072-uebergaben-nur-am-board.md).
- **Rollen:** Name, Aufgabe, Reihenfolge und frühere Namen, mit Verlauf, wer sie wann änderte. Benennt der Nutzer eine um, ziehen Karten, Wissen, Beiträge, Fragen und Übergaben im selben Schritt mit, oder es ändert sich nichts. Nennt eine Sitzung noch den alten Namen, meint das Board die Rolle von heute.
  Ändern kann Rollen nur der Nutzer (10). Platz, Tisch, Modell, Aufwand und ob sie ausgeblendet ist, gehören zu diesem PC und stehen nicht hier (3, 4). Warum so: [ADR 0074](adr/0074-rollen-am-board.md).
- **Arbeitsregeln** (6): Text, für wen, Reihenfolge, von wem und seit wann, mit Verlauf. Dazu merkt sich das Board, welche Fassung jede Sitzung kennt, und was der Nutzer bei „Nächste Aufgabe von selbst“ einstellte (8). Warum so: [ADR 0078](adr/0078-arbeitsregeln-am-board.md).
- **Wiederkehrende Karten:** Der Nutzer legt fest, was regelmäßig dran ist, etwa jeden Montag „Abhängigkeiten prüfen“: Titel, Beschreibung, „Fertig, wenn …“, für wen, Priorität und wie oft, also jeden Tag, jede Woche an einem Wochentag oder jeden Monat an einem Tag, dazu die Uhrzeit, ab Werk 08:00. Für den Prüfer kommt keine (8). Warum so: [ADR 0080](adr/0080-wiederkehrende-karten.md).
  - **Ist sie fällig, legt das Büro sie unter „Als Nächstes“,** und im Verlauf steht, dass es das Büro war. Dafür startet nie eine Sitzung, und niemand bekommt eine Nachricht. Ab da gilt für sie, was für jede Karte gilt: Ist „Nächste Aufgabe von selbst“ an (8), bekommt sie eine freie Sitzung, die schon läuft, ohne weiteren Klick.
  - **Die erste** kommt, wenn der Zeitplan das nächste Mal dran ist, nie sofort. Dasselbe gilt nach einer Pause und nach einem geänderten Zeitplan.
  - **War das Büro zu,** kommt die Karte beim nächsten Start, und zwar eine, nicht für jede verpasste Woche eine. Einen 31. gibt es nicht in jedem Monat, dann ist es der letzte Tag.
  - **Ist die vorige noch nicht fertig,** kommt keine zweite. Das steht an der Zeile, und beim nächsten Mal sieht das Büro neu nach. Ausgeblendete zählen nicht als offen.
  - **Ändern, anhalten, weiterlaufen lassen und entfernen** kann sie nur der Nutzer. Karten, die schon am Board hängen, bleiben, wie sie sind. Heißt eine Rolle anders, zieht die Angabe mit. Höchstens 30 je Büro, und dieselbe mit demselben Zeitplan gibt es nur einmal.
- **Commits zu einer Karte** sind die aus dem eigenen Verlauf (3.8), also aus den letzten 30 Tagen, und die von heute aus dem Stand, die er noch nicht mitschrieb, deren Titel sie nennt: „Karte 12“ oder „card #12“. „#12“ allein zählt nicht, das ist meist ein Pull Request. Wer eine Karte nimmt, wird darum gebeten.
- **Längen:** Titel 140 Zeichen, Beschreibung 20.000, Übergabe 1.500, Arbeitsregel 1.000, alles andere Lange 8.000, 50 Dateien. Was länger ist, wird abgelehnt, nie gekürzt. Texte sind Text, nie HTML.

### 3.10 Sicherung und lesbare Kopie des Boards

Was am Board steht, gibt es nirgends sonst. Warum so: [ADR 0034](adr/0034-sicherung.md).

- **Jeden Tag eine Sicherung** der ganzen `board.db`, also aller Büros zusammen, sobald das Büro an diesem Tag läuft. Niemand wartet darauf, auch wer gerade schreibt nicht. Sie zählt erst, wenn sie sich wieder öffnen ließ und
  heil ist. Dazu kommt eine, bevor ein neues Officorama den Aufbau der Datei ändert (ohne sie bleibt der alte), eine, bevor der Nutzer einen alten Stand zurückholt, und eine, bevor der Nutzer Aufgaben aus der Datei aufs Board holt (3.13).
- **30 Tage** bleibt jede, oder so lange, wie der Nutzer es einstellt (7 bis 365 Tage, 3.15), die neueste immer. Ist diese Angabe nicht zu verstehen, geht keine. Alte gehen erst, wenn die von heute da ist. Angefasst werden nur Dateien, die heißen wie `board-2026-12-28-091000-taeglich.db`.
- **Der Ordner** ist `%LOCALAPPDATA%\Officorama\sicherungen`, der Nutzer kann einen anderen wählen, und dort entsteht gleich die erste. Liegt er auf demselben Laufwerk wie `board.db`, steht das dabei: Geht das Laufwerk
  kaputt, ist beides weg. Sicherungen in einem früher gewählten Ordner bleiben dort liegen; zu sehen sind die im jetzigen und die im eigenen Ordner des Büros.
- **Klappt es nicht** (Platte voll, Ordner oder Laufwerk nicht da, `board.db` beschädigt), sagt das die Quelle „Sicherung“ unter `quellen`, und das Büro versucht es alle zehn Minuten wieder. Fehlt nur der gewählte Ordner, liegt
  solange eine am Tag im eigenen. Ist die letzte gute im gewählten Ordner älter als drei Tage, wird daraus eine Warnung (11).
- **Wiederherstellen** (Ansicht „Sicherung“): Der Nutzer wählt einen Tag, sieht Karte für Karte, was sich ändert, und bestätigt.
  - Es gilt **für dieses Büro**. Die Boards der anderen bleiben, wie sie sind.
  - **Der Stand von jetzt** wird vorher selbst gesichert. So geht es auch wieder zurück. Lässt er sich nicht sichern, ändert sich nichts.
  - **Was es damals noch nicht gab,** wird ausgeblendet, nicht gelöscht, und keine Nummer kommt noch einmal vor. Im Verlauf jeder Karte steht, dass und woraus sie zurückkam, und welche Texte dabei überschrieben wurden.
  - **Rollen** gehen nie verloren und heißen weiter wie jetzt: Aus der Sicherung kommen nur solche dazu, die fehlen, und was darin einen früheren Namen nennt, bekommt den von heute. Ist `board.db` beschädigt oder weg, weiß das Büro die von heute aus der Kopie in den Einstellungen (3).
  - **Arbeitsregeln** (6) bleiben, wie sie jetzt sind, auch geänderte und abgeschaffte. Aus der Sicherung kommen nur solche, die am Board fehlen, hinter die von heute, und keine, deren Text schon gilt; eine aus einem Meeting kommt dann beendet zurück. Wartet der Text heute nur als Vorschlag, gilt die Regel wieder, und der Vorschlag lässt sich nur noch ablehnen. Dass die Regeln aus den Dateien geholt sind (3.13), bleibt so oder kommt mit zurück. War `board.db` weg, hört danach jede laufende Sitzung alle noch einmal.
  - **Aufträge** (3.9), die am Board stehen, bleiben, auch, welche Karten dazugehören. Wird eine davon ausgeblendet, ist er wieder offen (3.9). Fehlende kommen dazu; ist die Nummer vergeben, bekommen sie die nächste, und ihre Karten ziehen mit.
  - **Wiederkehrende Karten** (3.9) bleiben ebenso, wie sie jetzt sind. Aus der Sicherung kommen nur solche, die fehlen und die der Nutzer nicht selbst entfernt hat, und keine, die mit Titel, Rolle und Zeitplan schon dasteht. Als letzte Karte von jeder gilt danach die, die mit dem alten Stand am Board hängt.
  - **Auf einen neuen PC** zieht das Board mit einer Sicherung um, samt Karten, Meetings, Arbeitsregeln und wiederkehrenden Karten: das Projekt unter demselben Pfad anhängen, den Ordner mit den Sicherungen wählen und die neueste zurückholen.
  - **Galt damals noch `AUFGABEN.md`** (3.13), ist am Board danach nur zu sehen, was damals daran hing, meist also nichts, und die Datei lässt sich neu holen. Die Vorschau sagt, was davon gilt.
  - **Es gilt nur, was er gesehen hat:** Ändert sich am Board noch etwas, bevor er bestätigt, geschieht nichts, und er sieht neu, was sich ändert.
  - **Ist `board.db` beschädigt oder weg,** kommen alle Büros auf einmal aus der Sicherung, auch solche, an deren Board nur Übergaben hängen. Fehlt sie und gibt es eine Sicherung, legt das Büro von selbst keine neue an, auch nicht für die Rollen: Die Warnung bleibt, bis der Nutzer sie zurückholt oder selbst etwas ans Board hängt. Vorher steht da, was je Büro zurückkommt. Die beschädigte bleibt als `board.defekt-<Zeit>.db` daneben liegen.
    Holt er danach noch eine andere zurück, oder hatte jemand schon neu angefangen, kommen auch Kommentare, Verlauf, Meetings, Änderungen am Ablauf, Beiträge und gemessene Zahlen (7) mit, die am Board fehlen, und die Vorschau sagt, wie viele Einträge. Was schon dasteht, bleibt; ist die Nummer eines Meetings, einer Änderung oder eines Beitrags inzwischen vergeben, bekommt das von damals die nächste, und was darauf zeigt, zieht mit.
- **Lesbare Kopie** auf Knopfdruck: Markdown zum Lesen, auch mit den Aufträgen, den Rollen, den Arbeitsregeln und den wiederkehrenden Karten, ohne Ausgeblendetes und ohne erledigte Beiträge, oder JSON, auch mit Ausgeblendetem und mit dem Verlauf der Karten und Arbeitsregeln. Beides ist ein Download des Browsers.
- **„Kopie ins Projekt legen“** ist ein Schalter je Büro, ab Werk aus. An, liegt der Markdown-Text als `docs/team/BOARD.md` im Projekt und folgt dem Board nach höchstens zehn Sekunden. Die erste Zeile sagt „wird erzeugt, nicht
  bearbeiten“ und trägt eine Prüfsumme über den Rest.
  - **Überschrieben wird nur, was das Büro selbst erzeugt hat** und niemand seitdem änderte, das sagt die Prüfsumme. Liegt dort etwas anderes, bleibt es, wie es ist, und das Büro sagt es; der Schalter lässt sich dann nicht
    einschalten.
  - **Ein leeres Board leert sie nicht,** auch keines, an dem nur Übergaben hängen. Ist `board.db` weg, bleibt die Kopie mit dem letzten Stand liegen, bis an diesem Board wieder etwas hängt.
  - **Kein Commit.** Die Ampel (8) zählt die eigene Kopie im Hauptordner nicht als ungesichert, solange Git sie einzeln nennt. Ist ganz `docs/team/` neu für Git, zählt der Ordner weiter.
  - Ausschalten lässt die Datei liegen.

### 3.11 Mediathek

Bilder, Klänge und Filme im angehängten Ordner. Warum so: [ADR 0039](adr/0039-mediathek.md), für Neues und Urteile [ADR 0060](adr/0060-neues-und-urteile.md), für Fassungen und Filme [ADR 0062](adr/0062-fruehere-fassungen.md). Wie sie aussieht, steht in Abschnitt 2.

- **Was dazugehört:** alles, was Git kennt oder nicht ignoriert (`git ls-files -co --exclude-standard`). In einem Projekt ohne Git ist es der Ordner selbst, ohne versteckte Ordner und `node_modules`, höchstens 100.000 Einträge und fünf
  Sekunden weit. `.claude/worktrees` zählt nie. Es sind Bilder (png, jpg, webp, gif, bmp, svg), Klänge (ogg, opus, mp3, wav, flac, m4a, aif, aiff, wma) und Filme (mp4, webm, ogv, mov), höchstens 10.000 Dateien. Ein GIF, WebP oder PNG mit mindestens zwei Bildern ist ein Film. Das liest das Büro vorn in der Datei und merkt es sich, bis sie sich ändert. Ist sie beschädigt oder abgeschnitten, bevor das zu erkennen ist, bleibt sie ein Bild.
  Sprites und ihre Bögen bleiben Bilder. Hat ein Eintrag mehrere Dateien, genügt eine, die sich bewegt. Reicht eine Grenze nicht, sagt die Liste, dass etwas fehlt.
- **Ein Ding ist ein Eintrag,** nicht jede Datei. In einem Ordner gehören zusammen:
  - die Ebenen `_color`, `_shadow`, `_team` und `_glow`,
  - die Varianten `cannon_1` bis `cannon_3`, mit höchstens drei Ziffern: `messung_2025` ist keine Variante,
  - die Bögen eines **Sprites**. Das ist eine JSON-Datei, die in ihren ersten 64 KB `"sheets"` oder `"cell_size"` nennt, mit den Bildern, die mit ihrem Namen beginnen. Heißt sie wie der Ordner oder ist sie die einzige und passt zu keinem Bild, sind es
    alle Bilder des Ordners. Vorschaubögen (`preview…`) bleiben eigene Bilder.

  Steht `gun_works_build` neben `gun_works`, bleiben es zwei Einträge, aber sie stehen beieinander.
- **Was in der JSON eines Sprites steht** ([ADR 0054](adr/0054-sprites.md)). `sheets` nennt je Bogen, was gilt; was dort fehlt, gilt von oben. Unbekannte Felder stören nicht.

  | Feld | Bedeutung |
  | --- | --- |
  | `rows`, `cols` | Bild Nummer = Zeile × `cols` + Spalte |
  | `row_meaning`, `col_meaning` | `frame` ist die Zeit, in beiden Achsen ein langer Ablauf. Alles andere ist ein Regler, auch Unbekanntes; `variant*8+direction` sind zwei |
  | `cell_size`, `pivot` | Größe einer Zelle und der Fußpunkt darin |
  | `fps`, `loop`, `frames` | Bilder je Sekunde (sonst 10), ob es eine Schleife ist (sonst ja, außer `die` und `fire`), Zahl der Bilder, wenn der Bogen nicht voll ist |
  | `passes` | welche Ebenen es gibt; die Datei heißt `<bogen>_<ebene>.png`, in einem Ordner mit mehreren Dingen `<name>_<bogen>_<ebene>.png` |
  | `wrap_rows` | nach so vielen Zeilen beginnt rechts daneben ein neuer Block |
  | `rects` | dicht gepackt: je Bild `[x, y, w, h, ox, oy]`, Ausschnitt und Lage in der Zelle |
  | `pieces` | dicht gepackt, je Bild eine Liste solcher Ausschnitte; leer heißt, es ist nichts zu zeichnen |
  | `clips` | Szenen im Leerlauf, je ein Teil (unten) |
  | `stages` | Abschnitte der Arbeit, der erste ist der Leerlauf. `at` (0 bis 1) sagt, ab welchem Fortschritt; ohne sind die nach dem Leerlauf gleich lang. `intro` läuft einmal, dann `loop` in Schleife; `alt` sind andere Schleifen, `scenes` Szenen statt der Schleife, `gags` in einer Schleife seltene Einlagen |

  Ein **Teil** nennt `from` und `frames` (sonst 1), gezählt über den ganzen Ablauf, und wahlweise `weight` (Gewicht beim Auslosen, sonst 1), `repeat: false` (nicht zweimal hintereinander), `hold` (Pause danach in Sekunden, eine Zahl oder von/bis), `sound` (`[[Bild, Klang], …]`, gezählt ab Anfang des Teils) und
  `state`: die Spalte im Bogen `state`, der zeigt, was schon fest steht. Ohne ist diese Ebene aus. Gezeichnet wird in der Reihenfolge ruhendes Gebäude, `unload`, `state`, Arbeit. Das ruhende Gebäude zu `halle_work` ist `halle` im selben Ordner. Hat es keine JSON, muss es so groß sein wie eine Zelle der Arbeit, sonst fehlt es,
  und die Ansicht sagt das.

  Passt die Größe eines Bildes nicht dazu, fehlt eine Datei oder ist die JSON kaputt, zeigt die Mediathek das Bild wie jedes andere und sagt, warum. Liegen Ebenen eines Bildes ohne eine solche JSON im Ordner, sagt sie auch das.
- **Gruppen** kommen aus den Ordnernamen: Es zählt der erste, der etwas sagt, also `units` und nicht `assets`. Je Büro kann der Nutzer eine umbenennen, ausblenden und wieder zeigen und weitere Ordner dazunehmen (bis zu 20), auch solche, die Git
  ignoriert oder die außerhalb des Projekts liegen. Das steht in `einstellungen.json` (3), am Projekt ändert sich davon nichts. Ist ein dazugenommener Ordner gerade nicht da, sagt die Liste das.
  Ausblenden gilt nur für diese eine Gruppe: Verschwinden die losen Bilder in `assets`, bleibt `units` zu sehen. Als nicht da gilt auch ein Netzlaufwerk, das zwei Sekunden lang nicht antwortet; der Rest der Mediathek geht dann weiter.
- **Angaben je Eintrag:** Maße oder Dauer je Datei, Größe, wann geändert, der letzte Commit und von wem er ist (wie 3.4; „noch nie“ nur, wenn Git die Datei als neu meldet, ohne Git fehlt die Angabe), ob etwas uncommittet ist, Quelle und Lizenz aus der nächsten `CREDITS.md`, in der die Datei steht. Sie darf eine Tabelle oder eine
  Liste sein und Dateien mit `mg_*.ogg` oder `sounds/` zusammenfassen. Das gilt für alles unter ihrem Ordner. Aus einer `CREDITS.md` in einem anderen Zweig zählen nur genaue Namen und was vom Projekt aus geschrieben ist (`assets/sounds/*.ogg`):
  Eine falsche Lizenz ist schlechter als keine. Namen mit Leerzeichen erkennt das Büro in Backticks und in Tabellen. Maße von SVG und Filmen und die Dauer von WebM kennt erst der Browser.
- **Vorschaubilder** sind höchstens 320 Pixel lang und entstehen erst, wenn jemand sie sehen will, eines nach dem anderen. Sie liegen in `%LOCALAPPDATA%\Officorama\vorschau`, höchstens 200 MB; was am längsten niemand sah, geht zuerst. Keines gibt es von SVG, Klängen,
  Filmen (von bewegten Bildern schon, es zeigt das erste), beschädigten Bildern und solchen über 100 Millionen Pixel.
- **Änderungen:** Wer die Mediathek öffnet, bekommt sie frisch gelesen. Ist sie offen, sieht das Büro nur nach den Dateien und Ordnern, die es kennt, und liest neu, sobald sich dort etwas tat, spätestens nach fünf Minuten. Tat sich in einem Ordner in den letzten zwei Sekunden vor dem Lesen etwas, liest es beim nächsten Nachsehen noch einmal. Die Seite fragt alle fünf Sekunden, solange die Mediathek offen
  und das Fenster zu sehen ist. Scheitert das, bleibt die letzte Liste stehen, und darüber steht, warum. Ist sie zu, fragt sie nur für das Regal: wenn der Nutzer ein Büro betritt oder die Mediathek schließt und danach höchstens alle fünf Minuten, solange er in den Raum sieht. Ist das Fenster verdeckt, fragt sie gar nicht.
- **Fassungen:** die letzten 20 früheren aus Git, auch unter früheren Namen; bei einem Sprite zählt jeder Commit, der eine seiner Dateien änderte. Liegt im Ordner etwas, das nicht committet ist, ist die letzte committete die erste frühere. Dazu kommt je Branch auf diesem PC (die 50 zuletzt geänderten) seine Fassung, wenn es
  sie hier noch nie gab. Git wird nur gefragt, nichts ausgecheckt und nichts geholt. Alte Dateien liegen in `%LOCALAPPDATA%\Officorama\frueher`, höchstens 1 GB; was am längsten niemand sah, geht zuerst, und solche über 500 MB zeigt das Büro nicht. Eine Datei, die es nur in einem Branch gibt, steht nicht in
  der Mediathek. Ohne Git, in Ordnern außerhalb und bei Git LFS gibt es keine früheren zu sehen.
- **Neu** ist ein Eintrag, der seit dem letzten Ansehen dazukam oder von dem sich eine Datei änderte (Größe oder Zeit). Öffnet der Nutzer die Mediathek eines Büros zum ersten Mal, ist nichts neu. Gesehen ist er, sobald er groß zu sehen war, abgespielt oder beurteilt wurde,
  oder mit „Alle als gesehen“. Dass er auf einer Kachel zu sehen war, genügt nicht. Gilt ein Bild auf einmal als Film oder umgekehrt, ohne dass sich seine Datei änderte, bleibt er gesehen und behält sein Urteil. Heißt ein Eintrag nur anders, bleibt er gesehen und behält sein Urteil, wenn genau einer verschwand und einer mit denselben Dateien dazukam. Eine markierte Stelle zieht mit ihrer Datei um; ist nicht eindeutig, welche es jetzt ist, ist das Urteil wieder offen und der Eintrag geändert. Nimmt der Nutzer einen Ordner dazu oder blendet eine Gruppe wieder ein, ist darin nichts neu. Was verschwindet, merkt sich das Büro 30 Tage. Solange die Liste
  unvollständig ist, gilt nichts als verschwunden.
- **Urteile** liegen in `%LOCALAPPDATA%\Officorama\ansehen`, je Büro eine Datei, nie im Projekt.
  - Ein Urteil gilt für die Fassung, die der Nutzer vor sich hatte. Ändert sich eine Datei, ist es wieder offen, und das alte steht als früheres dabei. War es noch nicht abgeschickt, geht es auch nicht mehr hinaus.
  - **Hinaus geht es nur auf Klick,** alle offenen zusammen als eine Nachricht (8) an die Leitung, ohne sie an die, die es gemacht haben (3.4). Je Eintrag nennt sie Name, Urteil, Text, Datei und Stand (Commit, dass es nicht committet ist, oder ohne Git „nicht bekannt“), bei einer Stelle die Bildpunkte in der Datei und einen kleinen
    Ausschnitt mit Ring als Anhang. Passt nicht alles in eine Nachricht, sind es mehrere.
  - **Nichts geht doppelt:** Was abgeschickt ist, ist nicht mehr offen, auch für den zweiten von zwei schnellen Klicks oder ein zweites Fenster. Hat sich seit dem letzten Blick etwas geändert, geht nichts hinaus, und die Ansicht zeigt, was jetzt gilt.
    Bricht es genau zwischen Briefkasten und Datei ab, stehen die Urteile noch als offen da: lieber einmal nachsehen als eines verlieren.
  - **Kam die Nachricht nie an,** sind ihre Urteile wieder offen, samt Ausschnitt: wenn der Nutzer sie in der Karte zurückzieht oder wenn ihr Briefkasten seit einer Minute weg ist, bevor sie zugestellt wurde. Hat der Nutzer inzwischen anders geurteilt, gilt das neue, und das alte steht als nicht abgeschickt im Verlauf. Lassen sich die
    Briefkästen gerade nicht lesen, bleibt abgeschickt, was es war.
  - **Kann das Büro der Leitung nicht schreiben,** heißt der Knopf „Text kopieren und Fenster nach vorn“ (8), ohne Ausschnitte. Mit „Eingefügt, abhaken“ gelten sie dann als abgeschickt, aber nur die, die genau so im kopierten Text standen: Ein Urteil, das der Nutzer danach änderte, bleibt offen. Der Knopf ist auch noch da, wenn er die Mediathek dazwischen schließt. Ist ohne Leitung niemand zu erreichen, bleiben die Urteile offen, und der Text lässt sich kopieren, bis jemand kommt oder geht oder der Nutzer die Mediathek schließt.
- **Nachsehen, ohne dass jemand hinsieht:** War der Nutzer schon einmal in der Mediathek eines Büros, vergleicht es einmal in der Minute, ob es Neues gibt, für die Zeile unter „Für dich“ (11). Ist sie für dieses Büro abgeschaltet, liest es nur, wenn er hinsieht.
- **Was das Büro herausgibt:** nur, was in der Liste steht oder was ein Text am Board nennt (3.9), auch dann nur Bilder, Filme und Klänge aus Projekt und dazugenommenen Ordnern. Die Seite nennt eine Kennung, nie einen Pfad. Führt eine Verknüpfung aus dem Projekt und den dazugenommenen Ordnern hinaus oder auf eine andere Art von Datei, gibt es sie nicht. Keine fremde Webseite kann etwas davon einbinden,
  und SVG ist nur ein Bild: Wer die Adresse selbst öffnet, lädt es herunter.

- **Aufräumen** sucht nur auf Knopfdruck, denn dafür liest das Büro Code, Szenen und JSON des ganzen Projekts, höchstens 8 MB je Datei und 300 MB zusammen; reicht das nicht, sagt es das. Wer dabei hinausgeht und wiederkommt, wartet auf dieselbe Suche. Es löscht, verschiebt und benennt nie etwas um. Warum so: [ADR 0055](adr/0055-aufraeumen.md).
  - **Vermutlich unbenutzt:** Kein Name des Eintrags kommt irgendwo vor. Zusammengesetzte zählen mit: `"%s_work" % id` nennt `kran_work`, wenn es `kran` irgendwo gibt, `"mg_" + str(n)` nennt `mg_3`, und in Godot zählt auch die `uid`. Die JSON eines Sprites nennt es nicht selbst, und in
    Markdown zählt nur, was ein Bild oder Verweis ist. Lädt ein Skript einen ganzen Ordner, sieht das Büro das nicht. Ohne Code und in dazugenommenen Ordnern sagt es dazu nichts, ebenso zu den Vorschaubögen (`preview…`) neben einem Sprite.
  - **Doppelt:** gleicher Inhalt, auch bei Varianten. Schatten, Leuchten und Teamfarbe zählen nicht, ein Sprite braucht sie unter seinem Namen. Eine Kopie eines ganzen Sprites ist ein Fund; in der Nachricht an die Leitung steht dann je Inhalt eine Zeile.
  - **Auffällig groß:** eine Datei, die mindestens 64 KB und viermal so groß ist wie die mittlere ihrer Gruppe, bei gleicher Art und Ebene. Unter fünf solchen Dateien gibt es kein „üblich“.
  - **Unvollständig:** Die JSON eines Sprites verspricht unter `passes` eine Ebene, die fehlt; zu einem Schatten fehlt das Bild; oder eine genannte Datei gibt es nirgends, auch nicht unter dem, was Git ignoriert. In JSON zählt jedes Medium, im Code jeder Klang und alles mit `res://`.
    Kommentare, auch hinter dem Code, Markdown und Zusammengesetztes zählen dabei nicht.
  - **Ohne Herkunft:** nur mit `CREDITS.md`. Ob etwas fremd ist, steht nirgends. Gemeint ist, was dort fehlt, obwohl anderes derselben Art aus demselben Ordner darin steht.

### 3.12 Helfer: Aufträge an Codex und Unteragenten

Wer gerade für wen arbeitet, woran und seit wann. Wie sie im Raum aussehen, steht in 2. Warum so: [ADR 0044](adr/0044-helfer.md).

**Codex** (0.177.4) schreibt je Auftrag eine Datei `~/.codex/sessions/JJJJ/MM/TT/rollout-*.jsonl`, 30 bis 90 MB groß, unter dem Tag, an dem er begann. Je Zeile `timestamp`, `type` und `payload`:

| Zeile | Was darin steht |
| --- | --- |
| `session_meta` | `id`, `cwd`, `source`: `exec` ist ein einzelner Auftrag, `cli` und `vscode` sind Gespräche, `subagent` ist ein Helfer von Codex selbst |
| `turn_context` | `model`, `effort` |
| `event_msg` | `task_started`, `task_complete` (mit der letzten Antwort oder `error`), `turn_aborted`, `user_message` oder `item_completed` mit `UserMessage`: der Auftrag, `token_count`: alle Tokens bis hierher und `rate_limits` |
| `response_item` | `function_call`, `custom_tool_call`, `local_shell_call` und ihre `…_output` mit derselben `call_id`, `message`: was Codex sagt |

- **Gelesen werden nur diese Dateien,** nichts anderes unter `.codex`, vor allem nicht `auth.json`. Beim ersten Mal das erste und das letzte MB (steht im letzten kein `token_count`, 8 MB), danach nur Neues. Endete im ersten MB schon ein Auftrag, begann der jetzige im Stück
  dazwischen: Sein Text ist dann unbekannt, also leer. Alles von heute und gestern, Älteres bis sieben
  Tage zurück nur, wenn heute noch jemand hineinschrieb. Gibt es davon nichts, die neueste Datei, wegen des Limits. Kein Codex auf dem PC ist kein Fehler.
- **Gezeigt wird, was läuft oder heute aufhörte,** wenn sein Ordner in einem Büro liegt. In einem Gespräch zählt der letzte Auftrag. Helfer von Codex selbst stehen nicht da, ihre Tokens zählen mit.
- **Läuft er noch?** Nennt das Protokoll ein Ende, gilt das. Sonst entscheidet der Prozess: Ein `codex exec` gehört zu dem Auftrag, der höchstens zwei Minuten nach seinem Start begann, bei mehreren der Reihe nach. Ist dieser Prozess weg, ist
  der Auftrag `abgebrochen`, Ende ist seine letzte Zeile. Hat das Büro den Prozess nie gesehen, gilt er als abgebrochen, wenn zehn Minuten nichts kam, oder sofort, wenn gar kein Codex läuft.
  Bei einem Gespräch ist nie zu sehen, ob sein Prozess es noch führt: Auch da zählen die zehn Minuten, außer es läuft gerade ein Werkzeug und ein Codex, das dazu passt.
- **Wer hat ihn geschickt?** Die Claude-Sitzung, zu der sein Prozess gehört, wie bei der Last (3.5). Findet sich keine, ist er Gast im Büro. Das Büro merkt es sich, solange es läuft: Von einem Auftrag, der vor seinem Start endete, weiß es niemand mehr.

**Unteragenten** stehen in `<sessionId>/subagents/agent-*.jsonl` (3.2). Die erste Zeile ist der Auftrag, daneben nennt `agent-*.meta.json` die Art (`agentType`) und den Auftrag in ein paar Worten (`description`). Fertig ist einer mit `stop_reason: end_turn`
in seiner letzten Antwort, abgebrochen mit `[Request interrupted by user`, wenn der Prozess seiner Sitzung nicht mehr läuft oder wenn zehn Minuten nichts kam und bei ihm kein Werkzeug läuft. Gezeigt wird, wer heute schrieb. Seine Tokens sind die
der letzten Antwort samt allem, was er dafür las: So zählt sie auch Claude Code. Im Verbrauch zählt jede Antwort (3.7).

### 3.13 Aufs Board holen, was in `AUFGABEN.md` und `BRETT.md` steht

Das Büro arbeitet am Board und zeigt aus den beiden Dateien nichts an (3.9). Was darin steht, holt der Nutzer auf Knopfdruck. Einen Weg zurück gibt es nicht. Warum so: [ADR 0073](adr/0073-jedes-buero-am-board.md).

- **Der Knopf** steht über der großen Aufgabenwand (2) und sagt, worum es geht:
  - Noch nichts übernommen: „12 aus AUFGABEN.md aufs Board holen …“. Stehen in den Dateien nur Zettel und Entscheidungen und hängt am Board noch nichts: „3 Einträge ins Wissen holen …“. Hängt dort schon etwas, bietet sie das schwarze Brett an (3.9).
  - Übernommen, aber im Projekt liegt die Datei noch wie zuvor: „Nachricht an die Leitung …“.
  - Sonst gibt es keinen. Legt die Leitung die neue Datei ins Projekt, geht er innerhalb einer Minute weg.
- **Das Angebot öffnet sich je Büro einmal von selbst,** beim Anhängen und nach einem Update. Wer es schließt, findet es am Knopf. Bis dahin ist die Wand leer und sagt, warum.
- **Vorschau:** links jede Karte und Frage, wie sie am Board liegen wird, mit Nummer, Spalte, Rolle und dem, was sie braucht, und was ins Wissen kommt; rechts, was in der Datei bleibt. Woran das Büro zweifelt, steht als Satz an der Karte. Spalte, Rolle und „Braucht“
  lassen sich ändern, und jeder Absatz lässt sich zu einer anderen Karte legen, zur eigenen Idee machen oder in der Datei lassen. Bis zum letzten Klick ändert sich nichts.
- **Nichts fällt weg.** Text zu einer Aufgabe geht an ihre Karte: ein Abschnitt „Zu 5a: …“, ein Absatz, der mit „**5a:**“ beginnt, und was unter „Danach“ steht. Unter „Ideen des Nutzers“ wird jeder Punkt eine Karte unter „Ideen“. Regeln
  und alles andere stehen unter „Bleibt in der Datei“, auch Entscheidungen; die kommen zusätzlich ins Wissen (3.9). Hat eine Zeile mehr Zellen als die Tabelle Spalten, bleibt der Überschuss dort, und die Karte sagt, dass etwas verrutscht sein kann. Passt sonst etwas aus einer Zeile in kein Feld der Karte, steht es an der Karte oder bleibt in der Datei.
- **Nummern** bleiben, wenn es geht (3.9). „Braucht“ zeigt danach auf die neuen. Nennt ein Text in der Datei noch eine alte Nummer, bekommt sie keine andere Karte.
- **„In Arbeit“** bleibt nur, was jemand hat, der gerade da ist; ein gescheiterter Start (8) zählt nicht. Sonst liegt die Karte vorn unter „Als Nächstes“.
- **In Ruhe:** Arbeitet noch jemand, steht da, wer, und dass Warten besser ist. Ist ein Zustand gerade unbekannt (3.14), steht auch das da. Verboten ist es nicht.
- **Was schon am Board hängt,** bleibt daneben liegen; hat es denselben Titel, sagt die Vorschau es.
- **War das Büro in einer älteren Version zur Datei zurückgekehrt,** sind seine Karten und Fragen von damals ausgeblendet, bis der Nutzer übernimmt. Dann findet jede Zeile ihre Karte wieder, mit Kommentaren und Verlauf. Was nicht mehr in der Datei steht, bleibt ausgeblendet, und die Vorschau nennt es.
- **Übernommen** wird die `AUFGABEN.md` ganz oder gar nicht. Vorher entsteht eine Sicherung (3.10), wenn es schon ein Board gibt; misslingt sie, geschieht nichts. Es gilt nur, was der Nutzer sah: Hat sich Datei oder Board seitdem geändert, sieht er die Vorschau neu.
  Was er an einer Aufgabe geändert hatte, bleibt an ihr, solange Nummer und Titel gleich sind, auch wenn darüber etwas dazukam. Sonst fällt es weg. Die Ansicht sagt, dass die Vorschau neu ist.
  Zettel und Entscheidungen kommen gleich danach ins Wissen, nichts doppelt. Scheitert nur das, sagt es die Ansicht: Die Aufgaben hängen dann schon am Board. Was dafür zu lang ist, nennt sie auch. Beides bietet das Brett weiter an (3.9).
- **Danach** liegt eine Nachricht an die Leitung bereit, mit der neuen `AUFGABEN.md` als Anhang: ein Satz, der aufs Board verweist, und was dort bleibt. Sie bittet auch, `CLAUDE.md` und die Regeldateien des Teams, falls es noch welche gibt, anzupassen und zu committen, und nennt für diese die Stellen: Einstieg, Übergaben und Rückblick stehen jetzt am Board. Um die Tabelle der Rollen geht es in einer eigenen Nachricht (10). Ein Knopf legt
  sie ins Schreibfeld der Leitung, abschicken muss sie der Nutzer. Läuft keine Leitung, der das Büro schreiben kann, kopiert er beides. Gab es nur eine `BRETT.md`, braucht es keine Nachricht.
- **Übergaben kommen mit,** in jedem Büro, auch wenn es nichts zu übernehmen gibt. Steht am Board noch keine von einer Rolle, in ihrer `UEBERGABE.md` von früher aber schon, steht das unter „Für dich“ (11), sobald jemand mit dieser Rolle da ist. Der Knopf legt eine Nachricht an sie ins Feld: eine Kurzfassung als Übergabe ans Board, die Karten ergänzen,
  Stolperfallen ins Wissen. Abschicken muss sie der Nutzer. Das Büro kürzt und verteilt nichts selbst, und die Datei bleibt, wie sie ist. Warum so: [ADR 0070](adr/0070-von-selbst-weitermachen.md).
  Ist gerade niemand mit der Rolle da, sagt ein Hinweis das und nennt die Dateien. „Verstanden“ heißt dort wie beim Angebot an die Rolle: Diese Übergabe braucht niemand mehr.
- **Danach können die alten Dateien weg.** Fehlt keine Übergabe mehr, egal ob jemand mit der Rolle da ist, nennt „Für dich“ (11) je Büro einmal die `UEBERGABE.md`, die noch daliegen. Der Knopf legt der Leitung eine Nachricht ins Feld: noch einmal durchsehen, die Dateien und die Stellen dazu in `CLAUDE.md` und den Regeldateien entfernen, committen.
  Abschicken muss sie der Nutzer, das Büro löscht nichts. Ist eine Datei laut ihrer Uhrzeit neuer als die Übergabe ihrer Rolle am Board, nennt die Nachricht sie zuerst. Mehr folgt daraus nicht, denn nach dem Wechsel eines Branches ist jede Datei neu. Eine Datei, die sich nicht lesen lässt, steht als nicht lesbar da und nicht zum Wegräumen.
- **Was danach noch jemand an Aufgaben oder Zetteln in `AUFGABEN.md` oder `BRETT.md` schreibt,** gilt nicht, und das Büro meldet es nicht. Dass das Board gilt, hören Sitzungen beim Start (8).

**Arbeitsregeln** aus `ABLAUF.md`, `LEITUNG.md` und aus `AUFGABEN.md` die Abschnitte „Regeln …“ und „Absprachen“ und was sich darüber im Kopf selbst eine Regel nennt („Für alle: …“, „Gilt weiter: …“), holt der Nutzer auf eigenen Knopfdruck, an der Tafel „Arbeitsregeln“ (2). Warum so: [ADR 0079](adr/0079-regeln-aus-den-dateien.md).

- **Bis dahin gelten die Dateien weiter,** und das Büro sagt es an dieser einen Stelle deutlich.
- **Vorschau:** links jeder Absatz, jeder Punkt und jede Zeile einer Tabelle unter ihrer Überschrift, mit Haken, Text und „für wen“, beides änderbar. Unterpunkte bleiben bei ihrem Punkt, ein Satz mit Doppelpunkt steht vor jedem Punkt seiner Liste. Steht dasselbe an zwei Stellen, kommt es einmal. Mehr als 1.000 Zeichen werden zwischen zwei Sätzen geteilt.
  Für wen etwas gilt, liest das Büro aus der Überschrift („Nur für die Grafik“) oder aus dem Anfang („Grafik: …“); was in `LEITUNG.md` steht, gilt der Leitung, alles andere allen.
- **Nicht angehakt** ist, was das Büro selbst regelt, jeweils mit dem Grund: Rollen, Board und Werkzeuge, Übergaben, Meeting und Rückblick, wie viele zugleich arbeiten; dazu, was in eine dieser Dateien schickt, was dort auskommentiert oder ganz durchgestrichen ist, und was unter „Offene Absprachen“ steht, oft nur Notizen für den Tag. Der Nutzer kann es trotzdem nehmen.
  Was unter einer Überschrift „Übergaben“ oder „Rollen“ steht, regelt das Büro, nicht aber alles in einer Datei, die so heißt. Und „höchstens zwei gleichzeitig“ regelt es nur, wenn Sitzungen, Rollen oder Personen gemeint sind, nicht Programme, und nicht bei einem Verbot wie „nie zwei Leute gleichzeitig an einer Szene“.
- **Nichts fällt still weg:** Rechts steht noch einmal alles, was in der Datei bliebe, bevor er übernimmt. Gilt etwas am Board schon, aber für andere Rollen als in der Datei, steht das dabei. Was in `AUFGABEN.md` nicht nach einer Regel aussieht, nennt ein Satz darunter mit seinen Abschnitten.
- **Übernommen** wird alles Angehakte oder nichts, und nur, was der Nutzer sah: Hat sich eine Datei geändert, sieht er die Vorschau neu, mit seinen Änderungen an allem, was es noch gibt. Was schon gilt, kommt nicht noch einmal dazu; was die Leitung mit demselben Text vorschlug, ist damit bestätigt. Auch „Nichts davon übernehmen“ geht. Im Projekt ändert sich nichts.
- **Danach zeigt nichts mehr auf die Dateien,** weder die Begrüßung noch ein Auftrag, ein Hinweis oder die Warnung über zu große Dateien (11). Eine Tabelle der Rollen darin ist auch kein Thema mehr (10).
- **Kommt später Neues hinein,** steht das an derselben Stelle. Es gilt erst, wenn der Nutzer es holt. Was er schon gesehen hat, ist nicht neu, auch nicht unter einer anderen Überschrift. Findet eine neue Version in den Dateien mehr als die, mit der er übernahm, meldet sich das Büro deswegen nicht: Es steht erst in der nächsten Vorschau, nicht angehakt und mit dem Grund.
- **Wegräumen** kann die Leitung: „Für dich“ (11) bietet je Büro einmal an, ihr eine Nachricht hinzulegen. Sie sieht `ABLAUF.md` und `LEITUNG.md` noch einmal durch, entfernt sie mit `git rm`, nimmt aus `AUFGABEN.md` nur die Regeln heraus und ändert die Stellen in `CLAUDE.md`. Stehen dort im Kopf welche, die der Nutzer nie sah, weil sie beim Übernehmen in der Vorschau fehlten, bittet die Nachricht, sie stehen zu lassen und sie ihm zu nennen. Liegen noch alte `UEBERGABE.md` da, kommt das Angebot erst danach: Wo die liegen, sagt vielleicht nur `ABLAUF.md`.
- **Rückblick und Prüfung** stehen am Board (6). Was in einem älteren Projekt noch in `RUECKBLICK.md` und `PRUEFUNG.md` steht, holt ein Knopf in „Zahlen“ dorthin (7.1).

### 3.14 Diagnose

Stimmt etwas nicht, sagt das Büro, was und warum. Verschickt wird nichts, geprüft wird nur durch Lesen, und Tokens kostet es keine. Warum so: [ADR 0045](adr/0045-diagnose.md).

- **Passt Claude Code noch?** Geprüft ist das Büro mit 2.1.358. Welche Version läuft, steht je Sitzung in der Sitzungsliste (3.1). Ist sie neuer oder nicht zu erkennen, sieht das Büro alle zehn Sekunden an den echten Dateien dieser Sitzungen nach:
  - **Zustände:** Die Felder der Sitzungsliste sind da, und `status` ist einer, den wir kennen.
  - **Protokolle:** Am Ende des Protokolls (die letzten 256 KB, nur bei Sitzungen in einem Büro) verstehen wir die Zeilen von Mensch und Claude.
  - **Tokens:** In der jüngsten Antwort stehen alle Zahlen, aus denen wir rechnen.
  - **Hooks:** Eine Sitzung, die das Büro gestartet hat, meldet sich, und ihr letzter Zug ist auch beim Briefkasten zu Ende.
- **Bestanden heißt: nichts zu sehen.** Sonst sagt eine Zeile oben, welcher Teil nicht stimmt („Zustände und Tokens unbekannt, Version 2.2.0 ist neuer als geprüft“). Ein Befund zählt erst, wenn er zweimal nacheinander da war, denn beim
  Start einer Sitzung ist vieles noch halb geschrieben.
- **Der Teil zeigt „unbekannt“ statt falscher Werte,** und zwar nur bei den Sitzungen, die es trifft: der Zustand, die Tätigkeit, der Kontext oder die Steuerbarkeit. Warnungen über
  diese Personen gibt es solange nicht. Wer auf „Hold“ steht, lässt sich trotzdem lösen. Meldet sich jemand nicht mehr über die Hooks, schickt das Büro nichts an diese Person, und „Alle anhalten“ nennt sie unter „Nicht erreicht“.
- **Fehlen Tokens, ist auch jede Summe ihres Büros unbekannt, in die sie eingehen,** ebenso der Verbrauch der Karten, an denen die Person saß, und was „Während du weg warst“ nennt. Das bleibt so, wenn die Sitzung endet oder das Büro neu startet: Das Kassenbuch (3.8) merkt sich je Sitzung,
  wann es zuletzt so war. Der nächste Tag zählt wieder, die sieben Tage erst, wenn dieser Tag hinausfällt. Mit der nächsten geprüften Version liest das Kassenbuch alles neu.
- **Läuft die neuere Version nur außerhalb der Büros,** sieht das Büro nicht nach und sagt das in der Ansicht.
- **Die Ansicht „Diagnose“** zeigt die Version, je Quelle, wann sie zuletzt gelesen wurde, wie lange das dauerte und was fehlt, was das Büro selbst an CPU und RAM braucht, und die letzten 30 Fehler: je einen Satz, dahinter zum Aufklappen die
  Art und die Stellen im Programm. Derselbe Fehler steht einmal da, mit einer Zahl.
- **Die Quelle „Team“** gleicht die Rollen jedes Büros ab (10) und sieht nach, was in seinen alten Dateien (3.3) noch steht. Lässt sich eine nicht lesen oder nicht verstehen, steht es dort, denn dann fehlte etwas beim Übernehmen. Das Board berührt es nicht.
- **Fehler in der Seite** landen im Protokoll des Programms und in derselben Liste, höchstens 20, bis die Seite neu lädt.
- **„Bericht kopieren“:** Der Nutzer sieht den Text und kopiert dann genau diesen. Darin stehen Versionen, Quellen, Verbrauch, Fehler und Einstellungen als Zahlen und Schalter. **Nie darin:** Texte aus Gesprächen, Nachrichten, Karten und
  Rollen, Kennwörter und die Meldung eines Fehlers, denn sie kann beides enthalten. Der Name des Nutzers ist in Pfaden durch `<Benutzer>` ersetzt.
- **Absturz:** Solange das Büro läuft, liegt `%LOCALAPPDATA%\Officorama\lauf.json` da. Liegt sie beim nächsten Start noch dort, ist es nicht richtig beendet worden: „Für dich“ sagt es (11), die Ansicht nennt Zeit und Stelle, wenn sie bekannt sind.
  Herunterfahren zählt nicht als Absturz: Ohne notierten Fehler gilt es nur bei derselben Anmeldung bei Windows. Lässt sich die Datei nicht schreiben, fehlt nur der Hinweis.

### 3.15 Einstellungen

Alles steht in `einstellungen.json`, nur der Autostart bei Windows selbst. Warum so: [ADR 0046](adr/0046-einstellungen-an-einem-ort.md).

| Feld | Was es ist | Voreinstellung |
| --- | --- | --- |
| `helligkeit` | `system`, `hell` oder `dunkel` | `system` |
| `sprache` | `de` oder `en` | wie Windows |
| `bewegung` | ob sich alle bewegen | `true` |
| `ton` | ein leiser Klang, sobald etwas Neues wartet | `false` |
| `mitteilungen` | eine Mitteilung von Windows, sobald jemand auf ihn wartet und er in einem anderen Fenster ist (11) | `false` |
| `lautstaerke` | so laut spielt die Mediathek Klänge ab, 0 bis 100 Prozent (2) | `70` |
| `terminals` | `im_hintergrund` oder `mit_fenster` (8) | `im_hintergrund` |
| `sicherungen` | Ordner für die Sicherungen (3.10) | der eigene |
| `aufbewahrung` | so viele Tage bleibt eine Sicherung, 7 bis 365 | `30` |
| `nach_updates_sehen` | ob das Büro von selbst nach neuen Versionen sieht (12) | `true` |

Je Büro lassen sich Name, Wandfarbe, die Sprache im Projekt (`sprache_im_projekt`, 4), Modell und Aufwand für alle, was nach jeder Karte geschieht (8), wann Meeting ist, nach wie vielen fertigen Aufgaben es fällig wird (`meeting_ab`, 1 bis 1.000, ab Werk 5) und wer danach über die Änderung entscheidet (6), „Nächste Aufgabe von selbst“ mit ihren beiden Grenzen (8), gemeinsame Dateien, die Kopie ins Projekt, ob „Für dich“ Pull Requests nennt (3.16), der Prüfbefehl vor dem Zusammenführen mit seinem Zeitlimit, ob es Geprüftes von selbst zusammenführt (3.4), ob das Büro sagt, was im Hauptbranch neu ist (8), ab wie vielen Commits ein Branch aufholen soll (3.4) und ob Neues in der Mediathek unter „Für dich“ steht (11) ändern; wie das in der Datei steht, sagt der Anfang von Abschnitt 3. Rollen mit eigenem Modell behalten es.

Was zu groß für eine Zeile ist, hat eine eigene Ansicht; die Zeile führt mit „Öffnen“ hin. Neben „Rollen“ steht dazu „Neue Rolle“ und führt gleich zum offenen Formular (10). Auch die wiederkehrenden Karten (3.9) sind so eine Zeile. Sie stehen am Board und nicht in dieser Datei.

- **Eine unverständliche oder neuere Datei wird nie überschrieben.** `fassung` nennt ihren Aufbau, ohne Angabe ist es der erste. Steht eine höhere da, gilt, was zu verstehen ist, ändern lässt sich nichts, und die Ansicht sagt, warum.
- **Was dieses Officorama nicht versteht, bleibt stehen:** oben, je Büro und in jeder einzelnen Wahl, etwa der einer Rolle, eines festen Teams oder einer Vorlage. Es verschwindet nur, wenn der Nutzer genau diese Wahl ersetzt oder löscht. Ein einzelner unverständlicher Wert gilt als nicht gewählt.
- **Gespeichert wird nur, was abweicht.** So wirkt eine neue Voreinstellung bei allen, die nie gewählt haben.
- **Steht „Gespeichert“ da, zeigt die Zeile schon, was gilt,** samt „Zurücksetzen“; das gilt auch fürs Zurücksetzen und Einlesen. Lässt sich der neue Stand nicht holen, steht die Meldung trotzdem da, und dahinter, warum er fehlt.
- **Mehrere Fenster** zeigen dasselbe: Eine Änderung steht gleich auch im anderen. Das gilt auch für alles, was der Nutzer an seinem gewohnten Ort ändert, etwa die Terminals in der Leiste oder „Nach jeder Karte“ unter „An alle im Büro“. Ändern zwei dasselbe, gilt das Letzte.
- **Umzug:** Helligkeit, Bewegung und Ton merkte sich früher der Browser. Beim ersten Öffnen ziehen sie um, außer der Nutzer hat hier schon etwas gewählt.
- **Mitnehmen:** „Als Datei speichern“ legt alles aus dieser Ansicht in eine Datei, samt Rollen, festen Teams, eigenen Vorlagen, der Wahl für nach der Karte und fürs Zustellen, der Ordnung der Mediathek samt dem, was dort in Ordnung ist, und dem, was auf den Tischen steht. Wo die Voreinstellung gilt, steht auch das darin. Ob ein Büro gerade Feierabend hat oder das Zusammenführen anhält, gilt nur hier. Was das Büro nicht kennt, etwa Zugangsdaten eines anderen Teils, kommt nicht hinein, ebenso wenig die Kopie ins Projekt und mit welchem Server ein Büro verbunden ist (3.16): Den bestätigt der Nutzer auf jedem PC selbst. Ein Prüfbefehl (3.4) steht darin, wird aber nie eingelesen: Er läuft als Programm, darum trägt ihn der Nutzer selbst ein. Beim Einlesen gilt, was
  in der Datei steht, alles andere bleibt, auch in einem Büro, das es hier schon gibt: Je Rolle mit eigenem Modell oder eigener Auswahl für schlanke Sitzungen, je Tisch, festem Team, Vorlage und Ordner der Mediathek zählt nur, was die Datei nennt. Hat ein Team oder eine Vorlage denselben Namen, gilt die aus der Datei. Nennt sie als Zahl der Aufgaben bis zum Meeting die, die hier ohnehin gilt, wird daraus keine Wahl des Nutzers: Eine andere aus einer alten `ABLAUF.md` kommt dann noch an (10). Büros, deren Ordner es hier gibt, kommen dazu. Rollen bekommt nur ein neues Büro, denn sie zu ändern löst Übergaben aus (10). Alles hat dieselben Grenzen wie in der Ansicht. Was nicht passt, wird ausgelassen und mit Büro, Einstellung und Grund genannt. Eine fremde oder neuere Datei ändert nichts.

### 3.16 Pull Requests und Prüfungen

Neben der Frage nach neuen Versionen (12.1) und dem Zusammenführen (3.4) die einzige Stelle, an der das Büro ins Netz geht ([ADR 0002](adr/0002-nur-dieser-rechner.md), [ADR 0059](adr/0059-pull-requests.md)). Ab Werk ist es aus, eingeschaltet wird es je Büro in der Git-Ansicht (3.4) unter „Pull Requests“.

- **Welcher Dienst,** sagt die Adresse von `origin`: `github.com` ist GitHub, jeder andere Server gilt als Forgejo. Bevor der Nutzer verbindet, steht da, wohin gefragt und was dabei geschickt wird. **Nur mit diesem Server** wird verbunden. Nennt `origin` ihn über SSH, steht dort nur der Rechner; Schema und Anschluss der
  Webseite kann der Nutzer dann ändern, etwa `http://forgejo:3000`, den Rechner nicht. Bei einer Adresse ohne Verschlüsselung warnt es. Zeigt `origin` später auf einen anderen Server oder auf keinen, fragt das Büro niemanden, bis er neu bestätigt, und „Für dich“ sagt nichts mehr vom alten. Trennen lässt sich die alte Verbindung auch dann.
- **Anmeldung:** Bei GitHub gilt, was `gh` auf dem PC schon hat; das Büro fragt `gh` jedes Mal und merkt es sich nicht. Für Forgejo legt der Nutzer ein Token an, das nur lesen darf (`repository` und `user`). Es liegt in der Windows-Anmeldeinformationsverwaltung unter `Officorama:<Server>`, nie in einer Datei, einem Protokoll oder der Seite.
  „Verbindung trennen“ löscht es, wenn kein anderes Büro diesen Server benutzt; wird ein Büro geschlossen, bleibt es.
- **Offene Pull Requests,** bei GitHub die neuesten 50, bei Forgejo 20, der Rest als Zahl mit Link: Titel, Branch, Person (wer hier im Worktree dieses Branches sitzt, sonst der Name beim Dienst), Alter, Prüfungen (laufen, grün, rot mit Namen, abgebrochen, keine), Konflikt, Freigabe, Entwurf. Dazu die letzten zehn Commits auf dem Hauptbranch mit ihren Prüfungen. Ein Klick öffnet die Seite dort.
  Gab es noch nie einen, steht da „Hier wird direkt zusammengeführt“.
- **Auf den Nutzer wartet** einer, wenn der Dienst ihn um eine Durchsicht bittet, oder wenn nur noch er fehlt: Er darf zusammenführen, es ist kein Entwurf, nichts ist rot oder läuft noch, es gibt keinen Konflikt, und keine Freigabe steht aus.
- **Rot ist der Hauptbranch,** wenn der neueste Commit mit fertigen Prüfungen rot ist. Er bleibt es, bis alles grün ist, was daran rot war. Läuft an einem neueren Commit noch etwas oder wurde etwas abgebrochen, zählt dort nur, was schon grün ist. Abgebrochen ist nie rot. Forgejo nennt es wie einen Fehler; zu erkennen ist es dort nur, wenn Forgejo Actions abbrach.
- **So selten wie möglich:** je Projekt höchstens alle zwei Minuten und nur, solange ein Fenster des Büros zu sehen ist; nur das Zusammenführen (3.4) fragt sofort. Dann aber für alle verbundenen Büros, damit „Für dich“ (11) stimmt. Will ein Dienst nicht mehr gefragt werden, wartet das Büro, bis er wieder will, und sagt das in jedem Büro an diesem Server.
- **Es liest nur** und führt dort nichts zusammen, legt nichts an, gibt nichts frei und kommentiert nicht. Das Zusammenführen (3.4) fragt es vorher, ob ein Pull Request offen ist; geholt und gepusht wird mit dem Git des Nutzers. Leitet ein Server auf einen anderen um, geht dorthin nichts, auch das Token nicht.
- **Klappt es nicht,** steht da, warum und was zu tun ist; der letzte Stand bleibt stehen, und alles andere läuft weiter.

## 4. Wer ist wer

Rolle einer Sitzung, der erste Treffer zählt: vom Nutzer in der Oberfläche gesetzt; Name der Sitzung ist eine Rolle; einer der ersten Sätze des Nutzers in der
Sitzung enthält „Du bist <Rolle>“, „Du bist die Leitung“ oder „You are the lead“; sonst ein freier Tisch mit dem Namen der Sitzung. Aufgabe einer Person: ihre Zeile unter „In Arbeit“,
sonst der Titel der Sitzung (`custom-title` vor `ai-title`). Wiederholt der nur eine Rolle („Spiel“, „Spiel (Mondhafen)“), hat sie keine, und die Karte sagt „Keine Aufgabe eingetragen“.

- **Rollen,** die das Büro überall erkennt: Leitung, Spiel, Grafik, Industrie, Performance, Tester und Prüfer, dazu „Ideen“, „Durchsicht“ und „Auskunft“ aus den fertigen Vorlagen (8). Diese drei startet jedes Büro, auch wenn sein Team sie nicht nennt; dann sitzen sie an einem freien Tisch und stehen nur mit ihrer Vorlage zur Auswahl.
  „Programmierung“, „Gestaltung“ und „Test“ erkennt es nur dort, wo das Büro sie als Rolle hat oder zur Auswahl stellt.
  Eine eigene Rolle erkennt es nur am Namen der Sitzung, nicht an „Du bist …“. Der Name muss ganz die Rolle sein, „<Rolle> (<Projekt>)“ gilt auch. „Du bist …“ zählt in den
  ersten zehn Sätzen aus den ersten drei Nachrichten des Nutzers. Er selbst darf jede Rolle vergeben, bis 40 Zeichen; ohne eigenen Platz sitzt sie an einem freien Tisch.
- **Sprache im Projekt:** Jedes Büro hat eine, Deutsch oder Englisch, unabhängig von der Oberfläche. In ihr schreibt das Büro an die Sitzungen, was das Board ihnen sagt, die Regeln zum Anfangen (10) und `BOARD.md`. Beim Eröffnen schlägt es die von `CLAUDE.md` oder
  README vor, in dieser Reihenfolge, und nimmt, was es davon gibt; ist keine deutlich, gilt die der Oberfläche. Ändern lässt sie sich in den Einstellungen (3.15). Sitzungen, die schon laufen, hören vom Board bis zum nächsten Start in der alten. Warum so: [ADR 0061](adr/0061-sprache-je-buero.md).
- **Rollen heißen auf Englisch** Lead, Game, Graphics, Industry, Performance, Tester, Examiner, Programming, Design, Test, Sound, Research, Writing, Ideas, Review und Guide. So schlägt sie ein englisches Büro vor. Erkannt werden beide Namen, und es gilt der, den es in diesem Büro
  gibt; in einem deutschen zählt ein englischer nur, wenn es die Rolle dort hat. Ein Büro, das Englisch spricht oder so eröffnet wurde, erkennt die eingebauten und die der Vorlagen auch, wenn sie nicht zu seinen Rollen gehören. Ein Wechsel der Sprache benennt keine Rolle und keine Karte um.
- **Zur Auswahl** stehen beim Starten (8) und in der Karte die Rollen des Büros vom Board (3.9), in ihrer Reihenfolge und höchstens zwölf. Es zählen nur Namen, die auch „Team einrichten“ annimmt (10), denn der Name
  steht im Befehl. Hat ein Büro noch keine eigenen, sind es die, die „Team einrichten“ für diesen Ordner vorschlägt (10), mit demselben Satz dazu; für eine Webseite also Leitung, Programmierung, Gestaltung, Test und Prüfer. Legt jemand im Projekt an, was dort die Art ändert, folgt die Auswahl nach etwa einer halben Minute.
  **Wer schon eine andere Rolle hat, behält sie** mit Namen, Tisch und Karten: Jede, die das Büro überall erkennt, steht mit in der Auswahl, solange sie jemand hat, und lässt sich fortsetzen und ablösen. Wird die Liste zur eigenen, weil der Nutzer etwas daran ändert, gehört sie dazu.
  In der Ansicht „Team“ kann der Nutzer Rollen dazunehmen, ändern, ausblenden und ihren Tisch ausstatten (10). Jede Änderung gilt sofort; ausgeblendete fehlen, solange sie niemand hat.
- **Umbenannte Rollen:** Das gilt sofort, auch während jemand mit ihr arbeitet: Ab da meint das Büro mit dem alten Namen die neue Rolle. Wer sie hat, behält Platz, Karte und Gespräch, auch wenn die Sitzung noch wie früher heißt. Modell und
  Aufwand gehen mit, ebenso der Tisch und was darauf steht (2): Dort sitzt auch der Nächste mit ihr.
- **Was macht wer?** Bei jeder Rolle zur Auswahl steht ein Satz, ohne Aufklappen. Er steht bei der Rolle am Board. Steht dort keiner, gilt der eingebaute, etwa Tester „probiert fertige Aufgaben aus und meldet Fehler“ und Prüfer
  „kommt nur zum Rückblick und misst, ob die letzte Änderung am Ablauf geholfen hat“. Eine eigene Rolle ohne Satz sagt in der Auswahl, dass er fehlt, und in der Karte nichts. Nach 100 Zeichen ist Schluss, der ganze Satz
  steht im Tooltip. Er ist Text, nie HTML, und kommt nie in einen Befehl.
- **Dieselbe Person** ist, wer im selben Prozess läuft oder dieselbe Sitzung fortsetzt. Nach `/clear` behält sie Rolle und Tisch, bis im neuen Gespräch etwas anderes steht. Umbenennen ändert die
  Rolle, nicht die Person; hatte die Sitzung nach `/clear` noch keinen Namen, ist der erste kein Umbenennen. Eine Sitzung in zwei Terminals ist eine Person.
- **Platz je Rolle:** Die Leitung hat immer denselben. Die Rollen des Büros bekommen ihren in ihrer Reihenfolge: Spiel, Grafik, Industrie, Performance und Tester dort, wo sie immer saßen, eine Rolle, die schon jemand
  hat, dort, wo er sitzt, die übrigen am nächsten Tisch, der keiner Rolle gehört, möglichst einem leeren. Hat das Büro noch keine eigenen,
  hat neben der Leitung eine Rolle einen Platz, sobald sie jemand mitbringt.
  - **Wie jemand aussieht,** hängt an Rolle und Platz. Am Platz von Spiel sieht auch „Coder“ so aus wie Spiel, am Platz von Industrie „Leveldesign“ (englisch „Level design“) wie Industrie. So heißen die beiden in der Vorführung.
  - **Wer einen Platz hat, behält ihn,** auch nach einem Neustart, wenn eine Rolle dazukommt. Das steht je Büro in `%LOCALAPPDATA%\Officorama\plaetze.json`. Fehlt eine Rolle oder ist sie
    ausgeblendet, bleibt ihr Platz vorgemerkt, bis ihn eine andere braucht. Ist die Datei nicht zu lesen, zählt, wo die Personen zuletzt saßen.
  - **Ist das Team gerade nicht bekannt,** weil sein Ordner fehlt oder das Büro nach dem Start noch nicht gelesen ist, ändert sich an den gemerkten Plätzen nichts. Sie bleiben frei, bis ihre Rolle kommt; wer schon dort sitzt, bleibt
    und behält seine Rolle, auch eine umbenannte, wenn seine Sitzung noch wie früher heißt.
    Rollen, die nur jemand mitbringt, bekommen einen der übrigen Tische. Gemerkt wird der nicht, er hängt an der Person.
  - **Der Prüfer hat keinen:** Er kommt nur zum Rückblick und nimmt einen freien Tisch. Bei mehr Rollen als Plätzen gehen die letzten leer aus; sie sitzen an einem freien Tisch oder am Besprechungstisch.
- **Tisch:** Haben zwei dieselbe Rolle, sitzt die zweite an einem freien Tisch und bleibt dort, auch wenn die erste geht. Frei ist einer, der keiner Rolle gehört. Ist keiner mehr frei, hat sie keinen. Wer da ist, wechselt den
  Tisch nur, wenn er eine andere Rolle bekommt; bekommt sein Tisch währenddessen eine Rolle, bleibt er sitzen.
- **Wer geht,** ist bis Mitternacht `weg` und behält den Tisch, bis ihn jemand braucht. Bekommt jemand währenddessen eine andere Rolle, gilt sie sofort, der passende Tisch
  kommt erst mit der Rückkehr. Nach einem Neustart des Büros stehen nur die da, die laufen.
- **Gemerkt** wird in `%LOCALAPPDATA%\Officorama\personen.json`: Rolle, Tisch und die Kennungen aller Protokolle einer Person, bis 30 Tage nach ihrem letzten Tag. Unter diesen Kennungen stehen Last und
  Verbrauch.

**Am Board** (3.9) handelt der Nutzer selbst, die Leitung oder eine andere Sitzung. Leitung ist, wer hier die Rolle „Leitung“ hat. Eine Arbeitsregel (6) legt nur der Nutzer an, die Leitung kann eine vorschlagen. Wer eine Karte hat oder gebaut hat, erkennt das Board an der Kennung der Person, nicht an Name
oder Rolle: Nach `/clear` und Umbenennen ist es noch dieselbe. Wen das Büro startet, den kennt es unter dieser Kennung, bevor er da ist.

**Modell und Aufwand** stellt der Nutzer je Rolle und Büro ein, für alle voreingestellt Opus (`opus`) mit `xhigh` (vom Nutzer am 28.12.2026 so gewollt). Was wirklich läuft, steht im Protokoll: das Modell in
`message.model`, der Aufwand in den Zeilen `type: api-request` unter `params.output_config.effort`.

- **Zur Wahl** stehen `opus`, `sonnet`, `haiku` und `fable`, jeweils die neueste Version, oder eine genaue Kennung wie `claude-sonnet-5-6`, dazu `low`, `medium`, `high`, `xhigh` und `max`. Neben jedem Namen steht, wofür er gut ist,
  beim Modell auch die Version, die in den letzten Tagen zuletzt wirklich lief.
- **Es gilt** die Wahl der Rolle, sonst die für alle im Büro, sonst die Voreinstellung. „Für alle in diesem Büro“ ersetzt auch jede eigene Wahl einer Rolle. Wer keine Rolle hat, bekommt, was für alle gilt.
  Eine Wahl im Startdialog, in der Karte oder unter „Team“ gilt sofort: Wer gleich danach startet, startet damit. Nur was unter „Einstellungen“ (3.15) für alle geändert wird, kennt der Startdialog erst mit dem nächsten Stand, rund eine halbe Sekunde später.
- **Die Karte** nennt, was die Sitzung wirklich benutzt, und wenn etwas anderes gewählt ist: „Das gilt ab dem nächsten Start.“ Für sofort zeigt sie `/model …` und `/effort …` zum Kopieren. Vor der ersten Antwort, auch nach dem
  Fortsetzen, ist nicht bekannt, was läuft. Am Schild steht es nur, wenn jemand nicht mit der Voreinstellung läuft („Sonnet, medium“).
- **Kennt ein Modell die gewählte Stufe nicht,** nimmt Claude Code die nächste darunter, oder es gibt keine. Das zählt nicht als Abweichung.
- **Gibt es ein Modell nicht mehr,** bekommt Claude Code die Kennung trotzdem und sagt es im Terminal. Das Büro nimmt nie still ein anderes.
- Das Büro ändert nie `~/.claude/settings.json` und nie das Modell einer laufenden Sitzung. Wie es gebaut ist: [ADR 0025](adr/0025-modell-und-aufwand.md).

## 5. Schnittstelle zwischen Server und Seite

`GET /api/stand` liefert alles, `GET /api/strom` (Server-Sent Events) danach Änderungen als `event: stand` mit demselben Aufbau, höchstens zweimal je Sekunde, und
`event: ereignis` für Einmaliges. Bricht der Strom ab, lädt die Seite den Stand und verbindet neu.

```json
{
  "zeit": "2026-12-28T10:00:00+01:00",
  "bueros": [{
    "id": "…", "name": "Mein Spiel", "ordner": "E:\\…", "gefunden": true,
    "wandfarbe": "salbei | himmel | heide | ton | sand | schiefer", "sprache": "de | en",
    "nach_der_karte": {"art": "aus | fragen | von_selbst", "unter": 80000},
    "feierabend": {"seit": "…", "nach_hause": true, "vorbei": "…", "meeting": {"stufe": "wartet | prueft | gehalten | ausgefallen | gescheitert", "warum": "…"}},
    "tagesabschluss": {"tag": "2026-12-28", "fertig": true, "weiter": ["Leitung", "Spiel"],
      "modelle": [{"person": "…", "rolle": "Spiel", "modell": "claude-fable-5-2", "aufwand": "high"}]},
    "modelle": {
      "alle": {"modell": "opus", "aufwand": "low | medium | high | xhigh | max"},
      "rollen": [{"rolle": "Spiel", "modell": "sonnet", "aufwand": "low | medium | high | xhigh | max"}],
      "zuletzt": ["claude-opus-5-6"]
    },
    "rollen": [{
      "name": "Tester", "aufgabe": "spielt jede fertige Aufgabe nach", "tisch": "leitung | spiel | grafik | industrie | performance | tester | frei_1 | frei_2 | frei_3",
      "ausstattung": "leitung | spiel | grafik | industrie | performance | tester | programmierung | gestaltung | texte | recherche | ton | reinigung",
      "zuletzt": "2026-12-27", "ausgeblendet": false,
      "prueft_mit": "ja | nein | nie"
    }],
    "rollen_ausgeblendet": [{"name": "Grafik", "aufgabe": "…", "tisch": null, "ausstattung": "grafik", "zuletzt": "2026-12-27", "prueft_mit": "ja | nein | nie"}],
    "teams": [{"name": "Alle", "mitglieder": [{"rolle": "Spiel", "mit": {"modell": "sonnet", "aufwand": "medium"}, "fortsetzen": true, "auftrag": "…"}]}],
    "vorlagen": [{"name": "Hafen prüfen", "rolle": "Tester", "mit": {"modell": "sonnet", "aufwand": "low | medium | high | xhigh | max"}, "auftrag": "…"}],
    "teamstart": {"name": "Alle", "laeuft": true, "mitglieder": [
      {"rolle": "Spiel", "stand": "wartet | startet | still | da | war_da | gescheitert | abgebrochen", "grund": "…", "neu_begonnen": false}]},
    "personen": [{
      "id": "…", "name": "Weiter am Spiel", "rolle": "Spiel",
      "tisch": "leitung | spiel | grafik | industrie | performance | tester | frei_1 | frei_2 | frei_3",
      "zustand": "arbeitet | wartet_auf_dich | hold | frei | weg | unbekannt", "steuerbar": true, "stumm": false, "terminal": "versteckt | sichtbar | fehlt", "markiert": false, "ohne_sitzung": false, "hold": "haelt_an | angehalten",
      "post": [{"id": "…", "text": "…", "gekuerzt": true, "anhaenge": 1, "geschrieben": "…", "zugestellt": "…", "ohne_zug": false, "hinweis": false}],
      "rueckfrage": {"id": "…", "fragen": [{"frage": "…", "mehrere": false, "antworten": [{"name": "Rot", "erklaerung": "…"}]}]},
      "taetigkeit": "liest | schreibt | testet | rendert | denkt | fasst_zusammen | nichts",
      "satz": "Prüft die neue Karte", "seit": "…", "geantwortet": "…", "entsorgt": "…", "aufgabe": {"nr": "3", "titel": "…"},
      "fertig": [{"nr": "2", "titel": "…"}],
      "nachrichten": [{"id": "…", "zeit": "…", "von": "du", "an": "…", "text": "…", "gekuerzt": true, "anhaenge": 0}],
      "zusammenfassungen": 4,
      "last": {"cpu": 12, "ram_mb": 2100, "gpu": 40, "vram_mb": 900,
               "programme": [{"name": "Godot", "anzahl": 1, "cpu": 11, "ram_mb": 1900, "gpu": 40, "vram_mb": 900}]},
      "modell": {"kennung": "claude-opus-5-6", "aufwand": "xhigh"},
      "kontext": {"tokens": 210000, "voll_bei": 370000, "cache_warm_bis": "…"},
      "verbrauch_heute": {"gewichtet": 0, "antworten": 0, "eingabe": 0, "cache_schreiben": 0, "cache_lesen": 0, "ausgabe": 0,
                          "neu_eingelesen": 0},
      "commits_heute": [{"id": "…", "titel": "Greifer des Krans umgebaut", "gekuerzt": false, "zeit": "…"}],
      "uebergabe": {"stand": "geschrieben | keine | keine_rolle | ohne_git | nicht_gelesen", "zeit": "…", "commits_seitdem": 2},
      "abloesung": {"schritt": "wartet | bereit | abgeloest", "seit": "…", "fehlt": ["Seit gestern gibt es keine Übergabe."], "hinweis": "…",
                    "mit": {"modell": "opus", "aufwand": "low | medium | high | xhigh | max"}},
      "frisch": {"schritt": "wartet | bereit | von_hand | laeuft | gescheitert | frisch | weiter", "karte": 14, "naechste": 18, "fehlt": ["An Karte 14 steht keine Übergabe von ihr."],
                 "unklar": "…",
                 "behalten": "…", "warum": "…", "zeit": "…", "tokens": 210000, "davor": "…"},
      "heimweg": {"stufe": "macht_fertig | schreibt_uebergabe | fertig | geht | zu_hause | ohne", "fehlt": ["Die Übergabe fehlt noch."], "uebergabe": true, "unklar": ["…"],
                  "haelt_auf": "…", "bis": "…", "ueberfaellig": false, "von_hand": false, "geht": false, "warum": "…"},
      "ueberschneidungen": [{"mit": "Grafik (leuchtturm)", "dateien": ["game/hafen/kai.gd"], "weitere": 0}],
      "helfer": [{"id": "…", "art": "codex | unteragent", "name": "Codex", "auftrag": "Fasse die Lichter je Straße zusammen.",
                  "stand": "arbeitet | fertig | gescheitert | abgebrochen", "taetigkeit": "liest | schreibt | fuehrt_aus | denkt | nichts",
                  "satz": "Führt godot aus", "seit": "…", "beendet": "…", "tokens": 1861400}],
      "naechste_karte": {"nummer": 18, "titel": "…", "pruefen": false, "von_selbst": true, "haelt_auf": 12,
        "belegt": [{"karte": 12, "branch": null, "worktree": null, "dateien": ["game/hafen/kran.gd"], "weitere": 0}]},
      "zugestellt": {"nummer": 18, "seit": "…"}
    }],
    "zustellen": {"an": false, "zugleich": 4, "woche": 90, "halt": "aus | feierabend | wochenlimit | voll", "unterwegs": [18],
      "pruefungen": [{"nummer": 20, "stand": "prueft | wartet | niemand", "wer": ["Tester"], "tester": true, "tester_baute": false, "beschaeftigt": true}],
      "verwaist": [{"nummer": 12, "hatte": "Spiel", "an": [{"id": "…", "name": "Spiel"}]}],
      "dateien": [{"nummer": 25, "belegt": [{"karte": 12, "branch": null, "worktree": null, "dateien": ["game/hafen/kran.gd"], "weitere": 0}]}]},
    "schlange": {"von_selbst": true, "halt": "von_hand | hauptbranch_rot | abgelehnt | geschuetzt | feierabend | hold", "satz": "…", "bei": 8,
      "laeuft": {"karte": 9, "titel": "…", "branch": "karte-9-container", "schritt": "holt | fuehrt_zusammen | prueft | prueft_haupt | pusht", "seit": "…", "von_selbst": true},
      "wartet": [{"karte": 10, "titel": "…", "branch": "karte-10-laden", "fehlt": "…"}], "dauerte": 240},
    "godot": [{"platz": 1, "person": "…"}, {"platz": 2, "person": null}],
    "godot_schlange": "ein_platz | beide_plaetze",
    "renderplatz": true,
    "team": {
      "rueckblick": {"nummer": 2, "datum": "28.12.2026", "aenderung": "…", "vorschlag": "…", "widersprueche": "…",
                     "beitraege": [{"rolle": "Prüfer", "person": "…", "art": "urteil | rueckblick | zusammenfassung | aenderung", "text": "…"}]},
      "fertig_seit_rueckblick": 3, "rueckblick_ab": 5,
      "rollentabelle": {"uebernommen_am": "2026-12-28T09:00:00+01:00", "rollen": ["Leitung", "Spiel"], "ausgelassen": ["…"], "anders": [{"name": "Ton", "aufgabe": "…"}], "alte_uebergaben": false},
      "meeting": {"rhythmus": "feierabend | aufgaben | woche | knopf", "vorschlag": true, "grund": "Seit dem letzten Meeting sind 3 Aufgaben fertig."}
    },
    "regeldateien": {"dateien": ["docs/team/ABLAUF.md"], "neu": 12, "uebernommen_am": "2026-12-28T09:00:00+01:00"},
    "board": {"fragen": 1, "ideen": 2, "als_naechstes": 3, "in_arbeit": 3, "pruefen": 1, "fertig": 2, "wieder_offen": 1, "neue_ideen": 2, "beitraege_offen": 1, "beitraege": [{"nummer": 5, "von": "…"}], "regeln": 4, "regeln_offen": 1, "aenderung": 57, "umgestellt": true, "nur_in_datei": 0, "datei_noch_alt": false, "noch_in_dateien": 2, "meeting": {"nummer": 3, "seit": "…"}},
    "verbrauch_heute": {"gewichtet": 0, "antworten": 0, "eingabe": 0, "cache_schreiben": 0, "cache_lesen": 0, "ausgabe": 0, "neu_eingelesen": 0},
    "verbrauch": {
      "heute": {"seit": "…", "personen": [{"person": "…", "name": "…", "rolle": "…", "verbrauch": {
        "gewichtet": 0, "antworten": 0, "eingabe": 0, "cache_schreiben": 0, "cache_lesen": 0, "ausgabe": 0, "neu_eingelesen": 0}}]},
      "seit_rueckblick": {"seit": "…", "personen": [{"person": "…", "name": "…", "rolle": "…", "verbrauch": {
        "gewichtet": 0, "antworten": 0, "eingabe": 0, "cache_schreiben": 0, "cache_lesen": 0, "ausgabe": 0, "neu_eingelesen": 0}}]},
      "sieben_tage": {"seit": "…", "personen": [{"person": "…", "name": "…", "rolle": "…", "verbrauch": {
        "gewichtet": 0, "antworten": 0, "eingabe": 0, "cache_schreiben": 0, "cache_lesen": 0, "ausgabe": 0, "neu_eingelesen": 0}}]},
      "unbekannte_modelle": ["…"],
      "anfang": [{"person": "…", "name": "…", "rolle": "…", "grundlast": 22400, "gelesen": 8900, "fertig": true, "dateien": [{"name": "docs/STATUS.md", "tokens": 4100}]}],
      "grundlast": [{"sitzung": "…", "person": "…", "name": "…", "beginn": "…", "tokens": 0}],
      "karten": [{"nummer": 12, "titel": "…", "person": "…", "name": "…", "abgegeben": "…", "verbrauch": {
        "gewichtet": 0, "antworten": 0, "eingabe": 0, "cache_schreiben": 0, "cache_lesen": 0, "ausgabe": 0, "neu_eingelesen": 0}}]
    },
    "last": {"cpu": 22, "ram_mb": 6100, "gpu": 40, "vram_mb": 900},
    "commits_heute_team": [{"id": "…", "titel": "Aufgaben für heute verteilt", "gekuerzt": false, "zeit": "…"}],
    "gaeste": [{"id": "…", "art": "codex | unteragent", "name": "Codex", "auftrag": "…",
                "stand": "arbeitet | fertig | gescheitert | abgebrochen", "taetigkeit": "liest | schreibt | fuehrt_aus | denkt | nichts",
                "satz": "…", "seit": "…", "beendet": "…", "tokens": 0}],
    "codex_heute": {"auftraege": 3, "eingabe": 0, "cache_lesen": 0, "ausgabe": 0, "gesamt": 0},
    "git": {"offen": 10, "aenderung": "…", "verbunden": false,
            "aufholen": [{"branch": "karte-8-anlegen", "wer": "Spiel", "stand": "wartet | gebeten | liegen_geblieben", "grund": "ohne_rolle | nicht_da | nicht_frei", "karten": 3}]}
  }],
  "rechner": {"cpu": 31, "ram_mb": 24000, "ram_gesamt_mb": 65000, "gpu": 55, "vram_mb": 6000, "vram_gesamt_mb": 16376},
  "andere_last": [{"name": "Übriges", "sitzung": "…", "cpu": 9, "ram_mb": 15000, "gpu": 5, "vram_mb": 300,
                   "programme": [{"name": "…", "anzahl": 1, "cpu": 9, "ram_mb": 15000, "gpu": 5, "vram_mb": 300}]}],
  "limits": {"woche": {"prozent": 11, "neu_um": "…", "je_stunde": 0.4, "aufgebraucht_um": "…"},
             "fuenf_stunden": {"prozent": 30, "neu_um": "…", "je_stunde": 8, "aufgebraucht_um": "…"}, "stand": "…"},
  "codex_limits": {"woche": {"prozent": 23, "neu_um": "…", "je_stunde": null, "aufgebraucht_um": null},
                   "fuenf_stunden": {"prozent": 6, "neu_um": "…", "je_stunde": null, "aufgebraucht_um": null}, "stand": "…"},
  "fuer_dich": [{"id": "…", "art": "frage | freigabe | terminal | aufgabe | ideen | pull_requests | mediathek | regel | arbeitsregel | meeting | warnung | fund", "buero": "…", "person": "…", "text": "…", "seit": "…", "vorschlag": "…",
                 "an": "person | leitung", "einzeln": ["der Branch nebel und der Branch werft: game/hafen/kai.gd"], "nummer": 11,
                 "regel": {"meeting": 3, "was": "…", "fuer": ["Grafik"], "gemessen": "Gemessen an: Rückfragen, je Lieferung. Bisher im Schnitt 5, aus 2 Fällen.", "entscheidet": "nutzer | leitung"},
                 "fund": {"art": "schon_im_hauptbranch | ohne_session | liegt | antwort_unterwegs | wartet_auf_ausgeblendetes | uebergabe_alt", "knopf": true}}],
  "feierabend": {"bereit": false, "offen": [{"buero": "…", "person": "…", "grund": "Grafik hat im Worktree leuchtturm 2 Änderungen noch nicht committet."}]},
  "quellen": [{"name": "Protokolle", "ok": true, "hinweis": "…", "zuletzt": "…"}],
  "einstellungen": {"aenderung": 3, "sprache": "de | en", "helligkeit": "system | hell | dunkel", "bewegung": true, "ton": false, "lautstaerke": 70, "mitteilungen": false}
}
```

- **Uhr:** Dauern rechnet die Seite nur mit `zeit`, nie mit der eigenen Uhr; in der Vorführung vergeht die Zeit schneller. Ohne Änderung kommt der Stand alle 10 Sekunden.
- **`einstellungen`** ist, was jedes offene Fenster sofort beachtet (3.15). `aenderung` steigt mit jeder Änderung und beginnt nach einem Neustart wieder bei 0.
- **Unbekannt ist `null`, nicht 0:** `rolle`, `tisch` (alle besetzt), `aufgabe` und ihre `nr`, `last`, `kontext`, `voll_bei`, `rueckblick`, `text` eines Beitrags („nichts Neues“),
  `modell` (noch keine Antwort) und sein `aufwand` (keine Stufen), `hold` (gilt nicht), `terminal` (kein eigenes im Hintergrund, 8; `fehlt` heißt, es ging nicht auf), `rueckfrage` (keine offen, oder nur im Terminal zu beantworten), `abloesung` (nicht gebeten) und ihr `hinweis`, `frisch` (keine Karte abgegeben) und darin alles, was gerade nicht gilt, `zugestellt` (wartet noch), `rechner`, `limits` und jedes Limit, `sitzung` („WSL“ und „Übriges“ sind keine), `cache_warm_bis`, `verbrauch` und
  `verbrauch_heute` (noch nicht gelesen, oder es fehlen Tokens, 3.14), `personen` in einer Zeit des Verbrauchs und `verbrauch` einer Karte (es fehlen Tokens), `seit_rueckblick` (es gab keinen), `person` und `buero`, wo es keine gibt, `godot_schlange`, wenn niemand ansteht.
  `godot` ist leer, wenn das Büro das nicht hat. `team` ist `null`, solange am Board keine Rollen dieses Büros stehen: Dann lässt es sich einrichten (10). `rueckblick_ab`: Nach so vielen fertigen Aufgaben ist ein Meeting fällig (3.15).
  `regeldateien` ist `null`, wenn in den Dateien des Teams keine Regel steht, die der Nutzer noch nicht gesehen hat. Sonst nennt es, in welchen, wie viele Absätze (`neu`) und wann er zuletzt welche holte (`null`: noch nie, dann gelten die Dateien noch).
  `rollentabelle` ist `null`, wenn darin keine Tabelle der Rollen mehr steht oder das Büro noch keine Rollen übernommen hat. Sonst nennt sie, wann und welche es übernahm (`null` und leer, wenn sie später dazukam), `ausgelassen`, was hier keine Rolle sein kann, und unter `anders`, was dort steht und nicht gilt.
  `alte_uebergaben`: Es liegen noch alte Übergabedateien da, deren Ordner die Tabelle vielleicht nennt; so lange bleibt sie stehen.
- **`markiert`** ist `true`, solange in ihrem Terminal seit mindestens fünf Sekunden etwas markiert ist und sie darum still steht. **`ohne_zug`** an einer Nachricht in `post`: Sie hat sie vor mindestens zwei Minuten abgeholt und seitdem keinen Zug begonnen (8).
- **`ohne_sitzung`** ist `true`, wenn Claude Code im Hintergrund mit einem Fehler endete oder das Terminal nicht aufging (8). Die Person sitzt noch da und sagt es, aber es läuft nichts, und ihre Rolle ist frei.
- **`board`** zählt, was am Board (3.9) nicht ausgeblendet ist: offene Fragen, Karten je Spalte und die, die wieder offen und noch nicht fertig sind. `neue_ideen` sind die, über die der Nutzer noch nicht entschieden hat. `beitraege_offen` zählt die Beiträge ohne Ausgang (3.9), `beitraege` nennt die letzten zehn und wer sie meldete, der älteste zuerst. `regeln` zählt die Arbeitsregeln (6), die gelten, auch die aus Meetings, `regeln_offen` die Vorschläge der Leitung, über die der Nutzer noch nicht entschieden hat; die Texte liefert nur `GET /api/bueros/<id>/regeln`. `null` nur, solange es seit dem Start nie zu lesen war; hängt nichts daran, sind alle Zahlen 0. `umgestellt`: Es kam aus einer `AUFGABEN.md` (3.13). `nur_in_datei`: So viele Aufgaben, Ideen und Fragen stehen nur dort, weil sie noch niemand übernommen hat. `datei_noch_alt`: Übernommen ist, aber im Projekt liegt die Datei noch wie zuvor. `aenderung`
  steigt mit jeder Änderung, auch an Texten: Ist die Zahl eine andere als in `GET /api/bueros/<id>/board`, liest die Seite dort neu. Ist die Antwort schon neuer als der Stand, wartet sie, bis er sich ändert, statt weiter zu fragen.
  `noch_in_dateien` zählt, was in `BRETT.md` und unter „Entschieden“ in `AUFGABEN.md` steht und noch nicht im Wissen.
- **`aufgabe`** ohne `nr` ist ein Text: der Titel der Sitzung (4).
- **`fertig`** sind die Karten der Person unter „Fertig“. **`nachrichten`** beginnt mit der neuesten: die letzten acht, die sie geschrieben oder bekommen hat, seit das Büro
  läuft, gekürzt wie in den Ereignissen.
- **`gekuerzt`** bei `nachrichten`, `post` und Commits heißt, dass vom Text nur der Anfang dasteht. Den ganzen gibt es einzeln, siehe unten.
- **`zustellen`** ist, was der Nutzer für „Nächste Aufgabe von selbst“ (8) eingestellt hat, `null`, solange das Board nie zu lesen war. `halt` sagt, warum gerade nichts von selbst hinausgeht, `null` heißt: Es geht. `unterwegs` sind die zugestellten Karten, auch wenn die Person noch nicht zu sehen ist, etwa weil Claude Code erst fragt, ob dem Ordner zu trauen ist. **`naechste_karte`** könnte die Person
  jetzt bekommen; sie steht nur bei jemandem, der frei ist. `von_selbst` ist `false`, wenn das Büro sie ihr auch ohne `halt` nicht zustellt (8): Dann gibt es den Knopf. **`zugestellt`** ist die Karte, die ihr das Büro gab, solange sie noch nichts damit getan hat.
  **`pruefungen`** nennt jede Karte unter „Prüfen“: wer sie hat (`prueft`), wer sie bekommen könnte (`wartet`) oder dass niemand da ist. `tester`: Es ist der Tester. `tester_baute`: Ein Tester hat daran gebaut, und kein anderer kann. `beschaeftigt`: Von denen in `wer` hat gerade keiner Zeit.
  **`verwaist`** nennt jede Karte in Arbeit bei jemandem, der nicht mehr da ist (8): `hatte` ist sein Name, `an`, wem der Nutzer sie geben kann, leer, wenn mit dieser Rolle niemand da ist oder gerade jemand startet. `haelt_auf` bei `naechste_karte` ist die verwaiste Karte, wegen der sie nicht von selbst kommt, sonst `null`.
  **`dateien`** nennt jede Karte unter „Als Nächstes“, die wartet, weil jemand dieselben Dateien ändert (8). `belegt` sagt, wer: eine `karte`, sonst ein `branch`, sonst der Name eines `worktree`, in dem keiner liegt; ist alles `null`, liegt es uncommittet im Hauptordner. `dateien` sind höchstens fünf, `weitere` zählt den Rest. Bei `naechste_karte` ist `belegt` leer, wenn die Person damit niemandem in die Quere kommt.
- **`schlange`** ist die Merge-Schlange (3.4), `null`, wenn das Büro nichts von selbst zusammenführt und auch nichts läuft. `halt` sagt, warum nichts beginnt, `satz` dasselbe in Worten, `bei` die Karte, an der es sich zeigte; `null` heißt: Es geht.
  `laeuft` ist auch nach einem Klick da, dann mit `von_selbst` `false`. `wartet` steht in der Reihenfolge, in der sie drankommen; `fehlt` ist `null`, wenn es losgehen kann. `dauerte` sind die Sekunden des letzten, das fertig wurde, seit das Büro läuft.
- **`prueft_mit`** bei einer Rolle: ob sie Karten prüft, wenn der Tester nicht kann. Beim Prüfer immer `nie`, beim Tester `null`.
- **`git`** ist `null`, wenn das Büro kein Git hat oder es noch nicht gelesen ist. `offen` zählt die Branches „in Arbeit“ und „wartet“ (3.4); ändert sich `aenderung`, fragt eine offene Git-Ansicht neu. `verbunden`: Der Nutzer hat für dieses Büro GitHub oder sein Forgejo eingeschaltet (3.16).
- **`commits_heute`** beginnt mit dem Neuesten, `commits_heute_team` sind die, die niemandem eindeutig gehören (3.4). Beide sind `null`, wenn das Büro kein Git hat oder es noch
  nicht gelesen ist, und leer, wenn heute noch nichts committet wurde. Titel sind höchstens 140 Zeichen lang.
- **`uebergabe`** ist die neueste der Rolle, die die Person hat, am Board (3.9). `zeit` ist, wann sie geschrieben wurde.
  `commits_seitdem` zählt, was die Rolle danach committet hat, bei `keine` alles seit gestern, denn weiter zurück liest das Büro nicht (3.4). Ist das mehr als 0, steht die fehlende Übergabe auch in `feierabend`.
  `keine` heißt, am Board steht noch keine. Bei `keine_rolle`, `ohne_git` und `nicht_gelesen` sind `zeit` und `commits_seitdem` `null`. Ganz
  `null` ist `uebergabe`, wenn das Büro keine Rollen kennt und die Person keine hat. Wer eine hat, schuldet eine Übergabe, auch wenn die Rolle nicht zu denen des Büros gehört.
- **`einzeln`** in `fuer_dich` nennt je Zeile ein Paar oder eine Karte, wenn der Eintrag für mehrere steht (11), sonst ist es leer. **`fund`** ist `null`, außer bei dem, was am Board nicht zusammenpasst (11); `knopf` ist `false`, wenn gerade niemand da ist, dem er schreiben könnte.
- **`ueberschneidungen`** sagt, mit wem die Person zusammenstößt oder dieselben Dateien ändert (3.4): `mit` ist die andere Seite in Worten, `dateien` sind höchstens fünf, `weitere` zählt den Rest. Leer, wenn es keine gibt oder Git noch nicht gelesen ist.
- **`helfer`** einer Person sind die, die für sie arbeiten (3.12), wer am längsten arbeitet, zuerst, dahinter höchstens fünf von heute, die aufgehört haben, der letzte zuerst. **`gaeste`** eines Büros sind die, von denen niemand weiß, wer sie geschickt hat, oder deren Sitzung in keinem Büro sitzt.
  `name` ist „Codex“ oder die Art des Unteragenten, leer, wenn sie nirgends steht. `auftrag` ist ein Satz, `satz`, was er gerade tut, leer, wenn er aufgehört hat; `beendet` ist `null`, solange er arbeitet. `tokens` sind bei Codex alle des Auftrags.
- **`codex_heute`** zählt die Aufträge von heute in diesem Büro, `null`, wenn es keinen gab. `eingabe` ist ohne das aus dem Cache. **`codex_limits`** ist aufgebaut wie `limits` und gilt für das Abo, mit dem Codex läuft; `je_stunde` und `aufgebraucht_um` sind immer `null`. Ganz `null`, solange
  kein Auftrag einen Stand nannte.
- **`grund`** in `feierabend` ist ein ganzer Satz mit dem Namen der Person, in der gewählten Sprache. `buero` sagt, wo; ohne `person` betrifft es das Team oder das ganze Büro.
- **`verbrauch`** eines Büros nennt je Zeitraum den Beginn und wer gearbeitet hat, auch wer nicht mehr da ist; `person`, `name` und `rolle` sind `null` bei Sitzungen, die zu niemandem gehören. `gewichtet` ist die Zahl zum
  Vergleichen, `neu_eingelesen` ihr Teil nach Zusammenfassungen (3.7). `unbekannte_modelle` stehen nicht in der Preisliste.
  `anfang` ist, was die Sitzungen, die gerade da sind, bis zur ersten Arbeit lasen, in Tokens, mit höchstens fünf Dateien je Sitzung (3.7).
  `grundlast` nennt die höchstens zwölf neuesten Sitzungen der letzten sieben Tage mit dem Kontext bei ihrer ersten Antwort, die neueste zuerst; Abzweigungen fehlen.
  `karten` nennt höchstens zwölf Karten, an denen in den letzten sieben Tagen jemand saß (3.7): erst die, an denen noch gearbeitet wird (`abgegeben` ist `null`), dann die zuletzt abgegebenen. `person` und `name` sind, wer zuletzt daran saß.
- **`limits`:** `je_stunde` sind Prozentpunkte, `null` heißt, es lässt sich noch nichts vorhersagen. `aufgebraucht_um` steht nur da, wenn es bei diesem Tempo nicht bis `neu_um` reicht.
- **`geantwortet`** ist, wann die Person zuletzt einen Zug mit einem Text an den Nutzer beendete, auch wenn eine andere Sitzung ihn auslöste oder danach noch ein Helfer oder ein Befehl im Hintergrund läuft. `null`: Es gibt keinen, oder der Nutzer schrieb ihr danach schon wieder. Ob er ihn gesehen hat, weiß nur die Seite.
- **`entsorgt`** ist, wann ein Befehl der Sitzung zuletzt Dateien löschte oder Branches oder Worktrees wegräumte und dabei nicht scheiterte; `null`: noch keiner. Wer putzt, trägt danach den Müll hinaus (2).
- **`hold`** sagt, ob „Hold“ gilt: `haelt_an`, solange ein Schritt, ein Befehl im Hintergrund oder ein Helfer zu Ende läuft (der Zustand bleibt `arbeitet`), dann `angehalten` mit dem Zustand `hold`, `seit` ist der Beginn davon.
- **`post`** ist, was der Nutzer der Person aus dem Büro schrieb, das neueste zuerst: alles, was noch wartet, und die letzten acht zugestellten, gekürzt wie in den Ereignissen.
  `anhaenge` ist, wie viel daran hängt, auch bei `nachrichten` und im Ereignis; die Pfade stehen nicht im `text`. Der ist leer, wenn der Nutzer nichts dazu schrieb. Die Seite sagt dann „Ein Anhang“ oder „3 Anhänge“.
- **`rueckfrage`** ist, was die Sitzung den Nutzer gerade fragt und er im Büro beantworten kann: eine bis vier Fragen aus einem Aufruf. `mehrere` heißt, er darf mehr als eine Antwort wählen. Der Zustand ist dann
  `wartet_auf_dich`, `satz` die erste Frage. Bei einer Freigabe ist sie immer `null`.
- **`abloesung`** sagt, wie weit „Übergeben und frisch weitermachen“ ist (8). `wartet`: `fehlt` nennt in ganzen Sätzen, was noch fehlt. `bereit`: Die frische Sitzung lässt sich starten, `mit` ist, womit. `abgeloest`: Sie ist gestartet,
  die Person hat keine `rolle` mehr. `seit` ist die Zeit der Bitte, danach die der Ablösung. `hinweis` hält nichts auf.
- **`frisch`** sagt, wie es nach ihrer Karte weitergeht (8). `wartet`: `fehlt` nennt, was noch fehlt. `bereit`: Ein Knopfdruck genügt; `unklar` nennt Uncommittetes in ihrem Ordner, das auch von anderen sein kann, `behalten` sagt, warum sie besser im selben Gespräch weitermacht. `von_hand`: Alles ist gesichert, aber
  `/clear` kann nur der Nutzer tippen. `laeuft`, dann `frisch` oder `gescheitert` mit dem Grund in `warum`. `weiter`: Sie machte im selben Gespräch weiter. `karte` ist die abgegebene, `naechste` die, zu der sie geweckt wird oder wurde, `zeit`
  und `tokens`, wann das war und wie voll ihr Kontext da war. `davor` ist das Gespräch von vorher, `null`, wenn es keines gibt.
- **`feierabend`** eines Büros ist der, der dort gerade läuft (8), sonst `null`; `vorbei`, seit wann alle weg sind. Nicht zu verwechseln mit `feierabend` ganz außen, der Ampel für den ganzen PC. `meeting` ist `null`, wenn keines verabredet war; `warum` nennt, woran es scheiterte.
- **`meeting`** in `team` ist der Vorschlag für den nächsten Feierabend (8). **`tagesabschluss`** ist der neueste, `null`, solange es keinen gibt. `fertig`: Alle sind gegangen, oder fertig, wenn niemand gehen sollte. `weiter` sind die Rollen, die bei „Weitermachen“ kämen: ohne die, die schon da sind. `modelle` nennt davon nur, wer mit dem Modell vom Abend käme statt mit dem seiner Rolle.
- **`heimweg`** sagt, ob die Sitzung enden kann, ohne dass etwas verloren geht (8), auch ohne Feierabend: `fehlt` nennt, was vorher noch fehlt, `unklar` Uncommittetes und Ungepushtes in ihrem Ordner, das auch von anderen sein kann. `uebergabe` ist `false`, wenn sie schon gearbeitet, aber nie übergeben hat.
  `von_hand`: Nur der Nutzer kann sie beenden. `geht`: Das Büro hat sie gerade darum gebeten, `warum`, weshalb sie trotzdem noch da ist. `stufe` und `bis` gibt es nur, solange der Feierabend für sie gilt. `haelt_auf` nennt, worauf nur der Nutzer antworten kann, `ueberfaellig` heißt, ihre Zeit ist um. `null`, wenn sie weg ist und kein Feierabend für sie gilt.
- **`nach_der_karte`** eines Büros ist, was der Nutzer dafür gewählt hat; unter `unter` Tokens macht sie im selben Gespräch weiter.
- **`modell`** einer Person ist, was laut Protokoll läuft, bei `weg`, was zuletzt lief. **`modelle`** eines Büros ist, was der Nutzer für den nächsten Start gewählt hat: `rollen` nur, wer etwas Eigenes hat, `alle` für die übrigen.
  `zuletzt` sind die Kennungen, die hier in den letzten Tagen antworteten, die neueste zuerst.
- **`rollen`** eines Büros sind die zur Auswahl (4), nie leer und schon geprüft: Diese nimmt der Server zum Starten an, dazu die der Vorlagen (8) und, solange das Büro keine eigenen Rollen hat, jede, die es überall erkennt (4). `aufgabe` ist der ganze Satz, `null`, wenn keiner da ist; den eingebauten kennt
  die Seite in ihrer Sprache. `tisch` ist der Platz der Rolle, `null`: Sie hat keinen eigenen. Die Kennungen heißen nach dem ersten Projekt und sagen nichts darüber, wer dort sitzt.
  `ausstattung` ist, was auf dem Tisch steht (2), `null`: nichts. `zuletzt` ist der letzte Tag, an dem sie jemand hatte, `null`, wenn das Büro keinen kennt. `ausgeblendet` ist `true`, wenn sie
  verborgen wäre, hätte sie nicht gerade jemand.
- **`rollen_ausgeblendet`** sind die übrigen, mit denselben Feldern außer `ausgeblendet`. Mit ihnen startet der Server niemanden, und sie haben keinen Tisch.
- **`renderplatz`** sagt, ob in diesem Büro ein Renderplatz steht (2).
- **`teams`** sind die festen Teams (8), das Standardteam zuerst. `mit` ist `null`, wenn gilt, was für die Rolle gewählt ist. Eine Rolle darin kann in `rollen` fehlen: ausgeblendet, gelöscht oder aus einem anderen Büro kopiert.
- **`vorlagen`** sind die eigenen Vorlagen für den ersten Auftrag (8), in der Reihenfolge des Speicherns. Die fertigen kennt nur die Seite. `rolle` kann wie bei `teams` in `rollen` fehlen.
- **`teamstart`** ist `null`, wenn gerade keines kommt und nichts mehr zu sagen ist. `laeuft` ist `true`, solange jemand `wartet` oder `startet`. `still`: gestartet, meldet sich aber noch nicht. `war_da`: war schon da oder kam ohne das Team. `grund` steht nur
  bei `gescheitert`; das wird auch, wer erst im Terminal scheitert. `neu_begonnen`: Das letzte Gespräch, das weitergehen sollte, gibt es nicht mehr. Ging alles gut, verschwindet der Eintrag nach 30 Sekunden, sonst mit „Fertig“.
- **`wandfarbe`** ist ein Name. Die Farbwerte für Tag und Abend stehen nur im Browser-Code; einen unbekannten Namen zeigt er als `salbei`.
- **`weg`:** Die Person hat einen Tisch, ihre Sitzung läuft aber nicht. So findet auch eine Nachricht an sie ihren Platz.
- **`last` eines Büros** ist die Summe seiner Personen. Personen, Büros und `andere_last` ergeben zusammen `rechner`; eine Sitzung ohne Büro steht unter `andere_last`.
- **`beitraege`** stehen in der Reihenfolge des Meetings, so wie sie bei seinem Ende am Board standen, nur die Änderung so, wie sie jetzt dasteht (6). `aenderung` ist leer, bis der Nutzer zugestimmt hat, so lange steht sie in `vorschlag`; `text` ist `null` bei „nichts Neues“. `person` ist `null`, wenn die Rolle gerade niemand hat.
  **`fuer_dich`** beginnt mit dem Ältesten, `aufgabe` ist eine Frage des Teams, die der Nutzer noch nicht beantwortet hat, `nummer` ist ihre Nummer am Board. `ideen` ist je Büro ein Eintrag für alle neuen, hinter den Fragen und vor den Warnungen, `mediathek` ebenso für alles Neue dort, hinter den Ideen. `regel` ist eine Änderung aus einem Meeting, über die noch niemand entschieden hat; steht darin `"entscheidet": "leitung"`, hat er es ihr überlassen (6) und kann ihr zuvorkommen. `arbeitsregel` ist eine, die die Leitung vorschlägt, `meeting` heißt, dass wieder eines fällig ist; alle stehen hinter den Fragen. Nur bei `regel` und `arbeitsregel` ist das Feld `regel` nicht `null`; bei `arbeitsregel` sind darin `meeting` und `gemessen` `null`.
- **Fällt eine Quelle aus,** bleibt ihre letzte Angabe stehen, `ok` ist `false`, `hinweis` sagt, was fehlt, und `zuletzt`, von wann die Angabe ist. Ist alles lesbar,
  sind beide `null`. `feierabend` ist sofort nicht mehr `bereit`, wenn Büros, Personen, Last, Team oder Git ausfallen, noch nicht gelesen oder nur teilweise lesbar
  sind; Verbrauch, Limit, Warnungen, Helfer und Board halten es nicht auf.
- **Die Quelle „Verlauf“** sagt, ob das Büro mitschreiben kann (3.8). Sie steht erst da, wenn es zum ersten Mal geschrieben hat, und in der Vorführung nie. Das Feierabend-Licht hält sie nicht auf.
- **`fuer_dich`** hat `buero` `null`, wenn eine Warnung den ganzen PC betrifft (Limit, zu viele Sitzungen zugleich). Die `id` bleibt gleich, solange es dieselbe Sache ist: Daran erkennt die Seite, was neu ist. Eine Frage ist dieselbe, solange ihre Nummer gleich bleibt.
  `vorschlag` ist eine vorbereitete Nachricht, `null` bei allem, wo es nichts zu schreiben gibt. `an` sagt, für wen: `person` zum „Anstupsen“, `leitung` für die Leitung von `buero`; ohne `vorschlag` ist es `null`.

`GET /api/personen/<id>/texte/<id>` liefert mit `{"text": "…"}` einen Text ganz: eine Nachricht, eine eigene aus `post` oder den Titel eines Commits, je mit der `id` aus dem Stand dieser Person. Die Seite
holt ihn erst, wenn der Nutzer ihn aufklappt. Er steht im Speicher, kein Protokoll wird dafür gelesen. 404: nicht mehr zu finden, etwa weil inzwischen acht neuere kamen oder das Büro neu gestartet ist.

`GET /api/helfer/<id>` liefert zu einem Helfer aus dem Stand alles, was das Büro weiß: dieselben Felder, dazu den ganzen Auftrag, das Ergebnis (leer, solange er arbeitet), Modell und Ordner. Dafür wird nichts gelesen. 404: Das Büro kennt ihn nicht mehr.

```json
{"id": "…", "art": "codex | unteragent", "name": "Codex", "auftrag": "…", "stand": "arbeitet | fertig | gescheitert | abgebrochen",
 "taetigkeit": "liest | schreibt | fuehrt_aus | denkt | nichts", "satz": "…", "seit": "…", "beendet": "…", "tokens": 0,
 "ganzer_auftrag": "…", "ergebnis": "…", "modell": {"kennung": "gpt-5.6-codex", "aufwand": "high"}, "ordner": "…"}
```

`GET /api/last` liefert die Last der letzten Stunde für die Ansicht „Last“, das Älteste zuerst. Alle 15 Sekunden steht darin ein Augenblick, je der Mittelwert der Messungen dieser Zeit:

```json
{"momente": [{
  "zeit": "2026-12-28T09:12:15+01:00",
  "rechner": {"cpu": 31, "ram_mb": 24000, "gpu": 55, "vram_mb": 6000},
  "personen": {"<person>": {"cpu": 12, "ram_mb": 2100, "gpu": 40, "vram_mb": 900, "programme": []}},
  "andere_last": []
}]}
```

- Jede Last darin ist aufgebaut wie im Stand, mit `programme`. `personen` und `andere_last` ergeben zusammen `rechner`. Wer nur einen Teil der 15 Sekunden da war, zählt für den Rest als 0.
- Wurde nichts gemessen, etwa weil der PC schlief, fehlt der Augenblick. Zugeordnet ist alles den Personen von jetzt: Was eine Person vor `/clear` brauchte, steht auch unter ihr.
- Die Stunde steht nur im Speicher und beginnt mit jedem Start neu. Was länger bleibt, steht in 3.8.

`GET /api/personen/<id>/gespraech` liefert das Neueste aus dem Gespräch des Nutzers mit dieser Sitzung, bei Bedarf aus ihrem Protokoll gelesen und nirgends gespeichert:

```json
{
  "teile": [{
    "id": "…", "art": "du | sitzung | schritte | frage | abgebrochen | fehler | neubeginn",
    "zeit": "2026-12-28T09:12:15+01:00", "bis": "2026-12-28T09:15:20+01:00", "text": "…", "anzahl": 12
  }],
  "aelter": "…", "neuer": "…", "von_vorn": false
}
```

- **`teile`** beginnt mit dem Ältesten. `du` ist, was der Nutzer schrieb, im Terminal oder im Büro (dann ohne Kennwort und Pfade, `anzahl` sagt, wie viel daran hing). `sitzung` ist ein Text der Sitzung; eine Antwort besteht oft aus mehreren.
  `schritte` zählt die Werkzeuge dazwischen in `anzahl`, von `zeit` bis `bis`. `frage` ist eine Rückfrage mit allen ihren Fragen, ohne die Antworten zur Auswahl, `abgebrochen` Esc, `fehler` ein abgerissener Zug mit dem Grund, `neubeginn` die Stelle von `/clear`, ohne `zeit`.
- Was andere Sitzungen schreiben und was Helfer sagen, steht nicht darin.
- **`aelter`** und **`neuer`** sind Stellen: `?vor=<aelter>` liefert, was davor steht, `?nach=<neuer>`, was seitdem dazukam. `aelter` ist `null`, wenn nichts mehr davor steht, und immer bei `?nach=`. Zwei Gruppen `schritte` hintereinander sind eine, auch über zwei Antworten hinweg.
- **`von_vorn`** heißt, dass die Stelle nicht mehr passt, etwa nach `/clear`: Diese Teile treten an die Stelle aller bisherigen.
- Eine Seite hat höchstens so viele Teile, wie in 8 MB des Protokolls stehen, manchmal also keine und trotzdem ein `aelter`.
- `text` ist, was jemand schrieb, unverändert und nie HTML. 404: Die Person ist nicht mehr da. 503: Das Protokoll ist gerade nicht zu lesen.

`GET /api/verlauf?tag=2026-12-27` liefert einen Tag für den Tagesverlauf (11), alle Büros in der Reihenfolge des Stands:

```json
{
  "tag": "2026-12-27", "von": "2026-12-27T00:00:00+01:00", "bis": "2026-12-28T00:00:00+01:00", "erster_tag": "2026-12-01",
  "aufgezeichnet": [{"von": "…", "bis": "…"}],
  "bueros": [{
    "id": "…",
    "personen": [{"id": "…", "zeiten": [{"zustand": "arbeitet | wartet_auf_dich | hold | frei", "von": "…", "bis": "…"}]}],
    "marken": [
      {"art": "commit | zusammenfassung | meeting", "zeit": "…", "person": "…", "text": "…"},
      {"art": "nachricht", "id": "…", "zeit": "…", "von": "…", "an": "…", "text": "…", "gekuerzt": true}
    ]
  }],
  "namen": {"<person>": "Weiter am Spiel"}
}
```

- `aufgezeichnet` sagt, wann das Büro lief. Außerhalb davon weiß niemand, was geschah; Commits stehen trotzdem da, wenn das Büro sie später am selben Tag sah. `erster_tag` ist `null`, solange noch gar nichts da ist.
- Wer nicht da war (`weg`), hat in dieser Zeit keinen Eintrag. `text` einer `zusammenfassung` ist ihre Nummer, die wievielte es war. 422: diesen Tag gibt es nicht.

- Bei einer `nachricht` ist `text` höchstens 140 Zeichen lang, in einer Zeile. `gekuerzt` heißt, es fehlt etwas davon; war sie kurz, fehlen nur ihre Zeilenumbrüche.

`GET /api/bueros/<id>/tagesabschluss` liefert den neuesten Tagesabschluss (8), mit `?tag=2026-12-28` den von diesem Tag. 503: Die Datei ist gerade nicht zu lesen.

```json
{"tage": ["2026-12-27", "2026-12-28"],
 "abschluss": {"tag": "2026-12-28", "seit": "…", "stand": "…", "fertig": true,
   "geschafft": [{"zeit": "…", "text": "Förderband vom Kai zur Halle", "wer": "Industrie"}],
   "weiter": [{"person": "…", "name": "…", "rolle": "Spiel", "aufgabe": "13 Leuchtturm", "schritt": "…", "uebergabe": "…", "fehlt": false}],
   "fragen": ["…"], "meeting": {"stufe": "gehalten", "aenderung": "…", "warum": null},
   "pc_kann_aus": true, "laeuft": ["…"], "verbrauch": 31855400}}
```

Unbekannt ist `null`: `geschafft` und `verbrauch`, wenn der Verlauf nicht zu lesen war, `schritt`, wenn in der Übergabe keiner steht, `uebergabe`, wenn es keine gibt, `meeting`, wenn keines verabredet war. `fehlt`: Die Übergabe von diesem Abend fehlt; `schritt` ist dann aus einer älteren.

`GET /api/verlauf/nachrichten/<id>` liefert mit `{"text": "…"}` eine Nachricht ganz, mit der `id` aus einem Tag oder einer Suche. Steht sie noch bei einer Person im Speicher, kommt sie von dort, sonst aus dem Protokoll dessen, der sie schrieb,
bei Nachrichten des Nutzers aus dem des Empfängers. Das Büro sucht die Stelle durch Halbieren nach der Zeit und liest höchstens 32 MB je Sitzung. Es merkt sich nichts davon. 404: nicht mehr zu finden, etwa weil Claude Code
das Protokoll gelöscht hat. 503: `verlauf.db` oder das Protokoll ist gerade nicht zu lesen.

`GET /api/verlauf/suche?wort=…` durchsucht Nachrichten und Commits aller Tage. Jedes Wort muss vorkommen, groß oder klein. Höchstens 100 Treffer, der neueste zuerst; `mehr` heißt, es gäbe noch ältere. 422: über 200 Zeichen.

```json
{"treffer": [{"buero": "…", "art": "commit", "zeit": "…", "person": "…", "text": "…"}], "mehr": false, "namen": {"<person>": "Weiter am Spiel"}}
```

`GET /api/abwesenheit?seit=2026-12-28T12:22:00%2B01:00` liefert, was seitdem geschah, für „Während du weg warst“:

```json
{
  "seit": "2026-12-28T12:22:00+01:00", "bis": "2026-12-28T15:02:00+01:00",
  "fertig": [{"buero": "…", "person": "…", "titel": "…", "zeit": "…"}],
  "fragen": [{"art": "frage | freigabe | aufgabe", "buero": "…", "person": "…", "text": "…", "seit": "…"}],
  "warnungen": [{"buero": "…", "person": "…", "text": "…", "zeit": "…", "vorbei": true}],
  "verbrauch": {"gewichtet": 0, "antworten": 0}, "namen": {"<person>": "Weiter am Spiel"}
}
```

- `fragen` sind nur die, die noch offen sind, `warnungen` auch erledigte: Bei `vorbei` steht sie nicht mehr in „Für dich“, weil ihr Anlass vorbei ist oder der Nutzer sie verstanden hat. `verbrauch` ist `null`, solange das Kassenbuch eines Büros noch nicht gelesen ist. 422: `seit` ohne Zeitzone.
- Tag, Suche und Abwesenheit: `namen` nennt auch, wer inzwischen gegangen ist. 503, wenn `verlauf.db` nicht lesbar ist, mit einem Satz in `detail`.

Ereignisse haben `art`, `buero` und `zeit`: `nachricht` (`von`, `an`, `text` mit höchstens 140 Zeichen, `anhaenge`; `von` ist `du`, wenn der Nutzer schreibt), `kommt` und `geht`
(`person`), `fertig` (`person`, `titel`), `meeting_beginnt`. Personen stehen darin mit ihrer `id`. Vor Ereignissen kommt immer der Stand, in dem sie schon
gelten. Wer nicht zusieht, bekommt sie nicht nachgeliefert.

- Wer schon da ist, wenn das Büro startet oder eröffnet wird, „kommt“ nicht. `/clear` und Umbenennen sind weder Kommen noch Gehen.
- Eine `nachricht` steht beim Büro des Absenders. Der Empfänger kann in einem anderen sitzen oder `weg` sein, dann findet ihn sein Name. Meint sie alle, einen
  Helfer, niemanden im Stand oder nicht genau eine Person, gibt es kein Ereignis.
- Schreibt der Nutzer aus dem Büro, gibt es die `nachricht` erst, wenn sie zugestellt ist, je Empfänger eine.
- `meeting_beginnt` kommt, wenn das Ergebnis eines Meetings am Board steht, höchstens einmal je Runde. Was beim Start schon da ist, zählt nicht, und was aus `RUECKBLICK.md` übernommen wird, auch nicht. Ein Ende gibt es nicht als Ereignis: Vorgespielt wird auf der Seite, und nur sie weiß, wann es vorbei ist.
- Wer geht und den Tisch im selben Augenblick verliert, steht noch in dem einen Stand vor `geht`, mit `tisch` `null`.

`POST /api/bueros/<id>/zustellen` mit `{"an": true, "zugleich": 4, "woche": 90}` stellt „Nächste Aufgabe von selbst“ (8) ein; was fehlt, bleibt, wie es ist. `zugleich` geht von 1 bis 20, `woche` von 1 bis 100. Der Feierabend (`…/feierabend`) lässt es ruhen,
`…/zustellen/weiter` hebt das auf. Antwort 204. 404: Das Büro gibt es nicht. 503: Es ließ sich nicht speichern, dann gilt, was vorher galt. `POST /api/personen/<id>/naechste-karte` gibt ihr die nächste Karte und antwortet mit
`{"nummer": 18}`. 404: Die Person ist nicht mehr da. 409: Sie ist nicht frei, oder am Board liegt nichts für sie. 503: Das Board ist nicht zu beschreiben.
`POST /api/bueros/<id>/mitpruefen` mit `{"rolle": "Grafik", "an": false}` bestimmt, ob diese Rolle mitprüft, wenn der Tester nicht kann. Antwort 204. 404 und 503 wie bei `zustellen`. 409: Der Prüfer bekommt nie Karten.

`POST /api/personen/<id>/rolle` mit `{"rolle": "Grafik"}` setzt die Rolle, mit `null` ergibt sie sich wieder von selbst. Antwort 204, im Stand steht es nach höchstens zwei Sekunden. 404: Die Person ist nicht
mehr da. 422: leer oder länger als 40 Zeichen. 503: Es ließ sich nicht speichern und gilt nicht. In der Vorführung gilt die Wahl, bis das Programm endet.

**Büros** (Abschnitt 10). Der Stand zeigt eine Änderung sofort. Jede Absage nennt in `detail` einen ganzen Satz für den Nutzer.

| Weg | Antwort |
| --- | --- |
| `GET /api/ordner` | `{"dialog": true, "zuletzt": [{"ordner": "…", "name": "…", "zeit": "…"}]}`: ob es den Ordnerdialog gibt, und bis zu sechs vorhandene Ordner ohne Büro, der neueste zuerst |
| `GET /api/erster-start` | `{"offen": true, "claude": {"da": true, "anmeldung": "fehlt"}, "system": "windows", "liest": "…", "speichert": "…", "vorfuehrung": true}`: ob es der erste Start ist (12.2), und was die Seite dann zeigt. `anmeldung` ist `da`, `fehlt` oder `unklar`, `system` `windows` oder `linux`; `liest` und `speichert` sind Ordner |
| `POST /api/vorfuehrung` | startet die Vorführung nebenher, in der Sprache der Seite: `{"adresse": "http://127.0.0.1:…/"}`, dieselbe, wenn sie schon läuft; 503: Sie startet nicht; 404: Hier gibt es keine |
| `POST /api/ordner/waehlen` | zeigt den Dialog und wartet auf den Nutzer: `{"ordner": "…"}`, `null` bei „Abbrechen“; 409: Er ist schon offen; 404: Hier gibt es keinen |
| `POST /api/bueros` mit `{"ordner": "…"}` | `{"id": "…"}`, auch wenn der Ordner schon ein Büro ist; 422: kein ganzer Pfad, nicht da oder in WSL |
| `POST /api/bueros/<id>/name` mit `{"name": "…"}` | 204; leer heißt wieder wie der Ordner; 422: über 80 Zeichen |
| `POST /api/bueros/<id>/modell` mit `{"rolle": "Spiel", "modell": "sonnet", "aufwand": "medium"}` | 204; `rolle` `null` heißt: für alle im Büro; 422: Modell oder Stufe gibt es nicht |
| `POST /api/bueros/<id>/ausstattung` mit `{"rolle": "Musik", "ausstattung": "ton"}` | 204; `ausstattung` `null` heißt: nichts auf dem Tisch; gilt nur für eigene Rollen (2). 422: Die Ausstattung gibt es nicht |
| `POST /api/bueros/<id>/nach-der-karte` mit `{"art": "aus", "unter": 80000}`, sonst `"fragen"` oder `"von_selbst"` | 204; 422: eine andere Art oder nicht zwischen 0 und 1.000.000 |
| `POST /api/bueros/<id>/schliessen` | 204 |

404: Das Büro gibt es nicht. 503: Es ließ sich nicht speichern und gilt nicht. In der Vorführung gelten Änderungen, bis das Programm endet, und der Dialog „wählt“ den ersten Vorschlag.

**Board** (3.9). `GET /api/bueros/<id>/board` liefert Karten und Fragen ohne Beschreibung, Dateien, Kommentare und Verlauf, je Spalte von oben nach unten, mit `?ausgeblendet=true` auch die ausgeblendeten:

```json
{
  "aenderung": 57,
  "karten": [{
    "nummer": 12, "titel": "Der Kran hält die Kiste", "fertig_wenn": "…", "spalte": "ideen | als_naechstes | in_arbeit | pruefen | fertig", "platz": 0,
    "prioritaet": "dringend | hoch | normal | niedrig", "fuer": {"name": "Spiel", "person": null},
    "hat": {"id": "…", "name": "Kevin", "rolle": "Spiel"}, "gebaut_von": [{"id": "…", "name": "Kevin", "rolle": "Spiel"}],
    "braucht": [11], "wartet_auf": [11], "nur_bei": [{"nummer": 11, "antworten": ["Ja"], "stand": "offen | frei | andere_antwort | eigene_worte | ausgeblendet | keine_frage", "antwort": "…"}],
    "abgegeben": {"commit": "9f3c1e07…", "branch": "agent/karte-12", "stand": "offen | konflikt | im_hauptbranch | kommt_nicht | unbekannt", "dateien": ["game/hafen/kran.gd"]},
    "ohne_dateien": false, "wieder_offen": 1, "war_fertig": 1, "fassung": 2, "bisher": "5a", "ausgeblendet": false, "entschieden": "spaeter | nein | zurueckgestellt", "zurueckgestellt_weil": "…", "auftrag": 2
  }],
  "fragen": [{
    "nummer": 11, "frage": "Bei Sturm offen?", "hintergrund": "…", "antworten": ["Ja", "Nein"], "empfehlung": "Ja", "karte": 12,
    "von": {"id": "…", "name": "Kevin", "rolle": "Spiel"}, "gefragt": "…", "antwort": "…", "beantwortet": "…",
    "fassung": 1, "bisher": "F1", "ausgeblendet": false, "dateien": ["art/kran.webp"],
    "fuer": "Grafik", "geht_an": "Grafik", "zustellung": {"stand": "wartet | unterwegs | zugestellt | nicht_zustellbar | nur_am_board", "an": "Grafik", "zeit": "…"},
    "medien": [{"id": "…", "name": "kran.webp", "art": "bild | klang | film", "geaendert": "…", "geschrieben": ["art/kran.webp"], "neuer": false, "fehlt": false}]
  }],
  "wissen": [{
    "nummer": 13, "art": "entscheidung | technik | stolperfalle", "titel": "Bei Sturm offen?", "text": "Ja", "grund": "…", "beleg": "…", "fuer": ["Spiel"],
    "von": {"id": "…", "name": "Kevin", "rolle": "Spiel"}, "zeit": "…", "frage": 11, "vorschlag": false, "ueberholt": false, "ersetzt_durch": 14, "pruefen_ab": "…", "ausgeblendet": false
  }],
  "beitraege": [{
    "nummer": 5, "art": "jetzt | technik | stolperfalle | ablauf", "text": "…", "beleg": "…", "fuer": ["Grafik"],
    "von": {"id": "…", "name": "Kevin", "rolle": "Spiel"}, "zeit": "…",
    "auch": [{"wer": {"id": "…", "name": "Kai", "rolle": "Industrie"}, "zeit": "…", "text": "…", "beleg": "…"}],
    "ausgang": "wartet | vorgemerkt | beschlossen | verteilt | geschlossen", "bekamen": [{"wer": {"id": "…", "name": "Grafik", "rolle": "Grafik"}, "zeit": "…"}],
    "wissen": 13, "geschlossen": {"wer": {"id": "…", "name": "Leitung", "rolle": "Leitung"}, "zeit": "…", "grund": "…"}
  }],
  "auftraege": [{
    "nummer": 2, "text": "…", "zeit": "…", "stand": "neu | laeuft | fertig", "karten": [12, 14], "fertig": 1, "wartet_auf_dich": [11], "aufgeteilt": "…", "ausgeblendet": false
  }]
}
```

`GET /api/bueros/<id>/board/suche?wort=…` liefert die Karten, an denen jedes Wort steht, jede einmal, nach Nummer und ohne ausgeblendete. 422: über 200 Zeichen.

```json
{
  "treffer": [{
    "nummer": 12,
    "stellen": [{"feld": "fertig_wenn | beschreibung | dateien | nutzen | erster_schritt | uebergabe | kommentar", "text": "… die dritte Kiste …", "wer": {"id": "…", "name": "Tester", "rolle": "Tester"}, "kommentar": 0}]
  }]
}
```

`stellen` nennt so wenige, dass jedes Wort zu sehen ist, das nicht in Nummer oder Titel steht; stehen alle dort, ist es leer. Dasselbe Feld kommt zweimal vor, wenn ein Ausschnitt nicht alle zeigt. `wer` haben nur Kommentar und Übergabe, `kommentar` ist die Stelle in `kommentare` der Karte, ab 0. Fragen durchsucht die Seite selbst, sie hat alle ihre Texte.

`GET /api/bueros/<id>/karten/<nr>` liefert eine Karte ganz, auch eine ausgeblendete:

```json
{
  "nummer": 12, "titel": "Der Kran hält die Kiste", "fertig_wenn": "…", "spalte": "ideen | als_naechstes | in_arbeit | pruefen | fertig", "platz": 0,
  "prioritaet": "dringend | hoch | normal | niedrig", "fuer": {"name": "Spiel", "person": null},
  "hat": {"id": "…", "name": "Kevin", "rolle": "Spiel"}, "gebaut_von": [{"id": "…", "name": "Kevin", "rolle": "Spiel"}],
  "braucht": [11], "wartet_auf": [11], "nur_bei": [{"nummer": 11, "antworten": ["Ja"], "stand": "offen | frei | andere_antwort | eigene_worte | ausgeblendet | keine_frage", "antwort": "…"}],
  "abgegeben": {"commit": "9f3c1e07…", "branch": "agent/karte-12", "stand": "offen | konflikt | im_hauptbranch | kommt_nicht | unbekannt", "dateien": ["game/hafen/kran.gd"]},
  "ohne_dateien": false, "wieder_offen": 1, "war_fertig": 1, "fassung": 2, "bisher": "5a", "ausgeblendet": false, "entschieden": "spaeter | nein | zurueckgestellt", "zurueckgestellt_weil": "…", "auftrag": 2,
  "beschreibung": "…", "dateien": ["game/hafen/kran.gd"], "nutzen": "…", "aufwand": "klein | mittel | gross", "erster_schritt": "…",
  "fragen": [{
    "nummer": 11, "frage": "Bei Sturm offen?", "hintergrund": "…", "antworten": ["Ja", "Nein"], "empfehlung": "Ja", "karte": 12,
    "von": {"id": "…", "name": "Kevin", "rolle": "Spiel"}, "gefragt": "…", "antwort": "…", "beantwortet": "…",
    "fassung": 1, "bisher": "F1", "ausgeblendet": false, "dateien": ["art/kran.webp"],
    "fuer": "Grafik", "geht_an": "Grafik", "zustellung": {"stand": "wartet | unterwegs | zugestellt | nicht_zustellbar | nur_am_board", "an": "Grafik", "zeit": "…"},
    "medien": [{"id": "…", "name": "kran.webp", "art": "bild | klang | film", "geaendert": "…", "geschrieben": ["art/kran.webp"], "neuer": false, "fehlt": false}]
  }],
  "kommentare": [{"zeit": "…", "wer": {"id": "…", "name": "Tester", "rolle": "Tester"}, "text": "…", "dateien": ["art/kran.webp"],
    "medien": [{"id": "…", "name": "kran.webp", "art": "bild | klang | film", "geaendert": "…", "geschrieben": ["art/kran.webp"], "neuer": false, "fehlt": false}]}],
  "verlauf": [{
    "zeit": "…", "wer": {"id": "…", "name": "Tester", "rolle": "Tester"},
    "was": "angelegt | geaendert | eingeplant | zurueckgestellt | spaeter | abgelehnt | zurueckgenommen | geordnet | priorisiert | verteilt | genommen | zurueckgegeben | zum_pruefen | gut | wieder_offen | ausgeblendet | eingeblendet | uebergabe | weitergegeben | zugestellt | liegen_geblieben | zustellung_zurueckgenommen | pruefung_erledigt | an_leitung | dateien_belegt | dateien_frei | frei_geworden | freigabe_weg | freigabe_da | auftrag | wiederhergestellt | zusammengefuehrt | nicht_zusammengefuehrt | erneut_pruefen | hauptbranch",
    "text": "…", "vorher": {}, "dateien": ["art/kran.webp"],
    "medien": [{"id": "…", "name": "kran.webp", "art": "bild | klang | film", "geaendert": "…", "geschrieben": ["art/kran.webp"], "neuer": false, "fehlt": false}]
  }],
  "medien": [{"id": "…", "name": "kran.webp", "art": "bild | klang | film", "geaendert": "…", "geschrieben": ["art/kran.webp"], "neuer": false, "fehlt": false}]
}
```

- `medien` nennt die Bilder, Filme und Klänge aus dem Text daneben (3.9), bei der Karte aus ihren eigenen Texten und `dateien`. `geschrieben` ist, wie sie dort stehen, `neuer`: Die Datei änderte sich, seit das geschrieben wurde, bei der Karte, seit sich zuletzt einer dieser Texte änderte. `fehlt`: Es gibt sie nicht mehr. `art` sagt hier nur die Endung; ob sich ein GIF, WebP oder PNG bewegt, zeigt sich beim Öffnen. `dateien` an Frage, Kommentar und Verlauf hat jemand
  ausdrücklich genannt. Bei beantworteten Fragen in der Liste des Boards ist `medien` leer, in der Kopie zum Lesen fehlt es.
- `null` sind `fuer` (noch nicht verteilt) und seine `person` (jeder mit dieser Rolle), `hat` (niemand), `rolle` (hat keine, wie der Nutzer: Seine `id` und sein `name` sind `du`, die Seite nennt ihn in ihrer Sprache), `karte` (hängt an keiner), `antwort` und `beantwortet` (noch offen), `aufwand` (keiner genannt) und `entschieden` (keine Idee, oder der Nutzer hat noch nicht entschieden).
- Bei einer Frage ist `fuer` die Rolle, für die sie ausdrücklich ist, sonst `null`, und `geht_an`, wer die Antwort bekommt (8). `zustellung` ist `null`, solange es keine Antwort gibt, und bei allen von früher. `an` ist, wer sie hat, haben soll oder nicht bekommen kann,
  `zeit`, seit wann, `null`, solange sie bei niemandem ist. Bei `nicht_zustellbar` kann das Büro dieser Sitzung nicht schreiben, bei `nur_am_board` zog der Nutzer die Nachricht zurück oder kümmert sich selbst.
- `wissen` steht in der Reihenfolge der Nummern, auch Überholtes. `text`, `grund` und `beleg` sind leer, wenn sie fehlen, `fuer`, wenn der Eintrag für alle ist. `frage` ist `null`, wenn er aus keiner Antwort kommt, `ersetzt_durch`, solange ihn
  keiner ersetzt. Ab `pruefen_ab` soll ihn der Nutzer prüfen (3.9).
  `vorschlag`: Eine Sitzung meldete es, und der Nutzer hat es noch nicht bestätigt.
- `beitraege` (3.9) steht in der Reihenfolge ihrer eigenen Nummern, auch Erledigtes. `fuer` ist leer, wenn der Beitrag für alle ist, `wissen` seine Nummer dort, sonst `null`. `geschlossen` ist `null`, solange ihn niemand schloss.
- `auftraege` (3.9) steht in der Reihenfolge ihrer eigenen Nummern. `karten` sind die nicht ausgeblendeten daraus, `fertig` zählt darin die fertigen, `wartet_auf_dich` nennt Fragen und Ideen. `aufgeteilt` ist, womit die Leitung meldete, dass jeder Wunsch eine Karte hat, vorher `null`. `auftrag` an einer Karte ist seine Nummer, sonst `null`; im Verlauf steht unter `auftrag`, dass sie ihm zugeordnet wurde.
- `gebaut_von` nennt alle, die sie je in Arbeit hatten, zuletzt den Letzten. `wartet_auf` ist der Teil von `braucht`, der noch offen ist. `nur_bei` nennt je Frage die Antworten, die freigeben; `stand` sagt, was die Antwort des Nutzers dafür heißt, und `antwort` ist sie selbst, `null`, solange es keine gibt. `war_fertig` ist der Teil von `wieder_offen`, bei dem sie davor schon fertig war, bei den übrigen kam sie nur vom Prüfen zurück. `abgegeben` ist der Stand vom letzten Abgeben, `null`, wenn dabei kein Commit entstand; `commit` ist `null`, wenn Git da nicht antwortete, `branch`, wenn keiner ausgecheckt war. `dateien` sind die, in denen es einen Konflikt gibt. `text` im Verlauf ist der Grund, die Bemerkung oder der neue Wert, `vorher` je geändertem Feld der alte Text.
  Bei `hauptbranch` ist `text` der neue Wert von `stand`. Holte der Nutzer eine Sicherung zurück, steht in `text` bei `wiederhergestellt`, `ausgeblendet` und `geordnet`, von wann sie ist.

`GET /api/bueros/<id>/genannt/<datei>/stand` liefert, wie es um eine Datei aus `medien` gerade steht. 404: Der Server kennt die Kennung nicht, oder es gibt die Datei nicht mehr:

```json
{"eintrag": "…", "aufnehmen": false, "geaendert": "…"}
```

`eintrag` ist ihr Eintrag in der Mediathek, `null`, wenn sie dort fehlt; `aufnehmen`, ob sich ihr Ordner dazunehmen lässt. `POST …/genannt/<datei>/aufnehmen` tut das und liefert denselben Aufbau; 422, wenn es nicht geht. `GET …/genannt/<datei>` ist die Datei selbst, auch in Stücken (`Range`), `…/vorschau` ihr Vorschaubild als WebP, 422, wenn es keines gibt.

`GET /api/bueros/<id>/mediathek/eintraege/<id>/genannt` liefert, wo ein Eintrag der Mediathek am Board vorkommt, ohne Ausgeblendetes:

```json
{"karten": [{"nummer": 12, "titel": "Der Kran hält die Kiste"}], "fragen": [{"nummer": 11, "frage": "Bei Sturm offen?", "karte": 12}]}
```

`GET /api/bueros/<id>/karten/<nr>/commits` liefert die Commits, deren Titel die Karte nennt (3.9), das Neueste zuerst, aus dem Verlauf (3.8) und dem Stand, falls der Verlauf den neuesten noch nicht mitgeschrieben hat. 503, wenn `verlauf.db` nicht lesbar ist:

```json
{"commits": [{"art": "commit", "zeit": "…", "person": "…", "text": "Karte 12: Greifer hält die Kiste"}], "namen": {}}
```

`GET /api/bueros/<id>/karten/<nr>/zusammenfuehren` sagt, ob sich der Branch einer Karte zusammenführen lässt (3.4), und wie weit es ist. Es fragt nur diesen PC:

```json
{
  "branch": "karte-12-kran", "fehlt": "In karte-12-kran sind 2 Dateien nicht committet.", "seite": "https://…", "pruefbefehl": "scripts\\pruefen.cmd", "commit": "…",
  "lauf": {
    "branch": "karte-12-kran", "schritt": "holt | fuehrt_zusammen | prueft | prueft_haupt | pusht", "versuch": 1,
    "ergebnis": "fertig | hindernis | konflikt | rot | hauptbranch_rot | zeitlimit | bewegt | abgelehnt | geschuetzt | abgebrochen | stoerung",
    "satz": "…", "dateien": ["spiel/kran.gd"], "weitere": 0, "ausgabe": "…", "hauptordner": "Dein Hauptordner liegt zurück: …"
  }
}
```

- `branch` ist `null`, wenn keiner eindeutig dazugehört. Ist `fehlt` `null` und `branch` da, kann es losgehen. `seite` führt zum offenen Pull Request oder dorthin, wo er sich anlegen lässt. Mit `commit` ist die Karte zusammengeführt.
- `lauf` ist das laufende oder letzte Zusammenführen dieser Karte, seit das Büro läuft, sonst `null`. Läuft es, ist `ergebnis` `null`, danach ist es `schritt`. `dateien` nennt höchstens 20 mit Konflikt, `weitere` zählt den Rest. `hauptordner` sagt, warum er zurückliegt.
- `POST` auf dieselbe Adresse mit `{"trotzdem": false}` beginnt und antwortet gleich mit 204. 428: Es gibt keinen Prüfbefehl; die Seite fragt nach und schickt es mit `"trotzdem": true` noch einmal. 409: Es fehlt etwas, oder in diesem Büro läuft schon eines.
- `POST …/zusammenfuehren/abbrechen` bricht ab (204). 409: Es läuft nichts, oder der Push läuft schon.
- `POST /api/bueros/<id>/schlange/anhalten` und `…/schlange/weiter` halten die Merge-Schlange an und lassen sie weiterlaufen (204). 404: Das Büro gibt es nicht. 503: Es ließ sich nicht speichern.

Auf der Seite handelt immer der Nutzer. Alles hier ist `POST` unter `/api/bueros/<id>` und antwortet mit der ganzen Karte oder Frage, wie sie danach aussieht:

| Weg | Wirkung |
| --- | --- |
| `/karten` mit `{"titel": "…"}`, wahlweise `beschreibung`, `fertig_wenn`, `dateien`, `braucht`, `nur_bei` (`[{"nummer": 11, "antworten": ["Ja"]}]`), `nutzen`, `aufwand`, `erster_schritt`, `spalte`, `prioritaet`, `fuer` | legt eine Karte unter „Ideen“ oder „Als Nächstes“ an, 201 |
| `/karten/<nr>` mit `{"fassung": 2, "titel": "…"}` | ändert die Texte, die dabei sind: `titel`, `beschreibung`, `fertig_wenn`, `dateien`, `braucht`, `nur_bei`, `nutzen`, `aufwand` (leer: keiner), `erster_schritt` |
| `/karten/<nr>/verschieben` mit `{"spalte": "pruefen", "vor": 12, "nach": 14, "grund": "…"}` | ein Schritt in eine andere Spalte oder ein anderer Platz in derselben: vor Karte 12, sonst hinter Karte 14. Ans Ende geht es mit `nach` allein. Ohne beide, oder wenn keine von ihnen dort noch liegt, an den Platz, der ihr zusteht |
| `/karten/<nr>/weitergeben` mit `{"an": "<person>"}` | gibt eine verwaiste Karte (3.9) jemandem aus `zustellen.verwaist`, 204. 409: Sie hat inzwischen jemand, oder diese Person kann sie nicht bekommen |
| `/karten/<nr>/idee` mit `{"entscheidung": "machen", "satz": "…"}`, sonst `"spaeter"`, `"nein"` oder `"offen"` | entscheidet über eine Idee, `offen` nimmt es zurück. Antwort: `{"karte": …, "leitung": "benachrichtigt"}`, sonst `"keine"` (keine da), `"nicht_erreicht"` oder `null` (sie geht es nichts an). War es schon so, ändert sich nichts. 409: An der Karte arbeitet schon jemand |
| `/karten/<nr>/prioritaet` mit `{"prioritaet": "hoch"}` | |
| `/karten/<nr>/fuer` mit `{"fuer": {"name": "Spiel", "person": null}}` | verteilt sie, `null` nimmt es zurück. 409: Der Prüfer bekommt nie Karten, auch nicht beim Anlegen (8) |
| `/karten/<nr>/kommentare` mit `{"text": "…"}` | |
| `/karten/<nr>/ausblenden`, `…/einblenden`, `/fragen/<nr>/ausblenden`, `…/einblenden` | auch, wenn es schon so war |
| `/fragen/<nr>/antwort` mit `{"antwort": "…", "fassung": 1}`, wahlweise `"festhalten": true` und `grund` | mit `festhalten` wird daraus eine Entscheidung im Wissen, im selben Schritt |
| `/wissen` mit `{"art": "technik", "titel": "…"}`, wahlweise `text`, `beleg`, `fuer` (Rollen), `ersetzt` (Nummer) | legt einen Eintrag an, 201. Der ersetzte ist danach überholt |
| `/wissen/<nr>/ueberholt`, `/wissen/<nr>/gilt` | `gilt` zählt auch als gelesen; ein ersetzter gilt nicht wieder |
| `/beitraege` mit `{"art": "jetzt", "text": "…"}`, wahlweise `beleg`, `fuer` (Rollen) | meldet etwas (3.9): `{"neu": true, "wissen": null, "beitrag": {…}}`. `neu` ist `false`, wenn es schon jemand meldete; `beitrag` ist `null`, wenn es schon im Wissen steht und nie ein Beitrag war |
| `/beitraege/<nr>/schliessen` mit `{"grund": "…"}` | schließt ihn und antwortet mit dem Beitrag. 409: Er ist schon geschlossen. Zog der Nutzer den Hinweis zurück, ist `grund` leer |
| `/auftraege` mit `{"text": "…"}` | gibt etwas in Auftrag (3.9), 201: `{"auftrag": {…}, "leitung": "benachrichtigt"}`, sonst `"keine"` oder `"nicht_erreicht"` wie oben |
| `/auftraege/<nr>/ausblenden`, `…/einblenden` | zieht ihn zurück oder legt ihn ab, und holt ihn wieder. Antwort wie eben; `leitung` ist `null`, wenn es sie nichts angeht |
| `/wissen/uebernehmen` | holt, was in `BRETT.md` und unter „Entschieden“ in `AUFGABEN.md` steht und noch fehlt: `{"uebernommen": 3, "bleibt": ["…"]}`. `bleibt` nennt, was nicht hineinpasst. Die Dateien ändert es nicht |

Jede Absage nennt in `detail` einen ganzen Satz in der gewählten Sprache, geändert ist dann nichts. 404: Büro oder Nummer gibt es nicht. 409: Eine Regel spricht dagegen. Bei einer alten `fassung` steht die geltende als `karte` oder `frage` dabei.
422: Etwas fehlt oder ist zu lang. 503: Die Datenbank ist gesperrt, beschädigt oder von einem neueren Officorama. In der Vorführung gelten Änderungen, bis das Programm endet.

`GET /api/bueros/<id>/board/kopie?art=md` liefert die lesbare Kopie (3.10) als Datei zum Herunterladen, mit `art=json` ein Objekt mit `buero` (dem Namen), `karten`, `fragen`, `wissen`, `beitraege`, `auftraege`, `rollen` (je `name`, `aufgabe` und `frueher`, die früheren Namen), `arbeitsregeln` und `wiederkehrend`, jede Karte wie unter `karten/<nr>`, auch ausgeblendete, und jede Regel wie unter `regeln`, auch vorgeschlagene und frühere, mit ihrem `verlauf`. Der ist leer bei einer aus einem Meeting. `wiederkehrend` ist wie unten bei den wiederkehrenden Karten, ohne `offen`.

**Schlanke Sitzungen** (8). `GET /api/bueros/<id>/schlank` liefert, was eine Sitzung hier laden würde, was davon benutzt wurde und was an bleibt:

```json
{
  "an": false, "gewaehlt": false,
  "bleibt": {"plugins": ["…@synced"], "server": ["blender"], "skills": ["…"], "werkzeuge": ["helfer"]},
  "rollen": [{"rolle": "Grafik", "bleibt": {"plugins": ["…"], "server": ["blender"], "skills": ["…"], "werkzeuge": ["…"]}}],
  "vorhanden": [{"art": "plugins | server | skills | werkzeuge", "name": "…", "benutzt": 0}],
  "seit": "2026-12-22T00:00:00+01:00", "unlesbar": ["settings.json"],
  "vorschlag": {
    "bleibt": {"plugins": ["…@synced"], "server": ["blender"], "skills": ["…"], "werkzeuge": ["helfer"]},
    "rollen": [{"rolle": "Grafik", "bleibt": {"plugins": ["…"], "server": ["blender"], "skills": ["…"], "werkzeuge": ["…"]}}]
  }
}
```

- `bleibt` nennt je Art, was alle behalten, `rollen`, was eine Rolle zusätzlich behält. `gewaehlt` ist `false`, solange der Nutzer hier noch nie gespeichert hat. `vorschlag` ist aufgebaut wie `bleibt` und `rollen` und
  wie `seit` `null`, solange die Protokolle nicht alle gezählt sind oder hier noch niemand ein Werkzeug benutzt hat. `unlesbar`: Was in diesen Dateien steht, fehlt in `vorhanden` und bleibt an.
- `POST` auf denselben Pfad mit `{"an": true, "bleibt": {…}, "rollen": […]}` ersetzt die ganze Auswahl, 204. Es gilt ab dem nächsten Start. 404: Das Büro gibt es nicht mehr. 409: Sein Ordner ist nicht da. 422: Ein Name ist leer oder zu lang. 503: `einstellungen.json` ließ sich nicht schreiben.

**Mediathek** (3.11). `GET /api/bueros/<id>/mediathek` liest alles neu und liefert die Liste:

```json
{
  "stand": "3f0c…", "vollstaendig": true,
  "gruppen": [{
    "id": "…", "name": "units", "ordner": "assets/units", "dazu": false,
    "eintraege": [{
      "id": "…", "name": "rover", "art": "bild | sprite | klang | film", "ordner": "rover", "neben": "…", "groesse": 48213, "geaendert": "2026-12-28T10:00:00+01:00",
      "beschreibung": "…", "beschrieben": "2026-12-28T10:00:00+01:00",
      "dateien": [{"id": "…", "name": "body_color.png", "bogen": "body", "ebene": "color | shadow | team | glow", "variante": 1, "groesse": 40100, "geaendert": "2026-12-28T10:00:00+01:00"}],
      "stempel": "9a41…", "neu": "neu | geaendert",
      "urteil": {"art": "gefaellt | aendern", "text": "Die Räder dunkler", "stelle": {"datei": "…", "x": 120, "y": 40}, "zeit": "2026-12-28T10:05:00+01:00", "marke": "5d20…", "abgeschickt": "2026-12-28T10:06:00+01:00"}
    }]
  }],
  "ausgeblendet": [{"id": "…", "name": "output", "ordner": "output", "dazu": false}],
  "fehlt": [{"id": "…", "name": "Filme", "ordner": "D:/Filme", "dazu": true}]
}
```

- `ordner` eines Eintrags zählt ab dem Ordner seiner Gruppe und ist leer, wenn er direkt darin liegt. `neben` ist die Kennung des Eintrags, bei dem er steht (`gun_works` bei `gun_works_build`), sonst `null`. `beschreibung` ist die Kennung der JSON eines Sprites und `beschrieben`, wann sich zuletzt sie oder das ruhende Gebäude unter einer Arbeitsszene änderte, sonst
  `null`, ebenso `ebene` und `variante`. Die erste Datei zeigt am besten, was es ist.
- `art` ist auch bei einem bewegten GIF, WebP oder PNG `film`. Ein Vorschaubild gibt es davon trotzdem; ob eine Datei ein Bild ist, sagt ihre Endung.
- `stempel` steht für die Fassung des Eintrags und ändert sich mit jeder seiner Dateien. `neu` ist `null`, sobald der Nutzer ihn so gesehen hat, `urteil` ist `null`, solange es offen ist, und darin `abgeschickt`, solange es nur hier steht. `stelle` zählt in Bildpunkten dieser Datei von links oben. `marke` steht für genau dieses Urteil: Urteilt der Nutzer neu, ist sie eine andere; benennt jemand die Datei um, bleibt sie.
- `?stand=<stand>` fragt, ob sich seitdem etwas geändert hat: 204, wenn nicht, sonst die neue Liste. So liest das Büro nicht jedes Mal alles.

`GET /api/bueros/<id>/mediathek/eintraege/<id>` liefert, was erst nachgesehen werden muss:

```json
{
  "id": "…", "name": "rover", "art": "bild | sprite | klang | film", "gruppe": "…",
  "dateien": [{"id": "…", "pfad": "assets/units/rover/body_color.png", "breite": 512, "hoehe": 256, "dauer": 1.5}],
  "commit": {"id": "…", "titel": "Rover fährt jetzt in acht Richtungen", "zeit": "2026-12-28T10:00:00+01:00", "person": "…", "rolle": "Grafik"},
  "uncommittet": false, "quelle": "…", "lizenz": "CC0",
  "frueher": [{"art": "gefaellt | aendern", "text": "Die Räder dunkler", "stelle": {"datei": "…", "x": 120, "y": 40}, "zeit": "2026-12-28T10:05:00+01:00", "marke": "5d20…", "abgeschickt": "2026-12-28T10:06:00+01:00"}]
}
```

`frueher` sind Urteile über frühere Fassungen und solche, die der Nutzer nach dem Abschicken änderte, das neueste zuerst. `breite`, `hoehe`, `dauer` (Sekunden), `commit`, `person`, `rolle`, `quelle` und `lizenz` sind `null`, wenn das Büro es nicht weiß; ohne `person` und `rolle` war es das Team.

`GET /api/bueros/<id>/mediathek/eintraege/<id>/aufbau` liefert, wie ein Sprite aus seinen Bögen entsteht. Der Server hat die JSON gelesen und mit den Bildern verglichen; wie sie gepackt sind, muss die Seite nicht wissen:

```json
{
  "grund": "Die JSON daneben lässt sich nicht lesen, …", "hinweis": "„halle“ passt nicht zu den Zellen dieser Szene und fehlt darum darunter.",
  "boegen": [{
    "name": "walk", "grund": "body_color.png ist 480 × 300 Pixel groß. …",
    "ebenen": {"color": "…", "shadow": "…", "team": "…", "glow": "…"},
    "zelle": [196, 184], "fuss": [80, 124],
    "achsen": [{"name": "direction", "bilder": [0, 8, 16]}],
    "ablauf": {"bilder": [0, 1, 2], "fps": 17, "schleife": true},
    "bilder": [[[196, 0, 196, 184, 0, 0]]],
    "darueber": true,
    "szenen": {
      "leerlauf": [{"von": 0, "bilder": 8, "zustand": 1, "gewicht": 2.5, "wiederholen": true, "pause": [1.5, 3.5], "klaenge": [{"bild": 2, "name": "tor"}]}],
      "stufen": [{
        "ab": 0.1,
        "einstieg": {"von": 0, "bilder": 8, "zustand": 1, "gewicht": 2.5, "wiederholen": true, "pause": [1.5, 3.5], "klaenge": [{"bild": 2, "name": "tor"}]},
        "schleifen": [{"von": 0, "bilder": 8, "zustand": 1, "gewicht": 2.5, "wiederholen": true, "pause": [1.5, 3.5], "klaenge": [{"bild": 2, "name": "tor"}]}],
        "szenen": [{"von": 0, "bilder": 8, "zustand": 1, "gewicht": 2.5, "wiederholen": true, "pause": [1.5, 3.5], "klaenge": [{"bild": 2, "name": "tor"}]}],
        "einlagen": [{"von": 0, "bilder": 8, "zustand": 1, "gewicht": 2.5, "wiederholen": true, "pause": [1.5, 3.5], "klaenge": [{"bild": 2, "name": "tor"}]}]
      }],
      "zustaende": {
        "ebenen": {"color": "…", "shadow": "…", "team": "…", "glow": "…"}, "zelle": [48, 60], "fuss": [24, 50], "achsen": [],
        "ablauf": {"bilder": [0, 1, 2], "fps": 10, "schleife": false}, "bilder": [[[0, 0, 48, 60, 0, 0]]]
      }
    }
  }],
  "dateien": [{"id": "…", "name": "body_color.png", "bogen": "body", "ebene": "color | shadow | team | glow", "variante": 1, "groesse": 40100, "geaendert": "2026-12-28T10:00:00+01:00"}]
}
```

- `bilder` nennt je Nummer die Ausschnitte, je `x, y, w, h` im Bogen und die Lage `ox, oy` in der Zelle; keinen, wo nichts zu zeichnen ist. Welche Nummer dran ist, ergibt die Summe aus dem gewählten Wert jeder Achse und dem Bild im `ablauf`. Fehlt eine Nummer, ist dort auch nichts.
- `ebenen` sind Kennungen von Dateien. `ablauf` ist `null`, wenn sich nichts bewegt. Was still steht, kommt zuerst, das Unterste vorn, dann die Bewegungen, die in Schleife vor den einmaligen.
- `szenen` hat nur ein Bogen mit `clips` oder `stages`, sonst `null`. `von` zählt im `ablauf`, `ab` ist der Fortschritt von 0 bis 1, und die erste Schleife ist die gewöhnliche. `zustaende` ist der Bogen `state`, `zustand` die Stelle in seinem `ablauf`; beides `null`, wo es keinen gibt. `darueber` heißt: Er liegt
  über dem ruhenden Gebäude, auch wenn er selbst einen Schatten wirft. Das Gebäude heißt immer `idle`, seine Dateien stehen unter `dateien`. `hinweis` sagt, warum es fehlt, sonst `null`.
- `grund` sagt, warum sich ein Bogen nicht zusammensetzen lässt, sonst `null`. Oben steht er nur, wenn es für keinen geht. 404: Es ist kein Sprite.

`GET /api/bueros/<id>/mediathek/eintraege/<id>/fassungen` liefert, womit sich ein Eintrag vergleichen lässt. Mit `?datei=<id>` gilt das für diese eine Datei, ohne für ein ganzes Sprite:

```json
{
  "fassungen": [{
    "id": "…", "branch": "grafik/rover-blau", "datei": "…", "titel": "Rover fährt jetzt in acht Richtungen", "zeit": "2026-12-28T10:00:00+01:00", "person": "…", "rolle": "Grafik"
  }]
}
```

- Zuerst kommen die früheren, die neueste vorn, mit `branch` `null`; danach neuere aus offenen Branches. `titel`, `zeit`, `person` und `rolle` sind die des Commits, der sie zuletzt änderte. Was jetzt im Ordner liegt, fehlt. Ohne Git und in einem Ordner außerhalb des Projekts ist die Liste leer.
- `id` ist ein Commit und `datei` die Kennung der Datei dort; bei einem Sprite ist es die seiner JSON. 404: Den Eintrag oder die Datei gibt es nicht (mehr), oder ohne `datei` ist es kein Sprite.

`GET /api/bueros/<id>/mediathek/eintraege/<id>/fassungen/<commit>/aufbau` liefert das Sprite von damals wie `…/aufbau`; unter `dateien` stehen dann alle seine Dateien.

`GET /api/bueros/<id>/mediathek/regal` liefert, was im Raum zu sehen ist, ohne die ganze Liste. Gezählt sind Einträge, Sprites als Bilder, bewegte Bilder als Filme:

```json
{
  "bilder": 312, "klaenge": 60, "filme": 2,
  "neueste": [{"id": "…", "name": "rover", "art": "bild | sprite", "geaendert": "2026-12-28T10:00:00+01:00", "beschrieben": "2026-12-28T10:00:00+01:00", "datei": {"id": "…", "name": "body_color.png", "bogen": "body", "ebene": "color | shadow | team | glow", "variante": 1, "groesse": 40100, "geaendert": "2026-12-28T10:00:00+01:00"}}]
}
```

`neueste` sind höchstens drei Bilder, das neueste zuerst, mit der Datei, die am besten zeigt, was es ist. 204: Das lässt sich gerade nicht sagen (Büro oder Ordner weg, Git antwortet nicht). Danach hat der Nutzer nicht gefragt, also ist es kein Fehler.

`GET /api/bueros/<id>/mediathek/aufraeumen` liest den Code des Projekts und liefert, was aufzuräumen wäre. Bei einem großen Projekt dauert das Sekunden:

```json
{
  "vollstaendig": true, "code": true,
  "befunde": [{
    "id": "…", "art": "unbenutzt | doppelt | gross | unvollstaendig | ohne_herkunft", "name": "rover", "eintrag": "…",
    "dateien": ["assets/units/rover/body_color.png"], "gleich": [["assets/units/rover/body_color.png"]], "groesse": 40100, "ueblich": 9000,
    "fehlt": ["assets/units/rover/body_glow.png"], "genannt_in": ["assets/units/rover/rover.json"], "in_ordnung": false
  }]
}
```

- `code` ist `false`, wenn das Projekt keinen hat; dann fehlt „unbenutzt“. `eintrag` ist `null`, wenn es zu dem Fund keinen gibt. `groesse` ist bei „doppelt“, was die Kopien zu viel brauchen, `ueblich` nur bei „gross“ nicht `null`. `gleich` teilt nur bei „doppelt“ die `dateien` nach Inhalt, aus jeder Gruppe muss eine bleiben; sonst ist es leer. `fehlt` und `genannt_in` sind nur bei „unvollstaendig“ gefüllt.

| Aufruf unter `/api/bueros/<id>/mediathek` | Antwort |
| --- | --- |
| `GET /dateien/<id>` | die Datei selbst, auch in Stücken (`Range`), damit Klänge und Filme springen können; auch die JSON eines Sprites |
| `GET /dateien/<id>/vorschau` | das Vorschaubild als WebP |
| `GET /fassungen/<commit>/dateien/<id>` | eine Datei aus einer früheren Fassung oder einem Branch, auch in Stücken. Nur, was die Seite aus `…/fassungen` oder dem `aufbau` dazu kennt, sonst 404; ebenso über 500 MB |
| `GET /eintraege/<id>/vorschau` | ein Sprite zusammengesetzt, als WebP; lässt es sich nicht zusammensetzen, das Vorschaubild seiner ersten Datei |
| `POST /eintraege/<id>/zeigen` mit `{"datei": "<id>"}` | 204, öffnet den Explorer und markiert diese Datei des Eintrags darin |
| `POST /aufraeumen/<id>/in-ordnung`, `/wieder` | 204, nimmt einen Fund dauerhaft aus der Liste oder wieder hinein. Am Projekt ändert sich nichts |
| `POST /ordner` mit `{"ordner": "D:\\Filme"}` | 204, nimmt einen Ordner dazu, ganz geschrieben oder vom Projekt aus |
| `POST /gruppen/<id>/name` mit `{"name": "Einheiten"}` | 204; leer gilt wieder der Name des Ordners |
| `POST /gruppen/<id>/ausblenden`, `/einblenden` | 204 |
| `POST /gruppen/<id>/entfernen` | 204, nimmt einen dazugenommenen Ordner aus der Liste, dem Ordner geschieht nichts |
| `POST /gesehen` mit `{"eintraege": {"<id>": "<stempel>"}}` | 204; wer sich seit diesem Stempel geändert hat, bleibt neu |
| `POST /eintraege/<id>/urteil` mit `{"stempel": "…", "art": "gefaellt | aendern | offen", "text": "…", "stelle": {"datei": "…", "x": 120, "y": 40, "bild": "<PNG als Base64>"}}` | 204; `offen` nimmt es zurück, `text` (bis 2000 Zeichen) und `stelle` dürfen fehlen, bei `aendern` aber nicht beide. Ohne `bild` bleibt der Ausschnitt, der zu dieser Stelle schon gemerkt ist. 409: Die Datei ist nicht mehr die mit diesem Stempel |
| `POST /urteile/abschicken` mit `{"eintraege": {"<id>": "<marke>"}}` | `{"abgeschickt": ["<id>"], "offen": ["<id>"]}`; `offen` ist, was nicht hinausging, meist weil niemand zu erreichen war. 409: Eines ist nicht mehr offen, es gilt inzwischen ein anderes, die Leitung ging eben, oder das Büro kann ihr nicht schreiben. 503: Der Briefkasten ließ sich nicht beschreiben. Dann ging nichts hinaus |
| `POST /urteile/text`, ebenso | `{"text": "…", "person": "…"}`, dieselbe Nachricht zum Einfügen von Hand, ohne Ausschnitte; `person` ist `null`, wenn sie an mehrere ginge oder niemand da ist |
| `POST /urteile/abhaken`, ebenso | 204, gilt als abgeschickt: Der Nutzer hat genau diese selbst eingefügt. 409 wie beim Abschicken |

404: Büro, Eintrag, Datei, Gruppe oder Fund gibt es nicht (mehr), oder ein Ordner zum Entfernen wurde nie dazugenommen. 409: Der Ordner des Büros ist nicht da. 416: So lang ist die Datei nicht. 422: Davon gibt es kein Vorschaubild, der Ordner ist nicht da oder das Projekt selbst, oder es sind schon 20.
503: Git antwortet nicht, der Explorer ging nicht auf (in der Vorführung nie), oder `einstellungen.json` ließ sich nicht schreiben. In der Vorführung liegt, was Mondhafen zeigt, unter `vorfuehrung/medien`.

**Diagnose** (3.14). `GET /api/diagnose` liefert, was die Ansicht zeigt:

```json
{
  "zeit": "2026-12-28T10:00:00+01:00", "fassung": "v1.4.0",
  "claude": {"version": "2.2.0", "geprueft": "2.1.358", "neuer": true, "nachgesehen": true,
             "befunde": [{"teil": "zustaende | protokolle | tokens | hooks", "text": "Der Zustand „paused“ ist neu."}]},
  "verbrauch": {"cpu": 0.4, "ram_mb": 118, "seit": "2026-12-28T08:00:00+01:00"},
  "absturz": {"begonnen": "2026-12-27T09:00:00+01:00", "zeit": "2026-12-27T17:48:00+01:00", "art": "MemoryError", "stellen": ["officorama/last/application/meter.py:88"]},
  "quellen": [{"name": "Protokolle", "ok": true, "hinweis": "…", "gelesen": "2026-12-28T09:59:58+01:00", "dauer_ms": 12}],
  "fehler": [{"text": "Fehler in der Seite", "zuletzt": "2026-12-28T09:41:00+01:00", "anzahl": 1, "art": "TypeError", "stellen": ["panels/card.mjs:212:18"]}]
}
```

- `version` ist die neueste, die gerade läuft, `null`, wenn keine Sitzung sie nennt. `neuer` heißt: Mindestens eine Sitzung läuft mit einer neueren als `geprueft`. `nachgesehen` ist dann `false`, wenn keine davon in einem Büro sitzt. `absturz` ist `null`, wenn das vorige Mal gut endete, seine `zeit`, wenn sie niemand kennt.
  `gelesen` und `dauer_ms` sind `null`, solange die Quelle noch nie fertig las. In `stellen` steht zuerst, wo es geschah; `art` ist leer, wo es keine gibt.
- `GET /api/diagnose/bericht` liefert `{"text": "# Officorama, Diagnose\n…"}` in der Sprache der Oberfläche, als Markdown.
- `POST /api/diagnose/fehler` mit `{"art": "TypeError", "meldung": "…", "stapel": "…"}` schickt die Seite selbst, wenn in ihr etwas schiefging: 204. Die Meldung steht danach nur in `programm.log`, nie in der Ansicht oder im Bericht.

**Sicherung** (3.10). `GET /api/bueros/<id>/sicherungen` liefert, wie es steht und was es gibt, das Neueste zuerst:

```json
{
  "ordner": "C:\\…\\sicherungen", "gewaehlt": false, "selbes_laufwerk": true, "zuletzt": "2026-12-28T09:10:00+01:00", "hinweis": "…",
  "sicherungen": [{"name": "2026-12-28-091000-taeglich", "zeit": "2026-12-28T09:10:00+01:00", "anlass": "taeglich | aufbau | wiederherstellen | umstellen", "beiseite": false}],
  "kopie": false, "kopie_hinweis": "…"
}
```

- Alles außer `kopie` und `kopie_hinweis` gilt für alle Büros zusammen. `zuletzt` ist die letzte gute im gewählten Ordner, `null`, solange es dort keine gibt. `hinweis` sagt als Satzteil, warum die von heute fehlt, `kopie_hinweis`, warum im Projekt
  gerade nicht die Kopie des Büros liegt, sonst sind beide `null`. `beiseite`: Sie liegt im eigenen Ordner, obwohl der Nutzer einen anderen gewählt hat.

`GET /api/bueros/<id>/sicherungen/<name>` liefert, was sich ändert, wenn dieses Büro dorthin zurückgeht:

```json
{
  "name": "2026-12-28-091000-taeglich", "zeit": "2026-12-28T09:10:00+01:00", "anlass": "taeglich | aufbau | wiederherstellen | umstellen", "beiseite": false,
  "aenderung": 57,
  "aendert": [{
    "nummer": 12, "art": "karte | frage | wissen", "titel": "Der Kran hält die Kiste", "was": "aendert_sich | kommt_zurueck | wird_ausgeblendet | anderer_platz",
    "worin": ["texte | spalte | prioritaet | fuer | arbeit | entscheidung | antwort | gueltigkeit"], "von": "in_arbeit", "nach": "als_naechstes"
  }],
  "bleibt": [14],
  "verlauf": 3,
  "datei_gilt": false,
  "danach_leer": false,
  "bueros": [{"id": "…", "name": "Mondhafen", "karten": 11, "fragen": 1, "wissen": 4, "uebergaben": 2}]
}
```

- `titel` ist der von damals. `von` und `nach` gibt es nur, wenn die Karte die Spalte wechselt. `bleibt` nennt Nummern, die inzwischen etwas anderes sind (Karte statt Frage) und darum so bleiben. `verlauf` zählt Kommentare und Einträge im Verlauf, Meetings, Änderungen am Ablauf und Beiträge, die am Board fehlen und dazukommen. Beides gibt es nur, wenn `board.db` einmal weg war. `datei_gilt`: Damals galt noch `AUFGABEN.md` (3.13), danach hängt am Board nur, was damals schon daran hing, und sie lässt sich neu holen. `danach_leer`: Am Board ist danach keine Karte und keine Frage zu sehen.
- Ist `board.db` beschädigt oder weg, ist `aenderung` `null`, `aendert` leer, und `bueros` nennt, was je Büro zurückkommt, `uebergaben` sind die ohne Karte. Auch Büros, an deren Board nur Übergaben hängen, stehen darin; ist nichts beschädigt, ist `bueros` `null`. `name` ist `null`, wenn das Büro gerade nicht offen ist.

| Weg | Wirkung |
| --- | --- |
| `POST /api/bueros/<id>/sicherungen/<name>/wiederherstellen` mit `{"aenderung": 57}` aus der Vorschau | 204; 409: Am Board hat sich seitdem etwas geändert, geschehen ist nichts; 404: Diese Sicherung gibt es nicht mehr |
| `POST /api/sicherung/ordner` mit `{"ordner": "E:\\Sicherungen"}`, `null` für den voreingestellten | 204, die erste Sicherung darin ist dann versucht; 422: kein ganzer Pfad oder nicht da |
| `POST /api/bueros/<id>/kopie` mit `{"an": true}` | 204; beim Einschalten ist die Datei dann da; 409: Der Ordner des Büros ist gerade nicht da |

503: Es ging nicht, `detail` sagt warum: Platte voll, Sicherung oder Datenbank nicht lesbar, fremde `BOARD.md`, Einstellung nicht zu speichern. Geändert ist dann nichts. In der Vorführung liegt alles nur im Speicher.

**Zahlen** (7). `GET /api/bueros/<id>/ablauf` liefert alle fertigen Karten mit dem, was an ihnen gemessen ist, und die Änderungen am Ablauf, beides das Neueste zuerst. Ohne Board ist beides leer:

```json
{
  "karten": [{
    "nummer": 12, "titel": "Der Kran hält die Kiste", "genommen": "2026-12-28T09:10:00+01:00", "fertig": "2026-12-28T11:40:00+01:00",
    "werte": {"dauer": 9000, "als_naechstes": 600, "in_arbeit": 5400, "pruefen": 1800, "auf_dich": 0, "wieder_offen": 1, "nachrichten": 7, "verbrauch": 2150000, "gelesen": 48000}
  }],
  "aenderungen": [{
    "nummer": 3, "was": "Vor jeder Probe lädt der Tester denselben Spielstand", "von": {"id": "…", "name": "Prüfer", "rolle": "Prüfer"}, "seit": "2026-12-28T09:10:00+01:00",
    "mass": "dauer | als_naechstes | in_arbeit | pruefen | auf_dich | wieder_offen | nachrichten | verbrauch | gelesen", "gezaehlt": "Versuche", "je": "Probe", "genug": 5, "besser": "weniger | mehr",
    "vorher": {"faelle": 4, "schnitt": 4.0, "alle": {"faelle": 4, "schnitt": 4.0}}, "nachher": {"faelle": 5, "schnitt": 1.8, "alle": {"faelle": 6, "schnitt": 3.0}},
    "urteil": "geholfen | nicht_geholfen | nicht_messbar", "hinweise": ["Wenige Fälle, 4 vorher und 5 nachher: Das kann auch Zufall sein."],
    "notizen": [{"text": "Der Tester läuft mit einem anderen Modell.", "wer": {"id": "…", "name": "Prüfer", "rolle": "Prüfer"}, "zeit": "2026-12-28T09:10:00+01:00"}],
    "faelle": [{
      "id": 8, "seite": "vorher | nachher | mittendrin", "text": "Probe bei Sturm", "wert": 9, "zeit": "2026-12-28T09:10:00+01:00", "karte": 12,
      "zaehlt_nicht": {"grund": "Godot ist abgestürzt.", "wer": {"id": "…", "name": "Prüfer", "rolle": "Prüfer"}, "zeit": "2026-12-28T09:10:00+01:00"}
    }],
    "datei": {"rueckblick": 1, "gemessen_an": "doppelte Suchen", "vorher": "3", "nachher": "0", "urteil": "wirkt"},
    "regel": {"meeting": 3, "stand": "vorgeschlagen | gilt | fest | abgelehnt | verworfen", "fuer": ["Grafik"], "beitraege": [1, 4], "bewaehrt": 1, "entscheidet": "nutzer | leitung",
      "bekommen": [{"wer": {"id": "…", "name": "Spiel", "rolle": "Spiel"}, "zeit": "2026-12-28T09:10:00+01:00"}],
      "entschieden": {"wer": {"id": "…", "name": "Prüfer", "rolle": "Prüfer"}, "zeit": "2026-12-28T09:10:00+01:00", "grund": "…"}}
  }],
  "in_datei": 1
}
```

- Zeiten in `werte` sind Sekunden, `verbrauch` gewichtete, `gelesen` einfache Tokens. `null` heißt „nicht messbar“, nie 0. `mass` ist `null`, wenn jemand selbst zählt; dann sagen es `gezaehlt` und `je`. `faelle` und `schnitt` sind ohne das, was nicht zählt, `alle` mit allem.
- `karte` gibt es nur, wenn das Board selbst zählt, `datei` nur bei einer Zeile aus `PRUEFUNG.md`; dort ist `seit` `null`. `regel` gibt es nur bei einer Änderung aus einem Meeting; `bekommen` nennt, wer sie kennt, und `entschieden` ist `null`, solange sie wartet, `entscheidet` danach. `in_datei` ist, wie viele Meetings und Zeilen aus `RUECKBLICK.md` und `PRUEFUNG.md` am Board fehlen oder dort älter sind.

Jede Antwort auf die folgenden ist wieder das Ganze, wie es danach dasteht:

| Weg | Wirkung |
| --- | --- |
| `POST /api/bueros/<id>/ablauf` mit `{"was": "…", "mass": null, "gezaehlt": "Versuche", "je": "Probe", "genug": 5, "besser": "weniger", "vorher": [{"text": "Montag", "wert": 4}], "seit": null, "hinweis": ""}` | 201, legt eine Änderung an. Mit `mass` fallen `gezaehlt`, `je` und `vorher` weg; `seit` mit Zeitzone, `null`: ab jetzt |
| `POST …/ablauf/uebernehmen` | holt die Meetings aus `RUECKBLICK.md` und die Zeilen aus `PRUEFUNG.md`, ein zweites Mal ändert nichts |
| `POST …/ablauf/<nr>/faelle` mit `{"text": "Mittwoch", "wert": 2}` | trägt einen Fall seit der Änderung ein |
| `POST …/ablauf/<nr>/faelle/<fall>/zaehlt` mit `{"grund": "…"}` | nimmt ihn heraus, ohne Grund zählt er wieder |
| `POST …/ablauf/<nr>/hinweise` mit `{"text": "…"}` | schreibt dazu, was sich sonst geändert hat |
| `POST …/ablauf/<nr>/entscheidung` mit `{"art": "bestaetigen", "was": "", "fuer": null, "grund": ""}`, sonst `"ablehnen"` oder `"beenden"` | was der Nutzer zu einer Änderung aus einem Meeting sagt (6). `was` und `fuer` ändern sie beim Bestätigen, leer und `null` lassen sie, wie sie ist; `fuer: []` heißt „für alle“. 409: Darüber ist schon entschieden |

404: Büro, Änderung oder Fall gibt es nicht. 409: die Änderung oder der Fall steht schon da, oder hier zählt das Board selbst. 422: ohne Wert davor, eine Angabe fehlt oder ist zu lang, kein Urteil ab so wenigen oder
vielen Fällen, in der Zukunft, keine Zahl ab 0. 503: `board.db` nicht zu lesen. `detail` sagt es in einem Satz.

**Wiederkehrende Karten** (3.9). `GET /api/bueros/<id>/wiederkehrend` liefert alle, die ältesten zuerst:

```json
{
  "karten": [{
    "nummer": 1, "titel": "Abhängigkeiten prüfen", "beschreibung": "", "fertig_wenn": "", "rolle": "Tester", "prioritaet": "normal",
    "jeden": "tag | woche | monat", "tag": 1, "um": "08:00", "angehalten": false, "naechste": "2027-01-04", "karte": 12, "offen": false,
    "seit": "2026-12-28T09:10:00+01:00", "fassung": 1
  }]
}
```

- `nummer` zählt getrennt von den Karten, und keine wird noch einmal vergeben. `seit` und `fassung` nennt jede Änderung wieder: So ändert ein altes Fenster nie eine, die es noch gar nicht gezeigt hat. `rolle` ist `null`, wenn die Leitung sie verteilt. `tag` ist bei `woche` der Wochentag, Montag ist 1, bei `monat` der Tag im Monat, bei `tag` `null`. `naechste` ist der Tag, an dem die nächste fällig ist, `null`, solange sie angehalten ist. `karte` ist die letzte, die ans Board kam, und `offen` heißt, dass sie noch nicht fertig ist: Solange kommt keine neue.

Jede Antwort auf die folgenden ist wieder das Ganze, wie es danach dasteht:

| Weg | Wirkung |
| --- | --- |
| `POST /api/bueros/<id>/wiederkehrend` mit `{"titel": "…", "beschreibung": "", "fertig_wenn": "", "rolle": null, "prioritaet": "normal", "jeden": "woche", "tag": 1, "um": "08:00"}` | 201, die erste kommt, wenn der Zeitplan das nächste Mal dran ist |
| `POST …/wiederkehrend/<nr>` mit denselben Angaben, dazu `"seit": "…", "fassung": 1` | ändert sie. 409, auch bei den beiden folgenden: Sie hat sich inzwischen geändert, oder unter der Nummer steht eine andere |
| `POST …/wiederkehrend/<nr>/anhalten` mit `{"an": true, "seit": "…", "fassung": 1}` | hält sie an, `false` lässt sie weiterlaufen |
| `POST …/wiederkehrend/<nr>/entfernen` mit `{"seit": "…", "fassung": 1}` | Karten, die schon am Board hängen, bleiben |

404: Büro oder wiederkehrende Karte gibt es nicht. 409: Dieselbe gibt es mit diesem Zeitplan schon, es sind schon 30, oder sie wäre für den Prüfer. 422: kein Titel, eine Angabe zu lang, oder den Tag gibt es nicht. 503: `board.db` nicht zu lesen. `detail` sagt es in einem Satz.

**Arbeitsregeln** (6). `GET /api/bueros/<id>/regeln` liefert, was gilt, in der Reihenfolge des Nutzers, eigene und die aus Meetings, dazu was noch wartet und was nicht mehr gilt, beides mit denselben Angaben:

```json
{
  "regeln": [{
    "id": "r3", "nummer": 3, "text": "Jede Karte bekommt einen eigenen Branch.", "fuer": ["Spiel"], "von": {"id": "…", "name": "Leitung", "rolle": "Leitung"}, "seit": "2026-12-28T09:10:00+01:00",
    "stand": "gilt | fest", "meeting": 3, "fassung": 1, "entschieden": {"zeit": "2026-12-28T09:10:00+01:00", "grund": "…"}
  }],
  "vorschlaege": [{
    "id": "r4", "nummer": 4, "text": "…", "fuer": ["Spiel"], "von": {"id": "…", "name": "Leitung", "rolle": "Leitung"}, "seit": "2026-12-28T09:10:00+01:00",
    "stand": "vorgeschlagen", "meeting": null, "fassung": 1, "entschieden": null
  }],
  "frueher": [{
    "id": "r1", "nummer": 1, "text": "…", "fuer": ["Spiel"], "von": {"id": "…", "name": "Leitung", "rolle": "Leitung"}, "seit": "2026-12-28T09:10:00+01:00",
    "stand": "abgelehnt | verworfen", "meeting": null, "fassung": 2, "entschieden": {"zeit": "2026-12-28T09:10:00+01:00", "grund": "…"}
  }],
  "zu_viel_fuer": ["Grafik"]
}
```

- `id` beginnt mit `r` für eine eigene und mit `m` für eine aus einem Meeting; `nummer` zählt je Art. Nur eine eigene hat eine `fassung`, nur eine aus einem Meeting ein `meeting`. `fuer` leer: für alle. `zu_viel_fuer` nennt die Rollen, in deren Einstieg nicht alle passen.

Jede Antwort auf die folgenden ist wieder das Ganze, wie es danach dasteht:

| Weg | Wirkung |
| --- | --- |
| `POST /api/bueros/<id>/regeln` mit `{"text": "…", "fuer": ["Spiel"]}` | 201, die Regel gilt ab sofort |
| `POST …/regeln/<nr>` mit `{"text": "…", "fuer": [], "fassung": 1}` | ändert eine eigene. 409: Sie hat sich inzwischen geändert oder gilt nicht mehr |
| `POST …/regeln/ordnen` mit `{"reihenfolge": ["r3", "m1"]}` | Was darin fehlt, bleibt dahinter in seiner Folge |
| `POST …/regeln/<nr>/entscheidung` mit `{"art": "bestaetigen", "was": "", "fuer": null, "grund": ""}`, sonst `"ablehnen"` oder `"beenden"` | wie bei einer Änderung aus einem Meeting. Die beendet der Nutzer unter `…/ablauf/<nr>/entscheidung` |

`GET /api/bueros/<id>/regeln/<nr>/verlauf` liefert, was mit einer eigenen geschah, das Älteste zuerst:

```json
{"verlauf": [{
  "zeit": "2026-12-28T09:10:00+01:00", "wer": {"id": "du", "name": "du", "rolle": "Leitung"},
  "schritt": "angelegt | vorgeschlagen | geaendert | rolle_umbenannt | bestaetigt | abgelehnt | abgeschafft | zurueckgeholt",
  "vorher": {"text": "…", "fuer": ["Spiel"]}, "grund": "…"
}]}
```

`GET /api/bueros/<id>/regeldateien` liefert, was in den Dateien des Teams steht (3.13):

```json
{"pruefsumme": "3f9c…", "platz": 57, "absaetze": [{
  "id": "9a1b…", "text": "Nie direkt auf main pushen.",
  "stellen": [{"datei": "docs/team/ABLAUF.md", "ueberschriften": ["Ablauf", "Arbeiten"]}],
  "fuer": ["Spiel"], "angehakt": true,
  "regelt_buero": "rollen | board | uebergabe | meeting | zugleich | datei | offen | kommentar | durchgestrichen",
  "am_board": false, "am_board_fuer": [], "gesehen": false, "uebersehen": false
}], "ausserdem": {"datei": "docs/team/AUFGABEN.md", "kopf": true, "abschnitte": ["In Arbeit"]}}
```

`regelt_buero` ist `null`, wo nichts dagegen spricht. `gesehen`: Der Nutzer sah es beim letzten Mal schon. `uebersehen`: Er hat schon übernommen, und damals fehlte es in der Vorschau. `ausserdem`: was in `AUFGABEN.md` nicht nach einer Regel aussieht, im `kopf` vor dem ersten Abschnitt und in welchen Abschnitten; `null`, wenn nichts. `am_board_fuer`: für wen es am Board gilt, leer: für alle; nur mit `am_board`. `platz`: So viele Regeln passen noch ans Board. `POST` an dieselbe Adresse mit `{"pruefsumme": "3f9c…", "regeln": [{"text": "…", "fuer": []}]}` übernimmt genau diese und antwortet mit `{"neu": 11}`.
409: In den Dateien steht nichts oder inzwischen etwas anderes, oder der Ordner ist gerade nicht da. 422: zu viele, eine ohne Text oder eine zu lange; dann gilt keine. 503: Eine Datei ist nicht zu lesen.

404: Büro oder Regel gibt es nicht. 409: Diese Regel gibt es schon. 422: ohne Text oder zu lang. 503: `board.db` nicht zu lesen.

**Meeting** (6). `GET /api/bueros/<id>/meeting` liefert, was das letzte Meeting am Board kostete und ob sich die letzten drei lohnten. `letztes` ist `null` vor dem ersten, `bilanz` vor dem dritten. `verbrauch` in gewichteten Tokens ist `null`, solange `gemessen` es nicht ist, und wenn es sich nicht messen lässt; in `bilanz` ist es die Summe der messbaren. `seltener` ist der Rhythmus, den das Büro vorschlägt, sonst `null`:

```json
{
  "letztes": {"nummer": 3, "gemessen": true, "verbrauch": 346940},
  "bilanz": {
    "meetings": [1, 2, 3],
    "gemessen": true,
    "verbrauch": 788500,
    "nicht_messbar": 1,
    "geholfen": 0,
    "nicht_geholfen": 1,
    "offen": 1,
    "seltener": "woche | knopf"
  }
}
```

**Git-Ansicht** (3.4). `GET /api/bueros/<id>/git?anzahl=200` liefert die Branches und so viele Commits, das Neueste zuerst:

```json
{
  "haupt": {"name": "main", "letzter": {"id": "…", "titel": "…", "zeit": "…"}, "vor": 0, "hinter": 0, "ungepusht": 279, "hinter_origin": 0},
  "nicht_committet": 21,
  "branches": [{
    "name": "kran", "letzter": {"id": "…", "titel": "Greifer des Krans umgebaut", "zeit": "…"}, "vor": 2, "hinter": 5, "ungepusht": 1, "hinter_origin": 0,
    "person": "…", "wer": "Kevin", "stand": "arbeit | wartet | fertig", "da": true, "uebernommen": "ganz | inhaltlich",
    "worktree": {"name": "kran", "hauptordner": false, "fehlt": false}, "nicht_committet": 3,
    "zusammenfuehren": {"stand": "glatt | konflikt | unverwandt | unbekannt", "dateien": ["game/hafen/wasser.gd"], "weitere": 0},
    "aufholen": "moeglich | noetig", "karte": 12
  }],
  "commits": [{"id": "…", "titel": "…", "zeit": "…", "person": "…", "wer": "Spiel", "eltern": ["…"], "karte": 12, "spitzen": ["kran"]}],
  "mehr": true
}
```

- `haupt` ist `null`, wenn es weder `main` noch `master` gibt; dann sind auch `vor`, `hinter`, `uebernommen` und `zusammenfuehren` `null`. `nicht_committet` ganz oben gilt für den Hauptordner. `name` ist `null` bei einem Worktree ohne Branch.
- `ungepusht` ist `null`, wenn es kein `origin` gibt, `hinter_origin`, wenn es den Branch dort nicht gibt. `wer` ist der Name der Person oder ihre Rolle, `null` heißt: das Team. `zusammenfuehren` ist `null`, wenn schon alles im Hauptbranch ist.
- `aufholen` gilt gegen den neuesten Stand des Hauptbranches (3.4), `hinter` gegen den lokalen. Es ist `null`, wenn dem Branch nichts fehlt, gerade jemand an ihm arbeitet oder er nicht mehr in den Hauptbranch soll.
- `POST /api/bueros/<id>/git/aufholen` mit `{"branches": ["karte-8-anlegen"]}` stellt sie in die Reihe (3.4), eine leere Liste alle, bei denen es nötig ist. `POST …/aufholen/abbrechen` leert sie. Beide antworten 204. 409: Es gibt nichts aufzuholen. 503: Git ist gerade nicht lesbar. Wie weit die Reihe ist, steht im Stand unter `git.aufholen`: `wer` ist die Rolle oder die Gebetene, `grund` sagt, warum gerade niemand an ihn geht, beide können `null` sein; `karten` zählt, wie viele auf seine warten.
- `karte` ist die Nummer, die der Commit oder der Branch nennt. Ob es die Karte gibt, weiß das Board. `eltern` sind die Vorgänger, `spitzen` die Branches, die dort enden.

`GET /api/bueros/<id>/git/commits/<commit>` liefert, was ein Commit ändert. `dazu` und `weg` sind Zeilen, beide `null`, wenn es kein Text ist; `bild` heißt, dass es sich als Bild zeigen lässt:

```json
{
  "id": "…", "titel": "…", "zeit": "…", "person": "…", "wer": "Spiel", "eltern": ["…"], "text": "…",
  "dateien": [{"pfad": "game/hafen/kran.gd", "dazu": 4, "weg": 1, "bild": false}]
}
```

`GET /api/bueros/<id>/git/commits/<commit>/aenderung?datei=<pfad>` liefert `{"text": "@@ …", "gekuerzt": false}`, wie `git diff` es schreibt. `…/bild?datei=<pfad>` liefert das Bild selbst, wie es nach dem Commit aussieht. SVG gibt es so nicht, denn es kann Skripte enthalten; es ist Text und hat eine Änderung.
404: Diesen Commit gibt es nicht, er ändert die Datei nicht, oder das Bild gibt es danach nicht mehr. 503: Git ist gerade nicht lesbar, `detail` sagt warum.

**Pull Requests** (3.16). `GET /api/bueros/<id>/pull-requests` fragt den Dienst, wenn das Letzte älter als zwei Minuten ist, und wartet darauf höchstens 45 Sekunden:

```json
{
  "dienst": {"art": "github | forgejo", "server": "https://git.beispiel.de", "projekt": "hafen/mondhafen", "fest": true, "verschluesselt": true, "seite": "https://git.beispiel.de/hafen/mondhafen"},
  "verbunden": true, "bisher": "https://alt.beispiel.de", "token": true, "gelesen": "…", "problem": "…", "anmelden": false,
  "stand": {
    "offen": 7, "je": true, "hauptbranch": "main",
    "pull_requests": [{
      "nummer": 30, "titel": "…", "branch": "leuchtturm", "person": "…", "von": "hafenmeister", "seit": "…", "entwurf": false,
      "pruefungen": {"stand": "laeuft | gruen | rot | abgebrochen", "rot": ["Tests"]}, "konflikt": false,
      "freigabe": "erteilt | abgelehnt | steht_aus", "wartet_auf_dich": true, "seite": "…"
    }],
    "laeufe": [{"commit": "…", "satz": "…", "zeit": "…", "pruefungen": {"stand": "laeuft | gruen | rot | abgebrochen", "rot": ["Tests"]}, "seite": "…"}]
  }
}
```

- `dienst` ist `null`, wenn `origin` auf keinen Server zeigt. `fest`: `origin` nennt die Adresse der Webseite, sonst nur den Rechner. `bisher` steht da, wenn `origin` nicht mehr auf den bestätigten Server zeigt; dann ist `verbunden` `false`. `token` sagt nur, ob eins hinterlegt ist.
- `problem` ist ein Satz, warum es gerade nichts Neues gibt, `anmelden`, ob dafür die Anmeldung fehlt. `stand` ist dann der letzte und `gelesen` seine Zeit; beide `null`, solange nie etwas kam. `konflikt` `null`: Der Dienst weiß es noch nicht. `stand` in `pruefungen` ist `null`, wenn nichts geprüft wird, `freigabe`, wenn niemand gefragt ist.
- `POST /api/bueros/<id>/verbindung` mit `{"adresse": "https://git.beispiel.de"}` bestätigt den Server, `null` trennt. `POST /api/bueros/<id>/verbindung/token` mit `{"token": "…"}` legt es ab. Beide antworten 204. 409: Das ist nicht der Server aus `origin`, oder das ist kein Token. 503: Git, Einstellungen oder die Anmeldeinformationsverwaltung machen nicht mit.

**Aufs Board holen** (3.13). Die Vorschau `POST /api/bueros/<id>/umzug/vorschau` bekommt die Wünsche des Nutzers mit und ändert nichts:

```json
{
  "pruefsumme": "3f0c…", "aenderung": 0,
  "karten": [{
    "kennung": "k4c0d…", "nummer": 23, "bisher": "5a", "neu": true, "titel": "Laterne auf dem Leuchtturm", "beschreibung": "…", "fertig_wenn": "sie sich dreht",
    "spalte": "ideen | als_naechstes | in_arbeit | fertig", "fuer": "Grafik", "hat": "Grafik (Hafen)", "braucht": "7 und das neue Modell",
    "zweifel": [{"an": "nummer | titel | spalte | rolle | braucht | text | zeile", "text": "…"}],
    "absaetze": [{"id": "9a1b…", "text": "…", "unter": ["Als Nächstes"], "sicher": true}]
  }],
  "fragen": [{
    "kennung": "f81e2…", "nummer": 24, "bisher": "F3", "neu": true, "titel": "Bleibt der Hafen bei Sturm offen?", "beschreibung": "…", "antworten": ["Ja", "Nein"], "empfehlung": "Ja",
    "zweifel": [{"an": "titel | antworten | zeile", "text": "…"}],
    "absaetze": [{"id": "9a1b…", "text": "…", "unter": ["Fragen an den Nutzer"], "sicher": true}]
  }],
  "wissen": [{"art": "entscheidung | technik | stolperfalle", "titel": "…"}],
  "bleibt": [{"id": "9a1b…", "text": "…", "unter": ["Aufgaben"], "sicher": true}],
  "gezaehlt": "Fertige Aufgaben seit dem letzten Rückblick: **2**",
  "faellt_weg": [{"nummer": 9, "bisher": null, "titel": "…"}]
}
```

- `kennung` folgt aus Nummer und Titel, die `id` eines Absatzes aus seinem Text und den Überschriften darüber. Ändert sich daran nichts, bleiben sie gleich, egal was sonst in `AUFGABEN.md` geschieht. Steht dieselbe Aufgabe mehrmals da, gehört auch dazu, wie oft. Wünsche zu einer unbekannten `kennung` zählen nicht. `neu` ist `false`, wenn die Karte von früher noch da ist. `faellt_weg` sind Karten und Fragen von früher, die nicht mehr in der Datei stehen: Sie bleiben ausgeblendet. `wissen` kommt aus `BRETT.md` und aus dem, was in `AUFGABEN.md` entschieden ist. Gibt es nur eine `BRETT.md`, sind `pruefsumme` und alle anderen Listen leer. `gezaehlt` ist die Zeile mit den fertigen Aufgaben, ab dann zählt das Board; `null`, wenn es keine gibt.

| Weg | Antwort |
| --- | --- |
| `POST /api/bueros/<id>/umzug/vorschau` mit `{"karten": {"k4c0d…": {"spalte": "ideen", "fuer": "Grafik", "braucht": "7"}}, "absaetze": {"9a1b…": "datei"}}` | die Vorschau; alles darin darf fehlen, dann bleibt es wie vorgeschlagen. Ein Absatz geht nach `datei`, `idee` oder zu einer `kennung` |
| `POST /api/bueros/<id>/umzug` mit denselben Wünschen, `pruefsumme` und `aenderung` aus der Vorschau | `{"nachricht": "…", "datei": "…", "hinweis": null}`: übernommen, dazu die Nachricht an die Leitung und die neue `AUFGABEN.md`; beides `null`, wenn es nur eine `BRETT.md` gibt. `hinweis`: ein Satz, wenn vom Wissen etwas nicht mitkam, weil es zu lang ist oder sich nicht schreiben ließ, sonst `null`. 409: Datei oder Board haben sich seitdem geändert, oder es ist schon übernommen. Was das Büro dort nur für sich notiert, zählt nicht: wie viele zugleich arbeiten und wer welche Arbeitsregeln kennt |
| `GET /api/bueros/<id>/umzug/nachricht` | `nachricht` und `datei` noch einmal; 409: Hier hat noch niemand etwas übernommen |

409 heißt immer: Geschehen ist nichts. Auch, wenn es nichts zu holen gibt oder der Ordner gerade nicht da ist. 503: Datei oder `board.db` nicht zu lesen, oder die Sicherung davor misslang; `detail` sagt es in einem Satz.

**Team einrichten** (Abschnitt 10):

| Weg | Antwort |
| --- | --- |
| `GET /api/bueros/<id>/team/vorschlag` | `{"art": "programm", "weil": "package.json", "leer": false, "arten": [{"art": "texte", "rollen": ["Leitung", "Recherche", "Texte", "Prüfer"], "zu_zweit": ["Leitung", "Texte"]}]}`; `arten` nennt alle: `spiel`, `programm`, `texte`, `unklar`. `weil` ist die Datei oder der Ordner, woran die Art zu erkennen war, sonst `null` |
| `POST /api/bueros/<id>/team/vorschau` mit `{"rollen": [{"name": "Ton", "aufgabe": "macht Klänge"}]}` | `{"plaetze": ["frei_1"], "regeln": [{"text": "…", "fuer": ["Prüfer"]}]}`; ändert nichts. `plaetze` nennt je geschickter Rolle ihren Platz oder `null`, `regeln` sind die zum Anfangen, passend zu diesen Rollen; `fuer: []` heißt „für alle“ |
| `POST /api/bueros/<id>/team` mit denselben `rollen` und `"regeln": [{"text": "…", "fuer": []}]` | 204. Rollen und Regeln stehen am Board, beides zusammen oder nichts; ohne `regeln` beginnt es ohne welche |

404: Das Büro gibt es nicht. 409: Es hat schon ein Team, in `ABLAUF.md` steht noch eine Tabelle der Rollen, die es gleich übernimmt, das Büro hat noch nicht nachgesehen, oder der Ordner ist gerade nicht da. 422: keine Rolle, mehr als zwölf oder eine, die nicht geht (bis 40 Zeichen, nur Buchstaben und Ziffern,
dazwischen Leerzeichen oder Bindestriche), es fehlt, was sie macht (bis 200 Zeichen), oder eine Regel geht nicht (6). 503: Es ließ sich nicht speichern. In der Vorführung steht alles nur im Speicher.

**Rollen ändern** (Abschnitt 10), Antwort 204, beim Dazunehmen 200:

| Weg | Wirkung |
| --- | --- |
| `POST /api/bueros/<id>/rollen` mit `{"name": "Ton", "aufgabe": "macht Klänge", "mit": {"modell": "sonnet", "aufwand": "medium"}, "ausstattung": "texte"}` | nimmt sie dazu. `mit` und `ausstattung` dürfen fehlen oder `null` sein: wie für alle, neutraler Tisch. Alles gilt zusammen oder gar nicht. Antwort: `{"rolle": "Ton"}`, so heißt sie jetzt |
| `POST /api/bueros/<id>/rollen/aendern` mit `{"rolle": "Ton", "name": "Klang", "aufgabe": "macht Klänge"}` | ändert Name und Aufgabe, sofort, auch an Karten, Wissen und Übergaben |
| `POST /api/bueros/<id>/rollen/ausblenden` und `/zurueckholen` mit `{"rolle": "Ton"}` | blendet sie aus oder holt sie zurück |
| `POST /api/bueros/<id>/rollen/uebernehmen` mit `{}` | übernimmt, was in der Tabelle in `ABLAUF.md` anders steht (`anders`); weg fällt keine Rolle, und ein zweites Mal ändert nichts |

404: Das Büro gibt es nicht. 409: Es widerspricht einer Regel aus Abschnitt 10, oder der Ordner ist gerade nicht da. 422: Name oder Aufgabe geht nicht, wie bei „Team einrichten“. 503: Es ließ sich nicht speichern und gilt nicht. `detail` sagt es in
einem Satz. In der Vorführung gilt es, bis das Programm endet.

**Feste Teams** (Abschnitt 8), Antwort auf jedes `POST` 204:

| Weg | Wirkung |
| --- | --- |
| `POST /api/bueros/<id>/teams` mit `{"name": "Alle", "mitglieder": [{"rolle": "Spiel", "mit": null, "fortsetzen": true, "auftrag": ""}], "bisher": null}` | speichert ein neues, mit `bisher` ändert es das, das so heißt |
| `POST /api/bueros/<id>/teams/loeschen` und `/standard` mit `{"name": "Alle"}` | löscht es oder stellt es nach vorn |
| `POST /api/bueros/<id>/teams/kopieren` mit `{"name": "Alle", "nach": "<id>"}` | legt es auch in dem anderen Büro an |
| `GET /api/bueros/<id>/teams/bedarf` | `{"ram_mb": {"Spiel": 2100}, "ram_mb_sonst": 900, "gespraeche": {"Spiel": {"titel": "…", "zeit": "…"}}, "macht_weiter": {"Spiel": "2026-12-28T23:56:00+01:00"}, "karten": {"Spiel": [12]}}`: Schnitt der letzten 7 Tage je Rolle und über alle, `null`, wenn nichts gemessen ist; `gespraeche` nennt, womit eine Rolle weitermachen würde, und ist `null`, wenn unklar ist, welche Sitzungen laufen; `macht_weiter` nennt je Rolle, die von selbst weitermacht (8), wann ihre Übergabe geschrieben wurde. Wer dort fehlt, wartet auf den Nutzer; `karten` nennt je Rolle die Karten, die mitkommen, auch bei eigenem Auftrag |
| `POST /api/bueros/<id>/teams/starten` mit `{"name": "Alle", "rollen": ["Leitung", "Spiel"]}` | startet daraus diese, einen nach dem anderen; wie weit es ist, steht in `teamstart` |
| `POST /api/bueros/<id>/teams/abbrechen` | wer noch wartet, kommt nicht |
| `POST /api/bueros/<id>/teams/nochmal` mit `{"rolle": "Spiel"}` | versucht es bei jemandem noch einmal, bei dem es nicht ging |
| `POST /api/bueros/<id>/teams/gesehen` | räumt `teamstart` weg |

404: Das Büro gibt es nicht, oder hier lässt sich nichts starten. 409: Name fehlt oder ist vergeben, keine Rolle, eine doppelt, zu viele, der Auftrag ist zu lang, das Team gibt es nicht mehr, es kommt gerade schon eines, oder der Ordner ist nicht da. 422: Modell
oder Aufwand gibt es nicht. 503: nicht gespeichert, es bleibt, wie es war. `detail` sagt es in einem Satz. In der Vorführung gilt alles, bis das Programm endet.

`GET /symbol/<zahl>.svg` ist das Symbol des Fensters mit der Zahl der Wartenden, ab zehn mit „9+“.

**Einstellungen** (3.15). `GET /api/einstellungen` liefert alles, was sich einstellen lässt, mit Namen und Erklärung in der gewählten Sprache. Daraus baut die Seite die Ansicht, ohne eine einzelne zu kennen:

```json
{
  "gesperrt": "…", "datei": "C:\\…\\einstellungen.json", "version": "v0.7.0",
  "allgemein": [{"schluessel": "ton", "name": "Ton", "erklaerung": "…", "art": "schalter | auswahl | zahl | text | liste | ordner | ansicht",
                 "wert": false, "voreinstellung": false, "abweichend": false, "hinweis": "…",
                 "auswahl": [{"wert": "hell", "name": "Hell"}], "grenzen": {"von": 7, "bis": 365, "einheit": "Tage"}, "laengstens": 80, "ansicht": "backups", "neu": "Neue Rolle"}],
  "daten": [],
  "ueber": [],
  "bueros": [{"id": "…", "name": "Mondhafen", "einstellungen": []}]
}
```

`gesperrt` sagt, warum sich gerade nichts ändern lässt, sonst `null`. `daten`, `ueber` und `einstellungen` eines Büros sind Listen wie `allgemein`. `voreinstellung` ist `null`, wo es keine gibt. `neu` ist die Aufschrift eines zweiten Knopfs neben „Öffnen“, wenn sich in der Ansicht gleich etwas anlegen lässt, sonst `null`.

| Weg | Antwort |
| --- | --- |
| `POST /api/einstellungen/<schluessel>` mit `{"wert": 60}` | `{"aenderung": 4}`; `null` stellt die Voreinstellung wieder her |
| `POST /api/bueros/<id>/einstellungen/<schluessel>` mit `{"wert": "Kai"}` | ebenso, für ein Büro |
| `GET /api/einstellungen/datei` | die Datei zum Mitnehmen: `{"officorama": "einstellungen", "fassung": 1, "allgemein": {"ton": true}, "bueros": [{"ordner": "…", "name": "…"}]}` |
| `POST /api/einstellungen/einlesen` mit ihrem Inhalt | `{"ausgelassen": [{"was": "…", "warum": "…"}]}` |

404: So heißt keine Einstellung, oder das Büro gibt es nicht. 409: Der Ordner des Büros fehlt. 422: Der Wert passt nicht, oder die Datei ist fremd oder neuer. 503: nicht gespeichert, im Projekt liegt schon eine fremde `BOARD.md`,
oder die eigene Datei ist gerade nicht zu verstehen. Geändert ist dann nichts.

`POST /api/sprache` mit `{"sprache": "de"}` oder `"en"` stellt um, was der Server sagt, Antwort `{"aenderung": 4}` wie bei den Einstellungen; der Stand kommt gleich in der neuen Sprache. 422: eine andere. 503: Sie gilt, ließ sich aber nicht merken.

`POST /api/funde/<id>/richten` ist der Knopf an einem Fund (11), Antwort 204, auch wenn sich ein Teil davon inzwischen selbst erledigt hat. 404: Der Fund gilt nicht mehr. 409: Die Nachricht erreichte niemanden, der Fund bleibt stehen. 503: Das Board lässt sich gerade nicht ändern, oder es ließ sich nicht speichern.

`POST /api/warnungen/<id>/verstanden` nimmt eine Warnung aus „Für dich“ (11), Antwort 204, auch wenn sie es schon war. 404: Sie gilt nicht mehr. 503: nicht gespeichert, sie bleibt stehen. In der
Vorführung gilt es, bis das Programm endet.

**Versionen** (Abschnitt 12). `GET /api/fassung` sagt, welche läuft und was neu ist:

```json
{
  "lauf": "5f0c2a9e1b7d4c36", "laeuft": "v0.13.0", "jetzt": "2026-12-29T15:02:00+01:00",
  "neu": {"version": "v0.15.0", "zeit": "2026-12-28T09:00:00+01:00", "neues": ["Die Kräne drehen sich"], "behoben": ["Die Tür quietscht nicht mehr"], "spaeter": false},
  "nachgesehen": "2026-12-29T15:02:00+01:00", "sieht_nach": false, "hindernis": "GitHub antwortet nicht. Vielleicht fehlt gerade das Netz.",
  "arbeit": {"version": "v0.15.0", "schritt": "laden", "fehler": null},
  "ergebnis": {"gelungen": true, "zurueck": false, "text": "v0.13.0 läuft."},
  "vorige": {"version": "v0.12.4", "zeit": "2026-12-27T15:02:00+01:00"}
}
```

- `lauf` ist bei jedem Start des Programms eine andere. `neu`, `arbeit`, `ergebnis` und `vorige` sind `null`, wenn es nichts zu sagen gibt; `spaeter`: Der Nutzer will diese Version jetzt nicht. `hindernis` ist ein ganzer Satz, warum sich nicht nachsehen ließ, sonst `null`.
- `schritt` ist `laden`, `einrichten`, `ausprobieren`, `sichern`, `umschalten`, oder `null`, wenn es nicht weiterging; dann sagt `fehler`, warum. `ergebnis` bleibt stehen, bis der Nutzer es gelesen hat; `zurueck`: Es ging zur vorigen Version. `vorige` ist die Version, zu der es zurückgeht, `zeit`: bis wann sie lief.

`GET /api/fassung/zurueck` nennt, was dabei verloren ginge, leer heißt nichts:

```json
{"verloren": ["23 Änderungen am Board: Karten, Fragen und Notizen sind wieder wie vor dem Update."]}
```

| Weg | Antwort |
| --- | --- |
| `POST /api/fassung/nachsehen` | 204, es sieht nebenher nach |
| `POST /api/fassung/aktualisieren`, `…/zurueck`, `…/spaeter`, je mit `{"version": "v0.15.0"}` | 204, die ersten beiden arbeiten nebenher |
| `POST /api/fassung/verstanden` | 204, `ergebnis` und `fehler` sind gelesen |

409: Es geht gerade nicht, `detail` nennt den Grund als ganzen Satz. Ab dem Umschalten sagt auch jeder Start einer Sitzung mit 409 ab.

`POST /api/beenden` beendet das Programm (12), Antwort 204. `GET /health` antwortet `{"status": "ok", "programm": "officorama"}`, sobald das Büro offen ist.

**Steuern** (Abschnitt 8), alles `POST`, im Stand nach höchstens zwei Sekunden:

| Weg | Antwort |
| --- | --- |
| `/api/anhaenge?name=Fehler.png`, die Datei selbst als Inhalt | 201 mit `{"id": "…"}` für `anhaenge`; 413: über 25 MB; 422: leer |
| `/api/personen/<id>/nachrichten` mit `{"text": "…", "anhaenge": ["<id>"]}` | 201 mit `{"id": "…"}`; ohne `anhaenge` geht nur der Text |
| `/api/personen/<id>/nachrichten/<id>/zurueckziehen` | 204; 409: schon zugestellt; 404: gibt es nicht (mehr) |
| `/api/personen/<id>/hold`, `…/weiter` | 204, auch wenn es schon so war |
| `/api/personen/<id>/rueckfrage/<id>` mit `{"antworten": [{"gewaehlt": [0, 2], "text": "…"}]}` | 204; 409: schon beantwortet; 422: Eine Frage blieb offen, oder die Antwort passt nicht zu ihr. Je Frage ein Eintrag in ihrer Reihenfolge: die Nummern der Antworten ab 0 und ein eigener Text, beides darf fehlen, aber nicht zugleich; nur bei `mehrere` geht mehr als eins |
| `/api/bueros/<id>/nachrichten` mit `{"text": "…", "anhaenge": []}` | 200 mit `{"nachrichten": {"<person>": "<id>"}, "nicht_erreicht": ["<person>"]}` |
| `/api/bueros/<id>/hold`, `…/weiter`, `/api/hold`, `/api/weiter` | 200 mit `{"personen": ["<person>"], "nicht_erreicht": []}` |

404: Person, Büro oder Anhang gibt es nicht (mehr). 409: Die Sitzung ist nicht steuerbar. 422: weder Text noch Anhang, über 8.000 Zeichen oder mehr als fünf Anhänge. 503: nicht gespeichert, es gilt nicht. Bei Büro und „alle“ zählen nur die steuerbaren Sitzungen, und
eine, die sich nicht erreichen lässt, hält die anderen nicht auf. „Alle“ meint auch Sitzungen, deren Büro gerade geschlossen ist; sie stehen dort mit der Kennung ihres Briefkastens.

**Starten, fortsetzen, Fenster** (Abschnitt 8). Auch hier nennt `detail` einen ganzen Satz.

| Weg | Antwort |
| --- | --- |
| `GET /api/bueros/<id>/frueher?rolle=Spiel` | `{"sitzungen": [{"id": "…", "titel": "…", "zeit": "…", "modell": "claude-opus-5-6"}]}`: die fünf neuesten beendeten dieser Rolle; `modell`, das zuletzt antwortete, oder `null` |
| `POST /api/bueros/<id>/sitzungen` mit `{"rolle": "Spiel", "fortsetzen": "<id>", "trotzdem": false, "mit": {"modell": "sonnet", "aufwand": "medium"}, "auftrag": "…"}` | 204; ohne `fortsetzen` beginnt sie neu; `mit` gilt nur für diesen Start, ohne gilt die Wahl der Rolle; `auftrag` kommt als Nachricht des Nutzers an, höchstens 8.000 Zeichen, sonst 409 |
| `POST /api/bueros/<id>/karten/<nr>/starten` mit `{"trotzdem": false}` | 204, sobald der Start bestellt ist; das Anlegen des Ordners kann bei großen Projekten dauern. 428 wie oben. 409: Für diese Karte geht es gerade nicht, es gibt schon einen Branch zu ihr, oder Git macht nicht mit |
| `POST /api/bueros/<id>/vorlagen` mit `{"name": "Hafen prüfen", "rolle": "Tester", "mit": {"modell": "sonnet", "aufwand": "medium"}, "auftrag": "…", "bisher": null}` | speichert eine neue Vorlage, mit `bisher` ändert es die, die so heißt; 409 mit dem Grund, wenn es so nicht geht |
| `POST /api/bueros/<id>/vorlagen/loeschen` mit `{"name": "Hafen prüfen"}` | löscht sie |
| `POST /api/personen/<id>/fortsetzen` mit `{"trotzdem": false, "gespraech": null}` | 204, für jemanden, der `weg` ist. `gespraech` ist `davor` aus `frisch`, `null`: ihr letztes. 409: Sie ist noch da |
| `POST /api/personen/<id>/weitermachen` mit `{"frisch": true}` | 204; leert ihren Kontext und weckt sie zur nächsten Karte, mit `false` nur das Zweite. 409: Es fehlt noch etwas, `detail` nennt das Erste; für `false` liegt keine Karte bereit |
| `POST /api/bueros/<id>/feierabend` mit `{"personen": ["…"], "text": "…", "text_leitung": "…", "minuten": 30, "nach_hause": true, "meeting": false}` | 204; läuft er dort schon, geschieht nichts. 409: Von ihnen ist niemand zu erreichen; 422: ein Text ist leer oder zu lang, oder die Minuten liegen nicht zwischen 5 und 240 |
| `POST /api/bueros/<id>/feierabend/ende` | 204; „Doch weitermachen“, nach dem Feierabend „Schließen“ |
| `POST /api/bueros/<id>/feierabend/meeting/ausfallen` | 204; das Meeting fällt aus, auch mittendrin. Ist keines offen, geschieht nichts |
| `POST /api/bueros/<id>/meeting` | 204; beruft ein Meeting ohne Feierabend ein (6). 409: Es läuft schon eines, der Prüfer ließ sich nicht starten, oder das Büro hat kein Team; `detail` sagt es |
| `POST /api/bueros/<id>/meeting/abbrechen` | 204; bricht das laufende ab, geändert ist dann nichts. Läuft keines, geschieht nichts |
| `POST /api/bueros/<id>/meeting/seltener/ablehnen` mit `{"nach": 3}` | dieselbe Antwort wie `GET /api/bueros/<id>/meeting`; der Nutzer will nach Meeting 3 nicht seltener tagen. Sind seitdem drei weitere gehalten, geschieht nichts. Zusagen heißt, die Einstellung `meeting` dieses Büros umzustellen |
| `POST /api/bueros/<id>/weitermachen` | 204; das Team aus dem letzten Tagesabschluss kommt mit frischen Sitzungen (8). 409: Es ist noch Feierabend, es gibt keinen Abschluss, alle sind schon da, oder ein Team kommt gerade |
| `POST /api/personen/<id>/feierabend` mit `{"art": "mehr_zeit"}`, sonst `"schluss"` oder `"ohne"` | 204; 409: Für sie läuft kein Feierabend |
| `POST /api/personen/<id>/nach-hause` | 204; das Büro bittet ihr Startskript um `/exit`. 409: Dabei ginge etwas verloren, `detail` nennt das Erste, oder nur der Nutzer kann sie beenden |
| `POST /api/personen/<id>/uebergeben` mit `{"text": "…", "anhaenge": []}` | 204; bittet sie um die Übergabe. 409: Sie übergibt schon, oder zu ihrer Rolle kennt das Büro keine Übergabe; sonst wie bei `nachrichten` |
| `POST /api/personen/<id>/uebergeben/abbrechen` | 204, auch wenn niemand gebeten war; 409: schon abgelöst |
| `POST /api/personen/<id>/abloesen` mit `{"trotzdem": false, "mit": null}` | 204; startet die frische Sitzung. `mit` wie beim Starten, `null`: womit die alte läuft. 409: Es fehlt noch etwas, `detail` nennt das Erste; nicht gebeten; schon abgelöst |
| `POST /api/personen/<id>/board` | `{"befehl": "claude --resume … --mcp-config …"}`: womit eine Sitzung aus dem Terminal dort weitermacht und das Board dazubekommt |
| `POST /api/personen/<id>/fenster` | `{"reiter": null}`, oder ihr Name, wenn in diesem Fenster mehrere Sitzungen laufen; zeigt auch ein verstecktes Terminal |
| `POST /api/personen/<id>/verstecken` | 204, versteckt ihr Terminal; nur, wenn das Büro es im Hintergrund geöffnet hat |
| `GET /api/terminals` | `{"hintergrund": true, "versteckt": 5}`: ob neue Sitzungen ohne Fenster starten, und wie viele Terminals gerade niemand sieht |
| `POST /api/terminals` mit `{"hintergrund": false}` | 204; gilt ab dem nächsten Start |
| `POST /api/personen/<id>/markierung/aufheben` | 204, hebt auf, was in ihrem Terminal markiert ist, und sonst nichts. Ist nichts mehr markiert, geschieht nichts |
| `POST /api/terminals/zeigen`, `/verstecken` | `{"anzahl": 5}`: alle auf einmal, auch die aus geschlossenen Büros |

428: Mit dieser Rolle läuft oder startet hier schon jemand; die Seite fragt nach und schickt es mit `"trotzdem": true` noch einmal. 409: Diese Sitzung läuft noch, ihr Fenster ist noch offen, oder der Ordner des Büros
fehlt gerade. 404: Büro, Person oder Sitzung gibt es nicht (mehr), oder das Programm läuft nicht unter Windows. 422: keine der `rollen` dieses Büros. 503: `claude` oder das Fenster ist nicht zu
finden, das Büro liegt auf einem Netzpfad und `claude` kommt von npm, es ließ sich nicht starten, oder es ist unklar, welche Sitzungen laufen.

In der Vorführung geht das genauso und gilt, bis das Programm endet; wen man startet, der bleibt bis zum Ende dieses Tages. Steht sie mit `--zeit` still, wird kein Schritt fertig: Wer arbeitet, bleibt bei `haelt_an`, und Nachrichten an ihn warten.

## 6. Meeting

Wann eines ist, stellt der Nutzer je Büro ein (3.15): **zum Feierabend** (voreingestellt), **nach einer Zahl fertiger Aufgaben** (`meeting_ab`, fünf ab Werk), **einmal die Woche** oder **nur auf Knopfdruck**. Oben steht, was gilt, beim zweiten „Meeting fällig“ oder wie viele Aufgaben noch fehlen.
Vorgeschlagen wird es in jedem Büro mit Team. Es beginnt nie von selbst: Zum Feierabend schlägt das Büro es vor (8). Bei „nach einer Zahl“ und „einmal die Woche“ steht „Meeting fällig“ in „Für dich“ (11), mit dem Knopf „Meeting einberufen“. Den gibt es auch hinter „Meeting …“ oben, jederzeit.

**Einer wertet aus, niemand redet reihum.** Die Sitzungen haben schon während der Arbeit ans Board gemeldet, was am Ablauf auffiel (3.9). Der **Prüfer** leitet das Meeting allein: eine frische, kurze Sitzung ohne eigene Arbeit, mit Modell und Aufwand wie jede Rolle (4). Ist einer da, fragt das Büro ihn; kennt das Büro keine solche Rolle, leitet es die Leitung.
Mit dem Werkzeug `meeting` bekommt er nur dreierlei: die Änderungen, die zur Probe laufen, mit Zahlen und Fällen (7.1), und die offenen Beiträge zu „So arbeiten wir“. Keine Protokolle, keine Dateien. Dann

1. **sagt er, ob die letzte Änderung half.** Half sie nicht, gilt sie ab da nicht mehr. Half sie in zwei Meetings mit genug neuen Fällen, steht sie fest. Ist sie noch nicht zu messen, läuft sie weiter.
2. **fasst er die Beiträge zusammen** und nennt, wo sie sich widersprechen. Ist etwas unklar, fragt er genau eine Sitzung.
3. **schlägt er höchstens eine Änderung vor:** ein Satz bis 200 Zeichen, für wen er gilt, aus welchen Beiträgen, woran man ihn misst und der Wert davor. Ohne den nimmt das Board sie nicht an, auch keine zweite, solange über die erste nicht entschieden ist oder jemand seit dem letzten Meeting nebenbei eine eintrug. Keine Änderung ist auch ein Ergebnis.

Was er nicht braucht, bleibt vorgemerkt, oder er schließt es mit Grund. Alles zusammen gilt ganz oder gar nicht: Bricht er mittendrin ab, ist nichts geschehen. Geht er, endet das Meeting gleich, kommt er gar nicht, nach drei Minuten. Ist er da und trägt nichts ein, räumt das Büro es nach 33 Minuten weg. Es läuft nie mehr als eines. Er ändert keine Projektdateien und gibt niemandem Aufträge.

- **Der Nutzer entscheidet** in „Für dich“ mit einem Klick: bestätigen, vorher ändern oder ablehnen. Bis dahin gilt nichts. Abgelehnt bleiben die Beiträge vorgemerkt, bestätigt haben sie den Ausgang „beschlossen“.
- **Er kann es der Leitung überlassen,** je Büro (3.15), voreingestellt ist es aus. Dann liest sie den Vorschlag mit `regel_entscheiden` (8) und bestätigt, ändert oder lehnt mit Grund ab. In „Für dich“ und „Zahlen“ steht er weiter, mit dem Zusatz, dass die Leitung entscheidet. Der Nutzer kann ihr zuvorkommen; entscheiden beide zugleich, gilt die erste Entscheidung. Hat die Leitung das Meeting selbst geleitet, entscheidet er. Stellt er es um, während ein Vorschlag wartet, gilt das sofort. Beenden kann sie keine Regel.
- **An der Änderung steht,** wer zuletzt über sie entschieden hat und wann.
- **Danach sagt es das Büro weiter:** Die Regel steht im Einstieg jeder Rolle, für die sie gilt, und kommt laufenden Sitzungen leise in den Briefkasten, ohne sie zu wecken. Hat sie dort unter den Arbeitsregeln keinen Platz, kommt sie auch dann in den Briefkasten. Zieht der Nutzer den Hinweis zurück, kommt er nicht wieder. An der Änderung steht, wer sie kennt, und gemessen wird ab dem Ersten. Gilt sie nicht mehr, hören es genau die, die sie kannten. Vorgaben des Nutzers und Berechtigungen ändert sie nie, egal, wer sie bestätigt hat: Verlangt ein Vorschlag das, lehnt die Leitung ihn ab und fragt den Nutzer.
- **Beenden** kann er jede geltende Regel in „Zahlen“ (7.1) und an der Tafel „Arbeitsregeln“ (2).

**Ob es sich lohnt,** steht hinter „Meeting …“ oben, sobald drei Meetings am Board gehalten sind, und danach nach je drei weiteren neu:

- **Was es kostete:** alles, was die Sitzung verbrauchte, die es leitete, vom Auftrag bis zum Ergebnis, gewichtet wie überall (3.7). Eine Minute nach dem Ende hält das Büro es fest, einmal für immer. Lässt es sich nicht messen, steht dort „nicht messbar“ und nie 0: Tokens fehlten im Protokoll, keine Antwort ist gebucht, währenddessen antwortete eine Sitzung, die niemandem gehört, oder das Kassenbuch (3.8) reicht nicht so weit zurück, es vergisst nach 30 Tagen. Dann heißt es zusammen „mindestens“. Solange das Büro nach dem Start noch nicht nachgesehen hat, wer da ist, oder ein Protokoll dieser Sitzung gerade nicht lesbar ist, wartet es und hält nichts fest.
- **Was es brachte:** wie viele der Änderungen daraus halfen, nach demselben Urteil wie in „Zahlen“ (7.1). Noch nicht messbare zählen weder als geholfen noch als nicht geholfen und stehen für sich. Wurde eine abgelehnt, vom Nutzer oder von der Leitung, oder beendete er sie, bevor sie zu messen war, zählt sie nicht.
- **Half keine, schlägt das Büro vor, seltener zu tagen:** einmal die Woche; lagen die drei schon so weit auseinander, nur auf Knopfdruck. Ein Knopf stellt den Rhythmus dieses Büros um (3.15), „So lassen“ lehnt ab, dann kommt der Vorschlag frühestens nach drei weiteren Meetings wieder. Was von beidem gilt, steht danach an derselben Stelle. **Ohne Klick ändert sich nichts.** Keinen Vorschlag gibt es, solange alle Änderungen noch nicht messbar sind, und wenn die drei nicht alle im heutigen Rhythmus waren.

Abgebrochene Meetings zählen nicht mit, Runden aus `RUECKBLICK.md` auch nicht, selbst wenn der Nutzer sie aufs Board geholt hat (7.1): Was sie kosteten, weiß niemand.

Warum so: [ADR 0077](adr/0077-meeting-mit-moderator.md).

**Arbeitsregeln** sagen, wie das Team arbeitet. Sie stehen am Board (3.9), eine Datei im Projekt braucht es dafür nicht. Was in einer steht, holt der Nutzer einmal herüber (3.13). `CLAUDE.md` und `.claude/rules` bleiben Dateien, sie gelten für den Code.

- **Der Nutzer** legt an der Tafel „Arbeitsregeln“ (2) Regeln an, ändert, ordnet und beendet sie, für alle oder für bestimmte Rollen. Das gilt sofort. Beendete bleiben mit Verlauf stehen.
- **Die Leitung** kann eine vorschlagen. Sie steht in „Für dich“ (11) und an der Tafel und gilt erst mit seinem Ja; er kann sie dabei ändern.
- **Es ist eine Liste** mit denen aus einem Meeting. Die behalten Messung und Urteil (7.1) und stehen, bis der Nutzer sie einordnet, am Ende. Dieselbe Regel gilt nie zweimal.
- **Ändert sich eine, während er sie ändert,** etwa in einem zweiten Fenster, wird nicht gespeichert. Er erfährt es, sieht den neuen Text, und seiner bleibt im Feld stehen, auch wenn die Regel jetzt für andere gilt. Gibt es sie oder den Vorschlag nicht mehr, steht sein Text danach unter „Neue Regel“.
- **Jede Sitzung liest ihre** im Einstieg (8), ganz und in dieser Reihenfolge. Passen nicht alle hinein, steht dort, wie viele fehlen, und die Ansicht nennt die Rollen, bei denen es so ist.
- **Laufende Sitzungen erfahren jede Änderung** als stillen Hinweis (8): was neu ist, was jetzt anders lautet und was nicht mehr gilt, mehrere auf einmal in einem. Eine andere Reihenfolge oder ein neuer Name einer Rolle ist keine Nachricht wert.
- **Sie ist Markdown** und steht im Büro auch so da, hier und in „Für dich“: Fettes, Kursives, Code und Listen, nie HTML ([ADR 0031](adr/0031-gespraech.md)). Nur im Feld zum Ändern steht sie mit ihren Zeichen, genau wie gespeichert, und so bekommen sie auch die Sitzungen.
- **Eine Regel** hat höchstens 1.000 Zeichen, 60 gelten oder warten zugleich, alle zusammen 30.000.
- **Was das Büro selbst einstellt, ist keine Regel:** Wie viele zugleich arbeiten, sagt nur „Nächste Aufgabe von selbst“ (8).

Warum so: [ADR 0078](adr/0078-arbeitsregeln-am-board.md).

Steht das Ergebnis am Board, **spielt das Büro das Meeting vor**: Alle gehen zum Besprechungstisch und sprechen der Reihe nach, danach geht jeder an seinen Platz.

1. **Prüfer:** was er zur laufenden Änderung sagt. Lief keine, sagt er dazu nichts.
2. **Jede Rolle** mit dem, was sie seit dem letzten Meeting unter „So arbeiten wir“ gemeldet hat und was noch offen ist. Hat sie in dieser Zeit nur übergeben, hat sie nichts Neues und schüttelt kurz den Kopf; hat sie beides nicht, kommt sie nicht vor. Warum so: [ADR 0070](adr/0070-von-selbst-weitermachen.md), [ADR 0072](adr/0072-uebergaben-nur-am-board.md).
3. **Prüfer:** die Zusammenfassung und, wenn es eine gibt, die Änderung. Ans schwarze Brett kommt sie, sobald der Nutzer zugestimmt hat, und bleibt dort bis zum nächsten Meeting.

**Ältere Büros** haben noch Runden in `RUECKBLICK.md`. Der Nutzer holt sie einmal aufs Board (7.1), danach stehen sie in derselben Liste wie die anderen. Bis dahin ist die letzte von dort das letzte Meeting, solange am Board keines gehalten ist, und das erste dort bekommt die Nummer danach. Was sie sagten, spricht die Leitung: was gut und was schlecht lief und die Änderung. Vorgespielt wird es nur auf Wunsch, nie von selbst.

- **Dauer:** Jeder Satz steht so lange, wie man zum Lesen braucht (1,5 Sekunden und eine je 17 Zeichen), und solange der Zeiger auf der Blase bleibt, nachdem der Nutzer ihn dort bewegt hat. Zusammen sind es höchstens 90 Sekunden, vom Aufstehen
  bis alle wieder am Platz sind; sonst bekommt jeder Satz entsprechend weniger.
- **Leiste am Raum**, solange es läuft: wer dran ist, „Pause“ und „Weiter“, „Überspringen“, „Als Text lesen“. Am Ende steht unter dem Raum, was vorgeschlagen ist oder schon gilt.
- **Hinter „Meeting …“ oben:** wann das nächste fällig ist, „Meeting einberufen“, ob gerade eines läuft, mit „Abbrechen“, und das letzte: was es kostete, „Noch einmal ansehen“, so oft man will, und „Als Text lesen“ mit allem, was gesagt wurde. Darunter, ob sich die letzten drei lohnten.
- **Fehlt eine Rolle,** liest ihren Satz vor, wer das Meeting leitet: „Grafik lässt ausrichten: …“. Fehlt auch er, tut es jemand anderes am Tisch.
- **Wer weiterarbeitet,** sitzt trotzdem am Tisch; Karte und Leisten zeigen, was er wirklich tut. Wer auf den Nutzer wartet, hebt auch dort die Hand. Wer später kommt, setzt sich dazu, wer geht, geht.
  Sind es mehr als zehn, hören die übrigen von ihrem Platz aus zu. Wer keinen eigenen Tisch hat und erst kommt, wenn alle Hocker vergeben sind, wartet vor der Tür, bis einer frei wird.
- **Nachrichten währenddessen** stehen sofort unter dem Raum und in der Karte. Hingegangen wird nach dem Meeting.
- **Schaut gerade niemand hin,** etwa weil ein anderes Büro offen ist, beginnt es, sobald der Nutzer hineingeht. Mit „Bewegung“ aus spielt niemand etwas vor, lesen lässt es sich trotzdem.
- **Noch einmal** heißt: dieselben Sätze wie beim ersten Mal, im Raum wie als Text. Eine Übergabe oder eine Rolle, die erst danach dazukommt, spricht im nächsten Meeting.

## 7. Zahlen für den Prüfer

Zwei Wege: `officorama pruefen` zählt einen Zeitraum aus, auch ohne Board und Büro. Am Board stehen Zahlen je Karte und ob eine Änderung am Ablauf geholfen hat. Beide zählen Karten und Zeiträume und stellen nie eine Rangliste von Personen auf.

### 7.1 Zahlen am Board

Für den Nutzer die Ansicht „Zahlen“ (2), für den Prüfer die Werkzeuge `zahlen`, `aenderung` und `fall` (8). Warum so: [ADR 0053](adr/0053-zahlen-und-aenderungen.md).

**Je fertiger Karte:** Dauer vom ersten Nehmen bis zum letzten Fertig; wie lange sie unter „Als Nächstes“, „In Arbeit“ und „Prüfen“ lag, über alle Runden zusammen; wie lange eine Frage an ihr auf den Nutzer wartete (zwei zugleich zählen einmal); wie oft sie wieder
offen war; Nachrichten, die ihre Person dabei schrieb; Verbrauch (3.7); und was eine Sitzung bis zur ersten Arbeit las, wenn sie mit dieser Karte begann.

- **Angehaltene Zeit zählt nicht mit,** weder bei der Dauer noch bei „In Arbeit“. War jemand vor und nach einer Lücke im Verlauf angehalten, war er es auch dazwischen.
- **Fehlt etwas, steht „nicht messbar“ da und nie eine 0.** Lief das Büro nicht, während jemand daran saß, weiß niemand, ob er da angehalten war, und dann fehlt auch die Dauer. Dasselbe gilt für eine Karte, die unterwegs aus einer Sicherung oder schon in Arbeit aus `AUFGABEN.md` kam.
- Angehaltene Zeit, Nachrichten, Verbrauch und Gelesenes misst das laufende Büro, sobald eine Karte fertig ist, und schreibt es eine Minute später zu ihr ans Board, einmal für immer: Seine Quellen vergessen nach 30 Tagen. Solange es nach dem Start noch nicht nachgesehen hat, wer da ist, oder ein Protokoll von jemandem, der an ihr saß, oder von niemandem, den es kennt, gerade nicht lesbar ist, wartet es und hält nichts fest; bis dahin steht „nicht messbar“ da. Der Verbrauch bleibt „nicht messbar“, wenn das Kassenbuch (3.8) nicht bis zu ihrem Anfang zurückreicht, Tokens fehlten (3.14) oder etwas fehlen kann: Währenddessen antwortete eine Sitzung, die niemandem gehört, oder ein Teil liegt inzwischen bei einem anderen Büro. Wird sie noch einmal geöffnet, misst es neu.

**Eine Änderung am Ablauf** nennt, was sich ändert, seit wann, woran man sie misst, je was gezählt wird, ab wie vielen Fällen es ein Urteil gibt (2 bis 100) und ob weniger oder mehr besser ist. Ohne etwas Messbares und ohne Wert davor lässt sie sich nicht anlegen.

- **Entweder zählt das Board selbst** eine der Zahlen oben, je Karte. **Oder jemand zählt,** etwa die Versuche je Test: Dann trägt er die Fälle davor beim Anlegen ein und danach jeden neuen.
- **Zählt das Board, gilt:** Davor sind die letzten 20 Karten, die fertig waren, als sie begann, danach alle, die seitdem jemand nahm. Eine, die da schon in Arbeit war, zählt auf keiner Seite; die Ansicht zeigt sie als „mittendrin“.
- **Urteil:** „geholfen“, wenn der Durchschnitt um mindestens ein Zehntel besser ist, sonst „nicht geholfen“. „Nicht messbar“, solange es danach zu wenige Fälle sind oder auf einer Seite keiner zählt. Unter fünf Fällen auf einer Seite steht dabei, dass es Zufall sein kann.
- **Jeder Fall steht dahinter** und lässt sich mit einem Grund herausnehmen und wieder hereinholen. Beide Zahlen bleiben sichtbar, mit und ohne ihn, und wenn das Urteil mit allen Fällen anders wäre, steht auch das da. Für einen herausgenommenen rückt kein älterer nach.
- **Was sich sonst geändert hat,** steht neben dem Urteil: andere Änderungen in derselben Zeit und neue Rollen findet das Board selbst, alles andere (anderes Modell, genauer hingesehen) schreibt jemand dazu.
- **Eintragen** dürfen Prüfer, Leitung und Nutzer. Wer baut, beurteilt nicht seine eigene Änderung.
- **Aus einem Meeting** (6) kommt eine Änderung als Vorschlag. An ihr steht dann, ob sie vorgeschlagen ist, zur Probe gilt, feststeht, abgelehnt oder beendet ist, wie oft sie sich bewährt hat und wer sie seit wann kennt. Der Nutzer bestätigt sie auch hier, lehnt sie ab oder beendet sie später. Was jemand von Hand einträgt, ist keine Regel und gilt für niemanden.
- **Aus `RUECKBLICK.md` und `PRUEFUNG.md`** (3.3) holt der Nutzer frühere Meetings und Änderungen mit einem Knopf, Wort für Wort und ohne Fälle dahinter, alles oder nichts. Ein Meeting behält seine Nummer, solange am Board kein anderes so heißt, und steht vor allen, die dort gehalten wurden. Steht sein Beschluss nicht mit demselben Wortlaut in `PRUEFUNG.md`, kommt er ohne Zahlen dazu, auch neben einer Zeile zu derselben Runde; das Meeting zeigt auf seinen eigenen Wortlaut. Leerraum und ein Punkt am Ende zählen dabei nicht, und eine Zeile ohne Nummer gehört zu der Runde, die dasselbe sagt. Ein zweites Mal ändert nichts, was später dazugeschrieben oder im Rückblick umformuliert wurde, kommt zu demselben Meeting oder derselben Änderung. Nur was schon Zahlen hat, behält seinen alten Wortlaut, und der neue kommt daneben. Die Dateien bleiben, wie sie sind. Ein Urteil, das sich nicht verstehen lässt, heißt
  „nicht messbar“; die Worte selbst stehen daneben.

### 7.2 Zahlen über einen Zeitraum

`officorama pruefen --von <Zeit> --bis <Zeit>` gibt Markdown und mit `--json` JSON aus, ohne laufendes Büro und ohne KI. Es gilt für das Projekt, in dem man steht (auch in einem Worktree),
oder für `--ordner`. Ohne `--bis` gilt jetzt, ein Tag ohne Uhrzeit heißt 0 Uhr. Darin stehen:

- **Zusammenarbeit:** Nachrichten gesamt und je Paar; Nachrichten mit bestimmten Wörtern (`--wort Platz --wort Slot`); Wartezeit auf den Nutzer und noch offene Rückfragen; wie oft er korrigiert oder abgebrochen hat.
- **Ergebnis:** Commits je Branch; Dateien, die in zwei offenen Branches geändert sind.
- **Signale je Sitzung:** gescheiterte Aufrufe und ihre längste Reihe, Wiederholungen, Zusammenfassungen und davon die mitten in einer Aufgabe (Regeln in [vorbilder.md](vorbilder.md), Abschnitt agentsview).
- **Verbrauch** gesamt und je Sitzung (3.7), dazu der Anteil, den das neue Einlesen nach Zusammenfassungen kostet.
- **Rechenzeit** von Godot und Blender je Sitzung, nur, solange das Büro lief. Wie lange das war, steht dabei.

Neben jeder Summe, bei der es passt, steht eine Quote je 100 Aufrufe, sonst sieht ein langer Tag wie ein schlechter aus. Jede Zahl hat einen Satz, wie sie gezählt wurde. Eine Warnung steht dabei, wenn
der Zeitraum klein ist (unter 100 Aufrufe) oder eine Quelle fehlt; was fehlt, ist „unbekannt“ und nie 0. Das Programm urteilt nicht. Das Urteil schreibt die Prüfer-Sitzung.

**Gleicher Zeitraum, gleiche Zahlen**, egal wann man fragt:

- Der Beginn gehört dazu, das Ende nicht. Was nach dem Ende geschah, ändert nichts. Grenzen zwei Zeiträume aneinander, zählt nichts doppelt und nichts fehlt.
  Einzige Ausnahme: Ob eine Zusammenfassung mitten in einer Aufgabe kam, zeigen erst die Aufrufe danach. Enden sie mit dem Zeitraum, zählt sie womöglich nicht als „mitten“.
- **Was vorher begann, wirkt weiter,** egal wie lange es her ist: Eine Rückfrage vom Freitag, die am Montag beantwortet wird, wartet an jedem Tag dazwischen, je mit ihrem Anteil an diesem Tag.
- **Eine Nachricht zählt einmal**, zu dem Zeitpunkt, an dem sie gesendet wurde, auch eine an einen Helfer. Beim Empfänger zählt sie nur, wenn sie zu keiner gesendeten passt, etwa weil der Absender an einem anderen
  Projekt arbeitet. Was zusammenpasst, entscheiden allein die Protokolle. Die Sitzungsliste liefert nur Namen, denn nach `/clear` steht dort eine andere Kennung.
- **Fertige Aufgaben** zählt dieser Weg nicht. Was am Board fertig wird, steht unter „Zahlen“ (7.1). In Runden von früher (3.8) bleiben die alten Zahlen stehen.
- **Commits** zählen nach dem Datum des Autors, jeder einmal. **Gemeinsame Dateien** sind der Stand am Ende des Zeitraums, ohne Uncommittetes.
- Dazu gehören die Protokolle des Projektordners und seiner Worktrees, nicht die aus anderen Unterordnern: Am Namen des Protokollordners sind sie nicht von einem anderen Projekt zu unterscheiden.
- Grenze: Claude Code löscht Protokolle nach 30 Tagen, und mit einem gelöschten Branch verschwinden seine nicht übernommenen Commits. Danach fehlt das auch hier.

**Vorher und nachher vergleichen:** `--vergleich` nimmt den gleich langen Zeitraum direkt davor, `--vergleich <Zeit>` einen gleich langen ab dieser Zeit; überlappen dürfen sie sich nicht. War der Wert vorher 0,
stehen beide Rohwerte da und keine Prozentzahl. Gleiche Fehlertexte werden zusammengefasst (Zahlen darin sind egal) und heißen **neu**, **wieder da** (im Zeitraum vorher nicht, aber in den 30 Tagen vor ihm oder zwischen den beiden) oder **weg**.

**Runden:** Bei jedem Meeting, also sobald sein Ergebnis am Board steht (6), legt das laufende Büro die Zahlen seit dem letzten Meeting dauerhaft ab. `officorama pruefen --runden` zeigt sie nebeneinander. Von der
ersten Runde, die es sieht, kennt das Büro den Anfang nicht, sie bekommt keine Zahlen. Wo das liegt und warum: [ADR 0011](adr/0011-verlauf-und-zahlen.md).

Zur Kontrolle, am 28.12.2026 kurz nach Mitternacht von Hand gezählt, Zeitraum ab 27.12.2026 00:00 UTC: 263 Nachrichten in fünf Sitzungen, 71 Zusammenfassungen.

## 8. Steuerung

Alles, was etwas auslöst, geschieht nur auf Knopfdruck des Nutzers. Drei Ausnahmen gibt es: „Nächste Aufgabe von selbst“ (unten) und „Von selbst anstupsen“ (11) schaltet er selbst ein, und stille Hinweise wecken niemanden (unten). Wie es technisch geht und was am PC geprüft ist: [ADR 0003](adr/0003-briefkasten.md).

- **Sitzung starten:** leeren Tisch anklicken, Rolle wählen (die des Teams, siehe 4; vorgeschlagen ist, wer hier sitzt, an einem Tisch ohne Rolle zuerst eine aus dem Team ohne eigenen Platz, etwa der Prüfer, sonst die erste, die noch niemand hat, oder mit „Neue Rolle …“ eine neue, die dann gleich gewählt ist, 10), neu beginnen oder eine der fünf neuesten beendeten Sitzungen dieser Rolle fortsetzen, in dem Ordner, in dem sie zuletzt lief. Wer heute schon da war und
  ging, lässt sich auch über die Karte fortsetzen. Läuft mit der Rolle schon jemand, fragt das Büro nach; ein gescheiterter Start zählt dabei nicht. Eine laufende Sitzung setzt es nie ein zweites Mal fort; ist unklar, welche laufen, setzt es keine fort und sagt
  es. Sie läuft im Ordner des Büros, voreingestellt im Hintergrund (unten). Fragt Claude Code, ob dem Ordner vertraut wird, beantwortet das der Nutzer im Terminal; das Büro weist darauf hin. Die Sitzung heißt `<Rolle> (<Projekt>)`, damit zwei
  Büros nicht zwei gleichnamige Leitungen haben. Daran erkennt das Büro sofort die Rolle, auch eine eigene. Der Modus wird ausdrücklich mit `--permission-mode auto` übergeben, wie der Nutzer heute arbeitet. „Alles erlauben“ bietet das Büro nicht an.
- **Erster Auftrag:** Im Fenster zum Starten kann der Nutzer einen Auftrag mitgeben, selbst geschrieben oder aus einer Vorlage, und ihn vorher ändern. Er kommt als seine Nachricht an, sobald die Sitzung da ist, auch wenn Claude Code erst nach dem Ordner fragt,
  und genau einmal. Eine fortgesetzte Sitzung bekommt ihn auch. Leer heißt: Sie wartet auf ihn. Höchstens 8.000 Zeichen, wie jede Nachricht. Warum so: [ADR 0043](adr/0043-vorlagen-fuer-den-ersten-auftrag.md).
  - **Fertige Vorlagen,** jede mit eigener Rolle an einem freien Tisch: „Ideen sammeln“ (Rolle „Ideen“, Sonnet mit `medium`) sucht fünf bis zehn Ideen, je mit Nutzen, grobem Aufwand und erstem Schritt, nichts Geplantes oder Abgelehntes, und legt jede als
    Karte in „Ideen“; „Projekt durchsehen“ („Durchsicht“, mit dem Modell des Büros) nennt Schwachstellen; „Erklär mir den Stand“ („Auskunft“, Sonnet mit `medium`) fasst kurz zusammen.
  - **Nichts ändern:** In jeder fertigen Vorlage steht, dass die Sitzung keine Dateien ändern soll. Verhindern kann das Büro es nicht, und das steht dabei.
  - **Was der Nutzer schreibt,** bleibt je Büro stehen, wenn das Fenster zugeht, bis damit jemand startet oder die Seite neu lädt. Hat er eine Vorlage nur angesehen, ist das Fenster beim nächsten Mal wie neu.
  - **„Worum geht es?“** (etwa „nur Grafik“) steht als eigene Zeile am Ende des Auftrags und folgt dem Feld. Was der Nutzer sonst schreibt, bleibt.
  - **Eigene Vorlagen** je Büro, höchstens zwölf: Name, Rolle, Modell, Aufwand und Auftrag, ohne das Thema. Unter ihrem Namen gespeichert, ersetzt die gewählte sich selbst, nie eine andere. Wird ihre Rolle umbenannt, geht sie mit; gibt es sie nicht mehr, steht es da.
  - **Modell und Aufwand einer Vorlage** gelten nur für diesen Start, außer der Nutzer nimmt den Haken „Nur für diese Sitzung“ weg.
  - Keine Vorlage startet von selbst oder nach einem Zeitplan. Nach Zeitplan kommen nur Karten ans Board (3.9), und auch dafür startet keine Sitzung.
- **Dafür jemanden starten,** an einer Karte unter „Als Nächstes“, die für eine Rolle bestimmt ist, auf nichts wartet und zu niemandem unterwegs ist, in Büros mit Git. Warum so: [ADR 0083](adr/0083-eigener-ordner-je-karte.md).
  - **Ein Klick** startet eine frische Sitzung mit dieser Rolle, deren Modell und Aufwand und dem Auftrag, die Karte zu nehmen. Sie ist ihr vorher zugestellt (3.9), also bekommt sie sonst niemand. Läuft mit der Rolle schon jemand, fragt das Büro nach. Für den Prüfer geht es nicht.
  - **Eigener Ordner:** Sie arbeitet in einem neuen Worktree unter `.claude/worktrees`, mit einem Branch wie `karte-12-kran` vom neuesten Hauptbranch, den dieser PC kennt. Liegt das Projekt in einem Unterordner des Repos, startet sie dort. Was Git nicht kennt, fehlt dort; das sagt ihr der Auftrag.
  - **Folgekarte:** Steht der eigene Ordner einer Sitzung noch auf dem Branch einer anderen Karte, sagt es ihr das Büro mit jeder Karte, die es ihr gibt, auch nach geleertem Kontext: erst auf deren Branch wechseln oder einen neuen anlegen. Dann entfällt der Satz, den alten aufzuholen (3.4), auch in ihrem Einstieg.
  - **Nur diese Karte:** Was von einer früheren Sitzung der Rolle noch in Arbeit ist, bekommt sie nicht dazu. Es bleibt am Board, und der Nutzer gibt es mit „An … geben“ weiter (unten).
  - **Gibt es zur Karte schon einen Branch,** hier oder auf der Gegenstelle, der nicht im Hauptbranch ist, startet niemand, und das Büro nennt ihn.
  - **Klappt der Start nicht,** ist die Karte wieder frei, und Ordner und Branch sind wieder weg, auch wenn das Anlegen nach 15 Minuten abbrach. Andere Worktrees rührt das Büro dabei nie an. Lässt sich der angefangene Ordner nicht löschen, nennt es ihn.
  - **Scheitert der Start erst im Fenster,** ist die Karte wieder frei, sobald das Büro es merkt, auch wenn das Fenster mit dem Fehler noch offen ist. Schließt der Nutzer es vorher, dauert es bis zu zwei Minuten. Kam das Terminal nur noch nicht in Gang, wartet das Büro so lange auch. Wartet im Fenster die Frage, ob dem Ordner zu trauen ist, bleiben Karte und Ordner bei dieser Sitzung, bis es zu ist, auch in einem gewöhnlichen Fenster, in dem das Büro sie noch nicht sieht. Ordner und Branch bleiben stehen, und der nächste Klick nimmt sie wieder, auf den neuesten Hauptbranch gebracht. Das gilt nur, solange dort nichts liegt, nie etwas entstand und niemand sitzt.
  - **Aufräumen:** Das Büro löscht danach nichts. Der Branch steht in der Git-Ansicht (3.4) unter „Kann weg“, sobald alles im Hauptbranch ist.
- **Von selbst weitermachen:** Wer startet, einzeln oder im Team, dem gehören die Karten, die seine Rolle in Arbeit hinterließ, auch mehrere und auch von mehreren Sitzungen, mit und ohne Übergabe, mit und ohne eigenen ersten Auftrag. Weitergegeben wird nur, was bei jemandem liegt, der nicht mehr da ist, und nur an die erste Sitzung mit der Rolle. Der Einstieg nennt die Karte.
  Wer keinen eigenen Auftrag hat und von dessen Rolle eine Übergabe am Board steht, bekommt dazu den Auftrag, dort weiterzumachen, wo sie aufhört, wie beim Ablösen (unten), genau einmal je Start. Ein eigener Auftrag bleibt, wie er ist. Klappt der Start nicht, hat jede Karte wieder, wer sie vorher hatte. Auf den Nutzer warten Rollen ohne Übergabe oder mit einer überholten (ohne Karte, und danach nahm oder bekam die Rolle eine Karte und übergab an ihr, und die ist inzwischen fertig), der Prüfer, eine zweite Sitzung derselben Rolle und wer im Startdialog ein altes Gespräch fortsetzt. Nichts startet dadurch von selbst. Je Büro abzuschalten (3.15), ab Werk an. Warum so: [ADR 0070](adr/0070-von-selbst-weitermachen.md).
- **Festes Team:** Der Nutzer stellt je Büro zusammen, wer zusammen kommt, und startet alle mit einem Klick. Warum so: [ADR 0039](adr/0039-feste-teams.md).
  - **Zusammenstellen:** Name und je Rolle, ob sie neu beginnt oder ihr letztes Gespräch fortsetzt, auf Wunsch Modell und Aufwand und ein erster Auftrag. Bis zu zwölf Teams je Büro, das erste ist der Standard. Beim ersten Mal schlägt das Büro vor, wer
    gerade da ist, sonst alle Rollen. „Neue Rolle …“ am Ende der Liste (10) legt eine an und hakt sie an; steht dort ein fertiges Team, gehört sie danach dazu, und das steht vorher da.
  - **Vor dem Start** stehen alle mit Haken da, jeder mit dem, womit er beginnt: „Macht weiter, Übergabe von gestern 23:56“, sein eigener Auftrag oder „Wartet auf dich“, dazu in jedem Fall, welche Karte mitkommt („Karte 12 kommt mit“). Wen der Nutzer abwählt, der fehlt nur dieses Mal. Darunter steht, was es braucht: Arbeitsspeicher nach dem Schnitt der letzten 7 Tage (3.8) und was gerade frei ist, dazu das Wochenlimit. Reicht der Speicher nicht,
    steht das da; starten lässt es sich trotzdem.
  - **Einer nach dem anderen,** die Leitung zuerst. Der Nächste startet, wenn sich der Vorige gemeldet hat, spätestens nach 15 Sekunden. „Abbrechen“ geht jederzeit: Wer schon startet, kommt noch, die anderen nicht.
  - **Wer schon da ist oder gerade kommt,** startet nicht noch einmal, auch nicht nach einem Neustart des Büros, und dasselbe Gespräch läuft nie zweimal. Gibt es das letzte Gespräch nicht mehr, beginnt die Rolle neu und es steht da.
  - **Klappt es bei einem nicht,** kommen die anderen trotzdem. Bei ihm steht, warum, mit „Noch einmal“, auch wenn Claude Code erst im Terminal mit einem Fehler endet oder das Terminal nicht aufgeht. „Noch einmal“ geht sofort, auch wenn das Fenster
    mit dem Fehler noch offen ist. Wer sich nach 15 Sekunden nicht meldet, ohne dass ein Fehler bekannt ist, ist nicht gescheitert: Dort fragt Claude Code vielleicht etwas.
  - **Nur auf Knopfdruck:** Weder beim Öffnen des Büros noch mit Windows startet ein Team. Wird das Büro mittendrin geschlossen, geht beim nächsten Mal nichts von selbst weiter.
  - **Der erste Auftrag** kommt als Nachricht des Nutzers an, sobald die Sitzung da ist.
  - **Für ein anderes Projekt** lässt sich ein Team kopieren (10).
- **Modell und Aufwand** je Teammitglied (Abschnitt 4) gehen immer mit `--model` und `--effort` in den Start, auch beim Fortsetzen. Im Fenster zum Starten stehen sie gleich da, vorbelegt mit der Wahl der Rolle. Wer dort etwas
  anderes nimmt, ändert damit die Wahl der Rolle, außer mit dem Haken „Nur für diese Sitzung“. Ändern lässt sie sich auch in der Karte und je Rolle in der Ansicht „Team“. Eine Änderung gilt ab dem nächsten Start; das steht dabei. Geht ein Gespräch mit einem
  anderen Modell weiter, steht da, dass es seinen Verlauf einmal neu einliest.
- **Schlanke Sitzungen,** je Büro ein Schalter: Ist er an, laden Sitzungen, die das Büro startet oder fortsetzt, von Plugins, MCP-Servern, Skills und eingebauten Werkzeugen nur, was der Nutzer angehakt hat. Eine Rolle kann mehr behalten als die anderen,
  etwa Blender nur die Grafik. Warum so: [ADR 0038](adr/0038-schlanke-sitzungen.md).
  - Es gilt ab dem nächsten Start. Wer läuft, behält, was er hat, und Sitzungen aus dem Terminal laden weiter alles. An den Einstellungen von Nutzer und Projekt ändert das Büro nichts.
  - **Nicht abschalten** lässt sich, was jede Sitzung im Team braucht: Lesen, Schreiben, Befehle, Rückfragen, Nachrichten, die Suche nach Werkzeugen, das Board und die Hooks des Büros.
  - **Kommt später etwas dazu,** ein neues Plugin etwa, laden schlanke Sitzungen es erst, wenn der Nutzer es anhakt. Was angehakt ist und gerade fehlt, stört keinen Start und steht mit „gerade nicht da“ in der Liste.
  - **Vorschlag:** Das Büro zählt in den Protokollen der letzten Tage, was seine Sitzungen benutzt haben. Vorgeschlagen ist, das zu behalten; hat ein Plugin, einen Server oder einen Skill nur eine Rolle benutzt, behält ihn nur sie. Bis der Nutzer zum ersten Mal
    speichert, steht der Vorschlag in den Häkchen, danach holt ihn ein Knopf. Abgeschaltet wird nie etwas von selbst. Was der Nutzer selbst mit `/` aufruft, zählt nicht mit; das steht dabei.
- **Rückfrage beantworten:** Fragt eine Sitzung mit `AskUserQuestion`, stehen Frage und Antworten auch in ihrer Karte und unter „Für dich“. Das Terminal zeigt sie weiter; wer zuerst antwortet, gilt, und im Büro verschwindet sie.
  Bei einer Frage mit einer Antwort genügt ein Klick. Bei mehreren Fragen auf einmal, oder wenn mehrere Antworten erlaubt sind, wählt der Nutzer erst alles und drückt dann „Antworten“. Zu jeder Frage kann er etwas
  Eigenes schreiben: statt der Vorschläge, oder dazu, wenn mehrere erlaubt sind. Holt die Sitzung die Antwort nicht ab, steht da, dass er im Terminal antworten soll. Freigaben und Pläne beantwortet er dort immer.
- **Bild oder Datei mitgeben:** in das Nachrichtenfeld einfügen (`Strg+V`) oder hineinziehen, bis zu fünf je Nachricht, jede bis 25 MB, auch ohne Text. Vor dem Abschicken steht darunter eine kleine Vorschau, und jede lässt sich wieder
  entfernen. Das Büro speichert sie unter `%LOCALAPPDATA%\Officorama\anhang`, nie im Projekt, unter einem eigenen Namen, und schreibt den vollen Pfad ans Ende der Nachricht. Wird sie zurückgezogen, gehen auch die Anhänge,
  außer jemand anderes hat sie auch bekommen. Nach sieben Tagen löscht es sie, und wenn es zusammen mehr als 1 GB sind, die ältesten zuerst. Das geht nur bei steuerbaren Sitzungen. Wie: [ADR 0027](adr/0027-anhaenge.md).
- **Übergeben und frisch weitermachen,** in der Karte jeder steuerbaren Sitzung mit einer Rolle, wo es Git gibt. Drei Schritte, die beiden Knopfdrücke macht der Nutzer:
  1. **Bitten:** Das Büro schlägt eine Nachricht vor (Schritt abschließen, committen, pushen, Übergabe ans Board schreiben: an jede ihrer Karten, ohne Karte für die Rolle), der Nutzer liest sie, ändert sie, wenn er will, und schickt sie ab.
  2. **Warten:** Das Büro wartet, bis die Sitzung die Nachricht bearbeitet hat und frei ist, die Übergabe neuer ist als ihr letzter Commit, an jeder ihrer Karten eine steht, die jünger ist als die Bitte, und in ihrem Ordner nichts Uncommittetes liegt. Bis dahin steht in der Karte,
     was fehlt, auch eine offene Rückfrage. Teilt sie den Ordner mit anderen, zählt nur, was sicher von ihr ist; der Rest steht als Hinweis dabei. Ob schon gepusht ist, sagt die Ampel. Abbrechen geht jederzeit: Was noch wartet, wird zurückgezogen, was sie schon gelesen hat, macht sie zu Ende.
  3. **Ablösen:** „Frische Sitzung starten“ öffnet eine neue mit derselben Rolle, demselben Modell und Aufwand und dem ersten Auftrag, dort weiterzumachen, wo die Übergabe aufhört. Ihre Karten hat sie da schon. Ist für die Rolle etwas anderes gewählt, bietet die Karte das an.
     Hat der Nutzer die Rolle seit der Bitte umbenannt (10), startet sie mit dem Namen, der jetzt gilt.

  Die alte Sitzung läuft weiter, das Büro beendet sie nie. Sie räumt den Tisch, sitzt ohne Rolle an einem freien, auch am Board hat sie keine mehr, und dort steht, dass ihr Fenster zu kann, bei einem Terminal im Hintergrund, dass `/exit` sie beendet. Hat jemand Drittes schon dieselbe Rolle, fragt das Büro nach. Alles gilt auch nach einem
  Neustart des Büros. Setzt der Nutzer die alte Sitzung später fort, hat sie ihre Rolle wieder; auch dann fragt das Büro vorher. Warum so: [ADR 0035](adr/0035-uebergeben-und-abloesen.md).
- **Nach jeder Karte frisch weitermachen,** im selben Fenster und nur, wer fertig ist; die anderen arbeiten ungestört. Hat eine Sitzung ihre Karte abgegeben und keine andere, steht das in ihrer Karte unter „Nach der Karte“. „Frisch weitermachen“
  leert ihren Kontext mit `/clear`, der Einstieg vom Board sagt ihr, wer sie ist, und eine Nachricht weckt sie zu ihrer nächsten Karte. Warum so: [ADR 0042](adr/0042-frisch-weitermachen.md).
  - **Erst, wenn alles gesichert ist:** Ihre Übergabe steht an der Karte, nichts von ihr ist uncommittet, kein Helfer oder Befehl läuft, keine Frage von ihr ist offen, keine Nachricht wartet oder kam eben erst an, und sie ist frei. Sonst steht da, was fehlt.
    Arbeitet noch jemand in ihrem Ordner, weiß das Büro von uncommittetem Code nicht, wem er gehört. Dann steht das da, von selbst geschieht nichts, und der Nutzer entscheidet mit dem Knopf.
  - **Je Büro** unter „An alle im Büro“ und in den Einstellungen (3.15): nichts tun, den Nutzer fragen (voreingestellt) oder von selbst. Von selbst geht es nur mit einer nächsten Karte. Die Leitung macht nur auf Knopfdruck frisch weiter, wenn sie übergeben hat und der Nutzer ihr
    seitdem nicht mehr schrieb.
  - **Ohne Neustart** rät das Büro, und von selbst macht es das dann auch so, wenn die Karte zurückkam, die nächste dieselben Dateien berührt oder ihr Kontext noch klein ist (unter 80.000 Tokens, einstellbar). Der Grund steht dabei.
  - **Nie zwei an derselben Karte:** Zuerst steht am Board, dass sie der Person zugestellt ist, dann weckt das Büro sie. Was schon zu jemandem unterwegs ist, bekommt niemand anderes. Scheitert das Leeren, ist die Karte sofort wieder frei.
  - **Klappt es nicht,** bleibt alles, wie es war, der Grund steht da, und die Karte bietet „Übergeben und frisch weitermachen“ an. Das Büro leert nie mitten in der Arbeit, nie über einen angefangenen Text oder einen Dialog hinweg. Bleibt sein eigenes `/clear` in der Eingabezeile stehen, nimmt es genau dieses wieder heraus.
  - **Ein stiller Hinweis** von anderen Sitzungen hält nicht auf. Er kommt im neuen Gespräch an.
  - **Das alte Gespräch** bleibt gespeichert. Ist die Person gegangen, öffnet „Altes Gespräch öffnen“ es wieder.
  - **Andere Fenster:** Hat das Büro die Sitzung nicht im Hintergrund gestartet, steht nur da, dass jetzt ein guter Zeitpunkt für `/clear` ist.
- **Nachricht schreiben**, an eine Person oder an alle im Büro. Arbeitet die Sitzung, bekommt sie die Nachricht nach dem laufenden Schritt, sonst sofort. Die Karte zeigt „wartet“ und
  dann „zugestellt um 14:03“. Solange sie wartet, lässt sie sich zurückziehen. Vor einer Nachricht an alle steht da, wen sie erreicht und wen nicht.
  - **Rührt sie sich nicht:** Hat eine freie Sitzung eine Nachricht abgeholt und beginnt danach zwei Minuten lang keinen Zug, steht an jeder solchen Nachricht statt „zugestellt“ „abgeholt um 14:03, rührt sich nicht“, auf ihrem Schild „steht still“, und in der Karte und in „Für dich“ (11) der Rat, in ihrem Terminal `Esc` zu drücken, mit „Fenster nach vorn“ oder „Terminal zeigen“.
    Beginnt sie doch, geht sie nach Hause oder steht sie auf „Hold“, verschwindet das von selbst. Das Büro schickt nichts noch einmal: Läuft sie weiter, liest sie, was sie abgeholt hat. So lange bekommt sie auch keine Karte, und eine, die sie schon abgeholt hat, bekommt niemand anderes.
- **Antworten lesen:** Was die Sitzung antwortet, steht im Gespräch in ihrer Karte (2), auch bei Sitzungen, denen das Büro nicht schreiben kann. Das Kennwort aus [ADR 0003](adr/0003-briefkasten.md) steht dort nie.
- **Arbeiten am Board** (3.9): Jede Sitzung, die das Büro startet oder fortsetzt, bekommt Werkzeuge dafür: `aufgaben` (was für sie ansteht, oder eine Spalte), `karte`, `nehmen`, `melden`, `abgeben` (zum Prüfen, mit dem Stand aus Git, oder unfertig
  zurück), `pruefen`, `vorschlagen`, `fragen`, `wissen` und `aufgefallen`. Die Leitung hat statt `vorschlagen` `anlegen` und `ordnen`: zurückstellen und wieder einplanen, was sie selbst zurückstellte, verteilen, umsortieren, Priorität und was eine Karte braucht. Welche Antwort freigibt, steht in `braucht` dabei: `"12: Ja"`. Eine Idee einplanen kann nur der Nutzer. Mit `auftrag` gehört eine Karte bei beiden zu einem Auftrag des Nutzers, und `aufgaben` liest einen ganz. `melden` mit `aufgeteilt` sagt, dass jeder Wunsch darin eine Karte hat. Vor `pruefen` steht in `aufgaben` und `karte`, wer sie schon prüft. Es gelten die Regeln aus 3.9. Kein Werkzeug beantwortet eine Frage, löscht etwas, liest
  den Inhalt von Dateien oder erreicht ein anderes Büro. Ein paar Sätze beim Start sagen, dass es das Board gibt und dass es statt `AUFGABEN.md` gilt, auch wenn noch nichts daran hängt.
  - **Einstieg:** Beim Start, beim Fortsetzen, nach `/clear` und nach einer Zusammenfassung bekommt die Sitzung von selbst, was sie zum Anfangen braucht, und jederzeit mit `einstieg`: ihre Rolle und deren Aufgabe, ihre Karte mit der letzten
    Übergabe, wer an denselben Dateien arbeitet, neue Antworten des Nutzers, höchstens drei passende Titel aus dem Wissen, die anderen Rollen im Team mit einem halben Satz und wo mehr steht; ohne Karte, was als Nächstes für sie ansteht. Höchstens rund 1.500 Tokens. Danach kommen auf eigenem Platz ihre Arbeitsregeln (6), höchstens 6.500 Zeichen, rund 3.400 Tokens, nie eine halbe, und bei der Leitung, wie viele zugleich arbeiten sollen. Er entsteht nur aus dem, was am Board steht, ohne KI. Was nicht
    hineinpasst, wird sichtbar gekürzt: „… mehr mit Karte 12“. Bei den Rollen bleiben dann nur die Namen. Nur die Übergabe steht immer ganz da. Wie: [ADR 0040](adr/0040-einstieg.md).
  - **Arbeitsregeln:** `regeln` nennt alle, die für sie gelten, auch die, die nicht in den Einstieg passten; der Rest kommt sonst von selbst als stiller Hinweis. Mit `regel_vorschlagen` schlägt die Leitung dem Nutzer eine vor (6).
  - **Änderung aus dem Meeting:** Überlässt der Nutzer es ihr (6), sagen `einstieg` und `aufgaben` der Leitung, dass eine auf sie wartet. `regel_entscheiden` ohne Angaben zeigt sie mit Zahlen, Beiträgen und Zusammenfassung, mit `nummer` und `gut` entscheidet sie. Sonst wird sie abgewiesen.
  - **Wissen:** `wissen` sucht nach Wörtern, auch „tueren“ für „Türen“, und nennt höchstens zehn Titel; ohne Wörter, was für die eigene Rolle ist. Ganz liest es `karte`. Mit `titel` und `art` trägt es ein, mit `ueberholt` ersetzt es oder erklärt
    für überholt. Entscheidungen kann es nur lesen.
  - **Aufgefallen:** Gibt jemand eine Karte zum Prüfen, fragt die Antwort, ob ihm etwas auffiel, das anderen hilft. `aufgefallen` nimmt es auf (3.9), jederzeit auch mitten in der Arbeit, und sagt, wohin es geht. Ohne `punkte` liest es, was für das nächste Meeting vorgemerkt ist.
  - **Hinweise aus dem Team:** Was jemanden jetzt betrifft, legt das Büro in dessen Briefkasten. Es weckt und unterbricht dafür niemanden: Der Hinweis kommt beim nächsten Schritt oder mit der nächsten Nachricht mit, bei Hold nach „Weiter“. In der Karte steht er unter den Nachrichten als „Hinweis aus dem Team“. Er kommt genau einmal an.
    Wer geht, bevor er ihn las, hat ihn nicht bekommen, dann wartet er wieder. Kann das Büro einer Sitzung nicht schreiben oder ist es zu, nennt ihn `aufgaben`. Zieht der Nutzer ihn zurück, solange er wartet, ist der Beitrag damit geschlossen und geht an niemanden mehr. Wird ein Beitrag geschlossen, verschwindet er auch aus jedem Briefkasten, in dem er noch ungelesen liegt.
  - **Der Hauptbranch ist weiter:** Kommt dort etwas Neues an, egal durch wen, sagt es das Büro denen, deren Branch dieselben Dateien ändert, committet oder noch nicht, auch ganz neue: welche Karte, welche Dateien, welcher Commit, höchstens fünf davon. Wer nicht betroffen ist, bekommt nichts, ebenso, wer keinen eigenen Branch in einem eigenen Worktree hat. Auch das ist ein stiller Hinweis.
    Eine Minute lang sammelt es, dann ist es einer für alles. Kommt mehr dazu, bevor sie ihn las, ersetzt der neue den alten und nennt beides. Was alle ständig ändern (`gemeinsame_dateien`, 3), zählt nicht. Je Büro ein Schalter, ab Werk an (3.15). Warum so: [ADR 0066](adr/0066-dem-hauptbranch-folgen.md).
  - **Aufholen als erster Schritt:** Ist es für ihren Branch nötig (3.4), steht das in ihrer nächsten Karte, beim Weitermachen und im Einstieg vor allem anderen, mit den Dateien, die zusammenstoßen. Eine Karte, die vom Zusammenführen zurückkommt, sagt es schon selbst.
    Startet das Büro jemanden im Worktree eines alten Branches, beim Fortsetzen und beim Ablösen, sieht es vorher nach, damit es schon im ersten Einstieg steht. Es gilt auch, wenn der Branch im Hauptbranch schon angekommen ist, denn wer dort weiterarbeitet, baut sonst auf altem Stand. Hat er mit dem Hauptbranch keinen gemeinsamen Anfang, sagt es nichts.
  - **Zeigen:** `fragen`, `melden` und `abgeben` nehmen unter `dateien` bis zu zehn Bilder, Filme oder Klänge, die der Nutzer dort sehen soll (3.9). Fehlt eine, liegt sie außerhalb oder ist sie kein Medium, antwortet das Werkzeug damit, und nichts davon wird geschrieben.
  - **Übergeben:** `melden` mit `uebergabe` schreibt die Übergabe an die eigene Karte, mit `nummer` 0 für die Rolle (3.9). Die Antwort nennt, wohin sie kam.
  - **Sparsam:** Listen nennen Nummer, Titel, Spalte und Rolle in höchstens 20 Zeilen, eine Änderung antwortet mit einer Zeile. Alle Beschreibungen zusammen bleiben je Sitzung unter 2.050 Tokens, bei der Leitung unter 2.600, nur beim Prüfer sind es mehr, „meine Aufgaben“ mit 30 Karten unter 400.
  - **Es geht auch, wenn das Büro zu ist,** und ein Update nimmt laufenden Sitzungen das Board nicht. Fällt es aus, liest die Sitzung in einem Satz, warum, und arbeitet weiter. Wie: [ADR 0033](adr/0033-board-fuer-sitzungen.md).
  - **Beantwortet der Nutzer eine Frage,** kommt die Antwort als Nachricht zu dem, der sie braucht: zu der Rolle, die in der Frage steht (`fuer`), sonst zu dem, der die Karte hat, sonst zu dem, für den sie ist, ohne Karte zu dem, der gefragt hat. Hat der Nutzer die Karte selbst, zählt er dabei nicht. Abgelöste bekommen nichts mehr, es gilt die Frische.
    In der Nachricht steht, dass der Nutzer selbst am Board geantwortet hat, dazu Frage, Karte, Antwort (nach 2.000 Zeichen gekürzt) und Grund, sonst nichts. Hat jemand anderes gefragt, etwa die Leitung, bekommt er nur einen Hinweis, der ihn nicht weckt: wer die Antwort hat, und dass er sie nicht weitergeben muss.
  - **Ist eine Karte nicht mehr freigegeben** (3.9), an der jemand arbeitet, weil der Nutzer seine Antwort änderte oder erst jetzt jemand die Bedingung eintrug, bekommt er es als Nachricht: Frage, Antwort, welche Antwort sie braucht, dass er die Karte behält und dass er anhalten und es klären soll. Wartet sie danach auf nichts mehr, weil die Antwort wieder stimmt oder die Bedingung oder die Voraussetzung wegfiel, erfährt er auch das. Sperrt noch eine zweite Frage, erfährt er nichts. Jedes davon einmal, auch über einen Neustart.
    - **Läuft gerade niemand mit dieser Rolle,** wartet sie am Board und steht in der ersten Nachricht der nächsten Sitzung mit ihr. Wer geht, ohne sie zu lesen, hat sie nicht bekommen: Dann wartet sie wieder.
    - **Jede kommt genau einmal an,** auch wenn das Büro dazwischen neu startet oder ein Start lange auf den Nutzer wartet: Nach zwei Minuten nimmt das Büro sie dort wieder heraus, und wer zuerst da ist, bekommt sie. Ändert der Nutzer sie, geht die neue denselben Weg.
    - **Kann das Büro dieser Sitzung nicht schreiben,** steht es an der Frage und unter „Für dich“ (11). Ruft sie selbst `aufgaben` auf, liest sie die Antwort dort ganz. Danach nennt `aufgaben` sie noch eine Woche lang kurz, auch der nächsten Sitzung mit dieser Rolle.
    - Warum so: [ADR 0071](adr/0071-antworten-zustellen.md).
  - **Aus dem Terminal gestartet:** Unter dem Grund in ihrer Karte zeigt „Befehl zeigen“ einen Befehl zum Kopieren. Der Nutzer beendet die Sitzung im Terminal und fügt ihn dort ein; sie macht dann mit dem Board weiter. Steuern kann das
    Büro sie dadurch nicht.
- **Nächste Aufgabe von selbst** (3.9), ein Schalter je Büro unter „An alle im Büro“, aus voreingestellt. Ist er aus oder hält ihn eine Grenze an, steht in der Karte einer freien Person „Nächste Karte geben“. Der Knopf gilt sofort und ohne die Grenzen.
  Warum so: [ADR 0050](adr/0050-aufgaben-zustellen.md).
  - **Wer was bekommt:** Ist eine Sitzung seit zehn Sekunden frei, schickt ihr das Büro die oberste Karte, die für ihre Rolle oder sie selbst bestimmt ist und auf nichts wartet: erst nach Priorität, dann nach dem Platz in der Spalte, was zu prüfen ist, vor
    Neuem. Sind mehrere mit der Rolle frei, bekommt sie, wer am längsten nichts zu tun hat. Was noch niemand verteilt hat, bleibt bei der Leitung.
  - **Frei ist,** wer nicht arbeitet, nicht wartet, nicht angehalten ist, keine Karte hat, nicht übergibt, dessen letzter Zug nicht an einem Fehler abriss, für den kein Helfer mehr arbeitet und zu dem keine Nachricht unterwegs ist.
  - **Was unter „Prüfen“ liegt,** bekommt der Tester (auch die Rolle „Test“). Erreicht das Büro keinen, der nicht selbst daran gebaut hat, prüft jemand anderes, die Leitung nur, wenn es sonst niemand kann. Arbeitet der Tester gerade, wartet sie auf ihn.
    Welche Rollen dann mitprüfen, wählt der Nutzer in der Ansicht „Team“, voreingestellt alle.
  - **Erst, was liegen blieb:** Hängt eine Karte einer Rolle noch bei einer Sitzung, die nicht mehr da ist (3.9), bekommt niemand mit dieser Rolle von selbst eine neue, auch nicht zum Prüfen. In der Karte der Person steht, welche es ist. „Nächste Karte geben“ geht trotzdem. Andere Rollen betrifft es nicht.
  - **Karten an denselben Dateien gehen nacheinander hinaus.** Ändert eine laufende Karte, eine beim Prüfen oder ein Branch, der noch nicht im Hauptbranch ist, gerade eine der Dateien, wartet die Karte, und die nächste passende geht hinaus. Es zählt, was an den Karten steht (Dateien, Ordner, Muster), und was Git sieht, Umbenanntes mit beiden Namen. `gemeinsame_dateien` (3) zählen nicht, der eigene Branch dessen, der sie bekäme, auch nicht, und wer prüft, wartet nie. Sitzt dort noch jemand mit einer Karte in Arbeit oder beim Prüfen, etwa im Hauptordner, zählt das Uncommittete in diesem Ordner. An der Karte steht „Wartet: Karte 28 ändert game/hafen/kran.gd“, ohne Karte der Branch, ohne beides der Ordner.
    Steht an einer Karte keine Datei, geht sie hinaus, und an ihr steht „Dateien unbekannt“, bis sie fertig ist. „Nächste Karte geben“ geht trotzdem, mit demselben Hinweis am Knopf und in der Nachricht, und nimmt zuerst eine, die niemandem in die Quere kommt. Auch „Dafür jemanden starten“ geht, mit dem Hinweis im Auftrag. Wer eine Karte selbst nimmt, liest denselben Hinweis in der Antwort. Was Git sieht, erfährt das Werkzeug vom offenen Büro; ist es länger als zehn Minuten zu, zählt dort nur, was am Board steht.
    Wartet eine länger als vier Stunden nur deswegen, geht sie an die Leitung. Verteilt die sie neu, wartet sie darauf nicht noch einmal. Ist der Schalter aus, im Feierabend und am Wochenlimit zählt die Zeit nicht. Warum so: [ADR 0091](adr/0091-dieselben-dateien.md).
  - **Der Prüfer bekommt nie eine Karte,** weder zum Bauen noch zum Prüfen, auch nicht auf Knopfdruck: Er misst zum Rückblick und soll vorher an nichts mitgearbeitet haben. Darum lässt sich auch keine an ihn verteilen: Seite, `anlegen` und `ordnen` lehnen es ab und sagen, warum. Hängt von früher noch eine für ihn am Board, gilt sie als nicht verteilt und liegt wieder bei der Leitung; ebenso, wenn eine Rolle in „Prüfer“ umbenannt wird, er jemanden ablöst oder eine Karte, die er baute, vom Zusammenführen zurückkommt. Ist eine Karte für eine bestimmte Person, zählt deren Rolle, nicht ihr Name: Ist oder wird sie Prüfer, nimmt das offene Büro ihr nach wenigen Sekunden ab, was unter „Als Nächstes“ für sie liegt, auch ohne „Nächste Aufgabe von selbst“, und es steht im Verlauf. Woran sie schon arbeitet, behält sie. Selbst nehmen darf er eine, die noch niemandem gehört. Warum so: [ADR 0064](adr/0064-wer-prueft-und-wer-zurueckholt.md).
  - **Niemand prüft umsonst:** Urteilt jemand anderes, während eine Karte zum Prüfen zugestellt ist, nimmt das Büro die ungelesene Nachricht zurück. Ist sie gelesen, kommt ein Hinweis, dass es erledigt ist, ohne jemanden zu wecken.
  - **Grenzen,** einstellbar: Höchstens vier arbeiten zugleich, und ab 90 % des Wochenlimits geht nichts mehr hinaus. Die Zahl steht nur hier: Die Leitung liest sie im Einstieg und erfährt jede Änderung als stillen Hinweis. Ist das Limit unbekannt, hält es nichts auf, und das steht dann beim Schalter. Ab dem Klick auf „Feierabend“ ruht es, auch über Nacht und nach einem Neustart, bis der Nutzer
    „Doch weitermachen“ oder „Weiter zustellen“ drückt oder den Schalter neu einschaltet.
  - **Der Schalter wirkt sofort:** Was noch niemand gelesen hat, kommt beim Ausschalten und beim Feierabend zurück. Was gelesen ist, bleibt bei der Person. Leert das Büro gerade ihren Kontext, um ihr danach
    eine Karte zu geben, führt es das noch zu Ende.
  - **Jede Karte geht genau einmal hinaus.** Zuerst steht es am Board, dann geht die Nachricht ab. Das gilt auch, wenn das Büro dazwischen neu startet.
  - **Bleibt eine Karte liegen,** weil die Person sie las und zwei Minuten nach ihrem Zug nichts mit ihr getan hat, geht sie wieder hinaus. Beim zweiten Mal, oder wenn sie zum zweiten Mal zurückkommt (wieder offen oder zurückgegeben, nicht vom Nutzer), geht
    sie an die Leitung. Lässt auch die sie zweimal liegen, geht sie nicht mehr von selbst hinaus. Verteilt die Leitung sie neu oder gibt die Merge-Schlange sie zurück, zählt es von vorn. Holt eine Sitzung die Nachricht zwei Minuten lang nicht ab, kommt die Karte zurück, ohne zu zählen, und diese
    Sitzung bekommt erst wieder eine, wenn sie seitdem etwas getan hat. Kommt eine Karte so nicht mehr von selbst, steht in der Karte der Person der Knopf „Nächste Karte geben“, auch wenn der Schalter an ist. Was zu oft liegen blieb, ist dabei zuletzt dran.
  - **Zu sehen** ist es am Board („Zugestellt an Spiel“) und in der Karte der Person. Im Verlauf der Karte und als Nachricht im Tagesverlauf (11) steht, wer was wann bekam. Eine Sitzung startet dafür nie.
    Unter „Nachrichten“ und im Tagesverlauf steht auch bei einer Karte, die von selbst kam, der Nutzer als Absender: Der Briefkasten kennt keinen Absender. Dass sie vom Büro kommt, sagen ihr Text und der Verlauf der Karte.
  - **Was die Merge-Schlange zurückgibt** (3.4), geht auch bei ausgeschaltetem Schalter von selbst hinaus, mit dem Grund. Grenzen und Feierabend gelten.
  - **Was noch in `AUFGABEN.md` steht** (3.13), geht nicht hinaus, auch nicht auf Knopfdruck. Erst wenn es am Board hängt, gilt dafür, was eingestellt ist.
  - **Zusammen mit „Nach jeder Karte“:** Ist dort „von selbst“ gewählt, geht das vor: Erst wird der Kontext leer, dann kommt die Karte. Fehlt dazu noch etwas, wartet das Zustellen zwei Minuten und gibt ihr die Karte dann im selben Gespräch. Steht dort „fragen“,
    kommt die Karte ohne Leeren. Ist der Schalter an, gelten seine Grenzen und der Feierabend auch für das Weitermachen von selbst. Bietet „Nach der Karte“ dieselbe Karte schon an, steht „Nächste Karte geben“ nicht noch einmal da.
- **Zahlen und Änderungen** (7.1): Nur eine Sitzung mit der Rolle „Prüfer“ bekommt dazu `zahlen` (alles, oder eine Änderung mit ihren Fällen), `aenderung` (eintragen, oder einen Hinweis dazuschreiben) und `fall` (eintragen oder herausnehmen). Jede andere trüge deren Beschreibung umsonst mit.
- **Hold** und **Weiter**, für eine Person, ein Büro oder alle („ich will jetzt spielen“). Die Sitzung hält vor ihrem nächsten Schritt an und verbraucht nichts; was gerade läuft, etwa ein Test in
  Godot, läuft zu Ende. Die Karte zeigt „hält an …“, dann „angehalten seit …“. Nachrichten an eine angehaltene Sitzung kommen beim Weiterlaufen an. Hold bleibt bestehen,
  wenn das Büro geschlossen wird; beim Schließen fragt es deshalb nach, ob erst alle weiterlaufen sollen, und `officorama weiter` löst alles auch ohne Oberfläche. Läuft dann jemand nicht weiter, bleibt
  das Büro offen und sagt, wer.
- **Meeting einberufen** startet den Prüfer mit dem Auftrag, es zu leiten (6). Ist schon einer da, bekommt er den Auftrag als Nachricht.
- **Feierabend** gilt für ein Büro und braucht keine Leitung. Der Nutzer sieht vorher, wer Bescheid bekommt, und kann die Texte ändern (2).
  - **Bescheid an alle direkt:** die laufende Aufgabe fertig machen, wenn das in der eingestellten Zeit geht (30 Minuten, 5 bis 240), sonst an sauberer Stelle aufhören, nichts Neues anfangen, alles committen und pushen, Übergabe schreiben, und sagen, ob noch
    etwas Langes läuft. Die Leitung bekommt einen eigenen Text: nichts mehr verteilen, Fertiges zusammenführen, offene Fragen sammeln. Sie ist als Letzte fertig. Wer frei ist und alles gesichert und übergeben hat, wird nicht geweckt. Liegt in ihrem Ordner etwas, das auch von anderen sein kann, hört sie es auch.
  - **Fertig** ist, wer frei ist, nichts Uncommittetes oder Ungepushtes hat, nach dem Bescheid übergeben hat und auf nichts wartet. Eine offene Frage am Board hält niemanden auf, die Antwort bekommt die nächste Sitzung.
  - **Wer den Abend aufhält:** eine offene Freigabe oder Rückfrage, Hold, das Limit oder ein Abbruch, oder die Zeit ist um. Der Nutzer wählt „Noch 15 Minuten“, „Zwischenstand sichern und Schluss“ (eine zweite Nachricht) oder „Ohne sie weiter“; dann bleibt sie, und niemand wartet auf sie. Dasselbe gilt, wenn er jemanden fortsetzt, der schon gegangen war.
  - **Nach Hause schicken:** Wer fertig ist, dessen Sitzung beendet das Büro mit `/exit`; das Gespräch bleibt gespeichert und lässt sich fortsetzen. Der Nutzer kann das abwählen, dann bleiben alle da. Einzeln geht es auch aus der Karte, ohne Feierabend, unter denselben Bedingungen. Von selbst geht
    niemand, solange die Ampel etwas nicht weiß oder in ihrem Ordner Uncommittetes oder Ungepushtes liegt, das auch von anderen sein kann. Klappt es dreimal nicht, steht da, warum. Hängt es bei mehreren am selben Grund, steht das auch in „Für dich“ (11), mit dem Weg von Hand.
    Ein stiller Hinweis hält niemanden auf und entfällt, wenn sie geht: Der nächste Einstieg vom Board sagt dasselbe. Eine Nachricht, die weckt, geht immer vor, auch wenn `/exit` schon in der Eingabezeile steht; dann nimmt das Büro es wieder heraus.
  - **Vorher Meeting:** In Büros mit Team schlägt das Büro nach dem Rhythmus (6) vor, ob heute eines ist, und sagt, warum. Sind seit dem letzten weniger als drei Aufgaben fertig, schlägt es vor, es ausfallen zu lassen. Der Nutzer entscheidet, auch noch mittendrin („Meeting ausfallen lassen“).
    Es beginnt, wenn alle übergeben haben: Das Büro startet den Prüfer als frische Sitzung, und er hält es allein (6). Gibt es keine Rolle Prüfer, leitet es die Leitung. Hat der Nutzer seit dem Klick selbst eines einberufen, ist das heute dieses, auch wenn es schon gehalten ist. Steht das Ergebnis am Board, setzen sich alle an den Tisch (6), danach geht einer nach dem anderen. Ist der Letzte weg, geht das Licht aus.
    Kommt der bestellte Prüfer erst, wenn das Meeting schon ausgefallen oder gescheitert ist, geht er wieder nach Hause, auch wenn alle anderen schon weg sind. Las er seinen Auftrag schon, macht er ihn vorher fertig. Lässt der Nutzer das Meeting ausfallen, gilt der Bescheid zum Feierabend weiter.
    Kommt der Prüfer nicht, geht er vorher, trägt er nichts ein, reicht das Limit nicht oder dauert es zu lange, steht da, woran es lag, und der Feierabend geht weiter.
  - **Tagesabschluss:** eine Seite je Büro und Tag, auch später nachzulesen, 100 Tage lang: heute fertig, je Person der nächste Schritt aus ihrer Übergabe, Fragen an den Nutzer (ein Vorschlag aus dem Meeting nur, wenn er selbst entscheidet), die Änderung aus dem Meeting, was noch läuft, Verbrauch des Tages, darüber die Ampel. Dazu merkt er sich je Person, mit welchem Modell und Aufwand sie zuletzt lief und was da für ihre Rolle gewählt war. Er nennt nur, was belegt ist. Fehlt eine Übergabe oder war etwas nicht zu lesen, steht das da.
    Er entsteht mit dem Klick auf „Feierabend“ und liegt in `tagesabschluss.json` neben den Einstellungen. Vollständig ist er erst, wenn alle weg sind, auf die jemand wartet, oder fertig, wenn der Nutzer das Nach-Hause-Schicken abgewählt hat. Schließt der Nutzer das Büro vorher, steht darin, wie es bis dahin war. Der Tag geht bis 5 Uhr früh. Bei einem zweiten Feierabend am selben Tag bleibt der Schritt jeder Rolle stehen, die dann nicht mehr dabei war, und die Änderung aus dem Meeting davor, bis ein neues gehalten ist.
  - **„Weitermachen“** startet das Team aus dem letzten Tagesabschluss mit frischen Sitzungen, einen nach dem anderen, ohne die, die schon da sind. Jeder bekommt Rolle, Aufgabe und seinen nächsten Schritt als ersten Auftrag, dazu den Einstieg vom Board, und übernimmt die Karten der Sitzung von gestern. Die Änderung aus dem Meeting nennt nur der Einstieg: denen, für die sie gilt, und nur, solange sie gilt (6).
    Jeder behält Modell und Aufwand vom Abend. Weicht das von der Wahl für die Rolle ab, steht es vor dem Klick bei „Weitermachen“ und im Tagesabschluss bei der Person. Hat der Nutzer die Wahl für die Rolle seit dem Klick auf „Feierabend“ geändert, gilt sie, ebenso, wenn das Modell vom Abend nicht bekannt ist. Wie: [ADR 0069](adr/0069-meeting-und-tagesabschluss.md).
  - **„Doch weitermachen“** sagt allen Bescheid, die davon gehört haben und noch da sind.
  - **Nichts von selbst:** Solange er läuft, beginnt niemand von selbst die nächste Karte. Er gilt auch nach einem Neustart des Büros weiter und endet, wenn danach jemand Neues kommt, spätestens nach 16 Stunden, oder wenn der Nutzer das Büro schließt.
  - **Im Terminal Gestartete** kann das Büro nicht benachrichtigen und nicht beenden. Wessen Fenster in Windows Terminal steht, bekommt den Bescheid, `/exit` tippt dort der Nutzer. Meldet sich jemand nicht mehr über die Hooks (3.14), gilt dasselbe wie im Terminal. Wie: [ADR 0049](adr/0049-feierabend.md).
- **Terminals im Hintergrund:** Neue und fortgesetzte Sitzungen haben kein sichtbares Fenster, in der Taskleiste steht nur das Büro. Beim Starten lässt sich das abwählen, dann öffnet jede ihr Fenster in Windows Terminal, ohne Windows Terminal in einer gewöhnlichen Konsole; die
  Wahl gilt für jeden Start.
  - **Keine läuft unbemerkt:** Jede versteckte steht im Büro und ist mit einem Klick zu sehen. Wird ihr Büro geschlossen, kommt ihr Fenster von selbst. Versteckt werden nur Fenster, die das Büro selbst geöffnet hat.
  - **Ein Klick hält niemanden an:** Eine klassische Konsole hält das Programm darin an, solange etwas markiert ist, und Claude Code meldet sich dabei weiter als frei. Darum beginnt ein Klick in Fenstern, die das Büro im Hintergrund oder ohne Windows Terminal öffnet, keine Markierung mehr; andere Konsolen bleiben, wie der Nutzer sie eingestellt hat. Kopieren geht über das Menü des Fensters, „Bearbeiten“, „Markieren“ (README).
    Ist länger als fünf Sekunden etwas markiert, steht in der Karte „Im Terminal ist etwas markiert, sie steht still“, mit dem Knopf zum Fenster und „Markierung aufheben“, das nur diese eine Markierung aufhebt. Sitzungen, die vor dieser Fassung starteten, melden Markierungen nicht; bei ihnen hilft der Hinweis nach zwei Minuten (oben).
  - **„Terminal zeigen“ und „Terminal verstecken“** stehen unten in der Karte, „Alle zeigen“ und „Alle verstecken“ unter „An alle im Büro“, sie gelten für alle Büros. Das X des Fensters ist ausgeschaltet, denn es beendete die
    Sitzung; das Büro sagt es dazu und nennt `/exit`.
  - **Braucht jemand etwas im Terminal,** hebt die Person die Hand, und „Terminal zeigen“ steht gleich dabei, in der Karte und in „Für dich“: bei einer Freigabe, wenn sich eine Sitzung 15 Sekunden nach dem Start nicht meldet (dann
    fragt Claude Code etwas, das nur dort steht, etwa ob es dem Ordner trauen darf) und wenn Claude Code mit einem Fehler endet. Nach einem Fehler bleibt das Fenster, bis der Nutzer die Eingabetaste drückt.
  - **Büro schließen:** Es fragt, ob die Versteckten weiterlaufen oder ihre Fenster zeigen sollen. Beim nächsten Start findet es alle wieder, auch nach einem Absturz. `officorama fenster` zeigt alle ohne Oberfläche.
  - Warum so: [ADR 0037](adr/0037-terminals-im-hintergrund.md).
- **Fenster nach vorn** holen. Laufen dort mehrere Sitzungen als Reiter, steht da, wie der richtige heißt. Steht etwas im Nachrichtenfeld, kopiert derselbe Knopf es vorher in die Zwischenablage.
- **Feierabend-Ampel**, nur lesend. „PC kann aus“, wenn in keinem Büro eine Sitzung arbeitet, auf den Nutzer wartet oder auf Hold steht, jede Übergabe neuer ist als der letzte Commit
  ihrer Rolle (auch bei Rollen, die nicht zu denen des Büros gehören), an jeder Karte in Arbeit eine von dem steht, der sie hat (wer gegangen ist, zählt dabei nicht), kein Worktree uncommittete oder nicht gepushte Änderungen hat und weder Godot noch Blender einer Sitzung läuft. Sonst steht da, was noch fehlt und bei wem.
  Wer noch laufende Helfer oder Hintergrundbefehle hat, arbeitet noch. Ein Büro ohne Git hat nichts zu sichern, ein Repo ohne Gegenstelle nichts zu pushen. Eine Übergabe zählt
  nur am Board. Die eigene Kopie des Boards im Projekt zählt nicht als uncommittet (3.10). Weiß die Ampel etwas nicht, ist sie nicht grün: Der Ordner eines Büros fehlt, oder jemand wurde nach dem letzten Blick ins Git fertig.

Steuern lassen sich nur Sitzungen, die das Büro gestartet hat (`steuerbar`). Bei anderen steht unten in der Karte statt Feld, „Senden“ und „Hold“ eine Zeile mit dem Grund und „Fenster nach vorn“ oder „Im Büro
fortsetzen“. Ein Klick auf den Grund zeigt den Weg: Sitzung im Terminal beenden, im Büro „fortsetzen“. Das Feld steht dort nur, solange ein Text oder Anhang darin ist, etwa ein vorbereitetes Meeting an die Leitung: „Text
kopieren und Fenster nach vorn“ geht bei jeder laufenden Sitzung. Wie das Starten geht: [ADR 0021](adr/0021-sitzungen-starten.md).

Das Programm tippt nur zweierlei: `/clear` und `/exit`, und nur in das Fenster einer Sitzung, die es selbst gestartet hat. In fremde Fenster tippt es nichts. Hebt es eine Markierung auf, gilt das nur dem Fenster, bei der Sitzung kommt davon keine Taste an. Es benutzt keine internen Verbindungen von Claude Code, beantwortet nie eine Freigabe, schaltet den PC nie aus und bricht keine Prozesse ab.

## 9. Grenzen

Was auf welchen PCs geht, steht mit Belegen in [fremde-pcs.md](fremde-pcs.md).

Keine Cloud, kein Handy, nur Ordner auf Windows (keine Projekte in WSL), keine Bearbeitung vorhandener Team-Dateien (auch für geänderte Rollen gibt es nur eine vorbereitete Nachricht, 10), keine Kosten in Euro (es ist ein Abo). Gespeichert werden Zählwerte,
Namen benutzter Werkzeuge, Skills und Helfer (3.8), Last, Nachrichten-Anfänge und Titel von Commits, Aufgaben, Fragen und Warnungen (3.8), Anhänge für sieben Tage (8), Antworten, bis die Leitung ihre Frage aus der Datei nimmt (11), das Board mit den Zahlen je Karte und seine Sicherungen (3.9, 3.10, 7.1), Vorschaubilder bis 200 MB (3.11), keine ganzen Protokolle. Das Gespräch in der Karte liest das Büro bei Bedarf aus dem Protokoll und speichert es nicht; löscht Claude Code
das Protokoll, ist es weg.

## 10. Büros: Ordner anhängen

- **„Büro eröffnen“** öffnet den Ordnerdialog von Windows. Daneben stehen Ordner, in denen zuletzt eine Claude-Sitzung lief, und ein Feld zum Einfügen eines Pfads.
  Der Ordnername wird zum Namen auf dem Schild und lässt sich ändern. Derselbe Ordner in anderer Schreibweise ist dasselbe Büro, ein Ordner in einem Ordner ein eigenes.
- **Jedes Büro hat seine eigene Wandfarbe,** solange es nicht mehr als sechs sind.
- **Neue Sitzungen** eines Büros starten in dessen Ordner. Nur wer jemanden ablöst (8), startet in dessen Worktree: Dort liegt die angefangene Arbeit. Und wer für eine Karte startet (8), bekommt einen eigenen.
- **Team einrichten:** Stehen am Board noch keine Rollen, bietet das Büro es oben in der Leiste an. Der Nutzer wählt die Rollen, vorgeschlagene und eigene, zusammen höchstens zwölf, und sieht daneben die Regeln, mit denen sie anfangen. Ein Knopfdruck stellt beides ans Board. **Im Projekt entsteht keine Datei.**
  Ohne Team sitzen Sitzungen an freien Tischen. Wer schon einzelne Rollen dazunahm oder änderte, hat damit ein Team; nur etwas auszublenden macht noch keines.
  - **Der Vorschlag passt zum Projekt.** Was dort entsteht, erkennt das Büro an Namen in den oberen zwei Ebenen des Ordners, ohne eine Datei zu öffnen, und sagt, woran:

    | Art | Erkannt an | Vorgeschlagen |
    | --- | --- | --- |
    | Spiel | `project.godot`, `*.uproject` oder den Ordnern `Assets` und `ProjectSettings` von Unity | Leitung, Spiel, Grafik, Test, Prüfer, dazu Ton, wenn Klänge daliegen |
    | Webseite oder Programm | `package.json`, `pyproject.toml`, `Cargo.toml` und ähnlichen, `*.xcodeproj`, `index.html` ganz oben oder in `public`, `www`, `htdocs`, `web` und `src`; sonst an Dateien mit Code, wenn nicht mindestens drei Dokumente daneben in der Überzahl sind | Leitung, Programmierung, Gestaltung, Test, Prüfer |
    | Texte oder Recherche | mindestens drei Dokumenten und fast nichts anderem | Leitung, Recherche, Texte, Prüfer |
    | Noch offen | nichts davon, oder der Ordner ist leer | Leitung, Programmierung, Test, Prüfer |

    Passen zwei Arten, geht vor, was weiter oben im Ordner liegt: Eine Webseite mit einem Spiel in `demo` ist eine Webseite. Liegt beides gleich hoch, gilt die Art weiter oben in dieser Tabelle. Dateien mit Code zählen erst, wenn sonst nichts passt. `README`, `CLAUDE.md`, `LICENSE` und ähnliche hat jedes Projekt, sie zählen nicht; Bilder und Tabellen auch nicht.
  - **Auch ohne Team gilt der Vorschlag:** Solange ein Büro keine eigenen Rollen hat, stehen dieselben beim Starten und in der Karte zur Auswahl (4).
  - **Umstellen:** Der Nutzer kann die Art selbst bestimmen, dann wechselt der Vorschlag. Alles lässt sich abwählen. Häkchen, Sätze und eigene Rollen, die er selbst geändert hat, bleiben dabei stehen.
  - **Ein Satz je Rolle** sagt, was sie macht, bis 200 Zeichen. Er ist ausgefüllt und lässt sich ändern; wer ihn leert, bekommt den üblichen zurück. Bei einer eigenen Rolle ist er Pflicht. Er steht danach am Board genau
    so, wie er links dasteht, und kommt nie in einen Befehl (8).
  - **Ausstattung:** Bei einer eigenen Rolle wählt der Nutzer, was auf ihrem Tisch steht (2), voreingestellt nichts. Heißt sie Putzkraft, Reinigung, Hausmeister oder Cleaner, sind Wischmopp und Eimer vorgewählt. Der Strich vor jeder Rolle hat die Farbe des Platzes, den sie bekommt.
  - **Größe:** Daneben steht, dass jede Rolle eine eigene Sitzung mit eigenem Verbrauch ist. „Zu zweit anfangen“ hakt nur die Leitung und eine zweite Rolle an, die zur Art passt.
  - **Regeln zum Anfangen:** zwei bis sechs kurze Sätze, die für jede Art von Projekt gelten und nur sagen, was das Büro nicht selbst regelt: wann eine Karte zum Prüfen darf, wer prüft, wem welcher Ordner unter `docs` gehört, was ans schwarze Brett kommt, dazu je eine nur für die Leitung und nur für den Prüfer.
    Sie passen sich an, wenn der Nutzer Rollen an- oder abwählt. Jede lässt sich ändern oder abhaken, auch alle; danach sind es gewöhnliche Arbeitsregeln (6).
  - **Ganz oder gar nicht:** Rollen und Regeln kommen in einem Schritt ans Board. Bricht er ab, steht dort nichts, und das Büro bietet es weiter an. Von zwei Fenstern zugleich gewinnt eines ganz, das andere hört, dass es schon ein Team gibt. Steht in einer `ABLAUF.md` von früher noch eine Tabelle der Rollen, gilt die (unten). Warum so: [ADR 0086](adr/0086-team-ohne-dateien.md).
  - **Aufgaben und Fragen** kommen auch ans Board (3.9). Liegt schon eine `AUFGABEN.md` im Projekt, lässt sich ihr Inhalt dorthin holen (3.13).
  - **Danach** lässt sich jede gewählte Rolle vom leeren Tisch aus starten, auch eine eigene (8). Wer eine eigene von Hand startet, gibt sie in der Karte an.
    Von da an gelten die gewählten Rollen: Was in der Ansicht „Team“ vorher ausgeblendet oder dazugenommen war, ist erledigt. Nur wer noch mit einem früheren Namen einer gewählten Rolle läuft, hat sie weiter. Lässt es sich nicht speichern, bleibt alles, wie es war.
  - **Die Sprache des Büros** (4) entscheidet, wie die Rollen heißen, was die Sätze dazu vorschlagen, in welcher Sprache die Regeln stehen und wie der erste Satz an eine Sitzung lautet. Die Ansicht spricht die der Oberfläche.
- **Rollen später ändern** geht in der Ansicht „Team“ (2). Sie stehen am Board (3.9), und jede Änderung gilt sofort. In eine vorhandene Datei schreibt das Büro auch dabei nie. Warum so: [ADR 0074](adr/0074-rollen-am-board.md).
  - **Neue Rolle:** Dasselbe Formular öffnet sich in der Ansicht „Team“, aus den Einstellungen (3.15), beim Starten an einem freien Tisch und unter „Team starten“ (8): Name, was sie macht, Modell und Aufwand (voreingestellt „Wie für alle“) und was auf ihrem Tisch steht.
    Klingt die Aufgabe nach Löschen, Entfernen oder Aufräumen, bietet es angehakt „Vor jedem Löschen den Nutzer fragen“ an; der Satz kommt in der Sprache des Büros in die Aufgabe. Danach steht in der Ansicht „Team“ „Jetzt starten“: Es öffnet das Fenster zum Starten mit dieser Rolle. In den beiden anderen ist sie gleich gewählt.
  - **Dazunehmen:** Name und Aufgabe nach denselben Regeln wie oben. Die Rolle lässt sich sofort starten. Im Projekt ändert das nichts.
  - **Name und Aufgabe ändern** geht auch, während jemand mit der Rolle arbeitet: Platz, Karten, Wissen, Übergaben und Gespräch bleiben ihre. Die Leitung behält ihren Namen, denn daran erkennt sie das Büro.
  - **Wer es wissen muss, erfährt es** mit seinem nächsten Schritt, als stiller Hinweis, der niemanden weckt (8), in der Sprache des Büros: einen neuen Namen und eine neue Rolle alle im Büro, eine neue Aufgabe nur, wer die Rolle hat. Wer neu startet, liest das Team im Einstieg (8). Nur was mit der einmaligen Übernahme gilt (unten), sagt dem Team niemand eigens: Wer den alten Namen nennt, meint schon die Rolle von heute, und der nächste Einstieg nennt den neuen.
  - **Arbeitsregeln** ändert der Nutzer an ihrer Tafel (6). Heißt eine Rolle anders, gelten ihre weiter für sie.
  - **Ausstattung:** Bei jeder eigenen Rolle, auch beim Dazunehmen, wählt der Nutzer aus derselben Liste wie oben, was auf ihrem Tisch steht (2). Es gilt sofort und nur auf diesem PC. Eine Rolle,
    die das Büro kennt, bringt ihre Ausstattung mit. Heißt eine Rolle anders, behält sie Tisch und Ausstattung; wer gerade mit ihr arbeitet, bleibt sitzen (4).
  - **Einmal übernommen** werden beim ersten Blick nach dem Update die Tabelle aus `ABLAUF.md` und was der Nutzer an ihr geändert hatte und noch nicht darin stand; ohne die Datei die eigene Liste. Die Ansicht sagt, wann und welche. Ein Name, den das Büro nicht annimmt, wird genannt. Ist die Datei nicht zu lesen, wartet das Büro,
    und Rollen lassen sich so lange nicht ändern, sonst ginge verloren, was darin steht. Steht darin keine Tabelle, die es versteht, wartet es auch; ändert der Nutzer dann etwas, gilt ab da, was er sieht. Danach zählt die Tabelle nicht mehr.
  - **Die Nachricht an die Leitung** liegt danach bereit, solange die Tabelle noch in `ABLAUF.md` steht: sie durch den Satz „Die Rollen stehen in Officorama.“ zu ersetzen. Ein Knopf legt sie ins Schreibfeld der Leitung, abschicken muss sie der Nutzer. Läuft keine Leitung, der das Büro schreiben
    kann, steht dort „Text kopieren“. Sie steht in der Sprache des Büros (4) und verschwindet, sobald die Tabelle weg ist. Liegen noch alte Übergabedateien da (3.13), kommt sie erst, wenn die weg sind, denn die Tabelle sagt, wo sie liegen. Stehen auch die Regeln aus der Datei am Board (3.13), braucht es sie nicht mehr: Dann bittet eine andere, die ganze Datei zu entfernen.
  - **Steht dort später etwas anderes,** eine neue Rolle oder eine andere Aufgabe, zeigt die Ansicht es und bietet „Übernehmen“ an. Bis dahin gilt es nicht. Fehlt eine Rolle in der Tabelle, heißt das nichts: Weg fällt so keine.
  - **Ausblenden:** Die Rolle verschwindet aus „Jemanden starten“ und aus dem Raum, am Board bleibt sie, und im Einstieg der anderen steht sie weiter. Das geht nur, wenn sie gerade niemand hat, und eine muss übrig bleiben. Bekommt eine ausgeblendete doch jemand, ist sie
    so lange zu sehen. Zurückholen geht jederzeit, solange es nicht mehr als zwölf werden.
  - **Ohne `ABLAUF.md`** ist alles genauso, nur gibt es nichts zu übernehmen und keine Nachricht.
- **Ein festes Team mitnehmen** (8): „Auch für das Büro …“ legt eine Kopie im anderen Büro an. Rollen, die es dort nicht gibt, stehen darin mit „Dazunehmen“, wenn ein anderes Büro oder die Vorlagen sagen, was sie machen, ausgeblendete mit „Zurückholen“; vorher starten sie nicht. Benennt der Nutzer eine Rolle um, gehen
  die Teams ihres Büros mit. Sie stehen in `%LOCALAPPDATA%\Officorama\einstellungen.json`, nie im Projekt.
- **Büro schließen** heißt in der Oberfläche „Aus der Liste nehmen“ und nimmt nur den Ordner aus der Liste. Dateien und Sitzungen bleiben, wie sie sind. „Büro schließen“ in der Leiste oben beendet das Programm (12).
- Ist der Ordner nicht da (Laufwerk fehlt), bleibt das Büro dunkel mit dem Hinweis, was fehlt. Sobald er wieder da ist, geht das Licht von selbst an.

## 11. Für dich, Warnungen und Tagesverlauf

- **„Für dich“** (`F`) ist eine Liste über alle Büros: Rückfragen, Freigaben, Terminals, die den Nutzer brauchen (8), auch von Sitzungen, die etwas abgeholt haben und sich nicht rühren, Fragen vom Board und immer darunter die Warnungen; jeweils das Älteste zuerst, Klick springt hin: zur Person mit offener Karte, bei einer Frage des
  Teams zu den Aufgaben ihres Büros. Rückfragen (8) und Fragen des Teams lassen sich gleich in der Liste beantworten. Was beantwortet ist, verschwindet von selbst. Auf Wunsch ein kurzer Ton, wenn etwas dazukommt, ab Werk aus. Sind mehrere Fenster offen, klingt nur eines. Nach dem Laden der Seite spielt der Browser ihn erst,
  wenn der Nutzer sie einmal angeklickt oder eine Taste gedrückt hat.
- **Mitteilungen von Windows** gibt es auf Wunsch (3.15), ab Werk aus. Sie melden, was der Nutzer beantworten muss: Rückfragen, Freigaben, Terminals und Fragen vom Board. Warnungen und alles, was nicht eilt, melden sie nicht.
  - **Nur, wenn er woanders ist:** Hat er das Fenster des Büros gerade vor sich, kommt keine. Sind mehrere offen, kommt sie höchstens einmal, auch dann, wenn er ein anderes davon vor sich hat.
  - **Was darin steht:** wer, was und die Frage. Jeder Eintrag hat seine eigene, auch wenn mehrere zugleich oder kurz nacheinander kommen; keine ersetzt eine andere. Sie ist stumm; ob es klingt, sagt nur „Ton“.
  - **Ein Klick** holt das Fenster nach vorn und führt hin wie ein Klick in der Liste. Ist es inzwischen erledigt, öffnet er die Liste.
  - **Der Browser muss zustimmen.** Er fragt beim Einschalten. Darf er noch nicht oder nicht mehr, steht das in den Einstellungen an der Zeile. Darf er, steht dort, dass auch Windows sie blockieren kann und wo das zu ändern ist: Der Browser meldet sie auch dann als gezeigt.
  - **Das Fenster muss offen sein,** auch verkleinert. Ist es zu, meldet niemand etwas.
- **Neue Ideen** (3.9) sind je Büro eine Zeile, „7 neue Ideen“, unter den Fragen und über den Warnungen. Ein Klick öffnet sie zum Durchgehen. Sie eilen nicht: kein Ton, und im Fenstertitel zählen sie nicht mit.
- **Eine Arbeitsregel, die die Leitung vorschlägt** (6), steht ebenfalls unter den Fragen, mit denselben drei Knöpfen. Ein Klick darauf öffnet die Tafel „Arbeitsregeln“. Auch sie eilt nicht.
- **Eine Änderung aus einem Meeting** (6) steht unter den Fragen, mit dem Satz, für wen er gilt und wie es bisher ist: „So machen“, „Ändern“ und „Nicht“. Entscheidet die Leitung (6), steht das dabei, und die Knöpfe bleiben. Ist wieder ein Meeting **fällig**, steht das hier mit „Meeting einberufen“, außer wenn es zum Feierabend ohnehin kommt. Beides eilt nicht: kein Ton, und im Fenstertitel zählt es nicht mit.
- **Pull Requests** (3.16), die auf den Nutzer warten, sind je Büro eine Zeile über den Ideen, mit dem Titel oder ihrer Zahl. Ein Klick zeigt sie in der Git-Ansicht. Auch sie zählen im Fenstertitel nicht mit. Je Büro lässt sich das unter „Einstellungen“ abschalten, zusammen mit der Warnung, dass der Hauptbranch rot ist.
- **Neues in der Mediathek** (3.11) ist je Büro eine Zeile, „4 neue Bilder zum Ansehen“ oder, wenn auch anderes dabei ist, „4 neue Einträge in der Mediathek“, unter den Ideen und so leise wie sie. Ein Klick öffnet die Mediathek mit dem Filter „Neu“. In den Einstellungen lässt sie sich je Büro abschalten.
- **Fragen vom Board beantworten**, am Board, in der offenen Karte oder in „Für dich“: Ein Klick auf eine Antwort genügt, die empfohlene ist gekennzeichnet, und eine eigene geht immer. Darunter steht, an wen sie geht (3.9). Die Antwort steht gleich am Board, die Leitung muss nichts
  eintragen oder weitergeben, und was darauf wartete, ist frei, wenn es diese Antwort braucht oder jede genügt (3.9). Eine angefangene eigene Antwort bleibt stehen, auch wenn sich etwas ändert.
- **Fragen aus `AUFGABEN.md`** erscheinen erst, wenn sie am Board hängen (3.13).
- **Fenstertitel:** wer wartet, dann Fragen und Warnungen, was es nicht gibt, fehlt: „● 2 warten auf dich, 1 Frage, 1 Warnung · Officorama“.
- **Warnungen**, je mit einem Satz und höchstens einmal je Anlass:
  - Zwei offene Branches stoßen beim Zusammenführen zusammen, oder zwei Sitzungen ändern gerade dieselbe Datei (3.4). Die Warnung nennt beide, mit Person und Branch, wenn klar ist, wer dort arbeitet, sonst nur den Branch, und die Dateien: fünf beim Namen, dann „und 3 weitere“. Je Paar gibt es eine. Eine
    neue kommt erst, wenn eine weitere Datei dazukommt, oder wenn beide zehn Minuten lang keine gemeinsame mehr hatten und dann wieder eine haben. Dass jemand
    Pause macht, zählt dabei nicht. **Mehr als drei Paare** eines Büros sind ein Eintrag: „5 Paare von Branches stoßen zusammen, am häufigsten prototyp-schleuse.“ „Paare zeigen“ klappt sie auf.
  - Mehrere **gehen zum Feierabend nicht nach Hause**, alle aus demselben Grund (8): wer, warum und wie der Nutzer sie von Hand beendet. „Verstanden“ gilt für diesen Abend.
  - Eine Sitzung **dreht sich im Kreis**: Dasselbe Werkzeug scheitert fünfmal nacheinander, oder 6 der letzten 12 Aufrufe sind gescheitert.
  - Eine Sitzung **hängt**: Ein Zug läuft 30 Minuten ohne neue Zeile, auch nicht bei ihren Helfern, und kein Programm rechnet für sie. Hold und offene Fragen zählen nicht als hängen, Warten auf einen Godot-Platz auch nicht. Weil sie eine Nachricht erst nach dem laufenden Schritt liest, nennt die Warnung auch Esc im Terminal.
  - Eine Antwort ist **abgerissen** (`StopFailure`), die Sitzung steht. Bei erreichtem Limit steht dabei, wann es weitergeht, aber nur, wenn das sicher stimmt; sonst steht da die Meldung von Claude Code, die die Zeit meist selbst nennt.
  - Der **Hauptbranch ist rot** (3.16), mit den Namen der Prüfungen und seit welchem Commit. Kommen weitere rote dazu, ist es dieselbe Warnung. Der Knopf fragt die Leitung.
  - Mehr als vier Sitzungen arbeiten zugleich. Wessen Zustand unbekannt ist (3.14), zählt nicht mit.
  - Das Limit ist bei diesem Tempo vor dem Zurücksetzen aufgebraucht.
  - Eine **Antwort des Nutzers kommt nicht an** (8): Die Person ist da, aber das Büro kann ihr nicht schreiben. Der Knopf kopiert die Nachricht und holt ihr Fenster nach vorn. Kann das Büro wieder schreiben oder liest sie die Antwort am Board, geht die Zeile von selbst; nach „Verstanden“ steht die Antwort nur noch am Board.
  - Die **Übergabe einer Rolle steht nur in ihrer alten Datei** (3.13). Je Rolle ist es eine Warnung, solange jemand mit ihr da ist. Der Knopf legt dieser Person die Nachricht hin, sie mitzunehmen. Kann gerade niemand etwas mitnehmen, steht je Büro eine Zeile mit den Rollen und Dateien da, um die es noch geht.
  - **Alte `UEBERGABE.md` liegen noch da,** die niemand mehr liest (3.13). Je Büro einmal, und erst, wenn keine Rolle mehr etwas daraus mitnehmen muss. Der Knopf legt der Leitung die Nachricht hin, sie wegzuräumen.
  - **Die Regeln stehen am Board, die Dateien liegen noch da** (3.13). Je Büro einmal. Der Knopf legt der Leitung die Nachricht hin, sie zu entfernen und die Stellen in `CLAUDE.md` anzupassen.
  - Eine Datei, die Sitzungen beim Anfangen lesen, ist **über 10 KB** groß. Es zählen `CLAUDE.md`, die Dateien des Teams (`docs/STATUS.md`, `docs/team/`), sobald eine Sitzung sie beim Anfangen las (`ABLAUF.md` und `LEITUNG.md` nicht mehr, wenn ihre Regeln am Board stehen), und jede andere `.md`-Datei
    des Projekts, die zwei lasen. Je Büro ist es eine Warnung, fünf Dateien beim Namen. „Leitung fragen“ legt der Leitung eine Nachricht hin, wie sie aufzuteilen sind: Offenes auf Karten, Dauerhaftes in die Doku zum Code, Altes ins Archiv.
  - Das Büro ist **beim letzten Mal abgestürzt** (3.14). Kennt niemand die Zeit, sagt die Warnung das und nennt nur, wann es gestartet war. Ein Klick öffnet die Ansicht „Diagnose“ mit dem Bericht dazu.
  - Die letzte gute Sicherung des Boards (3.10) ist **älter als drei Tage**, oder es gab noch nie eine, und auch heute klappt es nicht. Die Warnung sagt, warum. Ein Klick öffnet die Ansicht „Sicherung“ (3.10).
- **Handeln statt nur lesen:** Bei „im Kreis“, „hängt“, „abgerissen“ und einer Übergabe, die nur in der Datei steht, gibt es neben „Verstanden“ den Knopf „Anstupsen“, eine vorbereitete Nachricht, die der Nutzer vor dem Abschicken sieht.
  Sie steht dann im Nachrichtenfeld der Person, hinter einem Entwurf, wenn es dort einen gibt. Ist die Sitzung nicht steuerbar (8), heißt der Knopf „Text kopieren und Fenster nach vorn“. Ist ihr Fenster nicht zu finden, ist der Text trotzdem kopiert.
  Bei Branches, die zusammenstoßen, und bei zu großen Dateien heißt der Knopf „Leitung fragen“: Die Karte der Leitung geht auf, die Nachricht steht im Feld, bei Branches fragt sie, wer zuerst fertig wird. Stehen mehrere Paare in einem Eintrag, nennt sie bis zu zehn davon. Läuft keine Leitung, bietet das Büro an, sie zu starten.
- **Von selbst anstupsen** ([ADR 0090](adr/0090-wachrunde.md)) ist ein Schalter je Büro, ab Werk aus. Ist er an:
  - Bei „im Kreis“, „hängt“ und „abgerissen“ schickt das Büro die vorbereitete Nachricht **einmal** selbst, und die Warnung fehlt so lange unter „Für dich“. Ist nach zehn Minuten noch dasselbe los, steht sie da, mit dem Satz, wann das Büro schon schrieb. Reißt jemand in diesen zehn Minuten noch einmal ab, ist es derselbe Vorfall.
  - **Alle warten aufeinander:** Eine Karte ist in Arbeit, und seit einer Minute arbeitet im Büro niemand. Dann schreibt es einmal der Person, die sie hat, bei mehreren Karten der Leitung: welche offen sind und wer dort zuletzt etwas schrieb. Läuft keine Leitung oder kann das Büro ihr nicht schreiben, bekommt es, wer die erste hat. Eine lange Denkpause, ein laufender Befehl und Helfer zählen als Arbeit, eine Karte, zu der eine Frage an den Nutzer offen ist, zählt nicht. Nach zehn Minuten steht auch das unter „Für dich“.
  - Ein **neuer Vorfall** ist es, sobald wieder jemand gearbeitet hat: jemand anderes, der Angestupste mindestens zwei Minuten am Stück, oder eine Karte kam dazu oder ist weg. Antwortet er nur kurz, bleibt es derselbe, sonst weckte ihn das Büro immer wieder.
  - **Je Vorfall höchstens eine Nachricht,** auch nach einem Neustart und wenn der Nutzer sie zurückzieht. Zwei Vorfälle bei derselben Person liegen mindestens zehn Minuten auseinander. Nie geht eine an jemanden, der auf den Nutzer wartet, angehalten ist oder gerade abgelöst wird, und keine nach Feierabend. Ist ein Limit erreicht, wartet das Büro bis zum Zurücksetzen.
  - Wo das Büro nicht anstupsen kann, etwa bei einer Sitzung, die es nicht steuert, steht die Warnung gleich da wie ohne den Schalter.
- **Was nicht zusammenpasst** ([ADR 0090](adr/0090-wachrunde.md)), findet das Büro ohne KI, auch ohne den Schalter. Je Büro und Art ist es eine Zeile unter den Warnungen, auch bei zehn Karten; „Alle zeigen“ klappt sie auf. Sie eilt nicht: kein Ton, und im Fenstertitel zählt sie nicht mit. Von selbst ändert das Büro dabei nichts. An jeder steht ein Knopf:
  - Der Branch einer Karte ist **schon im Hauptbranch**, die Karte aber noch unter „Als Nächstes“, „In Arbeit“ oder „Prüfen“. „Abschließen“ legt sie unter „Fertig“. Ein Branch ohne eigenen Commit zählt nicht, und nicht, was vor dem letzten Zurückkommen der Karte entstand. Arbeitet jemand daran oder prüft sie gerade, steht nichts da.
  - Eine Karte ist **in Arbeit, aber ihre Sitzung ist seit zehn Minuten weg** (8). „Neu vergeben“ gibt sie jemandem mit derselben Rolle, sonst kommt sie zurück unter „Als Nächstes“.
  - Wer eine Karte hat, ist **seit einer Stunde frei**. „Nachfragen“ schreibt ihm.
  - Eine **Antwort des Nutzers** ist seit zehn Minuten bei niemandem angekommen. „Leitung schreiben“ schickt sie der Leitung.
  - Eine Karte **wartet auf eine Frage, die ausgeblendet ist** (3.9). „Nicht mehr warten“ nimmt diese Voraussetzung heraus.
  - Die **Übergabe an einer Karte ist älter** als der letzte Commit dessen, der sie hat und seit zehn Minuten frei ist. „Um neue bitten“ schreibt ihm.
  - Nach einem Knopf, der jemandem schreibt, ist der Fund eine Stunde still. **„In Ordnung so“** merkt er sich wie „Verstanden“, je Karte. Stimmt es wieder, geht die Zeile von selbst. Passt an einer Karte mehreres nicht, steht nur das Erste da. Ist niemand da oder Feierabend, stehen nur der erste und der fünfte da, und Karten und Antworten von gestern erst, wenn seit zehn Minuten wieder jemand da ist.
- **„Verstanden“** gilt für diesen Anlass, auch nach einem Neustart, und wird 30 Tage lang gemerkt, bei gemeinsamen Dateien so lange, wie es sie gibt. Bei mehreren Paaren in einem Eintrag gilt es für jedes davon; kommt danach eines dazu, steht nur dieses da. Ist der Anlass vorbei, geht die Warnung auch ohne den Knopf. Ein neuer Anlass ist eine neue Warnung: eine
  neue Reihe gescheiterter Aufrufe, eine neue Stille, ein neuer Abriss, ein neuer Zeitraum des Limits, eine weitere gemeinsame Datei, eine weitere zu große Datei, eine neue letzte gute Sicherung, oder mehr als vier zugleich, nachdem es zehn Minuten lang weniger waren
  oder das Büro so lange zu war.

Warum die Warnungen so sind: [ADR 0023](adr/0023-warnungen.md) und [ADR 0030](adr/0030-ueberschneidungen.md).

- **Tagesverlauf** (`T`): je Person ein Band über den Tag (arbeitet, wartet auf dich, angehalten, frei, Zustand unbekannt) mit Marken für Nachrichten, Commits, Zusammenfassungen, Hold und Meetings. Neben dem Namen steht, wie lange sie gearbeitet hat, und wie lange es unbekannt war (3.14). War es das den ganzen Tag, steht dort „–“.
  - **Der Zeiger** auf einer Marke nennt Uhrzeit und Satz, auf dem Band Zustand und Dauer. Was zu eng beieinander liegt, ist eine Marke mit Zahl; ein Klick hält alle Sätze fest. Mit der Tastatur führt `Tab` in jede Zeile, die Pfeiltasten
    gehen darin von Marke zu Marke.
  - **Eine Nachricht** steht bei dem, der sie schrieb, die des Nutzers beim Empfänger. Schickte er nur Anhänge, steht dort „ohne Text, mit Anhang“, denn aufgezeichnet sind nur ihre Worte. Commits ohne eindeutige Person und Meetings stehen in der Zeile „Team“.
  - **Schraffiert** ist, wann das Büro zu war. Commits aus dieser Zeit stehen trotzdem da. War es den ganzen Tag zu, sagt die Ansicht das.
  - **Tage blättern** mit den Pfeilen neben dem Datum, zurück bis zum ersten aufgezeichneten Tag, höchstens 30. Zu sehen ist das Büro, in dem der Nutzer steht, vor dem Gebäude alle untereinander.
  - **Nachrichten ganz lesen:** Festgehalten und in der Suche zeigt eine lange Nachricht ihren Anfang und klappt mit Klick oder Eingabetaste auf, wie in der Karte. Mit der Tastatur geht es nach dem Festhalten gleich in der ersten weiter,
    `Esc` führt zurück zur Marke. Der ganze Text kommt aus dem Speicher oder aus dem Protokoll der Sitzung. Gibt es ihn dort nicht mehr, bleibt der Anfang stehen, und darunter steht ein Satz dazu.
  - **Suche** über die Nachrichten (deren erste 140 Zeichen) und Commits aller Tage und Büros; ein Klick auf die Zeit eines Treffers führt zu seinem Tag und hält ihn fest. `Esc` leert erst die Suche und schließt dann.
- **„Während du weg warst“:** War der Nutzer mehr als 30 Minuten weg, steht beim Zurückkommen über dem Raum, seit wann, welche Aufgaben fertig wurden, welche neuen Fragen offen sind, welche Warnungen es gab (auch erledigte) und der Verbrauch
  seitdem. Es entsteht aus Zahlen und Titeln, ohne KI. Ein Klick führt zur Person, oder in ihr Büro, wenn sie inzwischen gegangen ist. Es bleibt, auch nach dem Neuladen, bis er „Verstanden“ drückt.
  - **Weg** heißt: Die Seite war zu, ihr Fenster nicht zu sehen, der PC schlief oder das Programm lief nicht. Steht das Fenster die ganze Zeit offen da, fragt niemand nach.
  - Was fertig wurde, während auch das Programm zu war, erkennt es beim nächsten Start daran, dass es das noch nicht kannte.

## 12. Starten und beenden

- **`start_officorama.bat`** ist der eine Weg für den Alltag: Doppelklick, und das Büro ist da. Die Datei richtet beim ersten Mal ein und startet das Programm ohne Konsole, nach einem Update immer die Version, die gilt.
- **Eigenes Fenster** ohne Adresszeile, in Edge, oder in Brave oder Chrome, wenn das der Standard-Browser ist. Fehlen alle drei, öffnet sich ein Reiter im Standard-Browser.
- **Nie zwei Büros:** Läuft es schon, kommt nur das offene Fenster nach vorn, oder ein neues, wenn es zu war. Das gilt auch für zwei schnelle Klicks.
- **„Büro schließen“** in der Leiste oben beendet das Programm und schließt das Fenster. Die Sitzungen laufen weiter; sind Terminals versteckt, fragt es vorher (8). Geht das Fenster nicht von selbst zu, steht darin, dass Schluss ist. Wer nur das
  Fenster schließt, lässt das Programm laufen: Der Verlauf (3.8) schreibt weiter mit.
- **Verknüpfung** auf dem Desktop und Start bei der Anmeldung gibt es nur, wenn der Nutzer es will: beides mit `scripts/verknuepfung.ps1`, den Start bei der Anmeldung auch in den Einstellungen (3.15). Beide Wege legen dieselbe Verknüpfung an; löscht er sie, ist der Schalter aus. Legt er sie noch einmal an, behält sie ihre Angaben, etwa `--port 8790`.
- **Geht etwas schief,** sagt es eine Meldung von Windows, denn eine Konsole gibt es nicht. Einzelheiten stehen in `%LOCALAPPDATA%\Officorama\programm.log`, höchstens 5 MB.
  Stürzt es ab, steht es beim nächsten Start in „Für dich“ (3.14).

- **Ein Datenordner:** Alles Eigene liegt in `%LOCALAPPDATA%\Officorama`.

Warum so: [ADR 0014](adr/0014-starten-und-beenden.md).

### 12.1 Neue Versionen

- **Von selbst nur nachsehen:** Solange die Seite offen ist, fragt das Büro alle sechs Stunden, ob es im eigenen Repo `Muslix/officorama` ein neueres Release gibt, über das Programm `gh` und die Anmeldung, die der Nutzer dort schon hat. Mehr geht nicht hinaus. Der Schalter dafür steht unter „Über“ (3.15), dort steht auch „Jetzt nachsehen“.
- **Gibt es eines,** steht über dem Raum eine ruhige Zeile: die Version, die erste Neuerung und wie viele noch, „Was ist neu?“, „Später“ und „Jetzt aktualisieren“. „Was ist neu?“ zeigt alles seit der laufenden Version. Nach „Später“ kommt sie für diese Version nicht wieder; unter „Über“ steht sie weiter.
- **Aktualisieren geschieht nur auf Knopfdruck** und nie, während jemand startet: Kommt noch jemand oder ein festes Team, fängt es nicht an, und kurz vor dem Umschalten wartet es bis zu einer Minute. Ab da startet niemand mehr, bis das Büro wieder da ist.
- **In dieser Reihenfolge:** laden und mit der veröffentlichten Prüfsumme vergleichen, in einem eigenen Ordner einrichten, mit der Vorführung ausprobieren, Daten sichern, umschalten, neu starten. Bis zum Umschalten läuft das Büro, als wäre nichts. Danach lädt sich jede offene Seite neu, sobald sie wieder verbunden ist, und sagt, wie es ausging.
- **Klappt etwas nicht,** läuft die Version von vorher, mit ihren Daten, und das Büro sagt, warum: kein Netz, kein Platz, falsche Prüfsumme, keine Anmeldung, oder die neue antwortet nicht. Darüber steht dann „Nicht gewechselt“, nach dem Rückweg „Vorige Version“ und nur nach dem Aktualisieren „Neue Version“.
- **Zurück** geht es unter „Über“ zur vorigen Version. Vorher steht da, was verloren ginge. Das ist nichts, solange beide Versionen dieselben Dateien verstehen. Hat die neue den Aufbau einer Datei geändert, kommt diese eine aus der Sicherung zurück; die jetzige bleibt 30 Tage daneben liegen.
- **Sitzungen merken davon nichts:** Sie laufen weiter, „Hold“ und wartende Nachrichten bleiben. Auch wer mit der alten Version gestartet ist, arbeitet ab dem Umschalten mit Hook und Board der neuen.

Alles liegt in `%LOCALAPPDATA%\Officorama\fassungen`, welche Version gilt, in `fassung.txt` daneben. Eine Version, die niemand mehr braucht, verliert beim nächsten Start ihre Pakete (etwa 40 MB) und nach 30 Tagen auch den Rest (etwa 13 MB). Warum so: [ADR 0058](adr/0058-fassungen.md).

### 12.2 Der erste Start

Solange auf diesem PC noch nie ein Büro offen war, zeigt die Seite, was jemand ohne Vorkenntnisse braucht. Danach kommt sie nicht wieder, auch nicht, wenn er alle Büros schließt.

- **Sprache:** Deutsch oder Englisch, wirkt sofort.
- **Claude Code:** ob es da ist. Fehlt es, steht da, was zu tun ist, mit dem Befehl zum Kopieren.
- **Anmeldung:** ob jemand bei Claude Code angemeldet ist, oder wie es geht. Das Büro sieht nur nach, ob es einen Eintrag gibt, und ruft Claude Code dafür nicht auf. Lässt es sich nicht erkennen, sagt es das.
- **Noch einmal nachsehen:** Die Seite tut es von selbst, wenn der Nutzer in ihr Fenster zurückkommt, und auf Knopfdruck. Ein Neustart ist nicht nötig. Antwortet das Büro dabei nicht, bleibt stehen, was zuletzt galt.
- **Erst ansehen:** öffnet die Vorführung im selben Fenster, neben dem echten Büro. Oben steht, dass alles erfunden ist, und der Weg zurück. Sie endet, wenn eine Minute lang niemand hinsieht, und mit dem Büro.
- **Ordner:** derselbe Weg wie immer (10). Er geht auch, solange noch etwas fehlt. Gibt es keinen vorzuschlagen, steht da, wo man anfängt.
- **Was das Büro liest und wo es etwas speichert,** in fünf Sätzen mit den echten Ordnern dieses PCs, bevor es beginnt.

Warum so: [ADR 0089](adr/0089-erster-start.md).
