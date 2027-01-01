import assert from "node:assert/strict";
import { test } from "node:test";

import { stepsFor } from "../../src/officorama/buero/adapters/static/knowledge.mjs";
import { alsoAt, isOpen, latestOf, outcomeOf, shownOf, slipsSince, voicesOf, WAY_IDS, wayName } from "../../src/officorama/buero/adapters/static/observations.mjs";

const GRAFIK = { id: "g", name: "Farben", rolle: "Grafik" };
const INDUSTRIE = { id: "i", name: "Kai", rolle: "Industrie" };
const YOU = { id: "du", name: "du", rolle: null };
const ZEIT = "2026-12-28T15:00:00+01:00";
const observation = (nummer, more = {}) => ({
  nummer, art: "ablauf", text: `Beitrag ${nummer}`, beleg: "drei Konflikte", fuer: [], von: GRAFIK, zeit: ZEIT, auch: [], ausgang: "vorgemerkt", bekamen: [], wissen: null, geschlossen: null, ...more,
});
const got = (...actors) => actors.map((wer) => ({ wer, zeit: ZEIT }));

test("die Ansicht zeigt alles Offene, Erledigtes nur auf Wunsch und dahinter", () => {
  const all = [observation(1), observation(2, { ausgang: "wartet" }), observation(3, { ausgang: "verteilt" }), observation(4, { ausgang: "geschlossen" })];
  assert.deepEqual(all.map(isOpen), [true, true, false, false]);
  assert.deepEqual(shownOf(all, false).map(({ nummer }) => nummer), [2, 1]);
  assert.deepEqual(shownOf(all, true).map(({ nummer }) => nummer), [2, 1, 4, 3]);
});

test("jeder Ausgang ist ein Satz", () => {
  const now = (more) => outcomeOf(observation(1, { art: "jetzt", ...more }));
  assert.equal(outcomeOf(observation(1)), "Vorgemerkt für das nächste Meeting");
  assert.equal(outcomeOf(observation(1, { ausgang: "beschlossen" })), "Daraus wurde in einem Meeting eine Änderung");
  assert.equal(now({ ausgang: "wartet", fuer: ["Spiel", "Ton"] }), "Wartet auf Spiel und Ton");
  assert.equal(now({ ausgang: "wartet" }), "Wartet, bis jemand da ist");
  assert.equal(now({ ausgang: "verteilt", bekamen: got(GRAFIK, INDUSTRIE, { ...GRAFIK, id: "g2" }) }), "Verteilt an Grafik und Industrie");
  assert.equal(outcomeOf(observation(1, { art: "technik", ausgang: "verteilt", wissen: 13 })), "Steht als 13 im Wissen");
  assert.equal(outcomeOf(observation(1, { ausgang: "geschlossen", geschlossen: { wer: YOU, zeit: ZEIT, grund: "Schon erledigt" } })), "Geschlossen: Schon erledigt");
  assert.equal(now({ ausgang: "geschlossen", geschlossen: { wer: YOU, zeit: ZEIT, grund: "" } }), "Du hast den Hinweis zurückgezogen");
  for (const way of WAY_IDS) assert.match(wayName(way), /\S/);
});

test("wem es auch auffiel, steht mit seinen Worten dabei", () => {
  const auch = [{ wer: INDUSTRIE, zeit: ZEIT, text: "Bei mir auch", beleg: "2 s" }, { wer: YOU, zeit: ZEIT, text: "Ja", beleg: "" }];
  assert.deepEqual(voicesOf(observation(1, { auch })), [["Auch Industrie", "Bei mir auch · 2 s"], ["Auch Du", "Ja"]]);
  const insight = { nummer: 13, von: GRAFIK };
  assert.equal(alsoAt(insight, [observation(1, { wissen: 13, auch: [auch[0]] }), observation(2, { wissen: 14, von: INDUSTRIE })]), "Industrie");
  assert.equal(alsoAt(insight, [observation(1, { wissen: 13 })]), "", "sein Verfasser zählt nicht noch einmal");
  assert.equal(alsoAt(insight), "");
});

test("einen Vorschlag kann der Nutzer bestätigen", () => {
  const insight = { ueberholt: false, ersetzt_durch: null, pruefen_ab: "2027-02-18T10:00:00+01:00", vorschlag: true };
  assert.deepEqual(stepsFor(insight, ZEIT), ["gilt", "ersetzen", "ueberholt"]);
  assert.deepEqual(stepsFor({ ...insight, vorschlag: false }, ZEIT), ["ersetzen", "ueberholt"]);
});

test("in den Kasten kommt nur, was seit dem letzten Stand neu ist, je Person ein Zettel", () => {
  const board = { beitraege: [{ nummer: 1, von: "a" }, { nummer: 2, von: "b" }, { nummer: 3, von: "a" }, { nummer: 4, von: "a" }] };
  assert.deepEqual(slipsSince(board, 1), [{ key: "beitrag:2", person: "b" }, { key: "beitrag:4", person: "a" }]);
  assert.deepEqual([slipsSince(board, 4), slipsSince(board, null), slipsSince(null, 1)], [[], [], []]);
  assert.deepEqual([latestOf(board), latestOf({ beitraege: [] }), latestOf(null)], [4, 0, null]);
});
