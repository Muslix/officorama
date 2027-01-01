# ADR 0059: Pull Requests fragt das Büro nur beim Server aus `origin`, und nur lesend

Stand: 2026-12-29, TB-61

## Kontext

Offene Pull Requests und rote Prüfungen sieht der Nutzer nur, wenn er im Browser nachsieht. Seine Projekte liegen teils auf GitHub, teils auf einem Forgejo im Heimnetz, dort ohne Pull Requests. Bisher ging das Büro nie ins Netz
([0002](0002-nur-dieser-rechner.md)), und das war ein Versprechen.

## Entscheidung

- **Der Nutzer bestätigt den Server, `origin` bestimmt ihn.** Gespeichert ist die bestätigte Adresse, nicht bloß ein Schalter. Bei jeder Runde wird sie mit `origin` verglichen: Ändert eine Sitzung `origin`, geht nichts mehr hinaus, statt dass das Token an einen fremden Server wandert. In der Datei zum Mitnehmen steht sie nicht, und beim Einlesen zählt sie nicht.
- **Hinter SSH darf er nur Schema und Anschluss nennen.** Aus `git@forgejo:hafen/projekt.git` ist nicht zu lesen, wo die Webseite liegt. Der Rechner bleibt fest. Wessen Webseite auf einem anderen Rechner liegt als SSH, muss `origin` auf HTTPS stellen.
- **Was nicht GitHub ist, gilt als Forgejo.** Das sagt die Adresse nicht sicher. Antwortet dort etwas anderes, steht das da.
- **GitHub über `gh`, aber ohne `gh api`.** `gh auth token` gibt die Anmeldung heraus, die Abfrage stellt das Büro selbst. So gelten für beide Dienste dieselben Zeitlimits und Umleitungen, und im Netz ist es ein Aufruf GraphQL je Runde statt eines je Pull Request.
- **Das Token für Forgejo liegt in der Windows-Anmeldeinformationsverwaltung,** nicht in `einstellungen.json`: Die Datei wandert in Berichte und auf andere PCs. Was das Token betrifft, sagt eine Fehlermeldung nie mit Inhalt; der Endpunkt prüft es von Hand, weil FastAPI bei einem Fehler die Eingabe zurückgäbe.
- **Eigene Verbindung mit `http.client`.** `urllib` folgte Umleitungen samt Token und nähme einen Proxy aus der Umgebung. Eine neue Abhängigkeit braucht es für zwei Dienste nicht.
- **Der Server drosselt, die Seite fragt.** Nur sie weiß, ob jemand hinsieht. Sie fragt jede Minute je verbundenem Büro, solange das Fenster zu sehen ist, auch bei offener Ansicht nur dann, und nie, solange eine Antwort aussteht: Ein Browser öffnet nur etwa sechs Verbindungen zum Büro, und eine Runde bei Forgejo kann eine halbe Minute dauern; hinaus geht höchstens alle zwei Minuten etwas. Zwei Fenster kosten darum nicht mehr als eins. „Zu sehen“ meint das Fenster, nicht den einen Raum: Sonst erführe der Nutzer von einem roten Hauptbranch nebenan nichts.
- **Eigenes Urteil statt der Summe des Dienstes.** GitHub nennt auch einen Commit rot, dessen Prüfungen nur abgebrochen wurden, etwa weil der nächste kam. Rot ist hier nur, was wirklich scheiterte. Forgejo meldet beides als `failure`; ein Abbruch steht nur in der Beschreibung („Has been cancelled“, nachgesehen am Quelltext und bei Codeberg am 2026-12-29).
- **Verglichen wird je Name.** Bricht jemand „Verteilen“ ab, während die „Tests“ wieder grün sind, ist ein Rot der „Tests“ vorbei. Brach er die „Tests“ selbst ab, bleibt es. Nur die übrigen Prüfungen zu werten, ließe die Warnung im zweiten Fall zu Unrecht verschwinden.
- **Die Warnung hängt am ersten roten Commit.** So meldet sie sich nach „Verstanden“ nicht bei jedem weiteren wieder.

## Folgen

- Den ersten roten Commit kennt nur der Arbeitsspeicher. Sind mehr als zehn hintereinander rot, gilt nach einem Neustart der älteste sichtbare als erster, und die Warnung kommt noch einmal, mit zu spätem „seit“. Dasselbe gilt, wenn lange kein Fenster zu sehen war und von den zehn Commits der letzten Antwort keiner mehr dabei ist: Dazwischen war vielleicht etwas grün, also ist es ein neuer Fehler.
- Bei Forgejo steht kurz „Konflikt“ da, wo keiner ist, wenn wir fragen, während es nach einem Push noch prüft: `mergeable` ist dann ebenso `false`, und den Unterschied nennt die API nicht (nachgesehen am Quelltext, `PullRequest.Mergeable`, am 2026-12-29). Die nächste Antwort stimmt wieder.
- Als rot gilt ein Abbruch weiter, wenn ihn bei Forgejo ein anderes Programm als Forgejo Actions meldet, und bei GitHub, wenn an einem Commit mehr als hundert Prüfungen hängen: Von den übrigen kennen wir nur die Summe.
- Eine Runde bei Forgejo sind zwei Anfragen je Pull Request und eine je Commit, über eine Verbindung. Codeberg brauchte am 2026-12-29 rund 0,6 Sekunden je Anfrage. Darum sieht es sich dort nur die neuesten 20 an, höchstens etwa 55 Anfragen, und bleibt unter seinen 45 Sekunden. Bei GitHub ist es eine Anfrage, ab 26 offenen zwei.
- Ist kein Fenster zu sehen, wird „Für dich“ dazu nicht frischer. Beim Hinsehen holt es das nach.
- Mehrere gleichzeitige Fragen zu einem Projekt warten auf dieselbe Antwort. Bricht das Programm mittendrin ab, fehlt nur diese Antwort: Gespeichert wird davon nichts.
- Ein anderer Dienst wie GitLab braucht einen eigenen Adapter hinter dem Port `Forge`.
- Außerhalb von Windows, also nur beim Entwickeln, gilt das Token, bis das Programm endet.
