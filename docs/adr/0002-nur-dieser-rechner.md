# ADR 0002: Nur auf diesem Rechner erreichbar

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Das Programm liest Protokolle mit privatem Inhalt und kann Sitzungen starten. Eine beliebige Webseite im Browser des Nutzers könnte versuchen, es über
`http://127.0.0.1` anzusprechen.

## Entscheidung

- Der Server lauscht nur auf `127.0.0.1`.
- Jede Anfrage braucht einen `Host` von `127.0.0.1` oder `localhost` mit dem eigenen Port, sonst 403 (schützt vor DNS-Rebinding).
- Anfragen, die etwas auslösen, sind `POST`, brauchen den eigenen `Origin` und ein beim Start gewürfeltes Kennzeichen, das nur die eigene Seite kennt.
- Keine CORS-Freigabe, eine strenge Content-Security-Policy (`default-src 'self'`), die Seite lädt nichts aus dem Netz.
- **Verbindungen nach außen** (ergänzt am 2026-12-29, TB-61). Es gibt genau diese. Die ersten beiden sind ab Werk aus und je Büro einzuschalten ([0059](0059-pull-requests.md)), die dritte ist ab Werk an und lässt sich unter „Über“ abschalten ([0058](0058-fassungen.md)), die vierte gibt es nur, wenn der Nutzer „Zusammenführen“ drückt ([0063](0063-das-buero-fuehrt-zusammen.md)) oder es je Büro von selbst laufen lässt, ab Werk aus ([0065](0065-merge-schlange.md), ergänzt am 2026-12-30, TB-118):

  | Wohin | Wann | Was hinausgeht |
  | --- | --- | --- |
  | `https://api.github.com/graphql`, wenn `origin` auf `github.com` zeigt | höchstens alle zwei Minuten, solange ein Fenster zu sehen ist, dazu vor jedem Zusammenführen | Besitzer und Name des Projekts, die Anmeldung von `gh`, als Programm nur „Officorama“ |
  | `<Server aus origin>/api/v1/…`, sonst (Forgejo) | ebenso | dasselbe mit dem Token des Nutzers für diesen Server, dazu Nummern und Commits, die der Server eben selbst nannte |
  | GitHub über `gh`, nur das eigene Repo des Programms, `Muslix/officorama` oder unter seinem alten Namen `Muslix/teambuero` ([0085](0085-name-officorama.md)) | siehe [0058](0058-fassungen.md); geladen wird erst auf Knopfdruck | nach welchem Repo es fragt, die Anmeldung von `gh` |
  | `origin` des Projekts, mit dem Git des Nutzers und seiner Anmeldung dort | nach einem Klick auf „Zusammenführen“; ist „Geprüftes von selbst zusammenführen“ an, für jede geprüfte Karte | die Namen der beiden Branches; beim Push die Commits des geprüften Branches, der schon dort liegt, und der neue Merge-Commit. In dessen Nachricht stehen Nummer und Titel der Karte, dazu Name und E-Mail aus dem Git des Nutzers |

  Die ersten drei sind nur Abfragen, die nichts ändern, und nichts aus Protokollen, vom Board oder aus den Dateien des Projekts geht mit. Eine Umleitung auf einen anderen Server wird dort nicht befolgt. Die vierte ändert den Hauptbranch bei `origin`; sonst geht auch dort nichts vom Board und nichts aus Protokollen mit. Was der Prüfbefehl oder ein Hook des Nutzers im Netz tut, bestimmt der Nutzer. Jede weitere Verbindung braucht eine Zeile in dieser Tabelle.

## Folgen

Ansehen vom Handy oder einem zweiten Rechner geht nicht. Das ist gewollt.

Umgesetzt in `shared/protection.py` für jede Anfrage. Das Kennzeichen steht in der Seite (`<meta name="kennzeichen">`), ein `POST` schickt es als
`X-Officorama-Kennzeichen`. Nach einem Neustart des Servers gilt ein neues: Eine noch offene Seite bekommt auf `POST` 403 und muss neu geladen werden.
Läuft danach eine andere Version, lädt sie sich selbst neu ([0058](0058-fassungen.md)); sonst bleibt stehen, was der Nutzer gerade tippt.
