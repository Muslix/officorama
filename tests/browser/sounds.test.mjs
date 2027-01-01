import assert from "node:assert/strict";
import { test } from "node:test";

import { overview } from "../../src/officorama/buero/adapters/static/media.mjs";
import { byFamily, hindrance, LARGEST, nextTrack, peaksOf, played, tooLarge, trackOf, variantName, waveform } from "../../src/officorama/buero/adapters/static/sounds.mjs";

const file = (name, variante = null) => ({ id: name, name, variante, groesse: 1000 });
const sound = (name, ...variants) => ({ id: name, name, art: "klang", ordner: "", groesse: 1000, geaendert: "2026-12-28T10:00:00+01:00", dateien: variants.length ? variants.map((each) => file(`${name}_${each}.ogg`, each)) : [file(`${name}.ogg`)] });
const names = (sections) => sections.map(({ name, entries }) => [name, ...entries.map((entry) => entry.name)]);

test("Musik, Schleifen und Oberfläche stehen vorn, dann gleiche Stämme, und was allein bliebe, am Ende", () => {
  const all = ["tank_fire", "zisch", "ui_klick", "music_menu", "alarm", "loop_wind", "tank_die", "mg_reload", "mg", "music_battle"].map((name) => sound(name));
  assert.deepEqual(names(byFamily(all, all)), [
    ["Musik", "music_battle", "music_menu"],
    ["Schleifen", "loop_wind"],
    ["Oberfläche", "ui_klick"],
    ["mg", "mg", "mg_reload"],
    ["tank", "tank_die", "tank_fire"],
    ["Einzelne", "alarm", "zisch"],
  ]);
});

test("der Stamm ist das erste Wort, egal wie es geschrieben ist, und nie nur sein Anfang", () => {
  const all = ["Tank Motor", "tank2_hupe", "tanker", "musical", "42", "7_auf"].map((name) => sound(name));
  assert.deepEqual(names(byFamily(all, all)), [["tank", "Tank Motor", "tank2_hupe"], ["Einzelne", "7_auf", "42", "musical", "tanker"]]);
  assert.deepEqual(byFamily([], all), []);
});

test("wer sucht, sieht dieselben Gruppen wie vorher", () => {
  const all = [sound("tank_die"), sound("tank_fire")];
  assert.deepEqual(names(byFamily([all[1]], all)), [["tank", "tank_fire"]]);
});

test("die Übersicht ordnet Klänge nach ihrem Namen, auch über Ordner hinweg, und zählt weiter je Ordner", () => {
  const at = (entry, hour) => ({ ...entry, geaendert: `2026-12-28T${hour}:00:00+01:00` });
  const list = { gruppen: [
    { id: "a", name: "a", ordner: "a", eintraege: [at(sound("ui_auf"), 10), at(sound("music_b"), 12), { ...sound("bild"), art: "bild" }] },
    { id: "b", name: "b", ordner: "b", eintraege: [at(sound("music_a"), 11)] },
  ] };
  const wish = { group: null, words: "", kind: "klang", sort: "name" };
  const found = overview(list, wish);
  assert.deepEqual(names(found.sections), [["Musik", "music_a", "music_b"], ["Oberfläche", "ui_auf"]]);
  assert.deepEqual([found.count, ...found.groups.map(({ count }) => count)], [3, 2, 1]);
  assert.deepEqual(names(overview(list, { ...wish, group: "a" }).sections), [["Musik", "music_b"], ["Oberfläche", "ui_auf"]]);
  assert.deepEqual(names(overview(list, { ...wish, sort: "neueste" }).sections), [["Musik", "music_b", "music_a"], ["Oberfläche", "ui_auf"]]);
});

test("rechts und links geht es durch jede Variante, auf und ab von Eintrag zu Eintrag", () => {
  const entries = [sound("alarm"), sound("mg", 1, 2, 3), sound("tor")];
  const go = (at, key) => nextTrack(entries, at && { entry: entries.find(({ dateien }) => dateien.some(({ id }) => id === at)), file: { id: at } }, key, () => true).file.id;
  assert.equal(go(null, "ArrowRight"), "alarm.ogg");
  assert.deepEqual(["alarm.ogg", "mg_1.ogg", "mg_3.ogg", "tor.ogg"].map((at) => go(at, "ArrowRight")), ["mg_1.ogg", "mg_2.ogg", "tor.ogg", "alarm.ogg"]);
  assert.deepEqual(["alarm.ogg", "mg_1.ogg", "tor.ogg"].map((at) => go(at, "ArrowLeft")), ["tor.ogg", "alarm.ogg", "mg_3.ogg"]);
  assert.deepEqual(["alarm.ogg", "mg_2.ogg", "tor.ogg"].map((at) => go(at, "ArrowDown")), ["mg_1.ogg", "tor.ogg", "alarm.ogg"]);
  assert.deepEqual(["alarm.ogg", "mg_2.ogg", "tor.ogg"].map((at) => go(at, "ArrowUp")), ["tor.ogg", "alarm.ogg", "mg_1.ogg"]);
  const gone = { entry: sound("weg"), file: file("weg.ogg") };
  assert.equal(nextTrack(entries, gone, "ArrowDown", () => true).entry.name, "alarm", "herausgesucht: Es beginnt vorn");
  assert.equal(nextTrack([], null, "ArrowDown", () => true), null);
});

test("eine Zeile spielt die erste Datei, die der Browser kann, und nur sonst die erste", () => {
  const plays = ({ name }) => !name.endsWith(".aiff");
  const tor = { ...sound("tor"), dateien: [file("tor.aiff"), file("tor.ogg"), file("tor.wav")] };
  const funk = { ...sound("funk"), dateien: [file("funk.aiff"), file("funk_2.aiff", 2)] };
  assert.deepEqual([tor, funk].map((entry) => trackOf(entry, plays).file.name), ["tor.ogg", "funk.aiff"]);
  const alarm = sound("alarm");
  const go = (at, key) => nextTrack([alarm, tor], { entry: alarm, file: { id: at } }, key, plays).file.name;
  assert.equal(go("alarm.ogg", "ArrowDown"), "tor.ogg");
  assert.equal(go("alarm.ogg", "ArrowRight"), "tor.aiff", "rechts und links zeigen jede Datei");
});

test("eine Variante heißt nach ihrer Nummer, zwei gleiche nach ihrer Datei", () => {
  const several = sound("mg", 1, 2);
  assert.deepEqual(several.dateien.map((each) => variantName(several, each)), ["1", "2"]);
  const twins = { dateien: [file("tor.ogg"), file("tor.wav"), file("tor_1.ogg", 1), file("tor_1.wav", 1)] };
  assert.deepEqual(twins.dateien.map((each) => variantName(twins, each)), ["tor.ogg", "tor.wav", "tor_1.ogg", "tor_1.wav"]);
});

test("was der Browser nicht kann, sagt, warum", () => {
  const chromium = (type) => (/ogg|mpeg|wav/.test(type) ? "maybe" : "");
  for (const name of ["a.ogg", "a.MP3", "a.b.wav", "a.opus"]) assert.equal(hindrance(file(name), chromium), "", name);
  assert.match(hindrance(file("a.aiff"), chromium), /„aiff“/);
  assert.match(hindrance(file("a.wma"), chromium), /„wma“/);
  assert.notEqual(hindrance(file("ohne"), () => "probably"), "");
});

test("ob ein Klang zu groß ist, sagt seine Dauer, nicht die Größe der Datei", async () => {
  const large = (name, kbits, minutes) => tooLarge({ name, groesse: (kbits * 1000 * 60 * minutes) / 8 }, async () => minutes * 60);
  assert.equal(await large("musik.mp3", 320, 12), false, "beste Qualität macht nur die Datei groß");
  assert.equal(await large("musik.wav", 1536, 17), false);
  assert.equal(await large("musik.wav", 1536, 18), true);
  assert.equal(await large("hoerspiel.ogg", 48, 45), true, "stark gepackt und trotzdem lang");
});

test("nach der Dauer fragt nur, wer sie braucht, und ohne sie wird geschätzt", async () => {
  let asked = 0;
  const unknown = async () => ((asked += 1), null);
  assert.equal(await tooLarge(file("klick.ogg"), unknown), false);
  assert.equal(asked, 0, "ein kurzer Klang beginnt sofort");
  const guess = (name, groesse) => tooLarge({ name, groesse }, unknown);
  assert.deepEqual([await guess("a.wav", LARGEST / 2), await guess("a.wav", LARGEST / 2 + 1)], [false, true]);
  assert.deepEqual([await guess("a.mp3", 12_000_000), await guess("a.ogg", LARGEST / 20)], [false, true]);
  assert.equal(asked, 4);
});

test("die Wellenform zeigt je Abschnitt den lautesten Punkt aller Kanäle", () => {
  const left = Float32Array.of(0, 0.5, 0, 0, 0.25, 0, 0, 0);
  const right = Float32Array.of(0, 0, -0.75, 0, 0, 0, 0, -2);
  assert.deepEqual(peaksOf([left, right], 4), [0.5, 0.75, 0.25, 1]);
  assert.deepEqual(peaksOf([Float32Array.of(0.5, 0.25)], 4), [0.5, 0.5, 0.25, 0.25], "ein ganz kurzer Klang füllt sie auch");
  const path = waveform([0, 1]);
  assert.equal(path.match(/M/g).length, 2);
  assert.ok(path.includes("v2.000"), "ganz laut heißt ganz hoch");
  assert.ok(path.includes("v0.040"), "Stille ist ein Strich");
});

test("kurze Klänge zählen in Zehnteln, lange in Minuten", () => {
  assert.equal(played(0.12, 1.5), "0,1 / 1,5 s");
  assert.equal(played(0, 6), "0,0 / 6,0 s");
  assert.equal(played(12.9, 185), "0:12 / 3:05");
});
