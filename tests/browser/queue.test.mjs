import assert from "node:assert/strict";
import { test } from "node:test";

import { queueFacts } from "../../src/officorama/buero/adapters/static/queue.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const plain = (words) => words.replaceAll("\u00a0", " ");
const waits = (karte, fehlt = null) => ({ karte, titel: "Kran", branch: `karte-${karte}-kran`, fehlt });
const running = (more = {}) => ({ karte: 9, titel: "Kran", branch: "karte-9-kran", schritt: "prueft", seit: "2026-12-28T14:59:00+01:00", von_selbst: true, ...more });
const facts = (more = {}) => queueFacts({ schlange: { von_selbst: true, halt: null, satz: null, bei: null, laeuft: null, wartet: [], dauerte: null, ...more } }, NOW);

test("wo nichts von selbst zusammenkommt und nichts läuft, steht nichts", () => {
  assert.equal(queueFacts({ schlange: null }, NOW), null);
});

test("was läuft, mit Schritt und Dauer, und was danach kommt", () => {
  const now = facts({ laeuft: running(), wartet: [waits(8), waits(7, "Nicht gepusht.")], dauerte: 250 });
  assert.deepEqual([now.kind, now.words], ["running", "Karte 9, karte-9-kran: Der Prüfbefehl läuft …"]);
  assert.equal(plain(now.more), "seit 3 min · Dauer zuletzt: 4 min");
  assert.deepEqual(now.waiting.map(({ number, title, missing }) => [number, title, missing]), [[8, "Kran", ""], [7, "Kran", "Nicht gepusht."]]);
  assert.deepEqual([now.canHalt, now.canGoOn], [true, false]);
  assert.match(facts({ laeuft: running({ schritt: "prueft_haupt" }) }).words, /Hauptbranch allein/);
});

test("läuft nichts, steht da, was gleich drankommt oder warum nichts", () => {
  assert.match(facts({ wartet: [waits(7, "Nicht gepusht."), waits(8)] }).words, /Karte 8/);
  assert.match(facts({ wartet: [waits(7, "Nicht gepusht.")] }).words, /keine der Karten/);
  const empty = facts({ dauerte: 20 });
  assert.match(empty.words, /wartet nichts/);
  assert.equal(plain(empty.more), "Dauer zuletzt: unter 1 min");
});

test("hält sie, steht da, warum; weiter geht es nur dort mit einem Klick, wo sie nicht von selbst weitermacht", () => {
  const halted = (halt) => facts({ halt, satz: "Darum.", wartet: [waits(8)] });
  for (const halt of ["feierabend", "hold"]) assert.deepEqual([halted(halt).kind, halted(halt).words, halted(halt).canHalt, halted(halt).canGoOn], ["halted", "Darum.", true, false]);
  assert.deepEqual([halted("von_hand").kind, halted("von_hand").canGoOn], ["halted", true]);
  for (const halt of ["hauptbranch_rot", "abgelehnt", "geschuetzt"]) assert.deepEqual([halted(halt).kind, halted(halt).canHalt, halted(halt).canGoOn], ["yours", false, true]);
});

test("angehalten, während eine läuft: Sie geht zu Ende, und der Halt steht dabei", () => {
  const now = facts({ laeuft: running({ seit: NOW }), halt: "von_hand", satz: "Angehalten." });
  assert.deepEqual([now.kind, now.more, now.canGoOn], ["running", "seit eben · Angehalten.", true]);
});

test("ein Klick läuft auch, wo es aus ist: ohne Knöpfe", () => {
  const now = facts({ von_selbst: false, laeuft: running({ von_selbst: false }) });
  assert.deepEqual([now.kind, now.canHalt, now.canGoOn], ["running", false, false]);
});
