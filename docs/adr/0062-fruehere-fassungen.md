# ADR 0062: Frühere Fassungen kommen aus Git, ohne auszuchecken, und Filme spielt der Browser

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Der Nutzer will in der Mediathek (Spec 3.11) sehen, was sich an einem Bild, Sprite oder Film geändert hat, auch wenn die neuere Fassung noch in einem Branch liegt. Bis dahin checkte er dafür einen alten Stand aus oder verließ sich auf die Beschreibung.
Am Projekt darf das Büro nichts ändern: Dort arbeiten gerade Sitzungen. Filme können Gigabytes groß sein.

## Entscheidung

**Fassungen**

- **Git nur fragen, nie bewegen.** `log`, `diff`, `ls-tree` und `cat-file`, alle mit `--no-optional-locks` und mit wörtlichen Pfaden. Kein `checkout`, kein `worktree`, kein `fetch`: Das Büro kennt nur, was auf diesem PC liegt.
- **Alte Inhalte liegen nur im Zwischenspeicher,** `%LOCALAPPDATA%\Officorama\frueher`, unter der Kennung, die Git dem Inhalt gibt. Dieselbe Fassung liegt also nur einmal da und kann nie veralten. Bei mehr als 1 GB geht zuerst, was am längsten niemand ansah; alles darin lässt sich neu holen.
  Git schreibt gleich in die Datei, damit ein Film nie durch den Speicher geht. Dateien über 500 MB holt es nicht.
- **Zur Wahl stehen die letzten 20 Fassungen,** über Umbenennungen hinweg. Ein Commit, der eine Datei nur verschob, ist keine. Bei einem Sprite zählt jeder Commit, der eine seiner Dateien änderte, denn zu sehen ist das Ganze.
  Was genauso aussieht wie jetzt, fehlt. Das sagt der Inhalt und nicht die Reihenfolge: Nach einem Merge ist der jüngste Commit nicht immer der, dessen Fassung im Ordner liegt.
- **Ein Branch steht dabei, wenn er etwas hat, das es hier noch nie gab.** Verglichen wird mit dem Stand, bei dem er sich trennte. Sonst stünde bei jedem alten Branch eine „neuere“ Fassung, die in Wahrheit die von damals ist. Es zählen die 50 zuletzt geänderten Branches auf diesem PC.
  Der Vergleich zweier Commits gilt für immer, darum fragt das Büro je Branch nur einmal, auch wenn er gar keine Medien ändert. Antwortet Git nicht rechtzeitig, merkt es sich nichts und fragt beim nächsten Mal wieder.
- **Heraus geht nur, was vorher zur Wahl stand,** wie bei der Liste ([ADR 0039](0039-mediathek.md)). Die Seite nennt Commit und Kennung, nie einen Pfad. So kommt niemand an andere alte Dateien, etwa an einen Schlüssel, der einmal im Repo lag.

**Abspielen**

- **Filme spielt `<video>`.** Der Browser holt sich mit `Range` nur die Stücke, die er braucht. Wie lang ein Bild ist, sagt er nicht: Die Seite misst es, beim Abspielen oder beim ersten Schritt, und springt dann in die Mitte des nächsten Bildes. Schritte, die der Nutzer währenddessen macht, zählt sie dazu; spielt er ab oder springt er woandershin, bricht sie das Messen ab.
- **GIF und WebP packt `ImageDecoder` aus.** In `<img>` ließen sie sich weder anhalten noch schrittweise zeigen. Kann ein Browser das nicht, sind sie ein Bild wie bisher.
- **Was sich bewegt, ist ein Film,** auch als GIF, WebP oder PNG: Der Nutzer sucht nach dem, was er sieht, und nicht nach einer Endung. Ob es mindestens zwei Bilder sind, liest `motion.py` aus dem Anfang der Datei, von Abschnitt zu Abschnitt; Pillow läse ein WebP dafür ganz.
  Ein GIF nennt die Länge seiner Bilder nicht. Ist nach 1 MB noch kein zweites da, zählt, ob es eine Schleife oder eine Dauer nennt. Gefragt wird nur für Bilder, die zu keinem Sprite gehören, und je Fassung einer Datei einmal.
  Kennung und Stempel eines Eintrags hängen nicht daran, sonst gingen mit der Art auch Urteile und „gesehen“ verloren.
- **Beim Vergleich führt die jetzige Fassung.** Die andere folgt ihr, stumm, auf dieselbe Zeit oder dasselbe Bild. Ein Sprite malt derselbe Abspieler zweimal, mit derselben Bewegung, Richtung und demselben Bild. Zwei getrennte Abspieler liefen auseinander.

## Folgen

- Gemessen auf Linux: Für 1.550 lose Bilder kostet das Nachsehen beim ersten Lesen rund 100 ms, danach nichts.
- Was mit Git LFS verwaltet wird, liegt in Git nur als Verweis: Die alte Fassung lässt sich dann nicht zeigen, und die Ansicht sagt das. Dateien außerhalb des Projekts haben keine früheren Fassungen.
- Eine Datei, die es nur in einem Branch gibt, steht nicht in der Mediathek: Sie zeigt, was im Ordner liegt. Sie erscheint mit dem Merge.
- Was nur auf dem Server liegt, sieht das Büro erst, wenn jemand es holt.
- Welche Filme laufen, entscheidet der Browser. Kann er einen nicht (oft `.mov`), sagt die Ansicht es und verweist auf „Im Ordner zeigen“.
- Misst der Browser bei einem Film mit wechselnder Bildrate, gilt das kürzeste Bild: Ein Schritt kann dann einmal stehen bleiben, aber keines überspringen.
