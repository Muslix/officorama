# ADR 0020: Steuern in der Oberfläche, und der Nutzer als Figur

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Die Wege zum Schreiben und Anhalten gibt es (Spec 5, ADR 0003). Zwischen Knopfdruck und Wirkung vergeht Zeit: Eine Nachricht wartet, bis ein Schritt fertig ist, „Hold“ ebenso. Der Nutzer darf dabei nichts
Geschriebenes verlieren und nicht im Unklaren sein, ob etwas gilt. Und seine Nachricht soll man im Raum sehen, obwohl er selbst in keinem Stand vorkommt.

## Entscheidung

- **Die Seite behauptet nichts, was der Stand nicht sagt.** „wartet“, „zugestellt um …“, „Hold“ oder „Weiter“ kommen nur aus `post` und `hold`. Nach einem Druck ist der Knopf gesperrt, bis der Stand es zeigt, höchstens
  drei Sekunden. Gesperrt heißt `aria-disabled`: So verliert die Tastatur ihren Platz nicht.
- **Entwürfe gehören dem Empfänger** (`Drafts` in `steering.mjs`), im Speicher der Seite. Eine Antwort des Servers landet bei dem, dem geschrieben wurde, auch wenn inzwischen eine andere Karte offen ist. Geleert wird
  nur, was genau so angenommen wurde. Kein `maxlength`: Es schnitte Eingefügtes still ab.
- **Das Ereignis `nachricht` entsteht beim Zustellen,** nicht beim Schreiben. Ein Brief ist neu zugestellt, wenn derselbe Briefkasten ihn in der Runde davor noch nicht als zugestellt nannte. Beim ersten Blick in einen
  Briefkasten gibt es keine Ereignisse, sonst spielte jeder Neustart des Büros Altes noch einmal vor.
- **„Du“ ist ein Besucher in der Schlange aus ADR 0015** (`visitor`): Er wohnt vor der Tür, darf von dort und auf dem Weg hinaus losgehen und verschwindet, wenn er nichts mehr zu sagen hat. Alles andere, etwa Warten am
  Tisch, Zettel und Kürzerfassen, gilt für ihn wie für alle. Gleicher Text an mehrere wird ein Gang, solange er noch nicht zu Ende gesprochen ist.
- **Eine begonnene Antwort gehört der Rückfrage** (`Replies` in `inquiry.mjs`), nicht der Stelle, an der sie begonnen wurde: Karte und „Für dich“ zeigen dieselbe Auswahl. Nach dem Abschicken bleibt alles gesperrt, bis der
  Stand die Frage nicht mehr nennt. Steht sie nach sechs Sekunden noch da, holt niemand die Antwort ab, und die Seite schickt den Nutzer ins Terminal. Noch einmal schicken hülfe nicht: Die erste Antwort liegt schon da.
- **Die Blase einer Rückfrage ist ein Zustand, kein Gang:** Sie kommt aus `rueckfrage` und nicht aus der Schlange, darum steht sie auch nach dem Neuladen da. Wer gerade zu jemandem spricht, sagt erst das. Weil sie so lange
  steht, weichen ihr die anderen Schilder aus (`firm` in `labels.mjs`), auch dem Gesicht darunter (`faceUnder` in `scene.mjs`). Vor einer Tafel nähme sie dem Nutzer den Klick darauf, darum rückt
  sie dort zur Seite (`besideBoards`).
- **„Weiterlaufen lassen und schließen“ beendet nur, wenn jeder erreicht wurde.** Sonst stünde jemand unbemerkt still.

## Folgen

- Bekommen Personen eine Nachricht an alle zu verschiedenen Zeiten, kommt „Du“ öfter herein. Das stimmt mit dem überein, was geschieht.
- Lädt die Seite neu, sind Entwürfe weg.
- Sitzungen aus geschlossenen Büros stehen nicht im Stand. „Hold für alle“ und „Weiter für alle“ gelten ihnen trotzdem; dass eine davon angehalten ist, weiß die Seite nur, bis sie neu lädt. `officorama weiter`
  löst sie immer.
- Nach dem Neustart des Büros fehlt in der Karte unter „Nachrichten“, was vorher zugestellt wurde. Der Fuß zeigt die letzte weiterhin, sie liegt im Briefkasten.
