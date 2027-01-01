import assert from "node:assert/strict";
import { test } from "node:test";

import { evidenceOf } from "../../src/officorama/buero/adapters/static/evidence.mjs";

const nachweis = {
  geprueft: "Zehnmal gedreht", grund: null, ohne: [], unklar: [],
  commits: [{ commit: "c1c1c1c1c1c1", titel: "Der Kran dreht sich" }], anzahl: 1, geaendert: 2, medien: [{ id: "kran.png" }],
};
const card = { spalte: "pruefen", abgegeben: { branch: "karte-1-kran" }, nachweis };
const lacking = (values) => evidenceOf({ ...card, nachweis: { ...nachweis, ...values } });

test("wer prüft, sieht Branch, Commits, Dateien, wie geprüft wurde und die Bilder dazu", () => {
  const found = evidenceOf(card);
  assert.equal(found.proof, "Zehnmal gedreht");
  assert.match(found.size, /karte-1-kran · .*1.*2/);
  assert.deepEqual(found.commits, [{ id: "c1c1c1c1", title: "Der Kran dreht sich" }]);
  assert.deepEqual(found.media, [{ id: "kran.png" }]);
  assert.deepEqual([found.without, found.reason, found.unsure, found.more], [[], "", [], ""]);
});

test("nur, solange jemand prüft oder noch nachsieht", () => {
  for (const spalte of ["ideen", "als_naechstes", "in_arbeit"]) assert.equal(evidenceOf({ ...card, spalte }), null);
  assert.ok(evidenceOf({ ...card, spalte: "fertig" }));
  assert.equal(evidenceOf({ ...card, nachweis: null }), null);
  assert.equal(evidenceOf({ spalte: "pruefen" }), null);
});

test("was fehlte, steht mit dem Grund da", () => {
  const found = lacking({ ohne: ["commit", "nicht_committet", "push", "befehl", "pruefung"], grund: "Nur Recherche", commits: [], anzahl: 0 });
  assert.equal(new Set(found.without).size, 5);
  assert.match(found.without[0], /ohne Commit/);
  assert.match(found.reason, /Nur Recherche/);
  assert.equal(found.size, "");
});

test("was das Büro nicht wusste, steht auch da", () => {
  const found = lacking({ unklar: ["git", "geteilt", "befehle", "hereingeholt"] });
  assert.equal(new Set(found.unsure).size, 4);
  assert.match(found.unsure[0], /Git/);
});

test("ohne Branch stehen nur die Zahlen da, und was nicht mehr hineinpasst, ist gezählt", () => {
  const found = evidenceOf({ ...card, abgegeben: null, nachweis: { ...nachweis, anzahl: 4 } });
  assert.doesNotMatch(found.size, /·/);
  assert.match(found.more, /3/);
});

test("ein Bild, das schon bei der Bemerkung steht, kommt nicht zweimal", () => {
  assert.deepEqual(evidenceOf(card, [{ id: "kran.png" }]).media, []);
  assert.deepEqual(lacking({ medien: undefined }).media, []);
});
