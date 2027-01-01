# ADR 0056: Helfer sitzen im Raum, gehören aber nicht zum Team

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Codex und Unteragenten von Claude standen im Stand ([ADR 0044](0044-helfer.md)), im Raum sah man sie nicht. Sie kommen oft, manche nur für Sekunden, bis zu einem halben Dutzend zugleich, und niemand außer ihrer Person kann mit ihnen sprechen.

**Was immer gilt:** Ein Helfer nimmt dem Team nie einen Tisch weg.

## Entscheidung

- **Eigene Hocker vor jedem Tisch,** im Grundriss fest wie alle Plätze, gezeichnet nur, solange einer gebraucht wird. So gelten für sie dieselben Wege, und ein Test hält sie frei. Dafür sind die Quergänge ein Stück nach vorn gerückt.
- **Dieselben Figuren in derselben Liste** wie die Menschen (`crew.mjs`), mit einem Merkmal `helper`. Ausweichen, Aufstehen und Gehen gibt es damit nur einmal. Meeting, Gänge und Zählungen fragen das Merkmal ab. Wer wo sitzt, entscheidet `helping.mjs` allein aus dem Stand.
- **Die Kennung im Raum ist `helfer:<id>`.** Eine Sitzung und ein Helfer können so nie verwechselt werden.
- **Ein Gast sitzt nur an einem Tisch, der weder einer Rolle noch einer Sitzung gehört,** auch keiner, die gerade weg ist. Er macht Platz, sobald dort jemand hingehört. Bis dahin steht das „+“ neben dem Tisch: Sonst nähme er dem Nutzer die Stelle, an der er jemanden starten kann.
- **Kleiner wird das fertige Bild der Figur,** nicht jedes ihrer Maße: um den Punkt am Boden, am richtigen Tisch um die Hände auf der Platte. Klick, Schild und Neuzeichnen rechnen mit demselben Punkt.
- **Codex ist kein Mensch,** sondern hat einen Helm mit Visier. Farbe allein trüge den Unterschied nicht, die gehört dem Tisch.
- **Unter zehn Sekunden erscheint niemand,** gemessen an `seit` und `zeit` aus dem Stand. Wer länger braucht, kommt also zehn Sekunden zu spät herein; an Karte und Leiste steht er sofort.
- **Ob er ein Ergebnis hinlegt, sagt sein letzter Stand.** Steht er nicht mehr darin, klappt er nur den Laptop zu.

Verworfen: Helfer am Besprechungstisch (dort sitzen Sitzungen ohne Tisch, und man sähe nicht, zu wem sie gehören) und ein eigener Bereich für alle Helfer (dasselbe).

## Folgen

- Eine neue Tätigkeit im Raum muss sagen, ob sie auch für Helfer gilt.
- Wird Codex einmal Mitglied des Teams (TB-97), ist es eine Person mit eigenem Tisch und kein Helfer.
