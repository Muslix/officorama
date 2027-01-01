import assert from "node:assert/strict";
import { test } from "node:test";

import { invitation, minutes, outcome, progress } from "../../src/officorama/buero/adapters/static/minutes.mjs";

const speech = (rolle, art, text, person = rolle.toLowerCase()) => ({ rolle, person, art, text });
const REVIEW = {
  nummer: 2, datum: "28.12.2026", aenderung: "Erst laden, dann melden.",
  beitraege: [speech("Prüfer", "urteil", "Nicht messbar.", null), speech("Leitung", "rueckblick", null), speech("Leitung", "aenderung", "Erst laden, dann melden.")],
};
const office = (values = {}) => ({ team: { fertig_seit_rueckblick: 0, rueckblick_ab: 5, rueckblick: REVIEW, meeting: { rhythmus: "aufgaben", vorschlag: false, grund: "" }, ...values } });

test("als Text steht zuerst, was jetzt gilt, dann alles, was gesagt wurde, der Reihe nach", () => {
  const { title, decision, speeches } = minutes(office());
  assert.deepEqual([title, decision], ["Meeting 2, 28.12.2026", "Erst laden, dann melden."]);
  assert.deepEqual(speeches.map(({ role, person, kind, text, silent }) => [role, person, kind, text, silent]), [
    ["Prüfer", null, "Urteil über die vorige Änderung", "Nicht messbar.", false],
    ["Leitung", "leitung", "Rückblick", "Nichts Neues.", true],
    ["Leitung", "leitung", "Änderung für die nächste Runde", "Erst laden, dann melden.", false],
  ]);
  assert.equal(new Set(speeches.map(({ id }) => id)).size, 3, "die Leitung spricht zweimal");
  assert.equal(minutes({ team: { rueckblick: { ...REVIEW, datum: "" } } }).title, "Meeting 2");
});

test("was ein Meeting vorschlug, gilt noch nicht, und Widersprüche stehen dabei", () => {
  const rueckblick = { ...REVIEW, aenderung: "", vorschlag: "Hol zuerst main.", widersprueche: "Spiel will kleinere Lieferungen, Industrie größere.", beitraege: [speech("Prüfer", "zusammenfassung", "Drei Konflikte, immer beim Pushen.")] };
  const { decision, proposal, conflicts, speeches } = minutes(office({ rueckblick }));
  assert.deepEqual([decision, proposal, conflicts], ["", rueckblick.vorschlag, rueckblick.widersprueche]);
  assert.equal(speeches[0].kind, "Zusammenfassung");
  assert.equal(outcome(rueckblick), "Das Meeting ist vorbei. Vorgeschlagen: Hol zuerst main.");
  const before = minutes(office());
  assert.deepEqual([before.proposal, before.conflicts], ["", ""]);
});

test("einberufen geht nur mit einem Team, und nie zwei zugleich", () => {
  const meeting = { rhythmus: "knopf", vorschlag: false, grund: "Auf Knopfdruck." };
  const facts = (values, board = null) => invitation({ ...office(values), board });
  assert.deepEqual([facts({ meeting }).callable, facts({ meeting }).running], [true, null]);
  assert.equal(invitation({ team: null }), null);
  const running = facts({ meeting }, { meeting: { nummer: 3, seit: "2026-12-28T15:00:00+01:00" } });
  assert.equal(running.callable, false);
  assert.match(running.running, /^Meeting 3 läuft/);
});

test("ohne Meeting gibt es nichts zu lesen", () => {
  for (const none of [null, { team: null }, office({ rueckblick: null })]) assert.equal(minutes(none), null);
});

test("die Liste sagt, wann das nächste fällig ist", () => {
  const at = (done, from = 5) => invitation(office({ fertig_seit_rueckblick: done, rueckblick_ab: from }));
  assert.deepEqual([0, 1, 4, 5, 7].map((done) => [at(done).due, at(done).next]), [
    [false, "Fällig ist es nach je 5 fertigen Aufgaben. Bis jetzt ist es keine."],
    [false, "Fällig ist es nach je 5 fertigen Aufgaben. Bis jetzt ist es 1."],
    [false, "Fällig ist es nach je 5 fertigen Aufgaben. Bis jetzt sind es 4."],
    [true, "5 Aufgaben sind seit dem letzten Rückblick fertig. Zeit für den nächsten."],
    [true, "7 Aufgaben sind seit dem letzten Rückblick fertig. Zeit für den nächsten."],
  ]);
  assert.equal(at(0, 1).next, "Fällig ist es nach jeder fertigen Aufgabe. Bis jetzt ist es keine.");
  assert.equal(at(1, 1).next, "Eine Aufgabe ist seit dem letzten Rückblick fertig. Zeit für den nächsten.");
});

test("in einem anderen Rhythmus drängt nichts, und da steht, was der Server dazu sagt", () => {
  const by = (rhythmus) => invitation(office({ fertig_seit_rueckblick: 7, meeting: { rhythmus, vorschlag: true, grund: "Seit dem letzten sind 7 fertig." } }));
  for (const rhythm of ["feierabend", "woche", "knopf"]) assert.deepEqual([by(rhythm).due, by(rhythm).next], [false, "Seit dem letzten sind 7 fertig."]);
  assert.deepEqual([by("aufgaben").due, by("aufgaben").next], [true, "7 Aufgaben sind seit dem letzten Rückblick fertig. Zeit für den nächsten."]);
});

test("noch einmal ansehen geht nur, wenn jemand etwas beigetragen hat", () => {
  assert.deepEqual([invitation(office()).last, invitation(office()).playable], ["Meeting 2, 28.12.2026", true]);
  assert.equal(invitation(office({ rueckblick: { ...REVIEW, beitraege: [] } })).playable, false);
  const never = invitation(office({ rueckblick: null }));
  assert.deepEqual([never.last, never.playable], [null, false]);
  assert.equal(invitation({ team: null }), null);
  assert.equal(invitation(null), null);
});

test("die Leiste sagt, wer dran ist", () => {
  const status = { number: 2, turn: 0, turns: 7, role: "", paused: false };
  const text = (values) => progress({ ...status, ...values }).text;
  assert.equal(progress(status).title, "Meeting 2");
  assert.equal(text({}), "Alle kommen an den Tisch");
  assert.equal(text({ turn: 3, role: "Grafik" }), "Grafik, 3 von 7");
  assert.equal(text({ turn: 3, role: "Grafik", paused: true }), "Pause, 3 von 7");
  assert.equal(text({ paused: true }), "Pause");
});

test("am Ende steht unter dem Raum, was sich ändert", () => {
  assert.equal(outcome(REVIEW), "Das Meeting ist vorbei. Ab jetzt gilt: Erst laden, dann melden.");
  assert.equal(outcome({ aenderung: "" }), "Das Meeting ist vorbei");
});

test("beim Vorschlag steht, wer darüber entscheidet, je Büro", () => {
  const place = { ...office({ rueckblick: { ...REVIEW, vorschlag: "Hol zuerst main." } }), id: "x" };
  const rule = (buero, entscheidet) => ({ buero, regel: { entscheidet } });
  assert.match(minutes(place, [{ buero: "x", regel: null }, rule("x", "nutzer")]).decides, /^Du entscheidest/);
  assert.match(minutes(place, [rule("y", "leitung")]).decides, /^Du entscheidest/);
  assert.match(minutes(place, [rule("x", "leitung")]).decides, /entscheidet die Leitung/);
});
