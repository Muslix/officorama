import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { backups, chooseBackupFolder, copyAddress, copyIntoProject, previewBackup, restoreBackup } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { preview, rows, standing, when } from "../../src/officorama/buero/adapters/static/backups.mjs";
import { forYou } from "../../src/officorama/buero/adapters/static/foryou.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const plain = (words) => words.replace(/\u00a0/g, " ");

beforeEach(() => speak("de"));

test("wann eine Sicherung entstand, in der Zeit des Servers", () => {
  assert.equal(when("2026-12-28T00:01:00+01:00", NOW), "heute, 00:01");
  assert.equal(when("2026-12-27T23:59:00+01:00", NOW), "gestern, 23:59");
  assert.equal(when("2026-12-25T09:10:00+01:00", NOW), "Freitag, 25. Dezember, 09:10");
  assert.equal(when("2026-12-31T23:59:00+01:00", "2027-01-01T08:00:00+01:00"), "gestern, 23:59");
  speak("en");
  assert.equal(when("2026-12-28T09:10:00+01:00", NOW), "today, 09:10");
});

test("bei jeder steht, warum es sie gibt, wenn es nicht die tägliche ist", () => {
  const backup = (name, anlass, beiseite = false) => ({ name, zeit: NOW, anlass, beiseite });
  const sicherungen = [backup("a", "taeglich"), backup("b", "aufbau"), backup("c", "wiederherstellen", true)];
  assert.deepEqual(rows({ sicherungen }, NOW), [
    { id: "a", when: "heute, 15:02", note: "" },
    { id: "b", when: "heute, 15:02", note: "vor einem Update" },
    { id: "c", when: "heute, 15:02", note: "vor dem Wiederherstellen, beim Büro, nicht im gewählten Ordner" },
  ]);
});

test("wie es steht", () => {
  assert.match(standing({ zuletzt: null, hinweis: null }, NOW), /^Noch gibt es nichts zu sichern/);
  assert.equal(standing({ zuletzt: NOW, hinweis: null }, NOW), "Zuletzt gesichert: heute, 15:02. Jeden Tag kommt eine dazu. Wie lange sie bleibt, steht in den Einstellungen.");
  const hinweis = "im Ordner E:\\ ist kein Platz mehr";
  assert.equal(standing({ zuletzt: null, hinweis }, NOW), "Heute klappt es nicht: im Ordner E:\\ ist kein Platz mehr.");
  assert.equal(standing({ zuletzt: "2026-12-27T09:10:00+01:00", hinweis }, NOW), "Heute klappt es nicht: im Ordner E:\\ ist kein Platz mehr. Zuletzt gesichert: gestern, 09:10.");
});

const card = (nummer, values) => ({ nummer, art: "karte", titel: "Kran", was: "aendert_sich", worin: [], von: null, nach: null, ...values });
const answer = (values) => ({ aenderung: 5, aendert: [], bleibt: [], verlauf: 0, bueros: null, ...values });

test("was sich ändert, Karte für Karte", () => {
  const aendert = [
    card(1, { worin: ["texte", "spalte", "prioritaet"], von: "fertig", nach: "pruefen" }),
    card(2, { worin: ["fuer", "arbeit", "entscheidung"] }),
    card(3, { art: "frage", titel: "Offen?", worin: ["antwort"] }),
    card(4, { was: "wird_ausgeblendet" }),
    card(5, { was: "kommt_zurueck", worin: ["texte"] }),
    card(6, { was: "anderer_platz" }),
  ];
  const { lost, same, rows: lines, notes } = preview(answer({ aendert, bleibt: [7, 9] }));
  assert.deepEqual([lost, same], [false, false]);
  assert.deepEqual(lines.map(({ title }) => title), ["1 · Kran", "2 · Kran", "3 · Offen?", "4 · Kran", "5 · Kran"]);
  assert.deepEqual(lines.map(({ what }) => what), [
    "Aus „Fertig“ zurück nach „Prüfen“. Anders: Text und Priorität.",
    "Anders: für wen, wer daran arbeitet und Entscheidung über die Idee.",
    "Anders: Antwort.",
    "Wird ausgeblendet, damals hing sie nicht am Board.",
    "Hängt dann wieder am Board.",
  ]);
  assert.deepEqual(notes, ["Eine weitere Karte liegt dann an einem anderen Platz.", "Die Nummern 7 und 9 sind inzwischen etwas anderes und bleiben, wie sie sind."]);
});

test("ändert sich nichts oder nur die Reihenfolge, steht das da", () => {
  assert.deepEqual(preview(answer({})), { lost: false, same: true, rows: [], notes: [] });
  const moved = preview(answer({ aendert: [card(1, { was: "anderer_platz" }), card(2, { was: "anderer_platz" })] }));
  assert.deepEqual([moved.same, moved.rows, moved.notes], [false, [], ["Nur 2 Karten liegen dann an einem anderen Platz."]]);
});

test("fehlen nur Kommentare und Verlauf, ist es nicht genau so", () => {
  const { same, rows: lines, notes } = preview(answer({ verlauf: 3 }));
  assert.deepEqual([same, lines, notes], [false, [], ["3 Einträge aus Kommentaren und Verlauf fehlen hier und kommen dazu."]]);
  const earlier = preview(answer({ datei_gilt: true, danach_leer: true }));
  assert.deepEqual([earlier.same, earlier.notes.length], [false, 1]);
  assert.match(earlier.notes[0], /ist das Board leer, bis du die Aufgaben von dort wieder aufs Board holst/);
  const beside = preview(answer({ datei_gilt: true, danach_leer: false }));
  assert.equal(beside.notes.length, 1);
  assert.match(beside.notes[0], /hängt am Board nur, was damals schon daran hing, bis du die Aufgaben von dort wieder aufs Board holst/);
  assert.deepEqual(preview(answer({ verlauf: 1 })).notes, ["Ein Eintrag aus Kommentaren und Verlauf fehlt hier und kommt dazu."]);
});

test("ist board.db verloren, kommen alle Büros zurück", () => {
  const bueros = [{ id: "a", name: "Hafen", karten: 11, fragen: 1, wissen: 4, uebergaben: 2 }, { id: "b", name: null, karten: 1, fragen: 0, wissen: 0, uebergaben: 0 }, { id: "c", name: "Turm", karten: 0, fragen: 0, wissen: 0, uebergaben: 1 }, { id: "d", name: "Kai", karten: 0, fragen: 0, wissen: 0, uebergaben: 0 }];
  const { lost, same, rows: lines } = preview(answer({ aenderung: null, bueros }));
  assert.deepEqual([lost, same], [true, false]);
  assert.deepEqual(lines, [
    { id: "a", title: "Hafen", what: "11 Karten, 1 Frage, 4 Einträge im Wissen und 2 Übergaben" },
    { id: "b", title: "Ein Büro, das gerade nicht offen ist", what: "1 Karte" },
    { id: "c", title: "Turm", what: "1 Übergabe" },
    { id: "d", title: "Kai", what: "0 Karten" },
  ]);
});

test("die Warnung führt zur Ansicht", () => {
  const notice = { id: "sicherung:20261225", art: "warnung", buero: null, person: null, text: "Alt", seit: NOW, vorschlag: null };
  const state = (bueros) => ({ zeit: NOW, bueros, fuer_dich: [notice, { ...notice, id: "limit:1" }] });
  const office = { id: "a", name: "Hafen", personen: [] };
  assert.deepEqual(forYou(state([office])).map(({ target }) => target), [{ backups: true }, null]);
  assert.deepEqual(forYou(state([])).map(({ target }) => target), [null, null]);
  assert.equal(plain(forYou(state([office]))[0].name), "Alle Büros");
});

/** Ein Server, der sich merkt, was er gefragt wurde. */
function fake(status, content) {
  const asked = [];
  const fetch = async (path, { method = "GET", headers = {}, body = "null" } = {}) => {
    asked.push([method, path, JSON.parse(body), headers["X-Officorama-Kennzeichen"]]);
    return new Response(status === 204 ? null : content, { status });
  };
  return { asked, server: { fetch, token: "k" } };
}

test("gefragt wird ohne Kennzeichen, geändert nur damit", async () => {
  const { asked, server } = fake(200, '{"ordner": "E:"}');
  assert.deepEqual(await backups(server, "a/b"), { answer: { ordner: "E:" }, trouble: null });
  await previewBackup(server, "a", "x y");
  await restoreBackup(server, "a", "x", 7);
  await chooseBackupFolder(server, null);
  await copyIntoProject(server, "a", true);
  assert.deepEqual(asked, [
    ["GET", "/api/bueros/a%2Fb/sicherungen", null, undefined],
    ["GET", "/api/bueros/a/sicherungen/x%20y", null, undefined],
    ["POST", "/api/bueros/a/sicherungen/x/wiederherstellen", { aenderung: 7 }, "k"],
    ["POST", "/api/sicherung/ordner", { ordner: null }, "k"],
    ["POST", "/api/bueros/a/kopie", { an: true }, "k"],
  ]);
  assert.equal(copyAddress("a/b", "md"), "/api/bueros/a%2Fb/board/kopie?art=md");
});

test("jede Absage ist ein Satz", async () => {
  const said = async (status, content) => (await backups(fake(status, content).server, "a")).trouble;
  assert.equal(await said(404, '{"detail": "Dieses Büro gibt es nicht."}'), "Dieses Büro gibt es nicht.");
  assert.equal(await said(500, "kaputt"), "Das ließ sich gerade nicht lesen.");
  const silent = { fetch: async () => { throw new TypeError(); }, token: "k" };
  assert.deepEqual(await backups(silent, "a"), { answer: null, trouble: "Das Büro antwortet nicht." });
});
