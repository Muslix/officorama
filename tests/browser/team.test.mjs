import assert from "node:assert/strict";
import { test } from "node:test";

import { again, decisionNote, openQuestions, testPlaces, testQueue } from "../../src/officorama/buero/adapters/static/team.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const office = (more = {}) => ({ team: null, board: null, personen: [], godot: [], godot_schlange: null, ...more });

test("„Schon einmal fertig“ steht nur da, wenn sie es war, sonst, dass sie vom Prüfen zurückkam", (t) => {
  const lines = () => [[0, 0], [1, 1], [2, 2], [1, 0], [2, 0], [2, 1]].map(([wieder_offen, war_fertig]) => again({ wieder_offen, war_fertig }));
  assert.deepEqual(lines(), [
    "", "War schon einmal fertig", "War schon 2-mal fertig", "Kam schon einmal vom Prüfen zurück", "Kam schon 2-mal vom Prüfen zurück",
    "Kam schon einmal vom Prüfen zurück · War schon einmal fertig",
  ]);
  speak("en");
  t.after(() => speak("de"));
  assert.deepEqual(lines().slice(1, 5), ["Was already done once", "Was already done 2 times", "Came back from review once", "Came back from review 2 times"]);
});

test("die beschlossene Änderung wird eine Karte fürs Brett, solange ein Rückblick eine nennt", () => {
  const rueckblick = { nummer: 2, datum: "28.12.2026", aenderung: "Erst laden, dann melden.", beitraege: [{ rolle: "Leitung", person: "l", art: "aenderung", text: "Erst laden, dann melden." }] };
  const of = (more) => decisionNote(office({ team: { rueckblick: more && { ...rueckblick, ...more } } }));
  assert.deepEqual(of({}), {
    id: "aenderung:2", decision: true, title: "Erst laden, dann melden.", who: "Leitung", person: "l", date: "28.12.2026", lines: [{ label: "Gilt seit", text: "Rückblick 2" }],
  });
  assert.deepEqual([of({ beitraege: [] }).who, of({ beitraege: [] }).person], ["", null], "auch wenn niemand sie sagt");
  assert.deepEqual([of({ aenderung: "" }), of(null), decisionNote(office()), decisionNote(null)], [null, null, null, null]);
});

test("offene Fragen werden am Board gezählt", () => {
  assert.deepEqual([0, 1, 2].map((fragen) => openQuestions(office({ board: { fragen } }))), ["", "1 Frage an dich", "2 Fragen an dich"]);
  assert.equal(openQuestions(office()), "", "bis das Board da ist, keine");
});

test("an den Testrechnern steht, wer sie nutzt und ob jemand ansteht", () => {
  const kran = { id: "a", name: "Kräne steuern" };
  const godot = [{ platz: 1, person: "a" }, { platz: 2, person: null }];
  const busy = office({ personen: [kran], godot });
  assert.deepEqual(testPlaces(busy), [{ number: 1, free: false, person: kran, text: "Kräne steuern" }, { number: 2, free: true, person: null, text: "frei" }]);
  assert.equal(testPlaces(office({ godot: [{ platz: 1, person: "fremd" }] }))[0].text, "belegt");
  assert.equal(testQueue(busy), "");
  assert.equal(testQueue({ ...busy, godot_schlange: "ein_platz" }), "Jemand wartet auf einen Testrechner");
  assert.equal(testQueue({ ...busy, godot_schlange: "beide_plaetze" }), "Jemand wartet auf beide Testrechner");
  assert.equal(testQueue({ ...busy, godot: [], godot_schlange: "ein_platz" }), "", "ohne Testrechner im Raum steht niemand an");
});
