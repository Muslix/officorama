import assert from "node:assert/strict";
import { test } from "node:test";

import { bringRules, previewRules } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { begun, beside, chosen, counted, done, groups, kept, nothing, notice, obstacle, pressWords, staying, wanted } from "../../src/officorama/buero/adapters/static/bringing.mjs";

const place = (...ueberschriften) => ({ datei: "docs/team/ABLAUF.md", ueberschriften });
const passage = (id, values = {}) => ({
  id, text: `Regel ${id}`, stellen: [place("Ablauf", "Arbeiten")], fuer: [], angehakt: true, regelt_buero: null, am_board: false, am_board_fuer: [], gesehen: false, uebersehen: false, ...values,
});
const preview = (absaetze, values = {}) => ({ pruefsumme: "3f", platz: 57, absaetze, ausserdem: null, ...values });
const GROWN = preview([
  passage("a", { stellen: [place("Ablauf", "Rollen")], angehakt: false, regelt_buero: "rollen" }),
  passage("b", { fuer: ["Grafik"] }),
  passage("c", { angehakt: false, am_board: true }),
  passage("d", { angehakt: false, gesehen: true }),
  passage("e", { stellen: [{ datei: "docs/team/LEITUNG.md", ueberschriften: [] }] }),
]);

test("jeder Absatz steht unter seiner Überschrift, mit dem Grund, wenn er nicht angehakt ist", () => {
  const all = groups(GROWN, begun(GROWN));
  assert.deepEqual(all.map(({ title, file, rows }) => [title, file, rows.map(({ id }) => id)]), [
    ["Ablauf › Rollen", "docs/team/ABLAUF.md", ["a"]],
    ["Ablauf › Arbeiten", "docs/team/ABLAUF.md", ["b", "c", "d"]],
    ["", "docs/team/LEITUNG.md", ["e"]],
  ]);
  const [a, b, c, d] = all.flatMap(({ rows }) => rows);
  assert.match(a.why, /^Das regelt das Büro: Die Rollen/);
  assert.deepEqual([b.on, b.whom, b.why], [true, "Für Grafik", ""]);
  assert.deepEqual([c.on, c.there, c.why], [true, true, "Steht schon am Board"]);
  assert.deepEqual([d.on, d.why], [false, "Das hast du beim letzten Mal schon gesehen"]);
});

test("für jeden Grund des Servers gibt es einen Satz", () => {
  for (const by of ["rollen", "board", "uebergabe", "meeting", "zugleich", "datei", "offen", "kommentar", "durchgestrichen"]) {
    const one = preview([passage("a", { regelt_buero: by, angehakt: false })]);
    assert.ok(groups(one, begun(one))[0].rows[0].why.length > 10, by);
  }
});

test("was nicht mitkommt, steht noch einmal da, auch was der Nutzer selbst abwählt", () => {
  const choices = chosen(begun(GROWN), "b", { on: false });
  assert.deepEqual(staying(GROWN, choices).map(({ id }) => id), ["a", "b", "d"]);
  assert.equal(staying(GROWN, choices)[1].why, "Du willst es nicht übernehmen");
  assert.deepEqual(staying(GROWN, chosen(choices, "a", { on: true })).map(({ id }) => id), ["b", "d"]);
});

test("was die Vorschau früher ausließ, sagt das, hier und rechts", () => {
  const missed = preview([passage("a", { angehakt: false, uebersehen: true })]);
  assert.match(groups(missed, begun(missed))[0].rows[0].why, /^Das fehlte in der Vorschau/);
  assert.match(staying(missed, begun(missed))[0].why, /^Das fehlte in der Vorschau/);
});

test("ein Satz nennt, was in der Datei außer Regeln steht", () => {
  const file = (values) => ({ datei: "docs/team/AUFGABEN.md", kopf: false, abschnitte: [], ...values });
  const start = "In docs/team/AUFGABEN.md steht noch mehr, das nicht nach einer Regel aussieht: ";
  const said = (values) => beside(preview([], { ausserdem: file(values) }));
  assert.equal(beside(preview([])), "");
  assert.equal(said({ kopf: true }), `${start}Zeilen am Anfang.`);
  assert.equal(said({ abschnitte: ["In Arbeit"] }), `${start}„In Arbeit“.`);
  assert.equal(said({ kopf: true, abschnitte: ["In Arbeit", "Ideen"] }), `${start}Zeilen am Anfang, „In Arbeit“ und „Ideen“.`);
});

test("gilt es am Board für andere, steht das dabei, und rechts, bis der Nutzer es einmal sah", () => {
  const there = { angehakt: false, am_board: true };
  const shown = preview([
    passage("a", { ...there, am_board_fuer: ["Spiel"] }),
    passage("b", { ...there, am_board_fuer: ["Spiel"], gesehen: true }),
    passage("c", { ...there, am_board_fuer: ["Ton", "Spiel"], fuer: ["Spiel", "Ton"] }),
  ]);
  const words = "Steht schon am Board, aber nicht für dieselben. Am Board: Für Spiel. In der Datei: Für alle";
  assert.deepEqual(groups(shown, begun(shown))[0].rows.map(({ why }) => why), [words, words, "Steht schon am Board"]);
  assert.deepEqual(staying(shown, begun(shown)).map(({ id, why }) => [id, why]), [["a", words]]);
  assert.deepEqual(wanted(shown, begun(shown)), []);
});

test("der Server bekommt, was angehakt ist, wie der Nutzer es geändert hat", () => {
  const choices = chosen(chosen(begun(GROWN), "b", { words: "  Anders. ", roles: [] }), "a", { on: true });
  assert.deepEqual(wanted(GROWN, choices), [
    { text: "Regel a", fuer: [] },
    { text: "Anders.", fuer: [] },
    { text: "Regel e", fuer: [] },
  ]);
  assert.equal(counted(GROWN, choices), "3 von 5 Absätzen werden Arbeitsregeln. 1 steht schon am Board.");
  assert.equal(pressWords(GROWN, choices), "3 Regeln übernehmen");
  const none = chosen(chosen(begun(GROWN), "b", { on: false }), "e", { on: false });
  assert.equal(pressWords(GROWN, none), "Nichts davon übernehmen");
  assert.equal(counted(preview([passage("a")]), begun(preview([passage("a")]))), "1 von 1 Absätzen wird eine Arbeitsregel.");
});

test("ohne Text oder ohne Platz geht es nicht", () => {
  const choices = begun(GROWN);
  assert.equal(obstacle(GROWN, choices), "");
  assert.match(obstacle(GROWN, chosen(choices, "b", { words: " " })), /keinen Text/);
  assert.match(obstacle({ ...GROWN, platz: 1 }, choices), /1 Regel zu viel: Am Board ist noch Platz für 1/);
});

test("ändert sich die Datei, bleibt, was er an den übrigen Absätzen wollte", () => {
  const choices = chosen(begun(GROWN), "b", { words: "Anders.", on: false });
  const now = preview([passage("b"), passage("neu")]);
  assert.deepEqual(kept(choices, now), { b: { on: false, words: "Anders.", roles: ["Grafik"] }, neu: { on: true, words: "Regel neu", roles: [] } });
});

test("über den Regeln steht, ob eine Datei noch gilt", () => {
  const office = (regeldateien) => ({ regeldateien });
  assert.equal(notice(null), null);
  assert.equal(notice(office(null)), null);
  const one = notice(office({ dateien: ["docs/team/ABLAUF.md"], neu: 9, uebernommen_am: null }));
  assert.match(one.words, /^Noch gilt auch docs\/team\/ABLAUF\.md\./);
  const two = notice(office({ dateien: ["a.md", "b.md"], neu: 9, uebernommen_am: null }));
  assert.match(two.words, /^Noch gelten auch a\.md und b\.md\./);
  const later = notice(office({ dateien: ["a.md"], neu: 2, uebernommen_am: "2026-12-28T09:00:00+01:00" }));
  assert.match(later.words, /^In a\.md stehen 2 Absätze/);
  assert.equal(later.press, "Ansehen …");
});

test("ohne etwas zu holen sagt die Ansicht, warum sie leer ist", () => {
  assert.ok(nothing(null));
  assert.match(nothing({ regeldateien: null }), /nichts mehr/);
  assert.equal(nothing({ regeldateien: { dateien: ["a.md"], neu: 1, uebernommen_am: null } }), "");
  assert.match(done(1), /1 neue Regel\./);
  assert.match(done(0), /^Neues kam nicht dazu/);
});

test("Vorschau und Übernehmen gehen an dieselbe Adresse", async () => {
  const calls = [];
  const fetch = async (path, options) => {
    calls.push([path, options?.method ?? "GET", options?.body && JSON.parse(options.body)]);
    return { ok: true, json: async () => ({ neu: 1 }) };
  };
  const server = { fetch, token: "t" };
  await previewRules(server, "mein hafen");
  await bringRules(server, "mein hafen", "3f", [{ text: "a", fuer: [] }]);
  assert.deepEqual(calls, [
    ["/api/bueros/mein%20hafen/regeldateien", "GET", undefined],
    ["/api/bueros/mein%20hafen/regeldateien", "POST", { pruefsumme: "3f", regeln: [{ text: "a", fuer: [] }] }],
  ]);
});
