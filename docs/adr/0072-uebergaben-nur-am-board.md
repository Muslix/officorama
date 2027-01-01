# ADR 0072: Übergaben gibt es nur am Board

- Status: angenommen
- Datum: 2026-12-30

## Kontext

Übergaben standen an zwei Orten: am Board und in `docs/<ordner>/UEBERGABE.md`. Seit [ADR 0070](0070-von-selbst-weitermachen.md) sagen alle Texte, das Board gelte. Trotzdem las das Büro die Datei weiter, nahm für Ampel und Karte die neuere von beiden und hatte jede Nachricht in zwei Fassungen,
mit und ohne Board. Am leeren Board durfte niemand übergeben. Der Nutzer hat am 30.12.2026 entschieden, dass die Datei wegfällt.

**Was immer gilt:** Kein Text geht verloren, und keine Datei im Projekt ändert das Büro.

## Entscheidung

- **Eine Übergabe steht am Board und sonst nirgends.** Ampel, Karte, Ablösen, Feierabend und Tagesabschluss fragen nur dort. Ein Commit, der eine `UEBERGABE.md` ändert, ist ein Commit wie jeder andere.
- **Das Board nimmt Übergaben in jedem Büro an,** auch wenn noch nichts daran hängt.
- **Wer eine Rolle hat und committet oder Feierabend macht, schuldet eine Übergabe,** in jedem Büro, auch ohne Team-Dateien. Beim Feierabend schuldet sie jeder, der Bescheid bekam, auch ohne Rolle: Seine Sitzung endet danach, und sonst wüsste niemand, wo er stand.
- **Fehlt einer Sitzung das Werkzeug,** schreibt sie die Übergabe als Antwort. So steht sie im Gespräch, statt in einer Datei, die niemand liest.
- **Der Ordner einer Rolle folgt aus ihrem Namen** und dient nur noch dazu, Commits unter `docs` zuzuordnen ([ADR 0012](0012-git-lesen.md)). Die Spalte „Übergabe“ oder „Ordner“ in `ABLAUF.md` darf fehlen; steht sie da, hilft sie nur, alte Dateien zu finden. Welche Rollen es gibt, sagt die erste Tabelle mit `Rolle` und einer Spalte dafür, wofür jede da ist; nur ohne eine solche zählt die mit dem Ordner.
- **Alte Dateien sieht das Büro noch, damit nichts verloren geht.** Erst bietet es jeder Rolle an, mitzunehmen, was nur in ihrer Datei steht ([ADR 0070](0070-von-selbst-weitermachen.md)). Ist nichts davon mehr offen, liegt je Büro einmal eine Nachricht an die Leitung bereit, Dateien und Stellen in `ABLAUF.md` und `CLAUDE.md` zu entfernen.
  Beides schickt der Nutzer ab. In dieser Reihenfolge, weil die Leitung sonst wegräumte, was noch niemand gelesen hat.
  Offen ist eine Übergabe auch, wenn gerade niemand die Rolle hat: Morgens ist oft zuerst nur die Leitung da. Dann nennt ein Hinweis, was noch fehlt. „Verstanden“ ist der Ausweg für Rollen, die niemand mehr startet, und gilt nur für die genannten. Steht am Board schon eine Übergabe der Rolle, ist nichts mehr offen, auch wenn die Datei neuer aussieht: Ihre Uhrzeit springt beim Wechsel eines Branches, und das Angebot käme immer wieder. Die Nachricht an die Leitung nennt solche Dateien zuerst.
  Eine Datei, die sich nicht lesen lässt, wird genannt, aber nicht zum Wegräumen angeboten.

Verworfen: die Datei als Ausweich, wenn das Board nicht zu lesen ist. Dann stünden Übergaben wieder an zwei Orten, und welche gilt, wäre wieder eine Frage der Uhrzeit.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal übergeben | Die neueste gilt, die ältere bleibt im Verlauf. |
| Erst übergeben, dann committet | Die Übergabe ist alt, Ampel und Heimweg sagen es, wie bisher. |
| Zwei zugleich | Beide stehen am Board. Je Rolle gilt die spätere. |
| Das Board ist nicht zu lesen | Es gilt, was zuletzt gelesen wurde. Wurde es nie gelesen, ist die Ampel nicht grün, und niemand geht nach Hause. |

## Folgen

- Nach dem Update schuldet am ersten Tag jede Rolle eine Übergabe am Board, die seit gestern committet und nur in ihre Datei geschrieben hat.
