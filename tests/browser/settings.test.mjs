import assert from "node:assert/strict";
import { test } from "node:test";

import { changedIn, fieldOf, matches, moveIn, Preferences, shownAreas, valueOf } from "../../src/officorama/buero/adapters/static/settings.mjs";

/** Ein Server, der erst antwortet, wenn der Test es sagt. */
function setUp(first = {}) {
  const applied = [];
  const asked = [];
  const preferences = new Preferences({
    first: { aenderung: 3, sprache: "de", helligkeit: "system", bewegung: true, ton: false, lautstaerke: 70, ...first },
    save: (key, value) => new Promise((resolve) => asked.push({ key, value, resolve })),
    apply: (...change) => applied.push(change),
  });
  const answer = (index, aenderung) => asked[index].resolve({ answer: { aenderung }, trouble: null });
  const refuse = (index) => asked[index].resolve({ answer: null, trouble: "Geht nicht." });
  return { preferences, applied, asked, answer, refuse };
}
const state = (aenderung, more = {}) => ({ aenderung, sprache: "de", helligkeit: "system", bewegung: true, ton: false, lautstaerke: 70, ...more });

test("eine eigene Wahl gilt sofort und geht zum Server", async () => {
  const { preferences, applied, asked, answer } = setUp();
  const saved = preferences.set("ton", true);
  assert.deepEqual(applied, [["ton", true]]);
  assert.deepEqual([asked[0].key, asked[0].value], ["ton", true]);
  answer(0, 4);
  assert.equal(await saved, null);
});

test("lässt sie sich nicht merken, gilt sie trotzdem und wird gesagt", async () => {
  const { preferences, refuse } = setUp();
  const saved = preferences.set("helligkeit", "dunkel");
  refuse(0);
  assert.equal(await saved, "Geht nicht.");
  assert.equal(preferences.get("helligkeit"), "dunkel");
});

test("was ein anderes Fenster ändert, kommt mit dem Stand, und nur einmal", () => {
  const { preferences, applied } = setUp();
  preferences.see(state(3, { ton: true }));
  preferences.see(null);
  assert.deepEqual(applied, []);
  preferences.see(state(4, { ton: true, helligkeit: "dunkel" }));
  preferences.see(state(4, { ton: true, helligkeit: "dunkel" }));
  assert.deepEqual(applied, [["helligkeit", "dunkel"], ["ton", true]]);
});

test("ein Stand von vor dem eigenen Klick dreht ihn nicht zurück, auch nicht nach der Antwort", async () => {
  const { preferences, answer } = setUp();
  const saved = preferences.set("ton", true);
  preferences.see(state(4, { helligkeit: "hell" }));
  assert.equal(preferences.get("ton"), true);
  assert.equal(preferences.get("helligkeit"), "hell");
  answer(0, 6);
  await saved;
  preferences.see(state(5));
  assert.equal(preferences.get("ton"), true);
  preferences.see(state(6, { ton: true }));
  preferences.see(state(7));
  assert.equal(preferences.get("ton"), false);
});

test("ändern zwei Fenster dasselbe zugleich, sehen am Ende beide das Letzte", async () => {
  const { preferences, answer } = setUp();
  const saved = preferences.set("helligkeit", "hell");
  // Das andere Fenster kam nach uns dran, sein Stand aber vor unserer Antwort.
  preferences.see(state(5, { helligkeit: "dunkel" }));
  assert.equal(preferences.get("helligkeit"), "hell");
  answer(0, 4);
  await saved;
  assert.equal(preferences.get("helligkeit"), "dunkel");
});

test("nennt die Antwort keine Nummer, dreht der letzte Stand die eigene Wahl nicht zurück", async () => {
  const { preferences, asked } = setUp();
  preferences.see(state(4));
  const saved = preferences.set("sprache", "en");
  asked[0].resolve({ answer: null, trouble: "Geht nicht." });
  await saved;
  assert.equal(preferences.get("sprache"), "en");
  preferences.see(state(5, { sprache: "en" }));
  preferences.see(state(6));
  assert.equal(preferences.get("sprache"), "de");
});

test("nach einem Neustart zählt der Server wieder von vorn", async () => {
  const { preferences, answer } = setUp();
  const saved = preferences.set("ton", true);
  answer(0, 9);
  await saved;
  preferences.see(state(0));
  assert.equal(preferences.get("ton"), true);
  preferences.forget();
  preferences.see(state(0));
  assert.equal(preferences.get("ton"), false);
});

function browser(entries) {
  const store = new Map(Object.entries(entries));
  return { store, storage: () => ({ getItem: (key) => store.get(key) ?? null, removeItem: (key) => store.delete(key) }) };
}

test("was sich der Browser früher merkte, zieht einmal um", async () => {
  const { store, storage } = browser({ helligkeit: "dunkel", bewegung: "aus", ton: "an", buero: "a1" });
  const saved = [];
  const preferences = new Preferences({ first: state(0), apply: () => {}, save: async (...what) => {
    saved.push(what);
    return { answer: { aenderung: saved.length }, trouble: null };
  } });
  await moveIn(storage, preferences);
  await moveIn(storage, preferences);
  assert.deepEqual(saved, [["helligkeit", "dunkel"], ["bewegung", false], ["ton", true]]);
  assert.deepEqual([...store.keys()], ["buero"]);
});

test("was der Nutzer beim Server schon wählte, geht vor; Unverständliches fällt weg", async () => {
  const { store, storage } = browser({ helligkeit: "dunkel", bewegung: "toString", ton: "aus" });
  const preferences = new Preferences({ first: state(0, { helligkeit: "hell" }), apply: () => {}, save: () => assert.fail("nichts zu speichern") });
  await moveIn(storage, preferences);
  assert.equal(preferences.get("helligkeit"), "hell");
  assert.equal(store.size, 0);
});

test("ging es nicht zu speichern, bleibt es im Browser; ohne Speicher geschieht nichts", async () => {
  const { store, storage } = browser({ ton: "an" });
  const preferences = new Preferences({ first: state(0), apply: () => {}, save: async () => ({ answer: null, trouble: "Geht nicht." }) });
  await moveIn(storage, preferences);
  assert.equal(store.get("ton"), "an");
  await moveIn(() => {
    throw new Error("gesperrt");
  }, preferences);
});

const setting = (name, more = {}) => ({ name, erklaerung: "", hinweis: null, auswahl: [], abweichend: false, ...more });
const AREAS = [
  { id: "allgemein", title: "Allgemein", settings: [setting("Darstellung", { auswahl: [{ wert: "dunkel", name: "Dunkel" }], abweichend: true }), setting("Ton", { erklaerung: "Ein Klang, wenn jemand auf dich wartet." })] },
  { id: "buero-1", title: "Müllers Büro", settings: [setting("Name")] },
];

test("gesucht wird in Name, Erklärung, Möglichkeiten und Überschrift, ohne auf Umlaute zu achten", () => {
  const [[look, sound], [name]] = AREAS.map(({ settings }) => settings);
  assert.ok(matches(look, "Allgemein", "DUNKEL"));
  assert.ok(matches(sound, "Allgemein", "  klang wartet "));
  assert.ok(matches(name, "Müllers Büro", "muller name"));
  assert.ok(!matches(sound, "Allgemein", "klang dunkel"));
});

test("ohne Suche steht ein Bereich da, mit Suche alles Passende", () => {
  assert.deepEqual(shownAreas(AREAS, "buero-1", " ").map(({ id }) => id), ["buero-1"]);
  const found = shownAreas(AREAS, "buero-1", "klang");
  assert.deepEqual(found.map(({ id, settings }) => [id, settings.map(({ name }) => name)]), [["allgemein", ["Ton"]]]);
  assert.equal(changedIn(AREAS[0]), 1);
});

test("ein Feld und sein Wert", () => {
  assert.equal(valueOf({ art: "zahl" }, " 45 "), 45);
  assert.equal(valueOf({ art: "zahl" }, "4.5"), "4.5");
  assert.deepEqual(valueOf({ art: "liste" }, "a.md\n\n b.md "), ["a.md", "b.md"]);
  assert.equal(valueOf({ art: "ordner" }, "  "), null);
  assert.equal(valueOf({ art: "text" }, " Laden "), " Laden ");
  assert.equal(fieldOf({ wert: ["a", "b"] }), "a\nb");
  assert.equal(fieldOf({ wert: null }), "");
});
