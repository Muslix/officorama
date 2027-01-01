import assert from "node:assert/strict";
import { test } from "node:test";

import { beside, committed, contents, dimensions, first, fitted, FRESH, hasPicture, isPicture, liesAs, moved, namesItsSize, neighbour, note, overview, partName, pictureAddress, previewAddress, Shelves, unexplained, waysOut, wholePath, zoomed } from "../../src/officorama/buero/adapters/static/media.mjs";

const file = (name, more = {}) => ({ id: name, name, bogen: name.replace(/\..*/, ""), ebene: null, variante: null, groesse: 1000, geaendert: "2026-12-28T10:00:00+01:00", ...more });
const entry = (name, art, more = {}) => ({ id: name, name, art, ordner: "", groesse: 1000, geaendert: "2026-12-28T10:00:00+01:00", dateien: [file(`${name}.png`)], ...more });
const at = (hour, more = {}) => ({ geaendert: `2026-12-28T${hour}:00:00+01:00`, ...more });
const list = {
  gruppen: [
    { id: "g1", name: "Einheiten", ordner: "assets/units", eintraege: [entry("tank", "sprite", at("08", { groesse: 10 })), entry("walker", "bild", at("12", { groesse: 900 }))] },
    { id: "g2", name: "klaenge", ordner: "klaenge", eintraege: [entry("alarm", "klang", at("11", { groesse: 50, ordner: "hafen" }))] },
    { id: "g3", name: "filme", ordner: "filme", eintraege: [entry("trailer", "film", at("09", { groesse: 5000, dateien: [file("trailer_final.webm")] }))] },
  ],
};
const wish = { group: null, words: "", kind: "alles", sort: "name" };
const names = ({ sections }) => sections.map(({ id, entries }) => [id, ...entries.map(({ name }) => name)]);

test("im Tooltip des Regals steht nur, was es gibt, in Ein- und Mehrzahl", () => {
  assert.equal(contents({ bilder: 312, klaenge: 60, filme: 0 }), "312 Bilder, 60 Klänge");
  assert.equal(contents({ bilder: 1, klaenge: 1, filme: 1 }), "1 Bild, 1 Klang, 1 Film");
  assert.equal(contents({ bilder: 0, klaenge: 0, filme: 0 }), "");
});

test("nie committet ist nur, was Git als neu kennt; ohne Git steht dazu nichts da", () => {
  const office = { personen: [{ id: "p1", name: "Grafik" }] };
  const now = "2026-12-28T14:00:00+01:00";
  assert.equal(committed(office, { commit: null, uncommittet: false }, now), "");
  assert.equal(committed(office, { commit: null, uncommittet: true }, now), "noch nie");
  const commit = { titel: "Rover fährt", zeit: "2026-12-28T10:00:00+01:00", person: "p1", rolle: null };
  assert.match(committed(office, { commit, uncommittet: true }, now), /Rover fährt.*Grafik/);
});

test("eine geänderte Datei hat eine neue Adresse, und ein SVG ist seine eigene Vorschau", () => {
  const one = file("a b.png");
  assert.match(previewAddress("x/y", one), /^\/api\/bueros\/x%2Fy\/mediathek\/dateien\/a%20b\.png\/vorschau\?v=/);
  assert.notEqual(previewAddress("x", one), previewAddress("x", { ...one, geaendert: "2026-12-28T10:00:01+01:00" }));
  const drawing = file("logo.SVG");
  assert.equal(previewAddress("x", drawing), pictureAddress("x", drawing));
});

test("die Übersicht zeigt alle Gruppen, eine davon oder nur eine Art, und zählt überall die Treffer", () => {
  assert.deepEqual(names(overview(list, wish)), [["g1", "tank", "walker"], ["g2", "alarm"], ["g3", "trailer"]]);
  assert.deepEqual(names(overview(list, { ...wish, group: "g2" })), [["g2", "alarm"]]);
  const pictures = overview(list, { ...wish, kind: "bild", group: "g2" });
  assert.deepEqual(names(pictures), [], "ein Sprite ist auch ein Bild, ein Klang nicht");
  assert.deepEqual([pictures.count, ...pictures.groups.map(({ count }) => count)], [2, 2, 0, 0]);
  assert.deepEqual(names(overview(list, { ...wish, kind: "film" })), [["g3", "trailer"]]);
  assert.deepEqual(["bild", "sprite", "klang", "film"].map((art) => isPicture({ art })), [true, true, false, false]);
});

test("ein bewegtes WebP zählt als Film, hat aber ein Vorschaubild und liegt wie ein Bild", () => {
  const moving = entry("kranhaus", "film", { dateien: [file("kranhaus.webp")] });
  const [{ eintraege: [sprite] }, { eintraege: [sound] }, { eintraege: [film] }] = list.gruppen;
  assert.deepEqual([moving, sprite, sound, film].map(hasPicture), [true, true, false, false]);
  assert.deepEqual([moving, sprite, sound, film].map(liesAs), ["bild", "sprite", "klang", "film"]);
  assert.deepEqual(names(overview({ gruppen: [{ id: "g", name: "", ordner: "", eintraege: [moving, film] }] }, { ...wish, kind: "film" })), [["g", "kranhaus", "trailer"]]);
});

test("ist nichts zu sehen, steht da, was es ohne den Filter gäbe", () => {
  const ways = (more) => waysOut(list, { ...wish, news: null, ...more }).map(({ id, contents }) => [id, contents]);
  assert.deepEqual(ways({ group: "g1", kind: "film" }), [["kind", "2 Bilder"]]);
  assert.deepEqual(ways({ group: "g1", words: "alarm" }), [["words", "2 Bilder"]]);
  assert.deepEqual(ways({ group: "g3", news: new Set() }), [["news", "1 Film"]]);
  assert.deepEqual(ways({ words: "nirgends" }), [["words", "2 Bilder, 1 Klang, 1 Film"]]);
  assert.deepEqual(ways({ group: "g1", kind: "film", words: "tank" }), [["kind", "1 Bild"]], "nur was allein hilft");
  assert.deepEqual(ways({ group: "g1", kind: "film", words: "alarm" }), [["all", "2 Bilder"]], "hilft keiner allein, dann alle");
  assert.deepEqual(waysOut(list, { ...wish, group: "g1", kind: "film", words: "alarm" })[0].lift, { kind: "alles", words: "" });
});

test("in einer leeren Gruppe hilft auch das Aufheben nicht", () => {
  const empty = { gruppen: [{ id: "g", name: "neu", ordner: "neu", eintraege: [] }] };
  assert.deepEqual(waysOut(empty, { ...wish, kind: "film" }), []);
  assert.deepEqual(waysOut(empty, { ...wish, kind: "film", words: "a" }), []);
  assert.deepEqual(waysOut(list, wish), []);
});

test("gesucht wird in Name, Gruppe, Ordner und Datei, jedes Wort muss passen", () => {
  const found = (words) => names(overview(list, { ...wish, words })).flatMap(([, ...rest]) => rest);
  assert.deepEqual(found(" TANK "), ["tank"]);
  assert.deepEqual(found("einheiten"), ["tank", "walker"]);
  assert.deepEqual(found("units wal"), ["walker"]);
  assert.deepEqual(found("hafen"), ["alarm"]);
  assert.deepEqual(found("final"), ["trailer"]);
  assert.deepEqual(found("tank alarm"), []);
});

test("nach Zeit oder Größe steht vorn, was das Neueste oder Größte hat, und die Liste selbst bleibt, wie sie war", () => {
  const before = JSON.stringify(list);
  assert.deepEqual(names(overview(list, { ...wish, sort: "neueste" })), [["g1", "walker", "tank"], ["g2", "alarm"], ["g3", "trailer"]]);
  assert.deepEqual(names(overview(list, { ...wish, sort: "groesste" })), [["g3", "trailer"], ["g1", "walker", "tank"], ["g2", "alarm"]]);
  assert.equal(JSON.stringify(list), before);
});

test("gezeigt werden erst einmal nur die ersten", () => {
  const { sections } = overview(list, wish);
  assert.deepEqual(names({ sections: first(sections, 3) }), [["g1", "tank", "walker"], ["g2", "alarm"]]);
  assert.deepEqual(names({ sections: first(sections, 1) }), [["g1", "tank"]]);
  assert.deepEqual(names({ sections: first(sections, 99) }), names({ sections }));
});

test("unter dem Namen steht die Größe oder, wie viele Dateien es sind", () => {
  assert.equal(note(entry("a", "bild", { groesse: 2048 })).replace("\u00a0", " "), "2 KB");
  assert.equal(note(entry("a", "bild", { dateien: [file("a_1.png"), file("a_2.png")] })), "2 Dateien");
});

test("eine Datei heißt nach dem, was sie von den anderen unterscheidet", () => {
  const parts = (art, name, files) => files.map((each) => partName({ art, name, dateien: files }, each));
  assert.deepEqual(parts("sprite", "tank", [file("body_color.png", { bogen: "body", ebene: "color" }), file("tower.png")]), ["body, color", "tower"]);
  assert.deepEqual(parts("bild", "cannon", [1, 2].map((variante) => file(`cannon_${variante}.png`, { bogen: "cannon", variante }))), ["Variante 1", "Variante 2"]);
  assert.deepEqual(parts("bild", "kiste", [file("kiste.png"), file("kiste_shadow.png", { bogen: "kiste", ebene: "shadow" })]), ["kiste.png", "shadow"]);
  const twins = ["tank.png", "tank.webp"].map((name) => file(name, { bogen: "tank" }));
  assert.deepEqual(parts("sprite", "tank", twins), ["tank.png", "tank.webp"], "gleiche Worte helfen nicht");
});

test("der kopierte Pfad ist einer, den der Explorer versteht", () => {
  assert.equal(wholePath("E:\\Projekte\\Mein Hafen", "assets/a b.png"), "E:\\Projekte\\Mein Hafen\\assets\\a b.png");
  assert.equal(wholePath("E:\\", "a.png"), "E:\\a.png");
  assert.equal(wholePath("E:\\Projekte", "D:/Filme/a.webm"), "D:\\Filme\\a.webm", "ein dazugenommener Ordner nennt sich ganz");
  assert.equal(wholePath("\\\\nas\\kunst", "a/b.png"), "\\\\nas\\kunst\\a\\b.png");
  assert.equal(wholePath("/home/hafen/", "a/b.png"), "/home/hafen/a/b.png");
});

test("ohne Maße steht da nichts", () => {
  assert.equal(dimensions(512, 256), "512 × 256 Pixel");
  for (const [width, height] of [[null, null], [undefined, 3], [0, 0]]) assert.equal(dimensions(width, height), "");
});

test("ein SVG hat nur Maße, wenn es sie selbst nennt", () => {
  const named = (attributes, before = "") => namesItsSize(`${before}<svg xmlns="http://www.w3.org/2000/svg" ${attributes}><rect width="9" height="9"/></svg>`);
  assert.equal(named('width="64" height="32"'), true);
  assert.equal(named("width='2.5cm'\n height = '40px'", '<?xml version="1.0"?>\n'), true);
  assert.equal(named('width="64" viewBox="0 0 10 20"'), true, "die zweite Seite folgt aus dem Verhältnis");
  assert.equal(named('viewBox="0 0 24 24"'), false);
  assert.equal(named('width="100%" height="100%" viewBox="0 0 24 24"'), false);
  assert.equal(named('width="64"'), false);
  assert.equal(named('stroke-width="2" line-height="3"'), false);
  assert.equal(named('viewBox="0 0 9 9"', '<!-- <svg width="1" height="1"> -->'), false);
  assert.equal(namesItsSize(""), false);
});

test("ein großes Bild passt ganz hinein, ein kleines wächst, aber nicht beliebig", () => {
  assert.deepEqual(fitted([1000, 500], [500, 500]), { scale: 0.5, x: 0, y: 0, fits: true });
  assert.equal(fitted([200, 100], [400, 400]).scale, 2);
  assert.equal(fitted([16, 16], [900, 900]).scale, 6);
});

test("beim Zoomen bleibt unter der Maus, was dort war", () => {
  const [size, field, point] = [[1000, 1000], [500, 500], [100, -50]];
  const before = { scale: 1, x: 0, y: 0, fits: false };
  const after = zoomed(before, 2, size, field, point);
  const under = ({ scale, x, y }) => [(point[0] - x) / scale, (point[1] - y) / scale];
  assert.deepEqual(under(after), under(before));
  assert.equal(after.fits, false);
});

test("der Zoom hat Grenzen, und ein Bild lässt sich nur bis zu seinem Rand schieben", () => {
  const [size, field] = [[1000, 400], [500, 500]];
  const place = { scale: 1, x: 0, y: 0, fits: false };
  assert.equal(zoomed(place, 1e9, size, field).scale, 40);
  assert.equal(zoomed(place, 1e-9, size, field).scale, 0.02);
  assert.deepEqual(moved(place, [9999, 9999], size, field), { ...place, x: 250, y: 0 });
  assert.deepEqual(moved(place, [-9999, 0], size, field), { ...place, x: -250 });
  assert.equal(zoomed({ ...place, x: 250 }, 0.5, size, field).x, 0, "ganz zu sehen liegt es wieder in der Mitte");
});

test("Blättern geht im Kreis; ist der Eintrag weg, beginnt es vorn", () => {
  const all = ["a", "b", "c"].map((id) => ({ id }));
  assert.equal(beside(all, "a", 1).id, "b");
  assert.equal(beside(all, "c", 1).id, "a");
  assert.equal(beside(all, "a", -1).id, "c");
  assert.equal(beside(all, "weg", 1).id, "a");
  assert.equal(beside([], "weg", 1), null);
});

test("mit den Pfeiltasten geht es über die Kacheln, auch von einer Gruppe in die nächste", () => {
  // Zwei Reihen zu drei und eine zu zwei Kacheln.
  const places = [[0, 0], [100, 0], [200, 0], [0, 50], [0, 120], [100, 120]].map(([left, top]) => ({ left, top }));
  const go = (from, key) => neighbour(places, from, key);
  assert.deepEqual([go(0, "ArrowRight"), go(5, "ArrowRight"), go(0, "ArrowLeft"), go(3, "ArrowLeft")], [1, 5, 0, 2]);
  assert.deepEqual([go(2, "ArrowDown"), go(3, "ArrowDown"), go(5, "ArrowDown")], [3, 4, 5]);
  assert.deepEqual([go(5, "ArrowUp"), go(3, "ArrowUp"), go(1, "ArrowUp")], [3, 0, 1]);
  assert.deepEqual([go(3, "Home"), go(3, "End")], [0, 5]);
});

/** Eine Welt, in der `answer` die nächste Antwort ist und kaputte Bilder „kaputt“ heißen. */
function world(answer) {
  const seen = { answer, asked: [], loaded: [], changes: 0, time: 0 };
  const shelves = new Shelves({
    ask: async (office) => (seen.asked.push(office), seen.answer),
    load: async (address) => (seen.loaded.push(address), address.includes("kaputt") ? null : { address }),
    now: () => seen.time,
    changed: () => (seen.changes += 1),
  });
  return { seen, shelves };
}
const glance = (...pictures) => ({ bilder: pictures.length, klaenge: 0, filme: 0, neueste: pictures.map((name) => ({ id: name, name, datei: file(`${name}.png`) })) });

test("das Regal fragt höchstens alle fünf Minuten und lädt nur neue Bilder", async () => {
  const { seen, shelves } = world(glance("a", "b"));
  assert.equal(shelves.of("hafen"), null);
  await Promise.all([shelves.look("hafen"), shelves.look("hafen")]);
  assert.deepEqual([seen.asked.length, seen.loaded.length, seen.changes], [1, 2, 1]);
  const shelf = shelves.of("hafen");
  assert.equal(shelf.title, "Mediathek: 2 Bilder");
  assert.deepEqual(shelf.newest.map(({ id, title }) => [id, title]), [["a", "Neu: a"], ["b", "Neu: b"]]);

  seen.time = FRESH - 1;
  await shelves.look("hafen");
  assert.equal(seen.asked.length, 1);
  seen.time = FRESH;
  seen.answer = glance("c", "a");
  await shelves.look("hafen");
  assert.deepEqual([seen.asked.length, seen.loaded.length], [2, 3]);
  assert.equal(shelves.of("hafen").newest[1].picture, shelf.newest[0].picture, "dasselbe Bild wird nicht neu gezeichnet");
});

test("nur mit Klängen steht ein Plattenspieler dabei, und er sagt, wie viele es sind", async () => {
  const { shelves } = world({ ...glance("a"), klaenge: 8 });
  await shelves.look("hafen");
  assert.equal(shelves.of("hafen").sounds, "8 Klänge anhören");
  const still = world(glance("a"));
  await still.shelves.look("hafen");
  assert.equal(still.shelves.of("hafen").sounds, "");
});

test("ein Sprite im Regal wird neu geholt, wenn sich irgendeine seiner Ebenen oder seine JSON ändert", async () => {
  const { seen, shelves } = world(null);
  const rover = (geaendert, beschrieben) => ({ bilder: 1, klaenge: 0, filme: 0, neueste: [{ id: "r", name: "rover", art: "sprite", geaendert, beschrieben, datei: file("body_color.png") }] });
  for (const [round, answer] of [rover("1", "1"), rover("1", "1"), rover("2", "1"), rover("2", "2")].entries()) {
    [seen.time, seen.answer] = [round * FRESH, answer];
    await shelves.look("hafen");
  }
  assert.equal(seen.loaded.length, 3);
});

test("Ebenen ohne JSON brauchen eine Erklärung, ein gewöhnliches Bild nicht", () => {
  const layered = (...layers) => layers.map((ebene, index) => file(`${index}.png`, { ebene }));
  assert.equal(unexplained(entry("haus", "bild", { dateien: layered("color", "shadow") })), true);
  assert.equal(unexplained(entry("haus", "bild", { dateien: layered("color", "color") })), false, "nur Varianten");
  assert.equal(unexplained(entry("haus", "bild", { dateien: layered(null, "color") })), false);
  assert.equal(unexplained(entry("haus", "bild")), false);
  assert.equal(unexplained(entry("haus", "sprite", { beschreibung: "j", dateien: layered("color", "shadow") })), false);
});

test("nach einem Besuch in der Mediathek fragt es gleich wieder, für jedes Büro einzeln", async () => {
  const { seen, shelves } = world(glance("a"));
  shelves.forget("hafen");
  await shelves.look("hafen");
  await shelves.look("turm");
  shelves.forget("hafen");
  await shelves.look("hafen");
  await shelves.look("turm");
  assert.deepEqual(seen.asked, ["hafen", "turm", "hafen"]);
});

test("ein beschädigtes Bild bekommt keinen Rahmen, und ohne Antwort bleibt, was da stand", async () => {
  const { seen, shelves } = world(glance("kaputt", "a"));
  await shelves.look("hafen");
  assert.deepEqual(shelves.of("hafen").newest.map(({ id }) => id), ["a"]);
  seen.time = FRESH;
  seen.answer = null;
  await shelves.look("hafen");
  assert.equal(shelves.of("hafen").newest.length, 1);
  assert.equal(seen.changes, 1);
});

test("ein leeres Regal ist nur ein Regal", async () => {
  const { shelves } = world(glance());
  await shelves.look("verein");
  assert.equal(shelves.of("verein"), null);
});
