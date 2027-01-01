# ADR 0050: Karten gehen genau einmal hinaus, erst als Eintrag am Board, dann als Nachricht

- Status: angenommen
- Datum: 2026-12-29
- Ergänzt durch: [ADR 0064](0064-wer-prueft-und-wer-zurueckholt.md) (wer prüft, und was geschieht, wenn jemand anderes schneller urteilt), [ADR 0066](0066-dem-hauptbranch-folgen.md) (erst aufholen, dann die Karte), [ADR 0070](0070-von-selbst-weitermachen.md) (was mit Karten geschieht, deren Sitzung weg ist), [ADR 0091](0091-dieselben-dateien.md) (Karten an denselben Dateien gehen nacheinander hinaus)

## Kontext

Wer mit einer Karte fertig ist, soll ohne Anstoß mit der nächsten weitermachen, wenn der Nutzer das einschaltet. Dabei darf keine Karte zweimal hinausgehen, auch nicht, wenn zwei Sitzungen derselben Rolle zugleich frei werden, der Nutzer im selben Augenblick
den Knopf drückt oder das Büro mittendrin neu startet. Bisher löste nur ein Knopfdruck etwas aus.

## Entscheidung

- **Das Board entscheidet, nicht der Stand.** Der Stand ist bis zu zwei Sekunden alt. Ob eine Karte noch zu haben ist und die Person nichts anderes hat, prüft deshalb dieselbe Transaktion, die „zugestellt“ in den Verlauf der Karte schreibt.
- **Erst der Eintrag, dann die Nachricht.** Endet das Programm dazwischen, ging nichts hinaus, und die Karte kommt nach zwei Minuten zurück. Umgekehrt ginge sie zweimal hinaus.
- **Was unterwegs ist und was zu oft liegen blieb, folgt nur aus dem Verlauf** der Karte. Es gibt keine zweite Liste, die davon abweichen könnte, und nach einem Neustart stimmt alles. Die Kennung der Nachricht merkt sich das Büro nur im Speicher; danach findet es
  sie am Zeitpunkt und an der Nummer im Text. Sie gilt nur für die Zustellung, zu der sie gehört: Kommt eine Karte wieder und geht noch einmal hinaus, sagt die gelesene Nachricht von damals nichts über die neue.
- **Aufgaben, die noch in `AUFGABEN.md` stehen,** gehen nicht hinaus, auch keine Karten von früher, die bis zum Übernehmen ausgeblendet sind ([ADR 0073](0073-jedes-buero-am-board.md)).
- **Der Schalter wird vor jeder einzelnen Karte neu gefragt.** Beim Ausschalten gilt er, bevor er gespeichert ist, und holt zurück, was noch niemand gelesen hat. Was gelesen ist, lässt sich nicht zurücknehmen.
- **Eine Nachricht ersetzt nicht das Nehmen.** Die Sitzung nimmt die Karte selbst mit `nehmen`. Tut sie es nicht, bleibt die Karte liegen, und das Büro behauptet nicht, jemand arbeite daran.
- **Ein Aussetzer der Sitzung zählt nicht gegen die Karte.** Holt sie die Nachricht nicht ab oder ist sie weg, kommt die Karte ohne Zählen zurück. Sonst landete nach einem Absturz das halbe Board bei der Leitung.
- **Feierabend ruht, statt auszuschalten,** und endet nur, wenn der Nutzer es sagt, auch mit „Doch weitermachen“ ([ADR 0049](0049-feierabend.md)). Ein Datum als Ende würde nachts um zwölf wieder zustellen.
- **Erst, was liegen blieb.** Hängt eine Karte in Arbeit noch bei einer Sitzung, die nicht mehr da ist, bekommt niemand mit dieser Rolle von selbst eine neue. Meist arbeitet dort schon jemand ohne Karte daran weiter und sähe für das Büro frei aus. Andere Rollen betrifft es nicht.
- **Der Knopf kennt keine der Grenzen.** Drückt der Nutzer ihn, will er es, auch bei 95 % des Wochenlimits.

## Folgen

- Zum ersten Mal schreibt das Büro einer Sitzung ohne Klick. Voreingestellt ist es aus, es startet nie eine Sitzung, und seine Nachricht sagt, dass sie vom Büro kommt.
- Wird mitten in der Lesung etwas an den Personen anders, kann eine Karte zu jemandem gehen, der eben wieder zu arbeiten beginnt. Dann wartet sie dort bis nach dem laufenden Schritt.
- Nimmt eine Sitzung ihre Karte ohne Umweg über das Büro, ist die Zustellung damit erledigt. Es gibt keinen Unterschied zwischen beiden Wegen.
- „Nach jeder Karte frisch weitermachen“ ([ADR 0042](0042-frisch-weitermachen.md)) weckt auch zu einer Karte. Es trägt sie vorher auf demselben Weg am Board ein (`Dispatching.reserve`), also geht sie auch dann nur einmal hinaus. Scheitert das Leeren, ist sie
  sofort wieder frei. Ist beides von selbst eingeschaltet, geht das Leeren vor: Bekäme die Person die Karte zuerst, bliebe ihr Kontext voll. Auf das, was dazu noch fehlt, wartet das Zustellen zwei Minuten.
- Ist der Schalter an, gelten seine Grenzen und der Feierabend auch für das Leeren von selbst. Sonst arbeiteten mehr zugleich, als der Nutzer wollte.
