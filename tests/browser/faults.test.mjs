import assert from "node:assert/strict";
import { test } from "node:test";

import { FaultReports, MOST } from "../../src/officorama/buero/adapters/static/faults.mjs";

function reports() {
  const sent = [];
  return { sent, faults: new FaultReports((fault) => sent.push(fault)) };
}

function failed(message, stack = `TypeError: ${message}\n at x (http://127.0.0.1/static/app.mjs:3:9)`) {
  return Object.assign(new TypeError(message), { stack });
}

test("ein Fehler im Skript geht einmal hinaus, auch wenn er in jedem Bild wiederkommt", () => {
  const { sent, faults } = reports();
  for (let turn = 0; turn < 60; turn += 1) faults.heard({ error: failed("x ist nicht da") });
  assert.deepEqual(sent, [{ art: "TypeError", meldung: "x ist nicht da", stapel: "TypeError: x ist nicht da\n at x (http://127.0.0.1/static/app.mjs:3:9)" }]);
});

test("mehr als eine Handvoll verschiedener meldet eine Seite nicht", () => {
  const { sent, faults } = reports();
  for (let turn = 0; turn < 2 * MOST; turn += 1) faults.report(failed("x", `app.mjs:${turn}:1`));
  assert.equal(sent.length, MOST);
});

test("was der Server nicht annähme, ist vorher gekürzt", () => {
  const { sent, faults } = reports();
  faults.report(failed("m".repeat(2000), "s".repeat(9000)));
  assert.deepEqual([sent[0].meldung.length, sent[0].stapel.length], [1000, 5000]);
});

test("auch was kein Fehler ist, eine fehlende Datei und ein Fehler ohne Stapel melden sich", () => {
  const { sent, faults } = reports();
  faults.report("nur ein Text");
  faults.report(undefined);
  faults.heard({ message: "Script error", filename: "http://127.0.0.1/static/card.mjs", lineno: 7, colno: 2 });
  faults.heard({ target: { tagName: "SCRIPT", src: "http://127.0.0.1/static/fehlt.mjs" } });
  faults.heard({ target: { tagName: "LINK", rel: "stylesheet", href: "http://127.0.0.1/static/fehlt.css" } });
  faults.heard({ target: {} });
  // Ein Bild, das nicht lädt, ersetzt die Seite selbst, etwa die Karte der Branches.
  faults.heard({ target: { tagName: "IMG", src: "http://127.0.0.1/api/medien/weg" } });
  assert.deepEqual(sent.map(({ art, stapel }) => [art, stapel]), [
    ["Error", ""],
    ["Error", "http://127.0.0.1/static/card.mjs:7:2"],
    ["Error", "http://127.0.0.1/static/fehlt.mjs:0"],
    ["Error", "http://127.0.0.1/static/fehlt.css:0"],
  ]);
});
