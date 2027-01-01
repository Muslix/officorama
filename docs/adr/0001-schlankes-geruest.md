# ADR 0001: Schlankes Gerüst statt Agenten-Vorlage

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Neue Projekte entstehen sonst aus einer privaten Vorlage. Die ist für Web-Produkte gebaut: PostgreSQL, Stripe, Docker, zwei Sprachen, Telefon, SEO.
Dieses Programm läuft für einen Nutzer auf einem Windows-PC.

## Entscheidung

- Eigenes Gerüst mit denselben Regeln: ein Prüfbefehl, strenge Typen, Import-Contracts, 100 % Abdeckung, Abnahme im Browser.
- Weggelassen: Datenbankserver, Docker, Zahlungen, Telefonansicht. Der Verlauf liegt in SQLite aus der Standardbibliothek.
- Die zweite Sprache war anfangs auch weggelassen. Seit [ADR 0024](0024-zwei-sprachen.md) gibt es Deutsch und Englisch, ohne Paket und ohne Build-Schritt.
- **Seit das Repo öffentlich ist** (01.01.2027, [ADR 0078](0078-offenes-repo.md)), läuft die ganze CI bei GitHub, und eigene Runner gibt es nicht. Was hier über sie und den PC steht, galt davor und erklärt, warum die Tests sind, wie sie sind. Die Abnahme läuft dort auf vier Rechnern zugleich, jeder mit jeder vierten Testdatei (`TEIL` in `scripts/acceptance.sh`): Auf einem brauchte sie 24 Minuten.
- Die CI lief auf dem eigenen Runner. Bis zum 28.12.2026 mittags lief alles bei GitHub, damit andere Projekte ihre Kapazität behalten; am
  selben Abend waren rund 8 von 12 freien $ im Monat verbraucht. Ist das Repo öffentlich, läuft alles bei GitHub, dort dann kostenlos
  ([ADR 0078](0078-offenes-repo.md)). Die Repo-Variablen dafür gibt es nicht mehr.
  Die Abnahme läuft auf dem eigenen Runner in einem eigenen Netz, weil dort nebenan startende Container sonst den Browser stören.
  Sie verteilt die Tests auf mehrere Browser: Nacheinander brauchten 190 Tests 15 Minuten, genau das Zeitlimit.
- Die Rechenzeit ist die Grenze, nicht die Zahl der Runner. Am 29.12.2026 brauchte die Abnahme mit 467 Tests bis zu 12 Minuten, weil vier Jobs mit je
  vier Browsern die 14 Kerne ganz füllten. Deshalb startet ein Test keine neue App von Grund auf, sondern zweigt sie aus einem Prozess ab, der alles
  schon geladen hat, und der Browser zeichnet 20 statt 60 Bilder je Sekunde. Nur wer selbst Bilder misst, bekommt alle (`alle_bilder`). Der Takt gilt
  auch für Playwright selbst: Sonst hielte es ein laufendes Schild für ruhig und klickte daneben. Außerdem laufen
  lieber wenige Jobs mit vielen Tests zugleich als viele mit wenigen: Der erste Pull Request ist früher fertig, der letzte nicht später.
- In der Abnahme ist das Abfangen von Anfragen von Anfang an eingeschaltet (Fixture `page` in `tests/acceptance/conftest.py`). Erst auf der laufenden
  Seite eingeschaltet, verpasst es unter Last manchmal die nächste Anfrage, und der Test ist zufällig rot. Wer in einem Test einen eigenen Browser-Kontext
  öffnet, ruft `route` deshalb vor `goto` auf.
- Wie viele Tests zugleich laufen, sagt `WORKERS`, ohne Angabe vier: Sie hängt am Rechner und an der Zahl seiner Runner. Am
  29.12.2026 waren drei Jobs mit je acht Browsern zu viel. Die Last stieg auf 70 bei 14 Kernen, und rund 30 Prüfungen je Lauf rissen ihre Frist von fünf
  Sekunden, obwohl nichts kaputt war. Sind viele Tests auf einmal rot, zuerst die Last ansehen, nicht die Fristen verlängern.
- Windows läuft auf dem PC des Nutzers, nach jedem Merge auf `main` (`windows.yml`). Bei GitHub kostet jede Minute Geld: Am Abend des 28.12.2026 waren
  es 19 Läufe mit 90 Minuten in sieben Stunden. Danach lief es einen halben Tag nur noch von Hand vor jedem Update, und Fehler fielen erst dort auf.
  Im Pull Request läuft es bewusst nicht: Ist der PC aus, warteten sonst alle auf ihn. Der Preis dafür: Ein Fehler nur unter Windows ist kurz auf
  `main`. werkbuch macht daraus von selbst ein Item. Der Runner arbeitet mit den Rechten des Nutzers und lehnt deshalb alles ab, was nicht `main` ist.
- Linux läuft auf zwei Rechnern, auf dem Server und auf dem PC. GitHub gibt jeden Job dem, der gerade frei ist. Ist der PC aus, macht der Server allein
  weiter. Auf dem PC hat der Runner einen eigenen Benutzer und 12 Kerne und sieht weder Dateien des Nutzers noch das Heimnetz, denn er führt Code aus,
  den noch niemand geprüft hat.
- Die Abnahme läuft nur im Pull Request, auf `main` nur Prüfungen und Tests. werkbuch holt vor dem Merge `main` in den Branch, der Pull Request
  hat also schon genau den Stand geprüft, der auf `main` landet. Am ersten Tag gingen rund 250 von 805 Minuten in Läufe auf `main`. Wer von Hand
  mergt, holt vorher selbst `main` in den Branch.
- Ein Merge ergibt auf `main` zwei Commits nacheinander: den Squash von GitHub und zwei Sekunden später denselben Stand als Commit von Muslix.
  Geprüft wird nur der zweite, den ersten überspringt die CI. Vorher brach der zweite den Lauf des ersten ab. Traf das den Augenblick, in dem
  ein Runner den Job annimmt, hing dieser Lauf fünf Minuten, und der richtige wartete (am 28.12.2026 dreimal bei 30 Merges).
- Nach je zehn Merges legt die CI selbst ein kleines GitHub-Release an (`scripts/changelog.py`), sobald `main` grün ist. Bis `v0.27.0` waren es
  fünf: So oft ein Update angeboten zu bekommen, stört andere eher. Die Liste kommt aus den
  Titeln der Pull Requests: `feat` steht unter „New“, `fix` unter „Fixed“, der Rest unter „Under the hood“, seit dem 01.01.2027 auf Englisch wie die Titel selbst. Mit etwas Neuem steigt die mittlere Zahl
  der Version, sonst die letzte. `v0.1.0` ist der Stand, mit dem der Nutzer am 28.12.2026 zu arbeiten begann. Eine `CHANGELOG.md` gibt es nicht: Sie
  gäbe in jedem Pull Request Konflikte. Daran hängt das Programm samt Prüfsumme (`scripts/publish.py`, [ADR 0058](0058-fassungen.md)).
- `adapters/windows*.py` ist vom Abdeckungstor ausgenommen, weil der Code auf Linux nicht laufen kann. `scripts/ci.sh windows` führt ihn auf dem PC wirklich aus.

## Folgen

Verbesserungen der Vorlage kommen hier nicht von selbst an.
