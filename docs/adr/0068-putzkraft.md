# ADR 0068: Wer putzt, erkennt das Büro an Wischmopp und Eimer, und nur diese Person arbeitet im Gehen

Stand: 2026-12-30, TB-116. Ergänzt [0004](0004-stand-aus-quellen.md) und [0010](0010-bewegung.md).

## Kontext

Eine Rolle, die alte Dateien und Branches wegräumt, saß wie alle am Tisch und tippte. Alle anderen Tätigkeiten im Raum haben genau einen Platz. Putzen hat keinen: Wer wischt, zieht umher.

**Was immer gilt:** Sie geht nie durch Möbel, steht niemandem im Weg und verdeckt weder Marken noch Schilder. Mopp und Eimer sind immer an genau einer Stelle: bei ihr oder dort, wo sie beides stehen ließ.

## Entscheidung

- **Die Ausstattung entscheidet, nicht der Name.** `reinigung` ist ein Wert mehr in der Liste „Auf dem Tisch“. So kann der Nutzer jede Rolle putzen lassen und eine „Putzkraft“ an den Tisch setzen. Der Name dient nur dazu, beim Anlegen die Ausstattung vorzuwählen.
- **Feste Stellen statt freier Bahnen.** Gewischt wird an sechs Stellen in drei Bereichen des Grundrisses, dazu kommt ein Platz an der Wand neben der Tür. Sie sind Plätze wie alle anderen: Dieselbe Wegsuche führt hin, und ein Test prüft jede gegen Möbel, Sitzende und Schilder. Zwei Putzkräfte teilen sich nie eine Stelle.
- **Das Gerät hat einen eigenen Zustand** neben Ort und Tätigkeit: in der Hand oder an einem Platz. Für Gänge, Meeting und Kaffee bleibt es stehen, danach führt der Weg zuerst dorthin zurück. Endet die Sitzung, nimmt sie es mit hinaus.
- **Den Müllsack löst ein Zeitpunkt im Stand aus,** `entsorgt`: wann die Sitzung zuletzt etwas löschte. Das Büro erkennt es an den Befehlen im Protokoll (etwa `rm`, `git branch -d`, `git worktree remove`), nicht an Dateien. Scheitert ein Befehl, zählt er nicht.
- **Höchstens alle 45 Sekunden ein Gang mit dem Sack.** Beim Aufräumen kommen oft viele Löschbefehle hintereinander, sonst wäre sie nur noch zur Tür unterwegs.
- **Wischen bewegt sich in 20 Haltungen je Sekunde,** nicht in 60, und legt keine fertigen Bilder auf Vorrat an. Alle anderen Tätigkeiten stehen zwischendurch still, diese nie.

Verworfen: Bahnen quer durch den ganzen Raum (sie kreuzten jeden Gang und liefen hinter Tafeln und Sprechblasen vorbei) und eine eigene Art von Figur neben dem Team (dann gälten Gänge, Meeting, Karte und Handheben nicht von selbst).

## Folgen

- Gemessen in Chromium ohne Grafikkarte, also im ungünstigsten Fall, auf zehn Kernen: Der Raum braucht mit der wischenden Person 0,9 Prozentpunkte CPU mehr als ohne sie. Jemand am Tisch kostet ebenso viel.
- Wiederholt: Derselbe Zeitpunkt in `entsorgt` löst keinen zweiten Gang aus. Vertauscht: Ein älterer ändert nichts. Abgebrochen: Geht die Sitzung unterwegs zu Ende oder fängt ein Meeting an, fällt der Gang weg. Nach dem Neuladen der Seite holt sie keinen alten nach.
- Rückt ein Möbelstück, kann eine Stelle im Weg sein. Der Test des Grundrisses sagt es.
