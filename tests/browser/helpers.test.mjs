import assert from "node:assert/strict";
import { test } from "node:test";

import { findHelper, helperCard, helperDetails, helperLine, helperName, helpersShort } from "../../src/officorama/buero/adapters/static/helpers.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const helper = (id, values = {}) => ({ id, art: "codex", name: "Codex", auftrag: "Leuchtturm", stand: "arbeitet", taetigkeit: "liest", satz: "Liest plan.md", seit: "2026-12-28T14:48:00+01:00", beendet: null, tokens: 1_400_000, ...values });
const done = { stand: "fertig", taetigkeit: "nichts", satz: "", beendet: "2026-12-28T14:55:00+01:00" };
const load = { cpu: 4, gpu: 0, ram_mb: 1024, programme: [{ name: "Claude", cpu: 2, gpu: 0, ram_mb: 800 }, { name: "Codex", cpu: 2.2, gpu: 0, ram_mb: 224 }] };
const state = (helfer, gaeste = [], last = load) => ({
  zeit: NOW,
  quellen: [{ name: "Helfer", ok: true, hinweis: null, zuletzt: NOW }],
  bueros: [{ id: "leer", personen: [], gaeste: [] }, { id: "hafen", personen: [{ id: "a", name: "Ruckler finden", last, helfer }], gaeste }],
});

test("in der Karte der Person steht in einer Zeile, wer seit wann woran arbeitet", () => {
  assert.equal(helperLine(helper("h"), NOW), "Codex arbeitet seit 12\u00a0min: Leuchtturm");
  assert.equal(helperLine(helper("h", done), NOW), "Codex fertig vor 5\u00a0min: Leuchtturm");
  assert.equal(helperLine(helper("h", { ...done, stand: "abgebrochen" }), NOW), "Codex abgebrochen vor 5\u00a0min: Leuchtturm");
  assert.equal(helperName(helper("h", { name: "" })), "Helfer");
});

test("ein Helfer findet sich bei seiner Person oder unter den Gästen", () => {
  const found = findHelper(state([helper("h")], [helper("g")]), "h");
  assert.deepEqual([found.person.id, found.office.id], ["a", "hafen"]);
  assert.equal(findHelper(state([], [helper("g")]), "g").person, null);
  assert.equal(findHelper(state([]), "h"), null);
  assert.equal(helperCard(state([]), "h"), null);
});

test("die Leiste nennt, wer gerade für jemanden arbeitet", () => {
  assert.equal(helpersShort({}), "");
  assert.equal(helpersShort({ helfer: [helper("x", done)] }), "");
  assert.equal(helpersShort({ helfer: [helper("h"), helper("x", done)] }), "Codex");
  assert.equal(helpersShort({ helfer: [helper("h"), helper("i", { name: "Explore" }), helper("j")] }), "Codex +2");
});

test("die Karte von Codex sagt, was er tut und was er braucht, und warum man ihm nicht schreibt", () => {
  const facts = helperCard(state([helper("h")]), "h");
  assert.deepEqual([facts.name, facts.person, facts.works], ["Codex", { id: "a", name: "Ruckler finden" }, true]);
  assert.deepEqual(facts.now, { condition: "liest", since: "seit 12\u00a0min", sentence: "Liest plan.md", stale: "" });
  assert.match(facts.load.amounts, /CPU 2\s%.*GPU 0\s%.*RAM 0,2\sGB/);
  assert.equal(facts.load.note, "");
  assert.match(facts.tokens, /^1,4\sMio\.$/);
  assert.match(facts.why, /„Hold“ gibt es hier nicht.*Schreib Ruckler finden/);
});

test("was sich nicht einzeln messen lässt, steht da, statt einer Null", () => {
  const two = helperCard(state([helper("h"), helper("i")]), "h");
  assert.match(two.load.note, /Alle Aufträge zusammen, die Ruckler finden/);
  const agent = helperCard(state([helper("h", { art: "unteragent", name: "Explore" })]), "h");
  assert.deepEqual([agent.load.amounts, agent.load.note.includes("Session von Ruckler finden")], ["", true]);
  const guest = helperCard(state([], [helper("g", { tokens: null })]), "g");
  assert.deepEqual([guest.person, guest.load.amounts, guest.tokens], [null, "", ""]);
  assert.doesNotMatch(guest.why, /Schreib /);
  for (const last of [null, { programme: [] }]) assert.equal(helperCard(state([helper("h")], [], last), "h").load.note, "Einzeln nicht zu messen.");
  assert.equal(helperCard(state([], [helper("g", { art: "unteragent" })]), "g").load.note, "Einzeln nicht zu messen.");
  assert.equal(helperCard(state([helper("h", done)]), "h").load.note, "Er läuft nicht mehr.");
});

test("Auftrag, Modell und Ergebnis kommen auf Abruf dazu", () => {
  const [working, ended] = [{ works: true, task: "Kurz" }, { works: false, task: "Kurz" }];
  assert.deepEqual(helperDetails(null, working), { task: "Kurz", model: "", result: "", none: "" });
  const more = { ganzer_auftrag: "Lang", modell: { kennung: "gpt-5.6-codex", aufwand: "high" }, ergebnis: "" };
  assert.deepEqual(helperDetails(more, working), { task: "Lang", model: "gpt-5.6-codex, high", result: "", none: "Noch keines, er arbeitet noch." });
  assert.equal(helperDetails({ ...more, ended: true }, ended).none, "Er hat keines hinterlassen.");
  // Eine Antwort von vor dem Ende sagt darüber nichts.
  assert.equal(helperDetails({ ...more, ended: false }, ended).none, "");
  assert.equal(helperDetails({ ...more, modell: null, ergebnis: "Fertig." }, ended).result, "Fertig.");
});
