import assert from "node:assert/strict";
import { test } from "node:test";

import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";
import { Versions, notice, restarted, standing } from "../../src/officorama/buero/adapters/static/versions.mjs";

speak("de");

const NEWS = { version: "v0.15.0", neues: ["Der Kran dreht sich", "Die Lampe leuchtet"], behoben: ["Die Tür quietscht nicht"], spaeter: false };
const QUIET = { lauf: "a", laeuft: "v0.13.0", neu: null, nachgesehen: null, sieht_nach: false, hindernis: null, arbeit: null, ergebnis: null, vorige: null };
const busy = (step, trouble = null) => ({ version: "v0.15.0", schritt: step, fehler: trouble });

test("ohne Neues bleibt der Streifen weg", () => {
  assert.equal(notice(null), null);
  assert.equal(notice(QUIET), null);
  assert.equal(notice({ ...QUIET, neu: { ...NEWS, spaeter: true } }), null);
});

test("die Zeile nennt das Erste und wie viel noch dazukam", () => {
  const seen = notice({ ...QUIET, neu: NEWS });
  assert.equal(seen.kind, "news");
  assert.equal(seen.title, "Neue Version v0.15.0");
  assert.equal(seen.words, "Der Kran dreht sich und 2 weitere Neuerungen");
  assert.equal(notice({ ...QUIET, neu: { ...NEWS, behoben: [] } }).words, "Der Kran dreht sich und 1 weitere Neuerung");
  assert.equal(notice({ ...QUIET, neu: { ...NEWS, neues: [], behoben: ["Ein Fehler"] } }).words, "Ein Fehler");
  assert.equal(notice({ ...QUIET, neu: { ...NEWS, neues: [], behoben: [] } }).words, "");
});

test("jeder Schritt hat einen Satz, und was gerade geschieht, geht vor", () => {
  for (const step of ["laden", "einrichten", "ausprobieren", "sichern", "umschalten"]) {
    const seen = notice({ ...QUIET, neu: NEWS, arbeit: busy(step), ergebnis: { gelungen: true, text: "x" } });
    assert.equal(seen.kind, "busy");
    assert.match(seen.words, / …$/);
  }
});

test("was nicht ging, steht da, bis es gelesen ist", () => {
  const failed = notice({ ...QUIET, neu: NEWS, arbeit: busy(null, "Kein Netz.") });
  assert.deepEqual([failed.kind, failed.title, failed.words], ["trouble", "v0.15.0 ist nicht eingerichtet", "Kein Netz."]);
  assert.equal(notice({ ...QUIET, ergebnis: { gelungen: false, text: "Ging nicht." } }).kind, "trouble");
  assert.equal(notice({ ...QUIET, ergebnis: { gelungen: true, text: "Läuft." } }).kind, "done");
});

test("die Überschrift passt zu dem, was geschah", (t) => {
  const vorige = { version: "v0.12.0" };
  const titles = () => [
    { ergebnis: { gelungen: true, zurueck: false, text: "x" } },
    { ergebnis: { gelungen: true, zurueck: true, text: "x" } },
    { ergebnis: { gelungen: false, zurueck: false, text: "x" } },
    { ergebnis: { gelungen: false, zurueck: true, text: "x" } },
    { vorige, arbeit: busy("umschalten") },
    { vorige, arbeit: { ...busy("umschalten"), version: vorige.version } },
  ].map((more) => notice({ ...QUIET, ...more }).title);
  assert.deepEqual(titles(), ["Neue Version", "Vorige Version", "Nicht gewechselt", "Nicht gewechselt", "Neue Version", "Vorige Version"]);
  speak("en");
  t.after(() => speak("de"));
  assert.deepEqual(titles(), ["New version", "Previous version", "Not switched", "Not switched", "New version", "Previous version"]);
});

test("unter „Über“ steht, wann nachgesehen wurde und was dabei herauskam", () => {
  const when = () => "15:02";
  assert.equal(standing(QUIET, when), "");
  assert.equal(standing({ ...QUIET, sieht_nach: true }, when), "Sieht nach …");
  assert.equal(standing({ ...QUIET, hindernis: "Kein Netz." }, when), "Kein Netz.");
  assert.equal(standing({ ...QUIET, nachgesehen: "x" }, when), "Das ist die neueste. Nachgesehen 15:02.");
  assert.equal(standing({ ...QUIET, nachgesehen: "x", neu: NEWS }, when), "Nachgesehen 15:02.");
});

test("neu geladen wird nur nach einem Wechsel", () => {
  const next = { ...QUIET, lauf: "b" };
  assert.equal(restarted(null, next), false);
  assert.equal(restarted(QUIET, QUIET), false);
  // Der Nutzer hat das Büro selbst neu gestartet: Was er gerade tippt, bleibt stehen.
  assert.equal(restarted(QUIET, next), false);
  assert.equal(restarted(QUIET, { ...next, laeuft: "v0.15.0" }), true);
  // Der Wechsel ging schief, die alte ist wieder da: Auch dann gilt das Kennzeichen nicht mehr.
  assert.equal(restarted({ ...QUIET, arbeit: busy("umschalten") }, next), true);
});

const settle = () => new Promise((resolve) => setImmediate(resolve));

/** Eine Seite, deren Server antwortet, was `answers` der Reihe nach sagt. */
function setUp(...answers) {
  const seen = { changed: [], reloads: 0, waits: [], cancelled: [] };
  const versions = new Versions({
    ask: async () => ({ answer: answers.shift() ?? null }),
    after: (step, milliseconds) => {
      seen.waits.push(milliseconds);
      seen.next = step;
      return seen.waits.length;
    },
    cancel: (timer) => seen.cancelled.push(timer),
    reload: () => (seen.reloads += 1),
    changed: (facts) => seen.changed.push(facts),
  });
  return { versions, seen };
}

test("solange etwas geschieht, fragt die Seite jede Sekunde", async () => {
  const { versions, seen } = setUp(QUIET, { ...QUIET, sieht_nach: true }, { ...QUIET, arbeit: busy("laden") }, QUIET);
  for (let count = 0; count < 4; count += 1) await versions.see();
  assert.deepEqual(seen.waits, [600_000, 1000, 1000, 600_000]);
  assert.deepEqual(seen.cancelled, [null, 1, 2, 3]);
});

test("während das Büro weg ist, fragt sie weiter und lädt sich dann neu", async () => {
  const { versions, seen } = setUp({ ...QUIET, arbeit: busy("umschalten") }, null, { ...QUIET, lauf: "b", laeuft: "v0.15.0" });
  await versions.see();
  await seen.next();
  assert.equal(seen.waits.at(-1), 1000);
  assert.equal(seen.reloads, 0);
  await seen.next();
  assert.equal(seen.reloads, 1);
  assert.equal(seen.changed.length, 1);
});

test("eine überholte Antwort zählt nicht, und am Ende fragt niemand mehr", async () => {
  const { versions, seen } = setUp(QUIET, { ...QUIET, laeuft: "v0.13.1" });
  await Promise.all([versions.see(), versions.see()]);
  assert.deepEqual(seen.changed.map(({ laeuft }) => laeuft), ["v0.13.1"]);
  const asking = versions.see();
  versions.end();
  await asking;
  assert.equal(seen.waits.length, 1);
});

test("hat ein anderes Fenster umgeschaltet, lädt sich die Seite neu, sobald sie wieder verbunden ist", async () => {
  const { versions, seen } = setUp({ ...QUIET, neu: NEWS }, { ...QUIET, lauf: "b", laeuft: "v0.15.0" });
  await versions.see();
  versions.connection(true);
  versions.connection(false);
  versions.connection(false);
  await settle();
  // Verbunden war sie schon, und ohne Server fragt sie nicht.
  assert.equal(seen.cancelled.length, 1);
  versions.connection(true);
  await settle();
  assert.equal(seen.reloads, 1);
});

test("nach einem Neustart ohne Wechsel zeigt die Seite das Neue und bleibt stehen", async () => {
  const { versions, seen } = setUp(QUIET, { ...QUIET, lauf: "b", neu: NEWS });
  await versions.see();
  versions.connection(false);
  versions.connection(true);
  versions.connection(true);
  await settle();
  assert.equal(seen.reloads, 0);
  assert.deepEqual(seen.changed.map(({ lauf }) => lauf), ["a", "b"]);
});
