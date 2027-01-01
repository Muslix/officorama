import assert from "node:assert/strict";
import { test } from "node:test";

import { worth as shown } from "../../src/officorama/buero/adapters/static/worth.mjs";

/** Zahl und Einheit trennt ein geschütztes Leerzeichen. */
const plain = (words) => words && words.replaceAll("\u00a0", " ");
const worth = (facts) => {
  const { cost, sum, rarer } = shown(facts);
  return { cost: plain(cost), sum: plain(sum), rarer };
};

const LAST = { nummer: 3, gemessen: true, verbrauch: 347_000 };
const FOUND = { meetings: [1, 2, 3], gemessen: true, verbrauch: 789_000, nicht_messbar: 0, geholfen: 0, nicht_geholfen: 0, offen: 0, seltener: null };
const said = (values) => worth({ letztes: LAST, bilanz: { ...FOUND, ...values } }).sum;

test("vor dem ersten Meeting steht nichts da, vor dem dritten nur, was das letzte kostete", () => {
  assert.deepEqual(worth({ letztes: null, bilanz: null }), { cost: null, sum: null, rarer: null });
  assert.deepEqual(worth({ letztes: LAST, bilanz: null }), { cost: "Verbrauch: 347 Tsd. Tokens", sum: null, rarer: null });
});

test("was sich nicht messen lässt, heißt so und ist nie 0", () => {
  const cost = (values) => worth({ letztes: { ...LAST, ...values }, bilanz: null }).cost;
  assert.equal(cost({ verbrauch: null }), "Verbrauch: nicht messbar");
  assert.equal(cost({ verbrauch: null, gemessen: false }), "Verbrauch: wird gleich gemessen");
  assert.match(said({}), /^Meeting 1, 2 und 3 kosteten zusammen 789 Tsd\. Tokens\. /);
  assert.match(said({ nicht_messbar: 1 }), /zusammen mindestens 789 Tsd\. Tokens, bei einem ist es nicht messbar\. /);
  assert.match(said({ nicht_messbar: 2 }), /mindestens 789 Tsd\. Tokens, bei 2 ist es nicht messbar\. /);
  assert.match(said({ nicht_messbar: 3, verbrauch: null }), /^Was Meeting 1, 2 und 3 kosteten, ist nicht messbar\. /);
  assert.match(said({ verbrauch: null, gemessen: false }), /^Was Meeting 1, 2 und 3 kosteten, wird gleich gemessen\. /);
});

test("wie viele der Änderungen halfen, und was noch offen ist, steht für sich", () => {
  const effects = (geholfen, nicht_geholfen, offen) => said({ geholfen, nicht_geholfen, offen }).split("Tokens. ")[1];
  assert.equal(effects(0, 0, 0), "Eine Änderung, die sich messen lässt, kam nicht heraus.");
  assert.equal(effects(1, 0, 0), "Die Änderung daraus half.");
  assert.equal(effects(3, 0, 0), "Alle 3 Änderungen daraus halfen.");
  assert.equal(effects(1, 1, 0), "Von 2 Änderungen daraus half eine.");
  assert.equal(effects(2, 1, 0), "Von 3 Änderungen daraus halfen 2.");
  assert.equal(effects(0, 1, 0), "Die Änderung daraus half nicht.");
  assert.equal(effects(0, 3, 0), "Von 3 Änderungen daraus half keine.");
  assert.equal(effects(0, 0, 1), "Die Änderung daraus ist noch nicht messbar.");
  assert.equal(effects(0, 0, 3), "Die 3 Änderungen daraus sind noch nicht messbar.");
  assert.equal(effects(1, 0, 1), "Die Änderung daraus half. Eine weitere ist noch nicht messbar.");
  assert.equal(effects(0, 1, 2), "Die Änderung daraus half nicht. 2 weitere sind noch nicht messbar.");
});

test("der Vorschlag nennt den Rhythmus und nach welchem Meeting er kam", () => {
  const rarer = (seltener) => worth({ letztes: LAST, bilanz: { ...FOUND, seltener } }).rarer;
  assert.deepEqual(rarer("woche"), { rhythm: "woche", name: "Einmal in der Woche", after: 3 });
  assert.deepEqual(rarer("knopf"), { rhythm: "knopf", name: "Nur auf Knopfdruck", after: 3 });
});
