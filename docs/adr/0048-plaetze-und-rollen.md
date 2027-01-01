# ADR 0048: Plätze gehören zum Raum, Rollen zum Projekt

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Raum entstand für ein Projekt: Sechs Tische hießen wie dessen Rollen, mit fester Farbe und Ausstattung. Ein Webprojekt hat andere Rollen und bekam trotzdem Kranmodell, Schutzhelm und Renderplatz zu sehen. Das erste Projekt
soll genau so bleiben, wie es ist, und niemand soll den Tisch wechseln, während er arbeitet.

## Entscheidung

- **Die neun Plätze bleiben, ihre Kennungen auch** (`spiel`, `frei_2`). Sie stehen in `personen.json`, im Grundriss und in Tests, und umzubenennen hätte nur Umzüge gebracht. Sie bedeuten nur noch „dieser Platz“.
- **Verteilt wird nach fester Regel** (`arranged` in `domain/places.py`, ohne Uhr und Zufall): was gemerkt ist, dann der angestammte Tisch der sechs ersten Rollen, dann wo schon jemand mit dieser Rolle sitzt, dann der nächste freie.
  Der angestammte Tisch sorgt dafür, dass das erste Projekt aussieht wie vorher, auch wenn seine Tabelle anders sortiert ist.
- **Gemerkt wird in einer eigenen Datei,** `plaetze.json`. `personen.json` vergisst nach 30 Tagen, ein Platz soll bleiben. In `einstellungen.json` steht nur, was der Nutzer selbst wählt, darum steht die Ausstattung dort.
- **Gemerkt wird auch, wo eine Rolle saß, die gerade fehlt.** Sitzungen bauen `ABLAUF.md` um, und für einen Moment fehlt dann eine Zeile. Den Platz bekommt eine andere Rolle erst, wenn sonst keiner frei ist.
- **Gemerkt wird nur, was ein bekanntes Team ergibt.** Ob es keins gibt oder die Datei nur gerade fehlt, sieht das Büro nicht, und nach jedem Start sind die Sitzungen manchmal vor den Team-Dateien gelesen. Ohne Team vergibt es darum
  keinen gemerkten Platz, weder an eine andere Rolle noch an einen Gast. Sonst säße dort jemand, der bleibt, und die Rolle käme nicht mehr an ihren Tisch.
  Wer eine umbenannte Rolle hat, behält sie so lange: Der Name seiner Sitzung sagt vielleicht noch „Spiel“, und ohne Team sähe das aus wie die eingebaute Rolle.
- **Wer abgelöst ist** ([ADR 0035](0035-uebergeben-und-abloesen.md)), räumt den Platz seiner Rolle, denn die frische Sitzung soll dort sitzen. Bis sie kommt, bleibt er frei.
- **Wird eine Rolle umbenannt** ([ADR 0074](0074-rollen-am-board.md)), nimmt sie Platz und Ausstattung mit, als hätte sie immer so geheißen. Eine ausgeblendete räumt ihren Tisch, solange sie niemand hat. Vorgemerkt bleibt er wie bei
  einer, die gerade fehlt.
- **Die Farbe hängt am Platz, nicht am Namen der Rolle.** Neun Farben lassen sich auch bei Rot-Grün-Schwäche unterscheiden, zwölf nicht mehr. Rollen ohne Platz sind grau, wie bisher Gäste.
- **Der Prüfer bekommt keinen Platz.** Er kommt nur zum Rückblick, und der Platz fehlte jemandem, der jeden Tag da ist.
- **Der Renderplatz steht in Projekten mit Godot oder Blender.** Ein Spiel hat meist beides, und Godot erkennt das Büro schon. Blender erkennt es an einer `.blend`-Datei oder daran, dass eine Sitzung es laufen ließ. Gesucht wird einmal
  je Programmstart in drei Ebenen, denn Projektordner können groß sein. Einmal erkannt, bleibt der Renderplatz, bis das Programm endet, sonst käme und ginge ein Möbelstück.
- **Wo jemand sitzt, zählt beim Verteilen immer mit.** Die Team-Dateien sind schneller gelesen als die nächste Runde durch die Sitzungen, darum fragt auch dieser Weg, wer da ist. Vor der ersten Runde nach einem Start zählt, wer am
  letzten Tag des Büros da war: Wer seitdem weiterläuft, ist darunter. Auf die erste Runde zu warten, ginge nicht: Ist die Sitzungsliste nicht zu lesen, kommt sie nie, und die Plätze wären nach dem nächsten Start andere.

## Folgen

- Löscht jemand `ABLAUF.md` für immer, bleiben die Plätze des alten Teams frei. Bei vielen Rollen sitzen Gäste dann eher am Besprechungstisch. Das ist selten, ein verlorener Platz wäre nach jedem Start möglich.
- Der Browser bekommt je Rolle `tisch` und `ausstattung` und kennt selbst keine Zuordnung mehr.
- „Programmierung“, „Gestaltung“ und „Test“ gelten nur noch, wo das Team sie hat. „Du bist Test“ in einem anderen Projekt ist kein Zeichen für eine Rolle.
- Eine neue `.blend`-Datei zeigt den Renderplatz erst nach einem Neustart, außer Blender läuft in einer Sitzung.
- Die Ausstattung einer eigenen Rolle wählt der Nutzer beim Einrichten des Teams und später in der Ansicht „Team“. Welche Rollen ihre selbst mitbringen, weiß auch die Seite (`USUAL_OUTFITS` in `founding.mjs`); ein Test vergleicht sie mit dem Server.
