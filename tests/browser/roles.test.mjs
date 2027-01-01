import assert from "node:assert/strict";
import { test } from "node:test";

import { builtIn, choices, isBuiltIn, leadOf, LONGEST, nearest, purpose, shortened, usual } from "../../src/officorama/buero/adapters/static/roles.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const SEVEN = ["Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester", "Prüfer"];
const KNOWN = [...SEVEN, "Programmierung", "Gestaltung", "Test", "Ideen", "Durchsicht", "Auskunft"];
const office = (...rollen) => ({ rollen: rollen.map(([name, aufgabe = null, tisch = null]) => ({ name, aufgabe, tisch })) });

test("jede Rolle, die das Büro kennt, hat einen Satz, in beiden Sprachen", (t) => {
  t.after(() => speak("de"));
  for (const language of ["de", "en"]) {
    speak(language);
    const all = choices(office(...KNOWN.map((name) => [name])));
    for (const { name, does, whole } of all) {
      assert.ok(does.length > 10, name);
      assert.equal(whole, "", `${name}: Der eingebaute Satz passt ganz hin.`);
    }
    assert.equal(new Set(all.map(({ does }) => does)).size, KNOWN.length);
  }
});

test("Tester und Prüfer sagen, was sie unterscheidet", () => {
  assert.equal(builtIn("Tester"), "probiert fertige Aufgaben aus und meldet Fehler");
  assert.equal(builtIn("Prüfer"), "kommt nur zum Rückblick und misst, ob die letzte Änderung am Ablauf geholfen hat");
});

test("für jede Rolle, die „Team einrichten“ vorschlägt, gibt es einen Satz, auch wenn das Büro sie sonst nicht kennt", () => {
  for (const role of ["Leitung", "Ton", "Recherche", "Texte"]) assert.ok(usual({}, role).length > 10, role);
  assert.equal(usual({}, "leitung"), builtIn("Leitung"));
  assert.deepEqual([usual({}, "Regatten"), usual({}, "constructor"), builtIn("Regatten")], ["", "", ""]);
  // Ohne eigenes Team bietet das Büro genau diese an, auch in Karte und Auswahl mit Satz.
  const texts = office(["Leitung"], ["Recherche"], ["Texte"], ["Prüfer"]);
  assert.deepEqual(choices(texts).map(({ name, does }) => does === usual({}, name)), [true, true, true, true]);
  assert.equal(purpose(texts, "Recherche").does, "sucht und prüft, was in die Texte gehört, und nennt die Quellen");
});

test("ein englisches Büro bekommt englische Sätze, und die Leitung heißt, wie sie dort heißt", () => {
  for (const role of ["Lead", "Sound", "Research", "Writing", "Examiner"]) assert.match(usual({ sprache: "en" }, role), /^[a-z][^äöüß]{10,}$/, role);
  assert.equal(usual({ sprache: "en" }, "Leitung"), usual({ sprache: "en" }, "lead"));
  assert.equal(leadOf({ rollen: [{ name: "Game" }, { name: "Lead" }] }), "Lead");
  assert.equal(leadOf({ rollen: [{ name: "Game" }, { name: "lead" }], sprache: "en" }), "lead");
  assert.equal(builtIn("lead"), builtIn("Lead"));
  // Der Wechsel der Sprache benennt niemanden um.
  assert.equal(leadOf({ rollen: [{ name: "Leitung" }], sprache: "en" }), "Leitung");
  assert.deepEqual([leadOf({ rollen: [], sprache: "en" }), leadOf({ rollen: [] })], ["Lead", "Leitung"]);
});

test("was in ABLAUF.md steht, geht vor", () => {
  const [spiel, ton, stumm] = choices(office(["Spiel", "baut Kräne", "spiel"], ["Ton", "macht Geräusche"], ["Licht"]));
  assert.deepEqual(spiel, { id: "Spiel", name: "Spiel", desk: "spiel", does: "baut Kräne", whole: "" });
  assert.deepEqual([ton.does, ton.desk], ["macht Geräusche", null]);
  assert.match(stumm.does, /^eigene Rolle.*steht noch nirgends$/);
});

test("ein langer Satz endet an einem Wort, der ganze steht im Tooltip", () => {
  const long = "baut Kräne, ".repeat(20).trim();
  const [{ does, whole }] = choices(office(["Spiel", long]));
  assert.equal(whole, long);
  assert.ok(does.length <= LONGEST);
  assert.match(does, /(Kräne|baut)…$/);
  assert.deepEqual(purpose(office(["Spiel", long]), "Spiel"), { does, whole });
  assert.equal(shortened("x".repeat(LONGEST)), "x".repeat(LONGEST));
  // Ein einziges langes Wort lässt sich nur mittendrin trennen.
  assert.equal(shortened("x".repeat(LONGEST + 1)), `${"x".repeat(LONGEST - 1)}…`);
});

test("auf der Karte steht nur ein Satz, den es gibt", () => {
  const team = office(["Spiel", "baut Kräne"], ["Ton"], ["Tester"]);
  assert.equal(purpose(team, "spiel").does, "baut Kräne");
  assert.equal(purpose(team, "Tester").does, builtIn("Tester"));
  // Auch eine Rolle, die dieses Team nicht hat, hat ihren eingebauten Satz.
  assert.equal(purpose(team, "Grafik").does, builtIn("Grafik"));
  for (const role of ["Regatten", "Erfunden", "constructor", null, ""]) assert.deepEqual(purpose(team, role), { does: "", whole: "" });
});

test("das Büro kennt seine Rollen, egal wie groß sie geschrieben sind", () => {
  assert.deepEqual(["Leitung", "TESTER", "Tests", "Prufer", "constructor"].map(isBuiltIn), [true, true, false, false, false]);
});

test("gibt es die gewünschte Rolle hier nicht, ist die erste gewählt", () => {
  assert.equal(nearest(office(["Leitung"], ["Ton"]), "Ton"), "Ton");
  assert.equal(nearest(office(["Leitung"], ["Ton"]), "Spiel"), "Leitung");
});
