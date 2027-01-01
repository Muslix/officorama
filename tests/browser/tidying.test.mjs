import assert from "node:assert/strict";
import { test } from "node:test";

import { files, kindName, order, reason, remarks, sections, settled } from "../../src/officorama/buero/adapters/static/tidying.mjs";

const HERE = { id: "hafen", sprache: "de" };
const finding = (id, art, more = {}) => ({ id, art, name: id, eintrag: null, dateien: [`${id}.png`], gleich: [], groesse: 2048, ueblich: null, fehlt: [], genannt_in: [], in_ordnung: false, ...more });
const plain = (words) => words.replaceAll("\u00a0", " ");
const why = (each) => plain(reason(each));
const answer = (...befunde) => ({ vollstaendig: true, code: true, befunde });
const lost = finding("funk.ogg", "unvollstaendig", { dateien: [], groesse: 0, fehlt: ["ton/funk.ogg"], genannt_in: ["ton.gd"] });
const twice = finding("kiste", "doppelt", { dateien: ["a/kiste.png", "b/kiste.png"], gleich: [["a/kiste.png", "b/kiste.png"]] });
const large = finding("riese", "gross", { groesse: 2_000_000, ueblich: 40_000 });

test("Funde stehen nach Art, ohne was in Ordnung ist", () => {
  const all = answer(lost, twice, finding("alt", "unbenutzt"), finding("gut", "unbenutzt", { in_ordnung: true }));
  assert.deepEqual(sections(all).map(({ title, findings }) => [title, findings.map(({ id }) => id)]), [["Vermutlich unbenutzt", ["alt"]], ["Doppelt", ["kiste"]], ["Unvollständig", ["funk.ogg"]]]);
  assert.deepEqual(settled(all).map(({ id }) => id), ["gut"]);
  assert.equal(kindName(twice), "Doppelt");
});

test("Jeder Fund sagt, was daran auffällt", () => {
  assert.equal(why(finding("alt", "unbenutzt")), "2 KB");
  assert.equal(why(finding("fremd", "ohne_herkunft")), "2 KB");
  assert.equal(why(twice), "1 Kopie, 2 KB zu viel");
  assert.equal(why(large), "2 MB, üblich sind hier 40 KB");
  assert.equal(why(lost), "Es fehlt ton/funk.ogg, genannt in ton.gd");
  assert.equal(why({ ...lost, genannt_in: [] }), "Es fehlt ton/funk.ogg");
});

test("Viele Dateien zählt die Zeile nur", () => {
  assert.equal(files({ dateien: ["a", "b", "c"] }), "a, b, c");
  assert.equal(files({ dateien: ["a", "b", "c", "d", "e"] }), "a, b, c und 2 weitere");
});

test("Was der Blick nicht sagen kann, steht dabei", () => {
  assert.equal(remarks(answer(twice)), "");
  assert.equal(remarks(answer()), "Hier gibt es nichts aufzuräumen.");
  const unsure = remarks({ ...answer(twice), code: false, vollstaendig: false });
  assert.match(unsure, /keinen Code.*nicht alles gelesen/);
});

test("Die Nachricht nennt nur das Gewählte, mit Grund und allen Dateien", () => {
  const many = finding("sprite", "unbenutzt", { dateien: ["a", "b", "c", "d", "e"] });
  const all = answer(many, finding("anderes", "unbenutzt"), twice, large, lost);
  const { words, sheet } = order(all, new Set(["sprite", "kiste", "riese", "funk.ogg"]), HERE);
  assert.equal(sheet, null);
  const said = plain(words);
  assert.match(words, /^Bitte räum/);
  assert.match(words, /Vermutlich unbenutzt.*:\n- `a`, `b`, `c`, `d`, `e`\n\nDoppelt/);
  assert.match(words, /- `a\/kiste.png`, `b\/kiste.png`\n/);
  assert.match(said, /- `riese.png`: 2 MB, üblich sind hier 40 KB\n/);
  assert.match(words, /- Es fehlt `ton\/funk.ogg`, genannt in `ton.gd`\n/);
  assert.match(words, /`\.import`, `\.uid`/);
  assert.doesNotMatch(words, /anderes/);
  assert.match(order(answer({ ...lost, genannt_in: [] }), new Set([lost.id]), HERE).words, /- Es fehlt `ton\/funk.ogg`\n/);
});

test("Hat ein Fund zwei Inhalte, bleibt aus jeder Zeile eine Datei", () => {
  const gleich = [["kran/gehen.png", "kopie/gehen.png"], ["kran/stehen.png", "kopie/stehen.png", "alt/stehen.png"]];
  const sprite = finding("kran", "doppelt", { dateien: gleich.flat(), gleich });
  assert.equal(why(sprite), "3 Kopien, 2 KB zu viel");
  const { words } = order(answer(sprite), new Set(["kran"]), HERE);
  assert.match(words, /je Zeile eine Datei.*:\n- `kran\/gehen.png`, `kopie\/gehen.png`\n- `kran\/stehen.png`, `kopie\/stehen.png`, `alt\/stehen.png`\n\n/);
});

test("In einem englischen Büro liest die Leitung sie englisch, auch wenn die Oberfläche deutsch ist", () => {
  const there = { id: "harbour", sprache: "en" };
  const { words } = order(answer(large, lost), new Set(["riese", "funk.ogg"]), there);
  assert.match(plain(words), /^Please tidy up.*:\n- `riese.png`: 2 MB, usual here is 40 KB\n.*:\n- Missing: `ton\/funk.ogg`, named in `ton.gd`\n\n/s);
  const some = Array.from({ length: 1200 }, (_, at) => finding(`bild_${at}`, "unbenutzt"));
  const long = order(answer(...some), new Set(some.map(({ id }) => id)), there);
  assert.match(long.words, /- Probably unused: 1,200\n/);
  assert.match(long.sheet.content, /^Probably unused\. Delete/);
});

test("Ohne Wahl gibt es keine Nachricht, auch nicht über etwas, das in Ordnung ist", () => {
  assert.equal(order(answer(twice), new Set(), HERE), null);
  assert.equal(order(answer({ ...twice, in_ordnung: true }), new Set(["kiste"]), HERE), null);
});

test("Eine lange Liste hängt als Datei an, und nichts davon fehlt", () => {
  const some = Array.from({ length: 1200 }, (_, at) => finding(`bild_${at}`, "unbenutzt"));
  const { words, sheet } = order(answer(...some), new Set(some.map(({ id }) => id)), HERE);
  assert.ok(words.length < 2000);
  assert.match(words, /aufraeumen\.md/);
  assert.match(words, /- Vermutlich unbenutzt: 1\.200\n/);
  assert.equal(sheet.name, "aufraeumen.md");
  assert.equal(sheet.content.match(/^- /gm).length, 1200);
});
