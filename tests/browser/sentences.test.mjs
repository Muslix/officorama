import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import {
  clock,
  condition,
  loadName,
  names,
  sentence,
  windowTitle,
} from "../../src/officorama/buero/adapters/static/sentences.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

afterEach(() => speak("de"));

const known = names({
  bueros: [
    { personen: [{ id: "a", name: "Grafik" }] },
    { personen: [{ id: "b", name: "Termine" }] },
  ],
});

test("jedes Ereignis der Schnittstelle wird ein Satz", () => {
  const cases = [
    [{ art: "nachricht", von: "du", an: "a", text: "Ja" }, "Du an Grafik: „Ja“"],
    [{ art: "nachricht", von: "b", an: "x", text: "Ja" }, "Termine an Jemand: „Ja“"],
    [{ art: "nachricht", von: "du", an: "a", text: "Ja", anhaenge: 2 }, "Du an Grafik: „Ja“"],
    [{ art: "nachricht", von: "du", an: "a", text: "", anhaenge: 1 }, "Du an Grafik: „Ein Anhang“"],
    [{ art: "nachricht", von: "du", an: "a", text: "", anhaenge: 3 }, "Du an Grafik: „3 Anhänge“"],
    [{ art: "kommt", person: "a" }, "Grafik ist da"],
    [{ art: "geht", person: "b" }, "Termine ist gegangen"],
    [{ art: "fertig", person: "a", titel: "Kran" }, "Grafik hat fertig: Kran"],
    [{ art: "fertig", person: null, titel: "Kran" }, "Jemand hat fertig: Kran"],
    [{ art: "meeting_beginnt" }, "Das Meeting beginnt"],
    [{ art: "etwas_neues" }, null],
  ];
  for (const [event, expected] of cases) assert.equal(sentence(event, known), expected);
});

test("jeder Zustand hat ein Wort, ein unbekannter bleibt lesbar", () => {
  assert.equal(condition({ zustand: "wartet_auf_dich" }), "wartet auf dich");
  assert.equal(condition({ zustand: "hold" }), "angehalten");
  assert.equal(condition({ zustand: "schläft" }), "schläft");
});

test("die Uhr zeigt die Zeit des Servers, nicht die des Browsers", () => {
  assert.equal(clock("2026-12-28T15:02:00+01:00"), "15:02");
});

test("der Fenstertitel sagt, wie viele warten, und endet immer mit dem Namen", () => {
  const none = { questions: 0, warnings: 0 };
  assert.deepEqual([0, 1, 2].map((waiting) => windowTitle(waiting, none)), ["Officorama", "● 1 wartet auf dich · Officorama", "● 2 warten auf dich · Officorama"]);
  assert.equal(windowTitle(0, { questions: 1, warnings: 0 }), "1 Frage · Officorama");
  assert.equal(windowTitle(0, { questions: 2, warnings: 1 }), "2 Fragen, 1 Warnung · Officorama");
  assert.equal(windowTitle(1, { questions: 0, warnings: 3 }), "● 1 wartet auf dich, 3 Warnungen · Officorama");
});

test("was die Messung selbst benennt, spricht beide Sprachen, Namen von Programmen und Sitzungen bleiben", () => {
  const measured = [
    ["Hilfsprogramme", undefined, "Helper programs"],
    ["Übriges", null, "Everything else"],
    ["Weitere Programme", undefined, "More programs"],
    ["Ohne Namen", undefined, "No name"],
    ["Unbekannte Sitzung 0a1b2c3d", "0a1b2c3d-4e5f", "Unknown session 0a1b2c3d"],
    ["Kräne steuern (beendet)", "s-1", "Kräne steuern (ended)"],
  ];
  const kept = [["Godot", undefined], ["Windows", undefined], ["WSL", null], ["Übriges", "s-1"], ["Hilfsprogramme", "s-1"], ["Kräne steuern", "s-1"]];
  for (const [name, sitzung] of [...measured, ...kept]) assert.equal(loadName({ name, sitzung }), name);
  speak("en");
  for (const [name, sitzung, english] of measured) assert.equal(loadName({ name, sitzung }), english);
  for (const [name, sitzung] of kept) assert.equal(loadName({ name, sitzung }), name);
});
