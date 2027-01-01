import assert from "node:assert/strict";
import { test } from "node:test";

import { boxOf, choices, cut, keyOf, newer, slid } from "../../src/officorama/buero/adapters/static/comparing.mjs";

const office = { mitarbeiter: [] };
const NOW = "2026-12-28T15:00:00+01:00";
const version = (id, branch = null, more = {}) => ({ id, branch, datei: `d-${id}`, titel: `Stand ${id}`, zeit: "2026-12-28T10:00:00+01:00", person: null, rolle: "Grafik", ...more });

test("frühere Fassungen und Branches stehen getrennt, und was fehlt, hat keine Überschrift", () => {
  const all = choices([version("a"), version("b"), version("c", "rot")], office, NOW);
  assert.deepEqual(all.map(({ name, rows }) => [name, rows.length]), [["Frühere Fassungen", 2], ["Aus anderen Branches", 1]]);
  assert.match(all[0].rows[0].words, /^„Stand a“ von Grafik, .*10:00 Uhr$/);
  assert.match(all[1].rows[0].words, /^Branch „rot“: „Stand c“ von Grafik/);
  assert.deepEqual(choices([version("c", "rot")], office, NOW).map(({ id }) => id), ["branches"]);
  assert.deepEqual(choices([], office, NOW), []);
});

test("derselbe Commit in zwei Branches sind zwei Zeilen", () => {
  assert.equal(new Set([version("a"), version("a", "rot"), version("a", "blau")].map(keyOf)).size, 3);
});

test("ein Hinweis steht nur da, wenn ein Branch etwas Neueres hat", () => {
  assert.equal(newer([version("a")]), "");
  assert.equal(newer([version("a"), version("c", "rot")]), "Im Branch „rot“ gibt es eine neuere Fassung.");
  assert.equal(newer([version("c", "rot"), version("d", "blau")]), "In 2 Branches gibt es neuere Fassungen: rot, blau.");
});

test("nur größer gerendert liegt genau darüber, anders geschnitten bleibt Pixel auf Pixel", () => {
  assert.deepEqual(boxOf([320, 180], [640, 360]), [640, 360]);
  assert.deepEqual(boxOf([641, 360], [320, 180]), [320, 180]);
  assert.deepEqual(boxOf([200, 200], [640, 360]), [200, 200]);
});

test("links vom Schieber steht immer das Ältere", () => {
  assert.equal(cut(30, false), "inset(0 70% 0 0)");
  assert.equal(cut(30, true), "inset(0 0 0 30%)");
});

test("der Schieber folgt der Maus und bleibt auf der Fläche", () => {
  const field = { left: 100, width: 400 };
  assert.deepEqual([100, 200, 500, 20, 900].map((x) => slid(x, field)), [0, 25, 100, 0, 100]);
});
