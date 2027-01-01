import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { choiceName, chosenFor, EFFORTS, forEveryone, modelFacts, modelName, MODELS, otherModel, PRESET, runningName, unusual, versions } from "../../src/officorama/buero/adapters/static/models.mjs";
import { speak, text } from "../../src/officorama/buero/adapters/static/texts.mjs";

const SONNET = { modell: "sonnet", aufwand: "medium" };
const office = (id, zuletzt = [], alle = PRESET, rollen = []) => ({ id, modelle: { alle, rollen, zuletzt } });
const running = (kennung, aufwand = "xhigh") => ({ kennung, aufwand });
const person = (modell, more = {}) => ({ modell, zustand: "arbeitet", rolle: "Spiel", ...more });
/** Ein Büro, in dem für „Spiel“ etwas gewählt ist. */
const chosen = (modell, aufwand) => office("a", [], PRESET, [{ rolle: "Spiel", modell, aufwand }]);

afterEach(() => speak("de"));

test("eine Kennung wird zu Name und Version, was sich nicht lesen lässt, bleibt stehen", () => {
  const names = {
    "claude-opus-5-6": "Opus 5.6", "claude-sonnet-5": "Sonnet 5", "claude-haiku-4-5-20251001": "Haiku 4.5", "claude-sonnet-4-6[1m]": "Sonnet 4.6",
    opus: "Opus", "claude-3-5-sonnet-20241022": "claude-3-5-sonnet-20241022", "claude-neu-9": "claude-neu-9", "claude-constructor-1": "claude-constructor-1",
  };
  for (const [id, name] of Object.entries(names)) assert.equal(modelName(id), name);
  assert.equal(runningName(running("claude-sonnet-5-6", "medium")), "Sonnet 5.6, medium");
  assert.equal(runningName(running("claude-haiku-4-5", null)), "Haiku 4.5");
  assert.equal(choiceName(SONNET), "Sonnet, medium");
});

test("zu jedem Modell und jeder Stufe steht da, wofür sie gut ist", () => {
  for (const why of [...Object.values(MODELS).map((each) => each.why), ...Object.values(EFFORTS)]) assert.match(text(why), /\S/);
});

test("eine Rolle ohne eigene Wahl nimmt, was für alle gilt", () => {
  const { modelle } = office("a", [], SONNET, [{ rolle: "Spiel", modell: "haiku", aufwand: "low" }]);
  assert.equal(choiceName(chosenFor(modelle, "Spiel")), "Haiku, low");
  assert.equal(chosenFor(modelle, "Grafik"), SONNET);
  assert.equal(chosenFor(modelle, null), SONNET);
  assert.equal(forEveryone(modelle, SONNET), false);
  assert.equal(forEveryone({ alle: SONNET, rollen: [] }, { ...SONNET }), true);
  assert.equal(forEveryone({ alle: SONNET, rollen: [] }, PRESET), false);
});

test("neben dem Namen steht die Version, die zuletzt lief, zuerst die aus diesem Büro", () => {
  const offices = [office("b", ["claude-opus-5-5", "claude-sonnet-5-6"]), office("a", ["claude-opus-5-6", "claude-opus-5-5", "claude-neu-9"])];
  assert.deepEqual(versions(offices, "a"), { opus: "5.6", sonnet: "5.6", haiku: "", fable: "" });
});

test("ein Name meint jede Version, eine Kennung genau eine", () => {
  assert.equal(otherModel("claude-opus-5-5", PRESET), false);
  assert.equal(otherModel("claude-opus-5-5", SONNET), true);
  assert.equal(otherModel("claude-opus-5-5", { modell: "claude-opus-5-6" }), true);
  assert.equal(otherModel("claude-opus-5-6-20261201", { modell: "claude-opus-5-6[1m]" }), false);
});

test("am Schild steht nur, wer nicht mit der Voreinstellung läuft", () => {
  assert.equal(unusual(person(running("claude-sonnet-5-6", "medium"))), "Sonnet, medium");
  assert.equal(unusual(person(running("claude-opus-5-6", "high"))), "Opus, high");
  assert.equal(unusual(person(running("claude-haiku-4-5", null))), "Haiku");
  assert.equal(unusual(person(running("claude-neu-9", "low"))), "claude-neu-9, low");
  const usual = [running("claude-opus-5-6"), running("claude-opus-5-6", null), running("claude-opus-4-6", "high"), null];
  for (const each of usual) assert.equal(unusual(person(each)), "");
  assert.equal(unusual(person(running("claude-sonnet-5-6"), { zustand: "weg" })), "");
});

test("die Karte sagt, was läuft, und nur bei einer Abweichung, ab wann das Gewählte gilt", () => {
  const opus = person(running("claude-opus-5-6"));
  assert.deepEqual(modelFacts(opus, office("a")), { running: "Opus 5.6, xhigh", away: false, chosen: "", commands: [] });
  const both = modelFacts(opus, chosen("sonnet", "medium"));
  assert.equal(both.chosen, "Gewählt ist Sonnet, medium. Das gilt ab dem nächsten Start.");
  assert.deepEqual(both.commands, ["/model sonnet", "/effort medium"]);
  assert.deepEqual(modelFacts(opus, chosen("opus", "low")).commands, ["/effort low"]);
  assert.deepEqual(modelFacts(opus, chosen("claude-opus-5-5", "xhigh")).commands, ["/model claude-opus-5-5"]);
});

test("ein Modell, das die gewählte Stufe nicht kennt, weicht nicht für immer ab", () => {
  assert.equal(modelFacts(person(running("claude-opus-4-6", "high")), chosen("claude-opus-4-6", "xhigh")).chosen, "");
  assert.equal(modelFacts(person(running("claude-haiku-4-5", null)), chosen("claude-haiku-4-5", "max")).chosen, "");
  assert.match(modelFacts(person(running("claude-opus-4-6", "low")), chosen("claude-opus-4-6", "xhigh")).chosen, /nächsten Start/);
});

test("wer weg ist, geht mit dem Gewählten weiter und liest nur bei anderem Modell neu ein", () => {
  const gone = person(running("claude-opus-5-6"), { zustand: "weg" });
  const other = modelFacts(gone, chosen("sonnet", "xhigh"));
  assert.equal(other.chosen, "Gewählt ist Sonnet, xhigh. Damit geht sie weiter und liest ihren Verlauf einmal neu ein.");
  assert.deepEqual(other.commands, []);
  assert.equal(modelFacts(gone, chosen("opus", "low")).chosen, "Gewählt ist Opus, low. Damit geht sie weiter.");
});

test("auf Englisch bleiben Namen, Stufen und Befehle, wie sie sind", () => {
  speak("en");
  const facts = modelFacts(person(running("claude-opus-5-6")), chosen("sonnet", "medium"));
  assert.equal(facts.running, "Opus 5.6, xhigh");
  assert.equal(facts.chosen, "Sonnet, medium is chosen. It applies from the next start.");
  assert.deepEqual(facts.commands, ["/model sonnet", "/effort medium"]);
});

test("vor der ersten Antwort steht nur da, was gewählt ist", () => {
  assert.deepEqual(modelFacts(person(null), office("a")), { running: "", away: false, chosen: "Gewählt ist Opus, xhigh.", commands: [] });
});
