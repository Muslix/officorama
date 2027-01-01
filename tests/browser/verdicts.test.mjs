import assert from "node:assert/strict";
import { test } from "node:test";

import { note, overview } from "../../src/officorama/buero/adapters/static/media.mjs";
import { cutout, formerly, inBrief, marksOf, newOnes, newsName, openOnes, outgoing, reachable, stampsOf, stillCopied, whether } from "../../src/officorama/buero/adapters/static/verdicts.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const like = (sent = null) => ({ art: "gefaellt", text: "", stelle: null, zeit: "2026-12-28T10:00:00+01:00", abgeschickt: sent });
const entry = (id, more = {}) => ({ id, name: id, art: "bild", ordner: "", groesse: 2048, geaendert: "2026-12-28T10:00:00+01:00", dateien: [{ name: `${id}.png` }], stempel: `s-${id}`, neu: null, urteil: null, ...more });
const list = { gruppen: [
  { id: "g1", name: "Bilder", ordner: "bilder", eintraege: [entry("kran", { neu: "neu" }), entry("tor", { urteil: like() })] },
  { id: "g2", name: "Klänge", ordner: "klaenge", eintraege: [entry("horn", { neu: "geaendert", art: "klang" }), entry("mast", { urteil: like("2026-12-28T11:00:00+01:00") })] },
] };
const lead = (steuerbar) => ({ personen: [{ id: "l", rolle: "Leitung", zustand: "arbeitet", steuerbar }] });
const ids = (entries) => entries.map(({ id }) => id);

test("neu ist, was der Nutzer so noch nicht sah, über alle Gruppen", () => {
  assert.deepEqual(ids(newOnes(list)), ["kran", "horn"]);
  assert.deepEqual(newOnes(list).map(newsName), ["Neu", "Geändert"]);
  assert.equal(newsName(entry("tor")), "");
  assert.deepEqual(stampsOf(newOnes(list)), { kran: "s-kran", horn: "s-horn" });
});

test("der Filter zeigt nur Neues, und was eben angesehen wurde, bleibt stehen", () => {
  const shown = (news) => overview(list, { group: null, words: "", kind: "alles", sort: "name", news }).count;
  assert.deepEqual([shown(null), shown(new Set()), shown(new Set(["tor"]))], [4, 2, 3]);
});

test("offen ist ein Urteil, bis es jemand bekommen hat", () => {
  assert.deepEqual(ids(openOnes(list)), ["tor"]);
  assert.equal(inBrief(like()), "Gefällt mir");
  assert.equal(inBrief(like(NOW)), "Gefällt mir, geschickt");
  assert.equal(whether(like(), NOW), "Noch nicht abgeschickt");
  assert.match(whether(like(NOW), NOW), /^Abgeschickt: .*15:00 Uhr$/);
  assert.equal(note(entry("tor", { urteil: like() })), "Gefällt mir");
});

test("ein früheres Urteil sagt, was es war und wann", () => {
  assert.match(formerly(like(), NOW), /^Gefällt mir, .*10:00 Uhr$/);
  assert.match(formerly({ ...like(), art: "aendern", text: "Räder dunkler" }, NOW), /^Bitte ändern: „Räder dunkler“, .*10:00 Uhr$/);
});

test("Urteile gehen an die Leitung, von Hand, wenn das Büro ihr nicht schreiben kann", () => {
  const open = openOnes(list);
  assert.deepEqual(outgoing(lead(true), open, new Set()), { byHand: false, words: "An die Leitung schicken", why: "" });
  const hand = outgoing(lead(false), open, new Set());
  assert.equal(hand.byHand, true);
  assert.match(hand.why, /Füg den Text selbst/);
});

test("ohne Leitung gehen sie an die, die es gemacht haben, und erst wenn keiner da ist, von Hand", () => {
  const open = [entry("a"), entry("b")];
  const none = { personen: [] };
  assert.equal(outgoing(none, open, new Set()).byHand, false);
  assert.equal(outgoing(none, open, new Set(["a"])).byHand, false);
  assert.equal(outgoing(none, open, new Set(["a", "b"])).byHand, true);
});

test("abhaken lässt sich nur, was noch genau so offen ist, wie es kopiert wurde", () => {
  const judged = (id, marke) => entry(id, { urteil: { ...like(), marke } });
  const copied = marksOf([judged("kran", "m1"), judged("tor", "m2")]);
  assert.deepEqual(copied, { kran: "m1", tor: "m2" });
  assert.deepEqual(stillCopied(copied, [judged("kran", "m1"), judged("tor", "m2")]), copied);
  assert.deepEqual(stillCopied(copied, [judged("kran", "anders"), judged("tor", "m2"), judged("neu", "m3")]), { tor: "m2" });
  assert.deepEqual(stillCopied(copied, []), {});
});

test("erreichbar ist, wem das Büro schreiben kann und wer nicht weg ist, egal in welcher Reihenfolge", () => {
  const one = (id, steuerbar, zustand = "arbeitet") => ({ id, steuerbar, zustand });
  assert.equal(reachable({ personen: [one("b", true), one("a", true), one("c", false), one("d", true, "weg")] }), "a b");
  assert.equal(reachable({ personen: [one("a", true), one("b", true, "wartet")] }), "a b");
  assert.equal(reachable({ personen: [] }), "");
});

test("der Ausschnitt liegt um die Stelle und nie neben dem Bild", () => {
  const middle = cutout([1000, 800], [500, 400]);
  assert.deepEqual([middle.left, middle.top, middle.width, middle.height], [375, 275, 250, 250]);
  for (const point of [[0, 0], [999, 799], [999, 0]]) {
    const { left, top, width, height, scale, at } = cutout([1000, 800], point);
    assert.ok(left >= 0 && top >= 0 && left + width <= 1000 && top + height <= 800, String(point));
    assert.ok(at[0] >= 0 && at[1] >= 0 && at[0] <= width * scale && at[1] <= height * scale, String(point));
  }
});

test("Kleines wird in ganzen Schritten größer, Großes kleiner", () => {
  assert.deepEqual(cutout([64, 32], [10, 10]), { left: 0, top: 0, width: 64, height: 32, scale: 3, at: [31.5, 31.5] });
  const large = cutout([4000, 3000], [2000, 1500]);
  assert.deepEqual([large.width, large.height], [1000, 1000]);
  assert.equal(large.width * large.scale, 240);
});
