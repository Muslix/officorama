# ADR 0031: Das Gespräch kommt bei Bedarf aus dem Protokoll und als Bausteine auf die Seite

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Nutzer konnte einer Sitzung aus dem Büro schreiben, ihre Antwort aber nur im Terminal lesen. Die Antworten stehen im Protokoll, neben Werkzeugen, Ergebnissen und Verbrauch, in Dateien bis über 700 MB. Sie sind Markdown und enthalten alles, was
die Sitzung irgendwo gelesen hat, also auch fremdes HTML.

## Entscheidung

- **Gelesen wird erst, wenn eine Karte offen ist,** in Stücken von 512 KB vom Ende her, bis 30 Texte beisammen sind. Ist eine Zeile länger, etwa ein Bildschirmfoto, wächst das Stück. Gezählt werden die
  gelesenen Bytes, nicht die Stücke: Nach 8 MB ist die Anfrage zu Ende, auch wenn dann wenig auf der Seite steht. Der Server merkt sich nichts und speichert nichts. Wo es weitergeht, steht in der Stelle
  `<sessionId>:<Byte>`, die jede Seite mitbringt. Angenommen wird sie nur für Sitzungen dieser Person: Aus einer Anfrage wird nie ein Pfad.
- **Nicht im Stand:** Er geht zweimal je Sekunde an die Seite. Dort steht nur `geantwortet`, die Zeit der letzten Antwort, die der Nutzer noch nicht erwidert hat. Nach Neuem fragt eine offene Karte jede Sekunde, und nur, solange die Seite zu sehen ist.
- **Ein fester Baum statt HTML:** `markdown.mjs` macht aus einem Text wenige Bausteine (Absatz, Überschrift, Liste, Tabelle, Code, Zitat, Linie, fett, kursiv, gestrichen). `panels/talk.mjs` baut daraus Elemente, Texte immer als `textContent`. Was keinen
  Baustein hat, bleibt Text. Ein Link wird zu Text mit seinem Ziel dahinter, ein Bild ebenso: Aus dem Büro führt nichts hinaus (ADR 0002). Eine fertige Bibliothek liefert HTML, das man danach säubern müsste, und wäre die erste
  Abhängigkeit im Browser.
- **Ein Zeichner, zwei Strengen:** Was der Nutzer schrieb, geht durch denselben Zeichner. Er tippt aber kein sauberes Markdown, sondern Pfade, Dateimuster und Befehle, und mit den Regeln für Antworten wurde aus `Hafen\.claude` „Hafen.claude“ und aus
  den Antworten „2.“ und „5.“ eine Liste mit 2 und 3. Für ihn gilt darum: Im Zweifel ist es Text. Ein Backslash bleibt immer, `*` und `_` machen nichts kursiv, `[a](b)` bleibt stehen, Fettes und Code stehen um ganze Wörter, und springt eine Zahl, beginnt eine
  neue Liste. Verworfen: dieselben Regeln auch für Antworten, denn Sitzungen schreiben Kursives, Links und `\*` mit Absicht.
- **Nachrichten aus dem Büro** erkennt das Gespräch an derselben Form, in der der Hook sie zustellt (ADR 0003). Das Kennwort fällt weg, auch wenn eine Sitzung es selbst nennt, und von Anhängen bleibt die Zahl.
- **Gesehen ist eine Antwort,** wenn das Ende des Gesprächs im Bild stand. Das weiß nur der Browser, also merkt er es sich, wie die Abwesenheit ([ADR 0028](0028-tagesverlauf.md)). Verglichen werden nur Zeiten des Servers.

## Folgen

- Die Antwort erscheint, wenn Claude Code ihre Zeile schreibt, also Absatz für Absatz und nicht Wort für Wort.
- Ändert Claude Code die Form der Hook-Zeilen, fehlen im Gespräch die Nachrichten aus dem Büro. Die Antworten stehen trotzdem da.
- Von einer Rückfrage stehen alle Fragen im Gespräch, aber weder die Antworten zur Auswahl noch die gegebene.
- Meldet sich ein Helfer in dem Augenblick, in dem der Zug endet, beginnt sofort der nächste, und das Büro sieht das Ende dazwischen nicht. Den Punkt gibt es dann erst mit der Antwort des nächsten.
- Löscht Claude Code ein Protokoll nach 30 Tagen, ist auch das Gespräch weg.
- Wer das Büro in zwei Browsern offen hat, sieht die Punkte in beiden, bis er dort gelesen hat.
