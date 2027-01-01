// Sieht jeder die Farben der Tische auseinander, auch mit Rot-Grün-Schwäche? Gerechnet nach Machado, Oliveira und Fernandes
// (2009) für den Fall, dass Rot oder Grün ganz fehlt; der Abstand ist der in OKLab, mal 100.

import assert from "node:assert/strict";
import { test } from "node:test";

import { look, parse, REST } from "../../src/officorama/buero/adapters/static/room/colours.mjs";

const DESKS = ["leitung", "spiel", "grafik", "industrie", "performance", "tester", "frei_1", "frei_2", "frei_3"];
const MISSING = {
  Rot: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  Grün: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
};
/** Ab hier gelten zwei Farben als sicher zu unterscheiden, mit und ohne Farbschwäche. */
const APART = 8;
const NEIGHBOURS_APART = 15;

const times = (matrix, vector) => matrix.map((row) => row.reduce((sum, factor, index) => sum + factor * vector[index], 0));
const linear = (hex) => parse(hex).map((value) => value / 255).map((value) => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4));
const oklab = (rgb) => {
  const cones = times([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]], rgb);
  return times([[0.2104542553, 0.793617785, -0.0040720468], [1.9779984951, -2.428592205, 0.4505937099], [0.0259040371, 0.7827717662, -0.808675766]], cones.map(Math.cbrt));
};
const seen = (hex, missing) => (missing ? times(MISSING[missing], linear(hex)).map((value) => Math.max(0, Math.min(1, value))) : linear(hex));
const distance = (a, b, missing) => 100 * Math.hypot(...oklab(seen(a, missing)).map((value, index) => value - oklab(seen(b, missing))[index]));

const colours = DESKS.map((tisch) => [tisch, look({ id: "x", rolle: null, tisch }).desk]);
const greys = Object.entries(REST).flatMap(([name, both]) => both.match(/#\w{6}/g).map((hex, index) => [`${name} ${["hell", "dunkel"][index]}`, hex]));

test("die Rechnung stimmt: Schwarz und Weiß sind 100 auseinander, Rot und Grün rücken ohne Grün zusammen", () => {
  assert.ok(Math.abs(distance("#000000", "#ffffff") - 100) < 0.1);
  assert.ok(distance("#c04040", "#5a8a30", "Grün") < distance("#c04040", "#5a8a30") / 2);
});

test("je zwei Tischfarben unterscheiden sich auch bei Rot-Grün-Schwäche, ebenso von den beiden Grautönen", () => {
  assert.equal(greys.length, 4);
  for (const missing of Object.keys(MISSING)) {
    colours.forEach(([name, colour], index) => {
      for (const [other, second] of [...colours.slice(index + 1), ...greys]) {
        const apart = distance(colour, second, missing);
        assert.ok(apart >= APART, `${name} und ${other} ohne ${missing}: ${apart.toFixed(1)}`);
      }
    });
    for (const index of [0, 1]) assert.ok(distance(greys[index][1], greys[index + 2][1], missing) >= APART, `Grau ohne ${missing}`);
  }
});

test("was im Verlauf aufeinanderliegt, ist für alle deutlich verschieden", () => {
  colours.slice(1).forEach(([name, colour], index) => {
    const [before, last] = colours[index];
    const apart = distance(last, colour);
    assert.ok(apart >= NEIGHBOURS_APART, `${before} und ${name}: ${apart.toFixed(1)}`);
  });
});
