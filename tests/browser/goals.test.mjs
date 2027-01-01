import assert from "node:assert/strict";
import { test } from "node:test";

import { actOf, goals } from "../../src/officorama/buero/adapters/static/room/goals.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const minutesAgo = (minutes) => new Date(Date.parse(NOW) - minutes * 60_000).toISOString();

const person = (id, tisch, values = {}) => ({ id, tisch, zustand: "arbeitet", taetigkeit: "schreibt", seit: minutesAgo(1), ...values });
const office = (personen, godot = []) => ({ personen, godot });
const free = (id, tisch, minutes) => person(id, tisch, { zustand: "frei", taetigkeit: "nichts", seit: minutesAgo(minutes) });
const places = (found) => Object.fromEntries([...found].map(([id, { place }]) => [id, place]));

test("jede Tätigkeit und jeder Zustand hat eine eigene Bewegung", () => {
  const work = ["liest", "schreibt", "testet", "rendert", "denkt", "fasst_zusammen"];
  assert.deepEqual(work.map((taetigkeit) => actOf({ zustand: "arbeitet", taetigkeit })), work);
  assert.deepEqual(
    ["wartet_auf_dich", "hold", "frei"].map((zustand) => actOf({ zustand, taetigkeit: "schreibt" })),
    ["meldet", "haelt", "ruht"],
  );
  assert.equal(actOf({ zustand: "arbeitet", taetigkeit: "etwas Neues" }), "denkt");
  assert.equal(actOf({ zustand: "etwas Neues", taetigkeit: "liest" }), "liest");
});

test("wer Godot laufen hat, steht am Testrechner, sonst sitzt er am eigenen Tisch", () => {
  const godot = [{ platz: 1, person: null }, { platz: 2, person: "a" }];
  const found = goals(office([person("a", "spiel"), person("b", "tester", { taetigkeit: "testet" })], godot), NOW);
  assert.deepEqual(found.get("a"), { seat: "spiel", place: "test_2", act: "testet" });
  assert.deepEqual(found.get("b"), { seat: "tester", place: "tester", act: "testet" });
});

test("wer wartet, bleibt, wo er ist; wer frei ist oder auf Hold steht, geht an seinen Tisch", () => {
  const godot = [{ platz: 1, person: "a" }];
  const as = (zustand) => goals(office([person("a", "spiel", { zustand })], godot), NOW).get("a");
  assert.deepEqual(as("wartet_auf_dich"), { seat: "spiel", place: "test_1", act: "meldet" });
  assert.equal(as("hold").place, "spiel");
  assert.equal(as("frei").place, "spiel");
  const long = goals(office([person("a", "spiel", { zustand: "wartet_auf_dich", seit: minutesAgo(90) })]), NOW);
  assert.deepEqual(long.get("a"), { seat: "spiel", place: "spiel", act: "meldet" });
});

test("einen dritten Testrechner gibt es nicht", () => {
  const godot = [1, 2, 3].map((platz) => ({ platz, person: `p${platz}` }));
  const found = goals(office(["spiel", "tester", "grafik"].map((tisch, i) => person(`p${i + 1}`, tisch, { taetigkeit: "testet" })), godot), NOW);
  assert.deepEqual(places(found), { p1: "test_1", p2: "test_2", p3: "grafik" });
});

test("einer sieht dem Rendern zu und behält den Platz, der zweite bleibt am Tisch", () => {
  const people = [person("a", "spiel"), person("b", "grafik", { taetigkeit: "rendert" })];
  const first = goals(office(people), NOW);
  assert.deepEqual(places(first), { a: "spiel", b: "render" });
  people[0].taetigkeit = "rendert";
  assert.deepEqual(places(goals(office(people), NOW, first)), { a: "spiel", b: "render" });
});

test("nach fünf Minuten ohne Arbeit geht es in die Kaffeeecke, dort hat jeder seinen festen Platz", () => {
  assert.equal(goals(office([free("a", "spiel", 4.9)]), NOW).get("a").place, "spiel");
  const desks = ["leitung", "spiel", "grafik", "industrie", "tester"];
  const all = desks.map((tisch, i) => free(`p${i}`, tisch, 5 + i));
  const first = goals(office(all), NOW);
  assert.deepEqual(first.get("p0"), { seat: "leitung", place: "kaffee_1", act: "kaffee" });
  // Vier haben Platz, der fünfte bleibt sitzen.
  assert.deepEqual(first.get("p4"), { seat: "tester", place: "tester", act: "ruht" });
  // Geht der erste wieder an die Arbeit, rückt der fünfte nach, die anderen bleiben stehen.
  const later = goals(office([person("p0", "leitung"), ...all.slice(1)]), NOW, first);
  assert.deepEqual(places(later), { p0: "leitung", p1: "kaffee_2", p2: "kaffee_3", p3: "kaffee_4", p4: "kaffee_1" });
});

test("wer weg ist oder keinen Platz findet, kommt nicht vor; Hocker werden nicht getauscht", () => {
  const crowd = Array.from({ length: 11 }, (_, i) => person(`p${i}`, null));
  const first = goals(office([...crowd, person("fort", "spiel", { zustand: "weg" })]), NOW);
  assert.equal(first.size, 10);
  assert.ok(!first.has("fort") && !first.has("p10"));
  const later = goals(office(crowd.slice(1)), NOW, first);
  assert.equal(later.get("p1").seat, first.get("p1").seat);
  assert.equal(later.get("p10").seat, first.get("p0").seat);
});

test("wessen Zustand unbekannt ist, der sitzt ruhig am eigenen Tisch", () => {
  const found = goals(office([person("a", "spiel", { zustand: "unbekannt", taetigkeit: "nichts" })]), NOW);
  assert.deepEqual(found.get("a"), { seat: "spiel", place: "spiel", act: "ruht" });
});
