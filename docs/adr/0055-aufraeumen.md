# ADR 0055: Beim Aufräumen findet das Büro nur, und im Zweifel gilt etwas als gebraucht

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Der Nutzer will sehen, was in seinem Projekt niemand braucht, was doppelt ist und was fehlt (Spec 3.11). Spiele setzen Dateinamen oft erst beim Laufen zusammen: `"%s_work" % id`, `"mg_" + str(n)`. Eine einfache Suche nach dem Namen hielte die Hälfte aller Bilder für
unbenutzt. In Godot hängen an jeder Datei `.import`, `.uid` und Verweise in Szenen; wer nur die Datei löscht, macht das Spiel kaputt.

## Entscheidung

- **Das Büro ändert nichts.** Es legt der Leitung eine Nachricht hin, der Nutzer schickt sie ab, und eine Sitzung räumt auf und prüft danach. Nur „Ist in Ordnung“ merkt es sich, in `einstellungen.json`.
- **Wörter statt Pfade.** Das Büro sammelt alle Wörter aus Code, Szenen und JSON. Kommt der Name eines Eintrags darunter vor, gilt er als gebraucht, auch wenn das Wort etwas anderes meint.
- **Muster mit Beleg.** Aus Platzhaltern und aus Texten, die mit `_` oder `-` beginnen oder enden, werden Muster. Ein Muster zählt nur, wenn in seiner Lücke eine Zahl oder ein Name steht, den es selbst irgendwo gibt. Ohne diese Bedingung entschuldigte ein einziges `"%s_%s"`
  jedes Bild, und die Liste wäre leer.
- **Ein Sprite belegt sich nicht selbst.** Seine JSON nennt fast immer seinen Namen.
- **Auf Knopfdruck, ohne Zwischenspeicher.** Der ganze Code eines Projekts gehört nicht dauernd in den Speicher.

Nicht gewählt: die Abhängigkeiten von Godot selbst lesen. Das gälte nur für Godot, bräuchte den Editor, und zusammengesetzte Namen kennt auch er nicht.

## Folgen

- Es heißt immer „vermutlich“. Lädt ein Skript einen ganzen Ordner, meldet das Büro dessen Dateien zu Unrecht; heißt ein unbenutztes Bild wie ein häufiges Wort, übersieht es das.
- „Ist in Ordnung“ gilt für diese Dateien. Kommt eine weitere Kopie dazu, ist es ein neuer Fund.
- Was fremd ist, weiß keine Datei. „Ohne Herkunft“ schließt darum aus den Nachbarn im selben Ordner.
