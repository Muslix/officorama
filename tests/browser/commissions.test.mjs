import assert from "node:assert/strict";
import { test } from "node:test";

import { awayLine, commissionsOf, sentLine } from "../../src/officorama/buero/adapters/static/commissions.mjs";

const given = (nummer, more = {}) => ({ nummer, text: `Wunsch ${nummer}\nund mehr`, stand: "neu", karten: [], fertig: 0, wartet_auf_dich: [], aufgeteilt: more.stand ? "Alles Karten" : null, ...more });
const card = (nummer, spalte = "als_naechstes") => ({ nummer, titel: `Karte ${nummer}`, spalte });
const board = (auftraege, karten = [], fragen = []) => ({ auftraege, karten, fragen });

test("ohne Board oder ohne Aufträge steht nichts", () => {
  assert.deepEqual([commissionsOf(null), commissionsOf(board([]))], [[], []]);
});

test("zuerst, wo der Nutzer dran ist, dann was läuft, zuletzt das Fertige, darin das Neueste zuerst", () => {
  const rows = commissionsOf(board([
    given(1, { stand: "fertig", karten: [1], fertig: 1 }),
    given(2, { stand: "laeuft", karten: [2, 3], wartet_auf_dich: [9] }),
    given(3, { stand: "laeuft", karten: [2] }),
    given(4),
    given(5),
  ], [card(1, "fertig"), card(2), card(3)]));
  assert.deepEqual(rows.map(({ number }) => number), [2, 5, 4, 3, 1]);
  assert.deepEqual(rows.map(({ kind }) => kind), ["yours", "neu", "neu", "laeuft", "fertig"]);
});

test("wie weit er ist, in Worten, und was man mit ihm tun kann", () => {
  const cards = [card(1, "fertig"), card(2)];
  const [row] = commissionsOf(board([given(1, { stand: "laeuft", karten: [1, 2, 7], fertig: 1 })], cards));
  assert.deepEqual([row.title, row.words, row.state, row.putAway], ["Wunsch 1", "Wunsch 1\nund mehr", "1 von 3 fertig", null]);
  // Die 7 zeigt die Seite noch nicht: Ein Verweis dorthin ginge ins Leere.
  assert.deepEqual(row.cards.map(({ number, done, column }) => [number, done, column]), [[1, true, "Fertig"], [2, false, "Als Nächstes"]]);
  const state = (more) => commissionsOf(board([given(1, more)], cards)).map((each) => [each.state, each.putAway])[0];
  assert.deepEqual(state({}), ["Noch keine Karten", "commissions.withdraw"]);
  assert.deepEqual(state({ stand: "fertig", karten: [1], fertig: 1 }), ["Fertig: 1 Karte", "commissions.put_away"]);
  assert.deepEqual(state({ stand: "fertig" }), ["Keine seiner Karten ist mehr am Board", "commissions.put_away"]);
  // Der Nutzer blendete alle aus, bevor die Leitung fertig war: Er will ihn nicht mehr.
  assert.deepEqual(state({ stand: "laeuft", aufgeteilt: null })[1], "commissions.withdraw");
});

test("solange die Leitung nicht alles aufgeteilt hat, steht das dabei, auch wenn alle bisherigen Karten fertig sind", () => {
  const [row] = commissionsOf(board([given(1, { stand: "laeuft", karten: [1], fertig: 1, aufgeteilt: null })], [card(1, "fertig")]));
  assert.deepEqual([row.state, row.report, row.putAway], ["1 von 1 fertig, wird noch aufgeteilt", "", null]);
  const [done] = commissionsOf(board([given(1, { stand: "fertig", karten: [1], fertig: 1 })], [card(1, "fertig")]));
  assert.equal(done.report, "Leitung: Alles Karten");
});

test("was auf den Nutzer wartet, ist eine Frage oder eine neue Idee", () => {
  const question = { nummer: 9, frage: "Offen?" };
  const [{ waits }] = commissionsOf(board([given(1, { stand: "laeuft", karten: [2], wartet_auf_dich: [9, 2] })], [card(2, "ideen")], [question]));
  assert.deepEqual(waits.map(({ words, question: found }) => [words, found]), [["Frage 9", question], ["Idee 2", null]]);
});

test("nach dem Abschicken und Ablegen steht da, ob die Leitung davon weiß", () => {
  assert.match(sentLine(given(4), "benachrichtigt"), /^Auftrag 4 geht an die Leitung/);
  assert.match(sentLine(given(4), "keine"), /keine Leitung/);
  assert.match(sentLine(given(4), "nicht_erreicht"), /nicht zu erreichen/);
  assert.equal(awayLine(given(4), null), "Auftrag 4 zurückgezogen.");
  assert.match(awayLine(given(4), "nicht_erreicht"), /zurückgezogen\. Die Leitung war nicht/);
  assert.equal(awayLine(given(4, { stand: "laeuft", aufgeteilt: null }), null), "Auftrag 4 zurückgezogen.");
  assert.match(awayLine(given(4, { stand: "fertig" }), null), /abgelegt/);
});
