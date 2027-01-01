# ADR 0067: Bilder, Filme und Klänge aus Texten am Board zeigt das Büro selbst, aber nur, was im Projekt liegt

Stand: 2026-12-29, TB-110. Ergänzt [0026](0026-board.md), wo das Büro genannte Dateien nie öffnete, und die Mediathek (Spec 3.11).

## Kontext

Eine Sitzung fragt „Gefällt dir der Film so?“ und nennt nur einen Pfad. Der Film liegt in einem Ordner, den Git ignoriert, also fehlt er in der Mediathek. Der Nutzer muss ihn im Explorer suchen, bevor er antworten kann.

**Was immer gilt:** Heraus gehen nur Bilder, Filme und Klänge aus dem Projektordner des Büros und aus dazugenommenen Ordnern. Kein Text am Board öffnet eine andere Datei, auch nicht über `..`, Verknüpfungen oder Netzlaufwerke. Nichts lädt aus dem Internet, nichts im Text wird HTML.

## Entscheidung

- **Der Server sucht im Text, nicht die Seite.** Ein Pfad mit Leerzeichen lässt sich nicht am Muster erkennen, nur daran, dass es die Datei gibt. Er sucht die Endungen und geht von dort Wort für Wort nach links, der längste Treffer gilt. Je Text sind die Blicke auf die Platte begrenzt, damit ein langer Text nichts aufhält.
- **Erst rechnen, dann nachsehen.** Ob ein Pfad innen liegt, entscheidet zuerst der Text allein. Was außen liegt, etwa ein Netzlaufwerk, fasst das Büro gar nicht erst an. Danach zählt, wohin Verknüpfungen wirklich führen, wie in der Mediathek.
- **Die Seite nennt nur Kennungen.** Der Server gibt eine Datei nur heraus, wenn ein Text am Board sie vorher nannte, und sieht bei jedem Öffnen neu nach. Welche das sind, merkt er sich nur im Speicher, höchstens 2.000 je Projekt. Kennt er eine nicht mehr, etwa nach einem Neustart, liest die Seite die Karte oder das Board neu und fragt noch einmal, bevor „Gibt es nicht mehr“ dasteht.
- **Von Git ignoriert ist kein Hindernis.** Wer einen Pfad an eine Frage schreibt, will ihn zeigen. In die Mediathek kommt der Ordner erst auf Knopfdruck. Dateien aus `.claude/worktrees` zeigt das Büro, nimmt ihren Ordner aber nicht auf: Der ist mit dem Branch wieder weg.
- **Sitzungen nennen Dateien besser ausdrücklich.** `dateien` an `fragen`, `melden` und `abgeben` steht in einer eigenen Spalte der `board.db`, vom Projekt aus geschrieben. Das Werkzeug prüft sie, bevor es schreibt. So erfährt die Sitzung den Tippfehler und nicht der Nutzer.
- **„Geändert“ heißt: Die Datei ist neuer als der Text,** mit zwei Sekunden Spielraum für grobe Dateisysteme. Bei den Texten einer Karte zählt, wann zuletzt einer davon anders wurde, der Dateien nennen kann; das steht im Verlauf. Ein neuer Titel zählt nicht. Einen Fingerabdruck zu speichern, hieße, beim Lesen des Boards jeden Film ganz zu lesen.
- **Es spielt immer nur eine Kachel,** mit dem Abspieler der Mediathek für Filme. Klänge spielt hier der Browser selbst: Er beginnt, während er lädt. Der Abspieler der Mediathek packt sie erst ganz aus, das braucht nur, wer in Schleife hört oder vergleicht.

Verworfen: den Ordner von selbst in die Mediathek zu nehmen (dort stünde dann jeder Zwischenstand) und die Pfade im Browser zu erkennen (er weiß nicht, was es gibt).

## Folgen

- Wiederholt: Ein zweites „Ordner in die Mediathek nehmen“ ändert nichts. Vertauscht: Wird die Datei gelöscht, während sie auf der Seite steht, sagt es die Kachel, sobald das Board neu gelesen ist, spätestens beim nächsten Klick. Gleichzeitig: Zwei Fenster dürfen dieselbe Datei abspielen. Abgebrochen: Der neue Schritt in `board.db` gilt ganz oder gar nicht.
- Wer eine Datei verschiebt, sieht an einer alten Karte nur noch ihren Pfad, wenn sie im Text stand, und „Gibt es nicht mehr“, wenn eine Sitzung sie ausdrücklich nannte.
- Wie Datei und Ordner heißen, darf nie stören. Kürzt die Seite einen Text nicht, zeigt sie ihn mit den ganzen Pfaden: Ein einzelner Text hält nie die ganze Tafel an.
- Rückfragen, die Claude selbst stellt (`AskUserQuestion`), stehen nicht am Board und zeigen nichts. Ein Pfad vom Worktree aus gilt nur, wenn es die Datei auch im Projektordner gibt.
- Das Board eines Büros zu lesen, kostet je genanntem Pfad einen Blick auf die Platte. Darum fehlen die Medien beantworteter Fragen in der Liste und stehen nur in der Karte.
