import assert from "node:assert/strict";
import { test } from "node:test";

import { isRunning, told, worthShowing } from "../../src/officorama/buero/adapters/static/merging.mjs";

const COMMIT = "3f9a1c27b0d4e5f60718293a4b5c6d7e8f901234";
const run = (more = {}) => ({ branch: "karte-12-kran", schritt: "holt", versuch: 1, ergebnis: null, satz: null, dateien: [], weitere: 0, ausgabe: "", hauptordner: null, ...more });
const offer = (more = {}) => ({ branch: "karte-12-kran", fehlt: null, seite: null, pruefbefehl: "make", commit: null, lauf: null, ...more });

test("wo es nichts zusammenzuführen gibt, steht nichts", () => {
  for (const nothing of [null, offer({ branch: null })]) assert.equal(worthShowing(nothing), false);
  for (const more of [{}, { branch: null, fehlt: "Mehrere." }, { branch: null, commit: COMMIT }, { branch: null, lauf: run() }]) assert.equal(worthShowing(offer(more)), true);
});

test("bereit: ein Knopf, und ohne Prüfbefehl steht das dabei", () => {
  const ready = told(offer());
  assert.deepEqual([ready.kind, ready.canBegin, ready.canCancel, ready.page], ["ready", true, false, null]);
  assert.match(ready.words, /^karte-12-kran ist bereit\. /);
  assert.match(told(offer({ pruefbefehl: null })).words, /keinen Prüfbefehl/);
});

test("fehlt etwas, steht es da, ohne Knopf, aber mit dem Weg zum Pull Request", () => {
  const blocked = told(offer({ fehlt: "Pull Request 7 ist offen.", seite: "https://nas/7" }));
  assert.deepEqual([blocked.kind, blocked.words, blocked.canBegin, blocked.page], ["blocked", "Pull Request 7 ist offen.", false, "https://nas/7"]);
  assert.equal(told(offer({ branch: null })).words, "");
});

test("solange es läuft: der Schritt, beim zweiten Mal der Versuch, abbrechen bis zum Push", () => {
  const steps = ["holt", "fuehrt_zusammen", "prueft", "pusht"].map((schritt) => told(offer({ lauf: run({ schritt, ausgabe: "ok" }) })));
  assert.deepEqual(steps.map(({ canCancel }) => canCancel), [true, true, true, false]);
  assert.equal(new Set(steps.map(({ words }) => words)).size, 4);
  assert.ok(steps.every(({ kind, canBegin, output }) => kind === "running" && !canBegin && output === "ok"));
  assert.match(told(offer({ lauf: run({ versuch: 2 }) })).words, /Versuch 2/);
  assert.equal(isRunning(offer({ lauf: run() })), true);
  for (const over of [null, offer(), offer({ lauf: run({ ergebnis: "rot" }) })]) assert.equal(isRunning(over), false);
});

test("danach steht der Commit da, und ob der Hauptordner zurückliegt", () => {
  const done = told(offer({ branch: null, commit: COMMIT, lauf: run({ schritt: null, ergebnis: "fertig", ausgabe: "ok", hauptordner: "Er liegt zurück." }) }));
  assert.deepEqual([done.kind, done.words, done.more, done.output, done.canBegin], ["done", "Zusammengeführt mit Commit 3f9a1c27.", "Er liegt zurück.", "ok", false]);
  const later = told(offer({ branch: null, commit: COMMIT }));
  assert.deepEqual([later.more, later.output], ["", ""]);
});

test("ging es schief: warum, in welchen Dateien, und ein neuer Versuch, wenn sonst nichts fehlt", () => {
  const lauf = run({ schritt: null, ergebnis: "konflikt", satz: "Es stößt zusammen.", dateien: ["a.gd", "b.gd"], weitere: 3 });
  const failed = told(offer({ lauf }));
  assert.deepEqual([failed.kind, failed.words, failed.more, failed.canBegin], ["failed", "Es stößt zusammen.", "", true]);
  assert.deepEqual(failed.files.slice(0, 2), ["a.gd", "b.gd"]);
  assert.match(failed.files[2], /3/);
  const stuck = told(offer({ lauf: { ...lauf, weitere: 0 }, fehlt: "Nicht gepusht.", seite: "https://nas/neu" }));
  assert.deepEqual([stuck.files, stuck.more, stuck.canBegin, stuck.page], [["a.gd", "b.gd"], "Nicht gepusht.", false, "https://nas/neu"]);
});
