import assert from "node:assert/strict";
import { test } from "node:test";

import { entryPreview } from "../../src/officorama/buero/adapters/static/media.mjs";
import { layersOf } from "../../src/officorama/buero/adapters/static/sheets.mjs";
import {
  advanced, axisName, besideScenes, cellsOf, frameAt, fromSheet, kept, movements, onSheet, pace, parts, previews, REST, sheetName, sliders, spread, stack, stageOf, stepped, tileStage, turned, usable, valueOf,
} from "../../src/officorama/buero/adapters/static/sprites.mjs";

const sheet = (name, more = {}) => ({
  name, grund: null, ebenen: { color: `${name}-c`, shadow: null, team: null, glow: null }, zelle: [10, 20], fuss: [5, 18], achsen: [], ablauf: null, bilder: [[[0, 0, 10, 20, 0, 0]]], darueber: false, szenen: null, ...more,
});
const flow = (count, fps, schleife = true) => ({ bilder: Array.from({ length: count }, (_, index) => index), fps, schleife });
const shadow = { color: "c", shadow: "s", team: null, glow: null };
const names = (sheets) => sheets.map(({ name }) => name);

/** Welche Bilder in dieser Zeit zu sehen sind, gemalt wie auf einem Bildschirm mit 60 Bildern je Sekunde. */
function played(ablauf, seconds, speed = 1) {
  const seen = [0];
  let at = 0;
  for (let step = 0; step < Math.round(seconds * 60); step += 1) {
    at = advanced(at, 1 / 60, ablauf, speed);
    if (frameAt(at, ablauf) !== seen.at(-1)) seen.push(frameAt(at, ablauf));
  }
  return seen;
}

test("eine Bewegung läuft in ihrer Geschwindigkeit, in Schleife", () => {
  assert.deepEqual(played(flow(4, 8), 0.45), [0, 1, 2, 3]);
  assert.deepEqual(played(flow(4, 8), 0.95), [0, 1, 2, 3, 0, 1, 2, 3]);
  // Doppelt so viele Bilder je Sekunde oder doppelte Geschwindigkeit ist dasselbe.
  assert.deepEqual(played(flow(4, 16), 0.45), played(flow(4, 8), 0.45, 2));
  assert.deepEqual(played(flow(4, 8), 0.95, 0.25), [0, 1]);
  assert.equal(played(flow(8, 17), 0.99).length, 17);
});

test("was einmal läuft, wartet auf dem letzten Bild und beginnt dann neu", () => {
  const die = flow(4, 10, false);
  assert.deepEqual(played(die, 0.4 + REST - 0.05), [0, 1, 2, 3]);
  assert.deepEqual(played(die, 0.4 + REST + 0.05), [0, 1, 2, 3, 0]);
});

test("nach einer langen Pause springt nichts weit", () => {
  assert.equal(frameAt(advanced(0, 3600, flow(100, 10)), flow(100, 10)), 2);
});

test("ein Bild vor und zurück, am Ende von vorn, auch aus der Wartezeit", () => {
  const die = flow(4, 10, false);
  assert.equal(stepped(0, -1, die), 3);
  assert.equal(stepped(3, 1, die), 0);
  assert.equal(stepped(1.7, 1, die), 2);
  assert.equal(stepped(9.5, -1, die), 2);
});

test("eine ganze Figur ersetzt den Rumpf, eine Drehscheibe liegt darüber, der Turm bleibt", () => {
  const sprite = { boegen: [sheet("body"), sheet("turret"), sheet("drive", { ablauf: flow(2, 8), ebenen: shadow }), sheet("spin", { ablauf: flow(2, 8) }), sheet("work", { grund: "geht nicht" })] };
  assert.deepEqual(names(usable(sprite)), ["body", "turret", "drive", "spin"]);
  assert.deepEqual([names(parts(sprite)), names(movements(sprite))], [["body", "turret"], ["drive", "spin"]]);
  const [drive, spin] = movements(sprite);
  assert.deepEqual(names(stack(sprite, null)), ["body", "turret"]);
  assert.deepEqual(names(stack(sprite, drive)), ["drive", "turret"]);
  assert.deepEqual(names(stack(sprite, spin)), ["body", "spin", "turret"]);
  // Der Nutzer weiß es besser.
  assert.deepEqual(names(stack(sprite, drive, { body: true, turret: false })), ["body", "drive"]);
  assert.deepEqual(names(stack({ boegen: [drive] }, drive)), ["drive"]);
});

test("der Fußpunkt liegt für alle Bögen an derselben Stelle", () => {
  const [walk, die] = [sheet("walk", { ablauf: flow(2, 8) }), sheet("die", { zelle: [40, 24], fuss: [20, 20], ablauf: flow(2, 8) })];
  assert.deepEqual(stageOf([walk, die]), { size: [40, 24], foot: [20, 20] });
  assert.deepEqual(stageOf([walk]), { size: [10, 20], foot: [5, 18] });
  // Eine Kachel spielt nur die erste Bewegung: Die anderen machen sie nicht kleiner.
  assert.deepEqual(tileStage({ boegen: [walk, die] }).size, [10, 20]);
});

test("je Achse ein Regler, für mehrere Bögen derselbe", () => {
  const body = sheet("body", { achsen: [{ name: "direction", bilder: Array.from({ length: 32 }, (_, index) => index) }] });
  const turret = sheet("turret", { achsen: [{ name: "direction", bilder: Array.from({ length: 16 }, (_, index) => index) }, { name: "zauber", bilder: [0, 16] }] });
  assert.deepEqual(sliders([body, turret]), [{ name: "direction", count: 32 }, { name: "zauber", count: 2 }]);
  // Beide sehen in dieselbe Richtung.
  const values = { direction: kept("direction", 12, 32), zauber: kept("zauber", 1, 2) };
  assert.equal(valueOf(values, "direction", 32), 12);
  assert.equal(valueOf(values, "direction", 16), 6);
  assert.equal(valueOf({ direction: 0.99 }, "direction", 16), 0);
  assert.equal(valueOf(values, "zauber", 1), 0);
  assert.equal(valueOf({}, "goods", 4), 0);
});

test("welche Ausschnitte zu sehen sind", () => {
  const bilder = Array.from({ length: 6 }, (_, index) => [[index, 0, 1, 1, 0, 0]]);
  bilder[4] = [];
  bilder[5] = [[5, 0, 1, 1, 0, 0], [6, 0, 1, 1, 0, 0]];
  const walk = sheet("walk", { achsen: [{ name: "direction", bilder: [0, 3] }], ablauf: flow(3, 8), bilder });
  const first = (...asked) => cellsOf(walk, ...asked).map(([x]) => x);
  assert.deepEqual(first({}, 2), [2]);
  assert.deepEqual(first({ direction: 0.5 }, 0), [3]);
  // Nichts zu zeichnen, und ein Bild aus zwei Stücken.
  assert.deepEqual([first({ direction: 0.5 }, 1), first({ direction: 0.5 }, 2)], [[], [5, 6]]);
  // Ein halb voller Bogen: Dazu gibt es kein Bild. Ohne Zustand ist die Ebene aus.
  assert.deepEqual(cellsOf({ ...walk, bilder: bilder.slice(0, 4) }, { direction: 0.5 }, 2), []);
  assert.deepEqual([first({}, null), first({}, 9)], [[], []]);
});

test("eine Szene liegt über dem ruhenden Gebäude und über dem, was schon fest steht", () => {
  const states = sheet("", { zelle: [60, 10], fuss: [30, 5], ablauf: flow(2, 8) });
  const szenen = { leerlauf: [], stufen: [], zustaende: states };
  const sprite = { boegen: [sheet("idle"), sheet("mast"), sheet("work", { ablauf: flow(2, 8), ebenen: shadow, darueber: true, szenen }), sheet("unload", { ablauf: flow(2, 8), darueber: true })] };
  const [work, unload] = movements(sprite);
  assert.deepEqual(stack(sprite, work), [sprite.boegen[0], states, work, sprite.boegen[1]]);
  assert.deepEqual(stack(sprite, work, { unload: true, idle: false }), [unload, states, work, sprite.boegen[1]]);
  assert.deepEqual([besideScenes(sprite, work), besideScenes(sprite, unload), besideScenes(sprite, null)], [[unload], [], []]);
  // Auch die Zustände müssen auf die Fläche passen.
  assert.deepEqual(stageOf([work]), { size: [60, 23], foot: [30, 18] });
});

test("Ziehen dreht im Kreis", () => {
  assert.equal(turned(0, 120), 0.25);
  assert.equal(turned(0, -120), 0.75);
  assert.equal(turned(0.75, 240), 0.25);
});

test("alle Richtungen passen in die Fläche, und große werden kleiner gemalt", () => {
  assert.deepEqual(spread(8, [50, 50], [900, 60]), { columns: 8, rows: 1, scale: 1 });
  assert.deepEqual(spread(8, [50, 50], [600, 300]), { columns: 4, rows: 2, scale: 1 });
  const { columns, rows, scale } = spread(32, [484, 362], [900, 300]);
  assert.ok(columns * rows >= 32);
  assert.ok(columns * 484 * scale * rows * 362 * scale <= 3_000_001);
});

test("Leuchten lädt nur, wer es sieht", () => {
  const ebenen = { color: "c", shadow: null, team: "t", glow: "g" };
  assert.deepEqual(layersOf({ ebenen }, false), ["c", "t"]);
  assert.deepEqual(layersOf({ ebenen }, true), ["c", "t", "g"]);
  assert.deepEqual(layersOf({ ebenen: { ...ebenen, color: null, team: null } }, false), ["g"]);
});

test("Vorschaubögen liegen im selben Ordner und nennen bei mehreren Sprites seinen Namen", () => {
  const entry = (id, name, art, ordner) => ({ id, name, art, ordner, dateien: [{ name: `${name}.png` }] });
  const lkw = entry("1", "lkw", "sprite", "lkw");
  const group = (...eintraege) => [{ eintraege: [entry("0", "preview", "bild", "")] }, { eintraege }];
  const own = [lkw, entry("2", "preview_alt", "bild", "lkw"), entry("3", "preview", "bild", "boot"), entry("4", "skizze", "bild", "lkw")];
  assert.deepEqual(previews(group(...own), lkw).map(({ id }) => id), ["2"]);
  const several = [lkw, entry("5", "boot", "sprite", "lkw"), entry("6", "preview_boot", "bild", "lkw"), entry("7", "preview_LKW", "bild", "lkw")];
  assert.deepEqual(previews(group(...several), lkw).map(({ id }) => id), ["7"]);
  assert.deepEqual(previews([], lkw), []);
});

test("Namen aus der JSON, bekannte auf Deutsch, unbekannte wie sie sind", () => {
  assert.deepEqual(["walk", "fire", "die", "tanzen", "constructor"].map(sheetName), ["Gehen", "Feuern", "Sterben", "tanzen", "constructor"]);
  assert.deepEqual(["direction", "low_side", "zauber"].map(axisName), ["Richtung", "Niedrige Seite", "zauber"]);
  assert.equal(pace(flow(8, 17)), "8 Bilder, 17 je Sekunde");
  assert.equal(pace(flow(2, 7.5)), "2 Bilder, 7,5 je Sekunde");
});

test("das Vorschaubild eines Sprites ist zusammengesetzt und ändert sich mit seiner JSON", () => {
  const datei = { id: "d", name: "a.png", geaendert: "x" };
  assert.equal(entryPreview("b", { id: "e", art: "bild", dateien: [datei] }), "/api/bueros/b/mediathek/dateien/d/vorschau?v=x");
  const before = entryPreview("b", { id: "e", art: "sprite", geaendert: "1", beschrieben: "2", dateien: [datei] });
  assert.match(before, /\/eintraege\/e\/vorschau\?v=/);
  assert.notEqual(before, entryPreview("b", { id: "e", art: "sprite", geaendert: "1", beschrieben: "3", dateien: [datei] }));
});

test("ein Klick auf die Figur trifft den Punkt in der Datei ihres Bogens", () => {
  const second = sheet("rumpf", { achsen: [{ name: "facing", bilder: [0, 1] }], bilder: [[[0, 0, 10, 20, 0, 0]], [[40, 60, 8, 16, 1, 2]]] });
  // Der Fußpunkt liegt bei 105, 118, die Zelle also ab 100, 100 und ihr beschnittenes Bild ab 101, 102.
  assert.deepEqual(onSheet(second, { facing: 1 }, 0, [105, 118], [103.7, 105.2]), [42, 63]);
  assert.deepEqual(onSheet(second, { facing: 1 }, 0, [105, 118], [0, 500]), [40, 75], "daneben zählt der nächste Rand");
  assert.equal(onSheet(sheet("leer", { bilder: [[]] }), {}, 0, [5, 18], [1, 1]), null);
});

test("eine Stelle aus der Datei liegt wieder dort, wo der Nutzer hinklickte, und nur in diesem Bild des Bogens", () => {
  const second = sheet("rumpf", { achsen: [{ name: "facing", bilder: [0, 1] }], bilder: [[[0, 0, 10, 20, 0, 0]], [[40, 60, 8, 16, 1, 2]]] });
  const point = onSheet(second, { facing: 1 }, 0, [105, 118], [103.7, 105.2]);
  assert.deepEqual(fromSheet(second, { facing: 1 }, 0, [105, 118], point), [103.5, 105.5]);
  assert.equal(fromSheet(second, { facing: 0 }, 0, [105, 118], point), null);
});

test("bei einem Bild aus Stücken zählt das oberste Stück unter dem Klick, sonst das nächste", () => {
  const crane = sheet("work", { bilder: [[[0, 0, 10, 20, 0, 0], [40, 60, 4, 4, 2, 3]]] });
  // Die Zelle beginnt bei 100, 100; der Ausleger liegt darin ab 2, 3 und verdeckt dort den Turm.
  assert.deepEqual(onSheet(crane, {}, 0, [105, 118], [103.5, 104.5]), [41, 61]);
  assert.deepEqual(onSheet(crane, {}, 0, [105, 118], [108.5, 119.5]), [8, 19], "neben dem Ausleger der Turm");
  assert.deepEqual(onSheet(crane, {}, 0, [105, 118], [130, 119.5]), [9, 19], "neben allen der nächste Rand");
  assert.deepEqual(fromSheet(crane, {}, 0, [105, 118], [41, 61]), [103.5, 104.5]);
  assert.equal(fromSheet(crane, {}, 0, [105, 118], [30, 30]), null, "diese Stelle ist gerade nicht zu sehen");
});
