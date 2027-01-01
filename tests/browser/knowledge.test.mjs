import assert from "node:assert/strict";
import { test } from "node:test";

import { authorOf, folded, found, isFiltered, isUnread, KIND_IDS, kindName, NO_FILTER, notesOf, rolesOf, stepsFor } from "../../src/officorama/buero/adapters/static/knowledge.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const entry = (nummer, more = {}) => ({
  nummer, art: "technik", titel: `Eintrag ${nummer}`, text: "", grund: "", beleg: "", fuer: [], von: { id: "g", name: "Farben", rolle: "Grafik" },
  zeit: "2026-12-20T10:00:00+01:00", frage: null, ueberholt: false, ersetzt_durch: null, pruefen_ab: "2027-02-18T10:00:00+01:00", ...more,
});
const numbers = (insights, filter = {}) => found(insights, { ...NO_FILTER, ...filter }, NOW).map(({ nummer }) => nummer);

test("die Suche findet Umlaute, egal wie sie geschrieben sind, und jedes Wort muss vorkommen", () => {
  const insights = [entry(1, { titel: "Große Türen", text: "immer grün" }), entry(2, { titel: "Kran", grund: "zu laut", beleg: "kran.gd" })];
  for (const words of ["türen", "TÜREN", "tueren", "tu\u0308ren", "gross", "grün türe", " "]) assert.ok(numbers(insights, { words }).includes(1), words);
  assert.deepEqual(numbers(insights, { words: "laut kran.gd" }), [2]);
  assert.deepEqual(numbers(insights, { words: "türen laut" }), []);
  assert.deepEqual(numbers(insights, { words: "2" }), [2]);
  assert.equal(folded("ÄÖÜß"), "aeoeuess");
});

test("das Neueste steht vorn, Überholtes nur auf Wunsch", () => {
  const insights = [entry(1), entry(2), entry(3, { zeit: "2026-12-19T10:00:00+01:00" }), entry(4, { ueberholt: true })];
  assert.deepEqual(numbers(insights), [2, 1, 3]);
  assert.deepEqual(numbers(insights, { outdated: true }), [4, 2, 1, 3]);
});

test("Art und Rolle filtern, und was für alle ist, ist auch für jede Rolle", () => {
  const insights = [entry(1, { art: "entscheidung" }), entry(2, { fuer: ["spiel"] }), entry(3, { fuer: ["Grafik"] })];
  assert.deepEqual(numbers(insights, { kind: "entscheidung" }), [1]);
  assert.deepEqual(numbers(insights, { role: "Spiel" }), [2, 1]);
  assert.deepEqual([isFiltered(NO_FILTER), isFiltered({ ...NO_FILTER, words: " " }), isFiltered({ ...NO_FILTER, kind: "technik" })], [false, false, true]);
  for (const kind of KIND_IDS) assert.match(kindName(kind), /\S/);
});

test("was lange niemand las, ist zu prüfen, solange es gilt", () => {
  const old = entry(1, { pruefen_ab: "2026-12-28T15:00:00+01:00" });
  assert.deepEqual([isUnread(old, NOW), isUnread(entry(2), NOW), isUnread({ ...old, ueberholt: true }, NOW)], [true, false, false]);
  assert.deepEqual(numbers([old, entry(2)], { check: true }), [1]);
  assert.deepEqual(stepsFor(old, NOW), ["gilt", "ersetzen", "ueberholt"]);
  assert.deepEqual(stepsFor(entry(2), NOW), ["ersetzen", "ueberholt"]);
  assert.deepEqual(stepsFor(entry(2, { ueberholt: true }), NOW), ["gilt"]);
  assert.deepEqual(stepsFor(entry(2, { ueberholt: true, ersetzt_durch: 3 }), NOW), [], "sonst gälten beide");
});

test("zur Wahl stehen die Rollen im Büro und die, die schon dastehen", () => {
  assert.deepEqual(rolesOf({ rollen: [{ name: "Spiel" }], kanban: { wissen: [entry(1, { fuer: ["spiel", "Ton"] })] } }), ["Spiel", "Ton"]);
  assert.deepEqual(rolesOf({ kanban: null }), []);
});

test("am Brett hängt, was gilt, der neueste Zettel zuletzt", () => {
  const you = { id: "du", name: "du", rolle: null };
  const wissen = [entry(3), entry(1, { von: you }), entry(2, { ueberholt: true }), entry(4, { von: { id: "x", name: "Ohne", rolle: null } })];
  assert.deepEqual(notesOf({ board: {}, kanban: { wissen } }).map(({ key, who, person }) => [key, who, person]), [["wissen:1", "", "du"], ["wissen:3", "Grafik", "g"], ["wissen:4", "Ohne", "x"]]);
  assert.equal(notesOf({ board: {}, kanban: null }), null);
  assert.equal(notesOf({ board: null }), null);
  assert.deepEqual(authorOf(entry(1)), { id: "g", name: "Farben", role: "Grafik" });
  assert.equal(authorOf(entry(1, { von: you })).name, "Du");
});
