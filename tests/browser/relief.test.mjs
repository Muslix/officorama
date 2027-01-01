import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { reliefFacts, reliefSign } from "../../src/officorama/buero/adapters/static/relief.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const OPUS = { modell: "opus", aufwand: "xhigh" };
const SONNET = { modell: "sonnet", aufwand: "medium" };
const office = (rollen = []) => ({ sprache: "de", rollen: [{ name: "Spiel" }], modelle: { alle: OPUS, rollen, zuletzt: [] } });
const person = (more = {}) => ({ rolle: "Spiel", zustand: "frei", steuerbar: true, uebergabe: { stand: "geschrieben" }, kontext: null, abloesung: null, ...more });
const relief = (schritt, more = {}) => ({ schritt, seit: "2026-12-28T14:59:00+01:00", fehlt: [], hinweis: null, mit: OPUS, ...more });
const facts = (more, where = office()) => reliefFacts(person(more), where, NOW);

afterEach(() => speak("de"));

test("angeboten wird es, wo das Büro die Übergabe prüfen kann", () => {
  assert.deepEqual(facts(), { step: "offen", sprache: "de", urgent: false });
  assert.equal(facts({ uebergabe: { stand: "keine" } }).step, "offen");
  // Wer schon gegangen ist, fremd ist, keine Rolle hat oder in keinem Repo arbeitet, kann nicht übergeben.
  for (const more of [{ steuerbar: false }, { rolle: null }, { rolle: "Koch" }, { uebergabe: null }, { uebergabe: { stand: "kein_git" } }]) assert.equal(facts(more), null);
});

test("kann sie gleich im selben Fenster frisch weitermachen, bietet das Büro nur das an", () => {
  for (const schritt of ["bereit", "laeuft"]) assert.equal(facts({ frisch: { schritt } }), null);
  for (const schritt of ["wartet", "gescheitert", "von_hand"]) assert.equal(facts({ frisch: { schritt } }).step, "offen");
});

test("bei vollem Kontext drängt es", () => {
  assert.equal(facts({ kontext: { tokens: 161, voll_bei: 200 } }).urgent, true);
  assert.equal(facts({ kontext: { tokens: 160, voll_bei: 200 } }).urgent, false);
  assert.equal(facts({ kontext: { tokens: 900, voll_bei: null } }).urgent, false);
});

test("solange etwas fehlt, steht da, was und seit wann", () => {
  const { step, lines, missing, hint, choice } = facts({ abloesung: relief("wartet", { fehlt: ["Die Übergabe fehlt."], hinweis: "Offen bei anderen: 2." }) });
  assert.deepEqual([step, missing, hint, choice], ["wartet", ["Die Übergabe fehlt."], "Offen bei anderen: 2.", null]);
  assert.match(lines[0].replaceAll("\u00a0", " "), /3 min/);
});

test("ist alles da, steht da, womit die frische startet", () => {
  const ready = facts({ abloesung: relief("bereit") });
  assert.match(ready.lines.join(" "), /Opus, xhigh/);
  assert.equal(ready.choice, null);
});

test("eine andere Wahl für die Rolle wird angeboten, nicht genommen", () => {
  const { lines, choice } = facts({ abloesung: relief("bereit") }, office([{ rolle: "Spiel", ...SONNET }]));
  assert.match(lines.join(" "), /Opus, xhigh/);
  assert.deepEqual(choice.model, SONNET);
  assert.match(choice.label, /Sonnet, medium/);
});

test("wer abgelöst ist, dessen Fenster kann zu, bis er es geschlossen hat", () => {
  const done = relief("abgeloest", { hinweis: "Den Arbeitsordner behalten." });
  const open = facts({ rolle: null, abloesung: done });
  assert.match(open.lines[0], /Fenster/);
  assert.equal(open.hint, "Den Arbeitsordner behalten.");
  const gone = facts({ rolle: null, zustand: "weg", abloesung: done });
  assert.doesNotMatch(gone.lines[0], /Fenster/);
  assert.equal(gone.hint, "");
});

test("im Hintergrund hat sie kein Fenster zum Schließen, dort endet sie mit /exit", () => {
  const done = relief("abgeloest");
  for (const terminal of ["versteckt", "sichtbar"]) {
    const open = facts({ rolle: null, terminal, abloesung: done });
    assert.match(open.lines[0], /\/exit/);
    assert.doesNotMatch(open.lines[0] + reliefSign(person({ terminal, abloesung: done })), /Fenster/);
    assert.match(reliefSign(person({ terminal, abloesung: done })), /abgelöst/);
  }
  assert.doesNotMatch(facts({ rolle: null, zustand: "weg", terminal: "versteckt", abloesung: done }).lines[0], /exit/);
});

test("das Schild sagt es nur bei jemandem, der frei ist", () => {
  assert.equal(reliefSign(person()), "");
  assert.equal(reliefSign(person({ abloesung: relief("wartet") })), "");
  assert.match(reliefSign(person({ abloesung: relief("bereit") })), /übergeben/);
  assert.match(reliefSign(person({ abloesung: relief("abgeloest") })), /Fenster/);
  assert.equal(reliefSign(person({ zustand: "arbeitet", abloesung: relief("abgeloest") })), "");
  speak("en");
  assert.match(reliefSign(person({ abloesung: relief("bereit") })), /handed over/);
});
