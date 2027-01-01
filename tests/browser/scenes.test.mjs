import assert from "node:assert/strict";
import { test } from "node:test";

import { choiceName, choices, course, drawn, due, family, reel, runningName, soundFile, stageAt } from "../../src/officorama/buero/adapters/static/scenes.mjs";

const part = (von, bilder = 1, more = {}) => ({ von, bilder, zustand: null, gewicht: 1, wiederholen: true, pause: [0, 0], klaenge: [], ...more });
const stage = (ab, more = {}) => ({ ab, einstieg: null, schleifen: [], szenen: [], einlagen: [], ...more });
const scenes = (stufen, leerlauf = []) => ({ leerlauf, stufen, zustaende: null });
/** Der Zufall sagt der Reihe nach das, zuletzt immer dasselbe. */
const says = (...values) => () => (values.length > 1 ? values.shift() : values[0]);

const WORK = scenes([
  stage(0, { schleifen: [part(0, 1, { zustand: 0 })] }),
  stage(0.1, { einstieg: part(1, 3, { zustand: 0 }), schleifen: [part(4, 2, { zustand: 1 }), part(6, 2)], einlagen: [part(8, 2)] }),
  stage(0.5, { einstieg: part(10, 2), szenen: [part(12, 4), part(16, 2, { wiederholen: false })] }),
]);

test("welche Stufe bei welchem Fortschritt dran ist", () => {
  assert.deepEqual([0, 0.05, 0.1, 0.49, 0.5, 1].map((progress) => stageAt(WORK.stufen, progress)), [0, 0, 1, 1, 2, 2]);
  // Beginnt die Arbeit bei 0, ist bei 0 trotzdem noch Ruhe.
  assert.deepEqual([0, 0.01].map((progress) => stageAt([stage(0), stage(0)], progress)), [0, 1]);
  assert.equal(stageAt([], 0.7), 0);
});

test("weiter geht es mit dem Einstieg, dann läuft die Schleife", () => {
  const run = course(WORK, 8, says(0));
  assert.deepEqual([run.now.kind, run.now.frames, run.now.states], ["loop", [0], [0]]);
  assert.equal(run.goTo(0.2), true);
  assert.deepEqual([run.now.kind, run.now.frames, run.now.states], ["intro", [1, 2, 3], [0, 0, 0]]);
  // In derselben Stufe läuft weiter, was läuft.
  assert.equal(run.goTo(0.3), false);
  assert.deepEqual([run.now.kind, run.at(0)], ["intro", { progress: 0.3, stage: 1, kind: "intro" }]);
  run.next();
  assert.deepEqual([run.now.kind, run.now.frames, run.now.states], ["loop", [4, 5], [1, 1]]);
  // Zurück gibt es keinen Einstieg.
  run.goTo(0.9);
  run.goTo(0.2);
  assert.equal(run.now.kind, "loop");
});

test("Einlagen sind selten und nie zweimal hintereinander", () => {
  const values = [0.9, 0.1, 0, 0.9];
  const run = course(WORK, 8, says(0, 0, 0, 0));
  run.goTo(0.2);
  run.next();
  run.next();
  assert.deepEqual([run.now.kind, run.now.frames], ["gag", [8, 9]]);
  run.next();
  assert.equal(run.now.kind, "loop");
  const other = course(WORK, 8, says(...values));
  other.goTo(0.2);
  other.next();
  assert.deepEqual(other.now.frames.length, 2);
  const many = course(WORK, 8);
  many.goTo(0.2);
  many.next();
  const kinds = Array.from({ length: 3000 }, () => (many.next(), many.now.kind));
  const share = kinds.filter((kind) => kind === "gag").length / kinds.length;
  assert.ok(share > 0.08 && share < 0.22, String(share));
});

test("ausgelost wird nach Gewicht, und wer nicht zweimal darf, setzt aus", () => {
  const [often, seldom, never] = [part(0, 1, { gewicht: 3 }), part(1, 1, { wiederholen: false }), part(2, 1, { gewicht: 0 })];
  assert.deepEqual([0, 0.74, 0.76, 0.999].map((value) => drawn([often, seldom, never], null, () => value)), [often, often, seldom, seldom]);
  assert.equal(drawn([often, seldom], seldom, () => 0.999), often);
  assert.equal(drawn([seldom], seldom, () => 0.5), seldom);
  assert.equal(drawn([never], null, () => 0.5), never);
});

test("im Leerlauf folgt nach der Pause die nächste Szene", () => {
  const idle = [part(0, 2, { pause: [1, 3] }), part(2, 2, { wiederholen: false })];
  const run = course(scenes([], idle), 8, says(0, 0.5, 0.9, 0));
  assert.deepEqual([run.now.kind, run.now.frames, run.now.rest], ["clip", [0, 1], 2]);
  run.next();
  assert.deepEqual([run.now.frames, run.now.rest], [[2, 3], 0]);
  // Mit Stufen gehören sie zur ersten.
  const both = course(scenes(WORK.stufen, idle), 8, says(0));
  assert.equal(both.now.kind, "clip");
  both.goTo(0.6);
  both.next();
  assert.deepEqual([both.now.kind, both.now.frames], ["scene", [12, 13, 14, 15]]);
});

test("eine Szene für sich wiederholt sich ohne Los, bis der Nutzer weitergeht", () => {
  const run = course(WORK, 8, says(0));
  const ids = choices(WORK).map(({ id }) => id);
  assert.deepEqual(ids, ["other-1-0", "gag-1-0", "scene-2-0", "scene-2-1"]);
  run.goTo(0.2);
  run.play("scene-2-1");
  assert.deepEqual([run.only, run.mode, run.now.frames, run.now.rest > 0], ["scene-2-1", "one", [16, 17], true]);
  run.next();
  assert.deepEqual(run.now.frames, [16, 17]);
  run.play("other-1-0");
  assert.deepEqual([run.now.frames, run.now.rest], [[6, 7], 0]);
  run.play("gibt es nicht mehr");
  assert.equal(run.only, "other-1-0");
  assert.equal(run.goTo(0.2), true);
  assert.deepEqual([run.only, run.mode, run.now.kind], [null, "game", "loop"]);
});

test("der ganze Vorgang zeigt jede Stufe und endet in Ruhe", () => {
  const run = course(WORK, 1, says(0));
  run.whole();
  assert.deepEqual(run.now.frames, [0, 0, 1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15, 16, 17]);
  assert.deepEqual(run.now.states.slice(0, 7), [0, 0, 0, 0, 0, 1, 1]);
  assert.deepEqual([0, 1, 2, 7].map((frame) => run.at(frame).progress), [0, 0.05, 0.1, 0.5]);
  assert.deepEqual([run.at(2), run.at(5).kind, run.at(14).stage], [{ kind: "intro", stage: 1, progress: 0.1 }, "loop", 2]);
  const steps = run.now.along.map(({ progress }) => progress);
  assert.deepEqual(steps, [...steps].sort((one, other) => one - other));
  run.next();
  assert.deepEqual([run.mode, run.at(0)], ["game", { progress: 0, stage: 0, kind: "loop" }]);
});

test("der ganze Vorgang ohne Stufen sind alle Szenen, und ein leerer hat ein leeres Bild", () => {
  const klaenge = [{ bild: 1, name: "tor" }];
  const film = reel(scenes([], [part(0, 2, { klaenge }), part(5, 2, { klaenge })]), 8);
  assert.deepEqual([film.frames, film.sounds], [[0, 1, 5, 6], [{ bild: 1, name: "tor" }, { bild: 3, name: "tor" }]]);
  assert.deepEqual(reel(scenes([stage(0), stage(0.5)]), 8).frames, [null]);
});

test("eine Stufe ohne Schleife bleibt stehen, eine ganz leere zeigt nichts", () => {
  const run = course(scenes([stage(0), stage(0.5, { einstieg: part(3, 4, { zustand: 2 }) })]), 8);
  assert.deepEqual([run.now.frames, run.now.states], [[null], [null]]);
  run.goTo(0.5);
  run.next();
  assert.deepEqual([run.now.frames, run.now.states], [[6], [2]]);
});

test("Klänge sind bei ihrem Bild fällig, auch wenn eines übersprungen wird", () => {
  const now = { sounds: [{ bild: 0, name: "tor" }, { bild: 3, name: "kran" }, { bild: 3, name: "ruf" }] };
  assert.deepEqual([due(now, -1, 0), due(now, 0, 2), due(now, 1, 4), due(now, 3, Infinity)], [["tor"], [], ["kran", "ruf"], []]);
});

test("ein Klang heißt wie seine Datei oder wie seine Varianten", () => {
  const file = (name) => ({ id: name, name });
  const groups = [{ eintraege: [{ name: "tor", art: "bild", dateien: [file("tor.png")] }] }, { eintraege: [{ name: "Tor", art: "klang", dateien: [file("Tor_1.ogg"), file("Tor_2.ogg")] }, { name: "kran", art: "klang", dateien: [file("kran.v2.wav")] }] }];
  const found = ["tor", "tor_2", "sounds/TOR_2.ogg", "kran.v2", "fehlt"].map((name) => soundFile(groups, name)?.name);
  assert.deepEqual(found, ["Tor_1.ogg", "Tor_2.ogg", "Tor_2.ogg", "kran.v2.wav", undefined]);
});

test("Ruhe, Bau und Arbeit stehen beisammen, wenn es mehr als eines gibt", () => {
  const entry = (id, name, more = {}) => ({ id, name, art: "sprite", ordner: "werk", dateien: [{ name: `${name}.png` }], ...more });
  const [rest, work, build] = [entry("1", "Werk", { art: "bild" }), entry("2", "werk_work"), entry("3", "werk_build")];
  const groups = [{ eintraege: [] }, { eintraege: [work, entry("4", "werk", { art: "klang" }), entry("5", "werk", { ordner: "alt" }), rest, build, entry("6", "kran")] }];
  for (const each of [rest, work, build]) assert.deepEqual(family(groups, each).map(({ entry: id, words }) => [id, words]), [["1", "Ruhe"], ["3", "Bau"], ["2", "Arbeit"]]);
  assert.deepEqual(family(groups, groups[1].eintraege[5]), []);
  assert.deepEqual(family([], rest), []);
});

test("wie Szenen heißen", () => {
  const all = choices({ leerlauf: [part(0)], stufen: [stage(0, { szenen: [part(0)] }), stage(0.5, { schleifen: [part(0), part(1)], einlagen: [part(2)] })] });
  assert.deepEqual(all.map(choiceName), ["Leerlauf 1", "Leerlauf, Szene 1", "Stufe 1, andere Schleife 1", "Stufe 1, Einlage 1"]);
  assert.deepEqual(["intro", "loop", "gag"].map((kind) => runningName({ kind, stage: 2 })), ["Stufe 2, Einstieg", "Stufe 2", "Stufe 2, Einlage"]);
});
