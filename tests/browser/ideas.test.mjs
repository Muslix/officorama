import assert from "node:assert/strict";
import { test } from "node:test";

import { decisionOf, EFFORT_CHOICES, effortOf, outcomeOf, Round, saidAbout, undoneOf } from "../../src/officorama/buero/adapters/static/ideas.mjs";

const idea = (nummer, entschieden = null, spalte = "ideen") => ({ nummer, titel: `Idee ${nummer}`, spalte, entschieden });
const office = (...karten) => ({ id: "a", kanban: { karten } });
const press = (key, more = {}) => ({ key, ctrlKey: false, altKey: false, metaKey: false, repeat: false, defaultPrevented: false, ...more });
const numbers = (cards) => cards.map(({ nummer }) => nummer);

test("M, S und N entscheiden, Z nimmt zurück, auch groß geschrieben", () => {
  assert.deepEqual(["m", "S", "n", "Z", "x", "Escape"].map((key) => decisionOf(press(key), false)), ["machen", "spaeter", "nein", "zurueck", null, null]);
});

test("wer schreibt, eine Taste hält oder etwas anderes meint, entscheidet nichts", () => {
  assert.equal(decisionOf(press("n"), true), null);
  for (const more of [{ repeat: true }, { ctrlKey: true }, { altKey: true }, { metaKey: true }, { defaultPrevented: true }]) assert.equal(decisionOf(press("n", more), false), null);
});

test("dran sind nur neue Ideen, in der Reihenfolge der Spalte", () => {
  const round = new Round();
  const place = office(idea(3), idea(1, "spaeter"), idea(2), idea(4, null, "als_naechstes"));
  assert.deepEqual(numbers(round.left(place)), [3, 2]);
  assert.equal(round.current(place).nummer, 3);
  assert.equal(round.waiting(place), 1);
  for (const empty of [null, { id: "a" }, { id: "a", kanban: null }, office()]) assert.equal(new Round().current(empty), null);
});

test("kommt eine dazu oder wird umsortiert, bleibt die stehen, die der Nutzer gerade liest", () => {
  const round = new Round();
  round.current(office(idea(3), idea(2)));
  assert.equal(round.current(office(idea(5), idea(2), idea(3))).nummer, 3);
  assert.equal(round.current(office(idea(5), idea(2))).nummer, 5, "ist sie weg, kommt die nächste");
});

test("eine entschiedene kommt in dieser Runde nicht wieder, auch bevor das Board es weiß", () => {
  const round = new Round();
  const place = office(idea(1), idea(2));
  round.decided(round.current(place));
  assert.equal(round.current(place).nummer, 2);
  round.decided(round.current(place));
  assert.equal(round.current(place), null);
});

test("zurückgestellte kommen nur auf Wunsch und nach den neuen, jede einmal", () => {
  const round = new Round();
  const place = office(idea(1, "spaeter"), idea(2));
  round.withShelved();
  assert.deepEqual(numbers(round.left(place)), [2, 1]);
  assert.equal(round.waiting(place), 0);
  round.decided(idea(2));
  round.decided(round.current(place));
  assert.equal(round.current(place), null, "noch einmal „Später“ legt sie weg");
});

test("eben mit „Später“ entschiedene stehen nicht gleich wieder zur Wahl", () => {
  const round = new Round();
  round.decided(idea(1));
  assert.equal(round.waiting(office(idea(1, "spaeter"), idea(2, "spaeter"))), 1);
});

test("zurücknehmen geht der Reihe nach, mit dem, was vorher galt, und sie ist gleich wieder dran", () => {
  const round = new Round();
  assert.equal(round.last, null);
  round.decided(idea(1));
  round.decided(idea(2, "spaeter"));
  assert.deepEqual(round.last, { number: 2, title: "Idee 2", before: "spaeter" });
  round.undone();
  assert.deepEqual(round.last, { number: 1, title: "Idee 1", before: "offen" });
  round.undone();
  assert.equal(round.last, null);
  assert.equal(round.current(office(idea(3), idea(1))).nummer, 1);
});

test("der Aufwand steht in Worten da, auch wenn ihn niemand nannte", () => {
  assert.deepEqual([...EFFORT_CHOICES, null, ""].map(effortOf), ["klein", "mittel", "groß", "nicht geschätzt", "nicht geschätzt"]);
});

test("was schon dazu gesagt wurde, steht der Zeit nach da, ohne Schritte ohne Worte", () => {
  const step = (was, zeit, text = "") => ({ wer: { id: "du", name: "Du" }, was, zeit, text, vorher: {} });
  const card = {
    verlauf: [step("angelegt", "2026-12-28T10:00:00+01:00", "x"), step("spaeter", "2026-12-28T12:00:00+01:00", "Nach dem Winter"), step("spaeter", "2026-12-28T13:00:00+01:00")],
    kommentare: [{ wer: { id: "g", name: "Grafik" }, zeit: "2026-12-28T11:00:00+01:00", text: "Geht schnell", medien: [{ id: "m" }] }],
  };
  assert.deepEqual(saidAbout(card).map(({ words }) => words), ["Geht schnell", "Nach dem Winter"]);
  assert.deepEqual(saidAbout(card).map(({ medien }) => medien), [[{ id: "m" }], []]);
});

test("nach der Entscheidung steht da, was daraus wurde und ob die Leitung es weiß", () => {
  assert.equal(outcomeOf("machen", "Möwen", "benachrichtigt"), "„Möwen“ steht jetzt unter „Als Nächstes“. Die Leitung bekommt Bescheid.");
  assert.match(outcomeOf("machen", "Möwen", "keine"), /keine Leitung da/);
  assert.match(outcomeOf("machen", "Möwen", "nicht_erreicht"), /nicht zu erreichen/);
  assert.equal(outcomeOf("spaeter", "Möwen", null), "„Möwen“ bleibt liegen.");
  assert.equal(outcomeOf("nein", "Möwen", null), "„Möwen“ ist abgelehnt und kommt nicht wieder.");
  assert.deepEqual([null, "benachrichtigt"].map((told) => undoneOf("Möwen", told)), Array(2).fill("„Möwen“ ist wieder offen."));
  assert.match(undoneOf("Möwen", "nicht_erreicht"), /Sag ihr selbst Bescheid/);
});
