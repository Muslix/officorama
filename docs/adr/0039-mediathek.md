# ADR 0039: Die Mediathek gibt nur heraus, was in ihrer Liste steht, und liest nur, wenn jemand hinsieht

- Status: angenommen, geändert durch [ADR 0060](0060-neues-und-urteile.md): Für „Neu“ sieht das Büro auch nach, wenn niemand hinsieht; ergänzt durch [ADR 0062](0062-fruehere-fassungen.md): Filme und frühere Fassungen
- Datum: 2026-12-29

## Kontext

Das Büro soll Bilder, Klänge und Filme eines Projekts zeigen (Spec 3.11). Das größte Projekt des Nutzers, ein Spiel, hat rund 3.600 davon, zusammen 840 MB, das größte Bild mit 39 Millionen Pixeln. Bisher lieferte der Server nur eigene Dateien aus. Jetzt sind es
fremde, und daneben liegen Schlüssel, `.env` und Quelltext. Jede Webseite, die der Nutzer offen hat, kann Adressen auf `127.0.0.1` aufrufen.

## Entscheidung

**Ausliefern**

- **Kennung statt Pfad.** Die Seite nennt, was sie aus der Liste kennt. Was dort nicht steht, gibt es nicht; ein Pfad von außen kommt nie an eine Datei.
- **Beim Öffnen noch einmal prüfen.** Zwischen Liste und Abruf kann jemand eine Verknüpfung hinlegen. Geöffnet wird, wohin der Pfad wirklich führt, und nur, wenn das im Projekt oder in einem dazugenommenen Ordner liegt und dieselbe Endung hat.
  Dazugenommene Ordner gelten wie angehängte: Der Nutzer hat sie selbst gewählt.
- **Die Art kommt aus einer festen Liste,** nicht aus der Registry von Windows und nicht aus dem Inhalt. `nosniff`, `Cross-Origin-Resource-Policy: same-origin` und die Prüfung des `Host` gelten schon für jede Antwort ([ADR 0002](0002-nur-dieser-rechner.md)).
- **SVG ist nur ein Bild.** Es kann Skripte enthalten. In `<img>` laufen sie nicht; die Adresse selbst lädt es mit `Content-Disposition: attachment` herunter.
- **Stücke (`Range`)** gibt der Server selbst heraus. `FileResponse` könnte es auch, öffnet die Datei aber noch einmal nach dem Pfad, also nach unserer Prüfung. Wird eine Datei beim Senden kürzer, bricht die Antwort ab.

**Im Ordner zeigen**

- **Über die Shell-Schnittstelle von Windows,** nicht über `explorer /select,…`: Dort trennt ein Komma im Namen die Argumente, und ein Dateiname käme in eine Befehlszeile. Die Seite nennt Eintrag und Datei mit ihrer Kennung, und es gilt dieselbe Prüfung wie beim Ausliefern.

**Vorschaubilder**

- **Pillow** verkleinert die Bilder, **tinytag** liest die Dauer von Klängen. Beide laufen ohne Netz und ohne weitere Pakete. Selbst geschrieben wären es Leser für fünf Bildformate und fünf Klangformate, die beschädigte Dateien aushalten müssen. Den Browser
  verkleinern zu lassen hieße, 840 MB an die Seite zu schicken. Beide stehen nur in den Adaptern der Mediathek.
- **Nur die fünf Formate, die wir zeigen.** Pillow kennt viele mehr, und für manche startet es fremde Programme.
- **Eines nach dem anderen, in Streifen, höchstens 100 Millionen Pixel.** Ausgepackt braucht das größte Bild 160 MB. In Streifen verkleinert, kommt kein zweites Mal so viel dazu.
- **Zwischenspeicher bis 200 MB** in `%LOCALAPPDATA%\Officorama\vorschau`. Der Name enthält Größe und Zeit der Datei, also gilt eine alte Vorschau nie für ein neues Bild. Entstehen kann jede neu, darum darf jederzeit alles weg.

**Abspielen**

- **Der Browser packt einen Klang ganz aus** (Web Audio) statt ihn mit `<audio>` zu streamen. Nur so läuft eine Schleife ohne Lücke, beginnt beim Vergleichen der zweite genau dort, wo der erste war, und ist die Wellenform gleich da. Dafür braucht eine Minute rund 23 MB,
  also behält die Seite nur den gewählten und den gemerkten Klang, nimmt keinen, der über 400 MB bräuchte, und gibt beim Schließen alles her.
  Wie viel er braucht, rechnet sie aus der Dauer (zwei Kanäle, 48 kHz), die der Server für die Angaben ohnehin misst. Nur ohne Dauer schätzt sie nach der Größe der Datei.
- **Zwei Wünsche zugleich gibt es nicht.** Jeder neue beendet erst, was klingt oder noch lädt. So bleibt es bei einem, auch wenn der Nutzer schnell weitergeht.
  Auspacken lässt sich nicht abbrechen, darum geht es einer nach dem anderen, und übersprungene kommen nicht mehr dran.

**Lesen**

- **Git nennt die Dateien.** Es kennt `.gitignore` und ist schneller als ein Gang durch den Baum. Antwortet Git nicht, obwohl es ein Repo ist, sagt das Büro das, statt Ignoriertes zu zeigen.
- **Keine Beobachtung des Ordners.** Solange die Mediathek offen ist, fragt die Seite nach, und das Büro vergleicht Größe und Zeit bekannter Dateien und Ordner. Einen ganz neuen Ordner sieht es so erst beim nächsten vollen Lesen, spätestens nach fünf Minuten.
- **Für das Regal fragt die Seite auch, wenn die Mediathek zu ist,** sonst wüsste niemand, ob es etwas zu öffnen gibt. Sie fragt beim Betreten eines Büros, nach einem Besuch in der Mediathek und danach höchstens alle fünf Minuten, nur für das Büro, das zu sehen ist, und nie, wenn etwas darüber
  liegt oder das Fenster verdeckt ist. Lässt es sich gerade nicht sagen, antwortet das Büro mit 204, und das Regal bleibt, wie es war.
- **Erst fragen, ob ein dazugenommener Ordner da ist.** Ein ausgeschaltetes Netzlaufwerk lässt unter Windows jede Frage bis zu einer Minute warten, und solange stünde die ganze Mediathek. Darum fragt dort zuerst `Folders` mit seiner Frist von
  zwei Sekunden, beim Lesen, beim Nachsehen und beim Öffnen einer Datei.

## Folgen

- Gemessen auf Linux mit 3.738 Dateien und 879 MB: Liste in rund 0,1 s, Nachsehen in 11 bis 19 ms, das größte Bild verkleinert in 0,3 s. Der Speicher stieg dabei kurz auf 236 MB und lag danach unter 60 MB. Auf Windows ist es langsamer; dort misst die Abnahme am PC.
- Maße von SVG und Filmen und die Dauer von WebM kennt der Server nicht. Der Browser sieht sie beim Abspielen.
- Ob eine JSON ein Sprite beschreibt, sagt ihr Inhalt (`"sheets"`, `"cell_size"`). Wer Sprites anders beschreibt, sieht Bilder. Wie daraus ein zusammengesetztes Bild wird, steht in [ADR 0054](0054-sprites.md).
- Schreiben Programme andere Endungen (`.tga`, `.psd`, `.exr`), fehlen sie: Der Browser könnte sie nicht zeigen. Bei Klängen stehen `.aif`, `.aiff` und `.wma` trotzdem da, mit Hinweis: Der Nutzer hat danach gefragt, und die Datei findet er so auch.
