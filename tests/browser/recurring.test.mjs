import assert from "node:assert/strict";
import { test } from "node:test";

import { daysFor, rhythm, rows, START, wanted } from "../../src/officorama/buero/adapters/static/recurring.mjs";

const plain = (words) => words.replaceAll("\u00a0", " ");
const card = (more = {}) => ({ nummer: 1, titel: "Abhängigkeiten prüfen", rolle: null, jeden: "woche", tag: 1, um: "08:00", angehalten: false, naechste: "2027-01-04", karte: null, offen: false, fassung: 1, ...more });

test("der Zeitplan steht in Worten da", () => {
  assert.equal(rhythm(card()), "Jeden Montag um 08:00");
  assert.equal(rhythm(card({ tag: 7, um: "18:30" })), "Jeden Sonntag um 18:30");
  assert.equal(rhythm(card({ jeden: "tag", tag: null })), "Jeden Tag um 08:00");
  assert.equal(rhythm(card({ jeden: "monat", tag: 31 })), "Jeden Monat am 31. um 08:00");
});

test("jede Zeile sagt, für wen sie ist und wie es um die nächste steht", () => {
  const found = rows({ karten: [card(), card({ rolle: "Tester", karte: 12, offen: true }), card({ angehalten: true, naechste: null, karte: 12, offen: true })] });
  assert.deepEqual(found.map(({ about }) => about), [
    "Jeden Montag um 08:00. Die Leitung verteilt sie",
    "Jeden Montag um 08:00. Für Tester",
    "Jeden Montag um 08:00. Die Leitung verteilt sie",
  ]);
  assert.match(plain(found[0].state), /^Die nächste kommt am Montag, 0?4\.0?1\.$/);
  assert.equal(found[1].state, "Karte 12 davon ist noch nicht fertig. Bis dahin kommt keine neue.");
  assert.equal(found[2].state, "Angehalten, es kommt keine neue");
});

test("zu jedem Rhythmus gibt es seine Tage", () => {
  assert.deepEqual(daysFor("tag"), []);
  assert.deepEqual(daysFor("woche").map(({ name }) => name), ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]);
  assert.deepEqual(daysFor("monat").at(-1), { id: "31", name: "Am 31." });
});

test("an den Server geht, was er kennt", () => {
  const fields = { ...START, titel: "Neu", rolle: "", tag: "3" };
  assert.deepEqual(wanted(fields), { ...START, titel: "Neu", tag: 3 });
  assert.equal(wanted({ ...fields, jeden: "tag" }).tag, null);
});
