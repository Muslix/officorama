# ADR 0060: Neu ist, was sich seit dem letzten Ansehen änderte, und ein Urteil gilt für eine Fassung

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Die Mediathek zeigt, was die Sitzungen gemacht haben (Spec 3.11). Der Nutzer will sehen, was davon neu ist, es abnehmen oder eine Änderung wünschen, und zwar gesammelt. Bis dahin schrieb er jeden Wunsch von Hand und musste Datei und Stand selbst heraussuchen.
Am Projekt darf das Büro nichts ändern, und nichts darf doppelt oder ohne Klick hinausgehen.

## Entscheidung

- **Ein Stempel je Eintrag** aus Größe und Zeit aller seiner Dateien, ohne die Namen. Neues, Gesehenes und Urteile hängen an ihm. Den Inhalt zu lesen hieße, 840 MB zu lesen. Nur nach Commits zu gehen, übersähe, was noch keiner committet hat, und gerade das will der Nutzer oft beurteilen.
- **Die Seite schickt den Stempel mit,** den sie zeigte. Ist die Datei inzwischen eine andere, lehnt das Büro das Urteil ab: Niemand nimmt etwas ab, das er nicht gesehen hat.
- **Eine Marke je Urteil** aus Art, Zeit, Text und Bildpunkten. Abschicken, Kopieren und Abhaken nennen sie, und das Büro lehnt ab, wenn inzwischen ein anderes Urteil gilt. Nur die Kennung des Eintrags genügt nicht: Wer kopiert, das Urteil ändert und dann abhakt, hätte das neue abgehakt, ohne dass es jemand bekam.
- **Umbenannt** ist ein Eintrag nur, wenn genau einer mit diesem Stempel verschwand und genau einer dazukam. Alles andere wäre geraten. Bei einer Stelle merkt sich das Büro dazu Größe und Zeit ihrer Datei und findet sie so unter dem neuen Namen. Passen mehrere, ist das Urteil wieder offen.
- **Ein eigener Ordner,** `%LOCALAPPDATA%\Officorama\ansehen`, eine JSON je Büro wie bei `plaetze.json`, ganz oder gar nicht geschrieben. In `einstellungen.json` gehört es nicht: Es ist keine Wahl, sondern ein Stand, der sich ständig ändert.
- **Erst der Briefkasten, dann der Vermerk,** beides unter einer Sperre. Zwei schnelle Klicks oder zwei Fenster schicken darum nur einmal. Bricht das Programm genau dazwischen ab, stehen die Urteile noch als offen da und können ein zweites Mal hinausgehen. Andersherum gingen sie verloren, ohne dass es jemand merkt.
- **Abgeschickt heißt nicht angekommen.** Das Urteil merkt sich Briefkasten und Kennung seiner Nachricht, bis sie zugestellt ist. Zieht der Nutzer sie zurück oder verschwindet der Briefkasten vorher, ist es wieder offen, wie bei den Antworten ([ADR 0032](0032-antworten-an-die-leitung.md)). Das Büro sieht dafür jede Sekunde in das, was es von
  den Briefkästen ohnehin gelesen hat, und nur, solange etwas unterwegs ist. Was fehlt, zählt erst nach einer Minute: Ein Briefkasten kann kurz nicht zu lesen sein, und eine Nachricht verschwindet auch dann, wenn der Nutzer sie eben zurückzieht.
- **Alles an die Leitung,** denn sie verteilt die Arbeit. Ohne Leitung bekommt jeder, was er gemacht hat; wer das ist, sagt der letzte Commit (Spec 3.4). Was niemandem zuzuordnen ist, bleibt offen, statt an irgendwen zu gehen.
- **Die Stelle steht in Bildpunkten der Datei,** auch wenn der Nutzer auf das zusammengesetzte Sprite zeigt: Die Seite rechnet über die Zelle im Bogen zurück. Den Ausschnitt malt sie selbst, denn nur sie weiß, was er sah. Der Server nimmt nur ein kleines PNG an und wirft es weg, sobald die Nachricht ankam: Bis dahin kann das Urteil noch einmal hinausgehen, und ohne Ausschnitt fehlte ihm die Hälfte.
- **Einmal in der Minute nachsehen,** auch bei geschlossener Mediathek, sonst erführe der Nutzer unter „Für dich“ nie von Neuem. Das ändert [ADR 0039](0039-mediathek.md), wonach das Büro nur liest, wenn jemand hinsieht. Es vergleicht dabei nur Größe und Zeit bekannter Dateien (11 bis 19 ms bei 3.738), nur in Büros, deren Mediathek der Nutzer
  schon einmal öffnete, und nicht, wenn er die Zeile dort abschaltet.

## Folgen

- Wechselt Git den Branch und schreibt dabei eine Datei neu, bekommt sie eine neue Zeit: Sie gilt als geändert, und ihr Urteil ist wieder offen. Das ist lästig, aber die sichere Seite. Aus demselben Grund gilt als neu, was ein `git pull` umbenennt.
- Wer die Reste eines Abbruchs zweimal schickt, erkennt es: In beiden Nachrichten stehen Name und Stand.
- Endet das Programm genau zwischen dem Zurückziehen und dem Vermerk, gilt die Nachricht später als zugestellt, und ihr Urteil bleibt abgeschickt. Bei den Antworten ist es ebenso.
- War ein Büro abgehängt, während Officorama neu startete, sieht dort niemand nach. Kam die Nachricht in dieser Zeit an und ist die Leitung schon weg, steht das Urteil als offen da.
- Fremde Sitzungen ohne Briefkasten bekommen den Text ohne Ausschnitt. Ein Bild lässt sich nicht mit in die Zwischenablage legen, ohne dass Text verloren geht.
