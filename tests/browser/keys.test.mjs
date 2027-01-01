import assert from "node:assert/strict";
import { test } from "node:test";

import { wishOf } from "../../src/officorama/buero/adapters/static/keys.mjs";

const page = { typing: false, covered: false };

test("1 bis 9 wählt eine Person, Esc schließt", () => {
  assert.deepEqual(wishOf({ key: "1" }, page), { person: 0 });
  assert.deepEqual(wishOf({ key: "9" }, page), { person: 8 });
  assert.deepEqual(wishOf({ key: "Escape" }, page), { close: true });
  for (const key of ["g", "Enter", "F1", "12"]) assert.equal(wishOf({ key }, page), null, key);
});

test("0 zeigt das Gebäude, aber nicht beim Schreiben", () => {
  assert.deepEqual(wishOf({ key: "0" }, page), { building: true });
  assert.equal(wishOf({ key: "0" }, { ...page, typing: true }), null);
});

test("V öffnet und schließt den Verbrauch, auch wenn er gerade offen ist", () => {
  for (const key of ["v", "V"]) assert.deepEqual(wishOf({ key }, page), { view: "spending" });
  assert.deepEqual(wishOf({ key: "v" }, { ...page, covered: true }), { view: "spending" });
});

test("T zeigt den Tagesverlauf, auch groß geschrieben, aber nicht im Suchfeld", () => {
  for (const key of ["t", "T"]) assert.deepEqual(wishOf({ key }, page), { view: "day" }, key);
  assert.equal(wishOf({ key: "t" }, { ...page, typing: true }), null);
});

test("F öffnet und schließt „Für dich“, auch wenn es gerade offen ist, aber nicht beim Schreiben", () => {
  for (const key of ["f", "F"]) assert.deepEqual(wishOf({ key }, page), { view: "forYou" });
  assert.deepEqual(wishOf({ key: "f" }, { ...page, covered: true }), { view: "forYou" });
  assert.equal(wishOf({ key: "f" }, { ...page, typing: true }), null);
});

test("M zeigt die Mediathek, auch groß geschrieben, aber nicht im Suchfeld", () => {
  for (const key of ["m", "M"]) assert.deepEqual(wishOf({ key }, page), { view: "media" }, key);
  assert.equal(wishOf({ key: "m" }, { ...page, typing: true }), null);
});

test("L zeigt die Last, auch groß geschrieben, aber nicht beim Schreiben", () => {
  for (const key of ["l", "L"]) assert.deepEqual(wishOf({ key }, page), { view: "load" }, key);
  assert.equal(wishOf({ key: "l" }, { ...page, typing: true }), null);
});

test("A zeigt die Aufgaben, auch groß geschrieben, aber nicht beim Schreiben", () => {
  for (const key of ["a", "A"]) assert.deepEqual(wishOf({ key }, page), { view: "tasks" }, key);
  assert.equal(wishOf({ key: "a" }, { ...page, typing: true }), null);
});

test("E öffnet und schließt die Einstellungen, auch groß geschrieben, aber nicht beim Schreiben", () => {
  for (const key of ["e", "E"]) assert.deepEqual(wishOf({ key }, page), { view: "settings" }, key);
  assert.equal(wishOf({ key: "e" }, { ...page, typing: true }), null);
});

test("Tastenkürzel des Browsers bleiben, was sie sind", () => {
  for (const held of ["ctrlKey", "altKey", "metaKey"]) for (const key of ["1", "l", "a", "v", "f", "e"]) assert.equal(wishOf({ key, [held]: true }, page), null, `${held} ${key}`);
});

test("wer schreibt, löst keine Taste aus, schließt aber mit Esc", () => {
  const typing = { ...page, typing: true };
  for (const key of ["3", "l", "a", "v"]) assert.equal(wishOf({ key }, typing), null);
  assert.deepEqual(wishOf({ key: "Escape" }, typing), { close: true });
});

test("Esc schließt nur, was zuoberst liegt", () => {
  assert.equal(wishOf({ key: "Escape" }, { ...page, covered: true }), null);
  assert.equal(wishOf({ key: "Escape", defaultPrevented: true }, page), null);
});
