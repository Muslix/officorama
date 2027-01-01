import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { freshFacts, freshSign, WAYS } from "../../src/officorama/buero/adapters/static/fresh.mjs";
import { reliefFacts } from "../../src/officorama/buero/adapters/static/relief.mjs";
import { speak, text } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const fresh = (schritt, more = {}) => ({ schritt, karte: 14, naechste: 18, fehlt: [], unklar: null, behalten: null, warum: null, zeit: "2026-12-28T14:59:00+01:00", tokens: 210_000, davor: null, ...more });
const facts = (frisch, zustand = "frei") => freshFacts({ frisch, zustand }, NOW);
const plain = (words) => words.replaceAll("\u00a0", " ");
const labels = ({ buttons }) => buttons.map(({ label, fresh: empty }) => [label, empty]);

afterEach(() => speak("de"));

test("ohne abgegebene Karte steht nichts da", () => {
  assert.equal(facts(null), null);
  assert.equal(freshSign({ frisch: null, zustand: "frei" }), "");
});

test("solange etwas fehlt, steht da, was, und kein Knopf", () => {
  const { lines, missing, buttons } = facts(fresh("wartet", { fehlt: ["Eine Frage ist offen."] }));
  assert.equal(lines[0], "Karte 14 ist abgegeben.");
  assert.deepEqual([missing, buttons], [["Eine Frage ist offen."], []]);
});

test("ist alles gesichert, rät das Büro zum leeren Kontext und nennt die nächste Karte", () => {
  const ready = facts(fresh("bereit"));
  assert.deepEqual(labels(ready), [["Frisch weitermachen", true], ["Ohne Neustart weitermachen", false]]);
  assert.match(ready.hint, /Karte 18/);
  const nothing = facts(fresh("bereit", { naechste: null }));
  assert.deepEqual(labels(nothing), [["Frisch weitermachen", true]]);
  assert.match(nothing.hint, /keine Karte bereit/);
  // Die Leitung gibt keine Karte ab.
  assert.equal(facts(fresh("bereit", { karte: null })).lines.length, 1);
});

test("nützt ihr der alte Kontext, steht der andere Knopf vorn und der Grund dabei", () => {
  const ready = facts(fresh("bereit", { behalten: "Karte 14 kam zurück." }));
  assert.match(ready.lines.join(" "), /ohne Neustart weiter\. Karte 14 kam zurück\./);
  assert.deepEqual(labels(ready).map(([, empty]) => empty), [false, true]);
});

test("in einem fremden Fenster steht nur, dass /clear jetzt passt", () => {
  const { lines, buttons } = facts(fresh("von_hand"));
  assert.match(lines.join(" "), /\/clear/);
  assert.deepEqual(buttons, []);
});

test("kann Uncommittetes von ihr sein, steht das da, und nirgends „alles gesichert“", () => {
  const unklar = "In ihrem Ordner sind noch 2 Änderungen nicht committet, die auch von anderen sein können.";
  for (const [step, more] of [["bereit", {}], ["von_hand", {}], ["bereit", { behalten: "Karte 14 kam zurück." }], ["gescheitert", { warum: "Zu spät." }]]) {
    const { lines } = facts(fresh(step, { unklar, ...more }));
    assert.ok(lines.includes(unklar), step);
    assert.doesNotMatch(lines.join(" "), /Alles ist gesichert/);
  }
  assert.equal(facts(fresh("bereit", { unklar })).buttons.length, 2);
});

test("geht es nicht, stehen Grund, neuer Versuch und die Ablösung da", () => {
  const failed = fresh("gescheitert", { warum: "In ihrer Eingabezeile steht ein angefangener Text.", behalten: "x" });
  assert.match(facts(failed).lines.join(" "), /angefangener Text.*ablösen/s);
  assert.deepEqual(labels(facts(failed)).map(([, empty]) => empty), [true, false]);
  assert.deepEqual(facts({ ...failed, fehlt: ["Sie arbeitet noch."] }).buttons, []);
  const office = { rollen: [{ name: "Spiel" }], board: {} };
  const person = { rolle: "Spiel", steuerbar: true, uebergabe: { stand: "geschrieben" }, kontext: null, abloesung: null, frisch: failed };
  assert.equal(reliefFacts(person, office, NOW).urgent, true);
});

test("danach steht da, seit wann und wie viel es vorher war", () => {
  assert.match(facts(fresh("laeuft")).lines[0], /geleert/);
  const done = facts(fresh("frisch", { davor: "s-1" }));
  assert.equal(plain(done.lines[0]), "Macht seit 3 min mit leerem Kontext weiter, vorher waren es 210 Tsd. Tokens.");
  assert.deepEqual([done.talk, done.hint === ""], [null, false]);
  assert.equal(plain(facts(fresh("frisch", { tokens: null })).lines[0]), "Macht seit 3 min mit leerem Kontext weiter.");
  assert.match(facts(fresh("weiter")).lines[0], /Karte 18/);
});

test("das alte Gespräch öffnet sich erst, wenn sie gegangen ist", () => {
  assert.equal(facts(fresh("frisch", { davor: "s-1" }), "weg").talk, "s-1");
  assert.equal(facts(fresh("frisch"), "weg").talk, null);
});

test("das Schild sagt es nur, solange sie frei ist", () => {
  for (const [step, sign] of [["bereit", "Karte fertig"], ["laeuft", "Räumt auf"], ["gescheitert", "Kontext noch voll"], ["frisch", ""], ["wartet", ""]]) {
    assert.equal(freshSign({ frisch: fresh(step), zustand: "frei" }), sign);
    assert.equal(freshSign({ frisch: fresh(step), zustand: "arbeitet" }), "");
  }
});

test("jede Wahl heißt in beiden Sprachen anders", () => {
  for (const language of ["de", "en"]) {
    speak(language);
    assert.equal(new Set(WAYS.map((way) => text(`fresh.way_${way}`))).size, 3);
  }
});
