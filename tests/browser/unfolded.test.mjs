import assert from "node:assert/strict";
import { test } from "node:test";

import { Unfolded } from "../../src/officorama/buero/adapters/static/unfolded.mjs";

const row = (id, more = {}) => ({ id, text: `Anfang ${id} …`, cut: true, ...more });
const ids = (rows) => rows.map(({ id }) => id);

test("der Rest fehlt, bis er da ist, und beim Zuklappen vergisst man ihn", () => {
  const opened = new Unfolded();
  const entry = opened.toggle(row("1"));
  assert.deepEqual([opened.of("1").text, opened.of("2")], [null, null]);
  opened.arrived(entry, { text: "Ganz", trouble: null });
  assert.deepEqual([opened.of("1").text, opened.of("1").trouble], ["Ganz", ""]);
  assert.equal(opened.toggle(row("1")), null);
  assert.equal(opened.of("1"), null);
});

test("was schon ganz dasteht, ist nicht erst zu holen", () => {
  const opened = new Unfolded();
  assert.equal(opened.toggle(row("1", { cut: false, text: "Kurz\nund gut" })), null);
  assert.equal(opened.of("1").text, "Kurz\nund gut");
});

test("ist er nicht zu bekommen, steht da, warum, und beim nächsten Mal wird wieder gefragt", () => {
  const opened = new Unfolded();
  opened.arrived(opened.toggle(row("1")), { text: null, trouble: "Weg." });
  assert.deepEqual([opened.of("1").text, opened.of("1").trouble], [null, "Weg."]);
  opened.toggle(row("1"));
  assert.notEqual(opened.toggle(row("1")), null);
});

test("eine späte Antwort gehört nicht zu dem, was inzwischen neu aufgeklappt ist", () => {
  const opened = new Unfolded();
  const first = opened.toggle(row("1"));
  opened.toggle(row("1"));
  opened.toggle(row("1"));
  opened.arrived(first, { text: "Alt", trouble: null });
  assert.equal(opened.of("1").text, null);
});

test("mehrere sind offen, und was jemand liest, bleibt hinten stehen, bis er es zuklappt", () => {
  const opened = new Unfolded();
  opened.toggle(row("1"));
  opened.toggle(row("2"));
  assert.deepEqual(ids(opened.among([row("4"), row("3"), row("2")])), ["4", "3", "2", "1"]);
  // Was sich an der Zeile ändert, gilt auch noch, wenn sie herausgefallen ist.
  opened.among([row("2", { who: "von Kai" })]);
  assert.deepEqual(opened.among([row("5")]).map(({ id, who }) => [id, who]), [["5", undefined], ["2", "von Kai"], ["1", undefined]]);
  opened.toggle(row("1"));
  assert.deepEqual(ids(opened.among([row("5")])), ["5", "2"]);
  opened.clear();
  assert.deepEqual(ids(opened.among([row("5")])), ["5"]);
});

test("was herausfällt, behält seine Reihenfolge, egal was zuerst aufgeklappt wurde", () => {
  const opened = new Unfolded();
  opened.among([row("3"), row("2"), row("1")]);
  opened.toggle(row("1"));
  opened.toggle(row("3"));
  assert.deepEqual(ids(opened.among([row("4"), row("3"), row("2")])), ["4", "3", "2", "1"]);
  assert.deepEqual(ids(opened.among([row("5"), row("4"), row("3")])), ["5", "4", "3", "1"]);
  assert.deepEqual(ids(opened.among([row("6"), row("5"), row("4")])), ["6", "5", "4", "3", "1"]);
  // Bei einer anderen Person beginnt es von vorn.
  opened.clear();
  opened.toggle(row("1"));
  opened.toggle(row("3"));
  assert.deepEqual(ids(opened.among([])), ["1", "3"]);
});

test("eine zurückgezogene Nachricht bleibt nicht stehen", () => {
  const opened = new Unfolded(false);
  opened.toggle(row("1"));
  assert.deepEqual(ids(opened.among([row("1"), row("2")])), ["1", "2"]);
  assert.deepEqual(ids(opened.among([row("2")])), ["2"]);
  assert.equal(opened.of("1"), null);
});

test("dieselbe Zeile steht nur einmal da", () => {
  assert.deepEqual(ids(new Unfolded().among([row("1"), row("2"), row("1")])), ["1", "2"]);
});
