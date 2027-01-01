import assert from "node:assert/strict";
import { test } from "node:test";

import { exhibitAddress, exhibitPreview, inShort, named, remarkOn, shareOut } from "../../src/officorama/buero/adapters/static/exhibits.mjs";

const media = (name, ...geschrieben) => ({ id: name, name, art: "bild", geaendert: "2026-12-28T10:00:00+00:00", geschrieben, neuer: false, fehlt: false });
const crane = media("kran hoch.webp", "D:\\Spiele\\Hafen\\art\\kran hoch.webp", "art/kran hoch.webp");

test("im Text steht statt des langen Pfads nur der Name, wie auch immer er dasteht", () => {
  assert.equal(named("Sieh D:\\Spiele\\Hafen\\art\\kran hoch.webp, bitte.", [crane]), "Sieh kran hoch.webp, bitte.");
  assert.equal(named("„art/kran hoch.webp“ (art/kran hoch.webp)", [crane]), "„kran hoch.webp“ (kran hoch.webp)");
  assert.equal(named("`art/kran hoch.webp`", [crane]), "`kran hoch.webp`");
});

test("ein Pfad mit _ und Zeichen, die in einem Muster etwas bedeuten, bleibt heil", () => {
  const odd = media("a+b (1).png", "_arbeit\\$x\\a+b (1).png");
  assert.equal(named("Bild _arbeit\\$x\\a+b (1).png!", [odd]), "Bild a+b (1).png!");
});

test("ein Pfad mitten in einem anderen bleibt stehen, und der längere gewinnt", () => {
  const [short, long] = [media("tor.png", "art/tor.png"), media("tor.png", "alt/art/tor.png")];
  assert.equal(named("alt/art/tor.png und art/tor.png", [short, long]), "tor.png und tor.png");
  assert.equal(named("weg/art/tor.png und art/tor.pngx", [short]), "weg/art/tor.png und art/tor.pngx");
});

test("ein Bindestrich im Namen oder im Ordner stört nicht, auch nicht neben anderen Zeichen", () => {
  for (const [name, written] of [
    ["Brot-v2.mp4", "Vorschau/Brot-v2.mp4"],
    ["Start.png", "web-390/Start.png"],
    ["Tor.webm", "D:\\Spiele\\Hafen\\.claude\\worktrees\\spiel-code\\art\\Tor.webm"],
    ["Tor.webm", ".claude/worktrees/spiel-code/art/Tor.webm"],
    ["Möwe-1.5 (neu+alt) - Kopie.ogg", "Klänge-2/Möwe-1.5 (neu+alt) - Kopie.ogg"],
  ]) assert.equal(named(`Sieh ${written}, bitte.`, [media(name, written)]), `Sieh ${name}, bitte.`);
});

test("auch mit Bindestrich gewinnt der längere Pfad, und mitten in einem anderen bleibt er stehen", () => {
  const [short, long] = [media("Tor-1.png", "web-390/Tor-1.png"), media("Tor-1.png", ".claude/worktrees/spiel-code/web-390/Tor-1.png")];
  assert.equal(named(".claude/worktrees/spiel-code/web-390/Tor-1.png und web-390/Tor-1.png", [short, long]), "Tor-1.png und Tor-1.png");
  assert.equal(named("alt/web-390/Tor-1.png und alt-web-390/Tor-1.png", [short]), "alt/web-390/Tor-1.png und alt-web-390/Tor-1.png");
});

test("lässt sich ein Text nicht kürzen, steht er da, wie er ist", () => {
  // So lang nimmt der Browser kein Muster an und wirft.
  const endless = media("tor.png", `${"tief/".repeat(100_000)}tor.png`);
  assert.equal(named("Sieh art/kran hoch.webp.", [crane, endless]), "Sieh art/kran hoch.webp.");
});

test("in einem Block Code gilt der ganze Pfad, denn dort steht ein Befehl", () => {
  const words = "Sieh art/kran hoch.webp:\n```sh\nspiele art/kran hoch.webp\n```\nDann art/kran hoch.webp.";
  assert.equal(named(words, [crane]), "Sieh kran hoch.webp:\n```sh\nspiele art/kran hoch.webp\n```\nDann kran hoch.webp.");
});

test("ohne Dateien bleibt jeder Text, wie er ist", () => {
  assert.equal(named("art/tor.png"), "art/tor.png");
  assert.equal(named("", [crane]), "");
});

test("jede Kachel steht einmal, unter dem ersten Text, der sie nennt, sonst unter dem letzten", () => {
  const [gate, lost] = [media("tor.png", "art/tor.png"), media("weg.png", "weg.png")];
  const shares = shareOut([crane, gate, lost], ["Erst art/tor.png", "art/tor.png und art/kran hoch.webp", ""]);
  assert.deepEqual(shares, [[gate], [crane], [lost]]);
});

test("eine geänderte Datei hat eine neue Adresse, und ein SVG ist seine eigene Vorschau", () => {
  const drawing = media("logo.svg", "logo.svg");
  assert.equal(exhibitAddress("x/y", crane), "/api/bueros/x%2Fy/genannt/kran%20hoch.webp?v=2026-12-28T10%3A00%3A00%2B00%3A00");
  assert.match(exhibitPreview("x", crane), /\/vorschau\?v=/);
  assert.equal(exhibitPreview("x", drawing), exhibitAddress("x", drawing));
  assert.notEqual(exhibitAddress("x", crane), exhibitAddress("x", { ...crane, geaendert: "2026-12-28T10:00:01+00:00" }));
});

test("an der Kachel steht, dass die Datei neuer ist oder fehlt", () => {
  assert.equal(remarkOn(crane), "");
  assert.equal(remarkOn({ ...crane, neuer: true }), "Seitdem geändert");
  assert.equal(remarkOn({ ...crane, neuer: true, fehlt: true }), "Gibt es nicht mehr");
});

test("klein steht der erste Name und wie viele noch dazugehören", () => {
  assert.equal(inShort([crane]), "kran hoch.webp");
  assert.equal(inShort([crane, media("a.png"), media("b.png")]), "kran hoch.webp und 2 weitere");
});
