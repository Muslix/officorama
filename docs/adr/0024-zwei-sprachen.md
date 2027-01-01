# ADR 0024: Deutsch und Englisch aus eigenen Katalogen, geprüft in der CI

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Die Oberfläche soll es auf Deutsch und Englisch geben (TB-65). Texte entstehen an zwei Orten: auf der Seite und im Server, der Gründe, Absagen und Warnungen als ganze Sätze schickt. Der Browser-Code hat
keinen Build-Schritt, und alles kommt aus dem Repo (ADR 0001, 0002). Hunderte feste deutsche Texte in rund 80 Dateien ziehen in mehreren Schritten um.

## Entscheidung

- **Kataloge sind JSON-Dateien,** je Sprache eine für die Seite (`static/texts/`) und eine für den Server (`shared/texts/`). Einen Text kennt immer nur einer von beiden. Kein Paket: Platzhalter und Mehrzahl sind
  auf beiden Seiten wenige Zeilen, Zahlen, Datum, Listen und Mehrzahl kann im Browser `Intl` (`de-DE`, `en-GB`).
- **Schlüssel sind flach und englisch,** `bereich.name`, und stehen im Code immer ausgeschrieben. Nur so sieht die Prüfung, ob einer fehlt oder unbenutzt ist. Mehrzahl ist `one` und `other`, `count` entscheidet.
- **Die Domäne sagt, was gemeint ist, nicht wie es heißt:** `Sentence` hat Schlüssel und Werte. Zum Text wird er erst in `wire.py` und `web.py`, in der Sprache, die gerade gilt. Einzige Ausnahme ist der Verlauf
  ([ADR 0028](0028-tagesverlauf.md)).
- **Fehlt etwas, steht der deutsche Satz da,** nie ein Schlüssel. Was Menschen und Sitzungen schrieben, kommt als Wert hinein und bleibt Zeichen für Zeichen stehen. Ein Text kommt nie als HTML auf die Seite.
- **Eine Sprache für das ganze Programm,** nicht je Fenster: `sprache` in `einstellungen.json`, weil auch der Server und die Befehle sie brauchen. Beim ersten Start gilt die Anzeigesprache von Windows,
  ist sie nicht Deutsch, dann Englisch. Der Server schreibt sie in die Seite, damit nichts erst in der falschen Sprache erscheint.
- **Die Vorführung hat beide Sprachen:** `arbeitstag.en.json` nennt zu jedem deutschen Text des Drehbuchs den englischen, ein Test hält beide vollständig. Mit `--sprache en` beginnt sie englisch, sonst deutsch. Wer in ihr
  umschaltet, sieht nur die Oberfläche wechseln, denn was die erfundenen Leute schrieben, wird wie im echten Büro nicht übersetzt.
- **Auch Fehler sind Sätze:** `SpokenError` trägt einen `Sentence`; sein `str()` ist deutsch, für das Protokoll des Programms. Ein Befehl sagt ihn mit `in_words(error.why, say)`.
- **`scripts/check_texts.py` hält das fest:** gleiche Schlüssel, Formen und Platzhalter, nichts unbenutzt. Was noch fest auf Deutsch dasteht, zählt `scripts/feste_texte.txt` je Datei. Seit TB-107 ist die Liste leer und bleibt es: Die Zahlen dürfen gegenüber
  `main` nur sinken, neue Dateien kommen nicht hinein. In der CI ist `main` der erste Vorgänger des geprüften Commits, darum holt der Job zwei Commits.
- **Feldnamen und Werte der Schnittstelle** (`wartet_auf_dich`), Bezeichner und Doku bleiben, wie sie sind.

## Folgen

- `tests/acceptance/test_english.py` öffnet jede Ansicht der englischen Vorführung und sucht nach Texten aus den deutschen Katalogen und dem deutschen Drehbuch. Eine neue Ansicht gehört dort hinein.
- Das gilt für die Oberfläche. Was in ein Projekt oder an eine Sitzung geht, folgt der Sprache des Büros ([ADR 0061](0061-sprache-je-buero.md)). Befehle, Bericht, Ordnerdialog und die Startdatei folgen der Oberfläche.
- **Auf Deutsch gibt jeder Befehl wörtlich dasselbe aus wie früher.** `tests/golden/` hält Hilfe, Bericht und Vergleich in beiden Sprachen fest. Namen von Befehlen und Schaltern, Felder und feste Werte in JSON
  (`"einheit": "Anzahl"`) werden nicht übersetzt, daran hängen Skripte.
- **Zahlen je Runde liegen immer deutsch in `verlauf.db`,** gleich, was beim Meeting eingestellt war. Beim Lesen übersetzt `rounds.py` einen Titel oder Satz nur, wenn er dem heutigen deutschen gleicht. Wurde früher anders gezählt, bleibt der
  alte Text stehen, denn er sagt, was die Zahl bedeutet. Abgelegte Warnungen bleiben in `--runden --json` deutsch.
- **`Officorama starten.bat` hat ihre Sätze selbst,** denn sie spricht nur, wenn das Programm noch nicht laufen kann. Sie fragt PowerShell nach `sprache` in `einstellungen.json`, sonst nach der Anzeigesprache von Windows, und das nur, wenn sie etwas zu sagen hat.
  Ein neuer Satz kommt dort in beide Sprachen.
- Was die Messung selbst benennt („Hilfsprogramme“, „Übriges“, „… (beendet)“), bleibt in Schnittstelle und Verlauf deutsch. Die Seite übersetzt es in `loadName`, `officorama messen` in `last/application/table.py`; ein Test wird rot, wenn die Seite einen Namen nicht kennt.
- Ist ein zweites Fenster offen, sagt es die Sätze des Servers gleich in der neuen Sprache, seine eigenen erst nach dem Neuladen.
- Die Prüfung erkennt Deutsch an Umlauten und häufigen Wörtern. Ein einzelnes seltenes Hauptwort kann ihr entgehen. Deutsche Wörter, die das Programm nur liest, etwa Spalten in `AUFGABEN.md`, brauchen in ihrer Zeile
  `kein Text: <Grund>`, ein Text über mehrere Zeilen in Python hinter seinem Ende.
