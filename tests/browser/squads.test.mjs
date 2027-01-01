import assert from "node:assert/strict";
import { test } from "node:test";

import { beginSquad, cancelSquad, copySquad, dismissSquad, preferSquad, removeSquad, retrySquad, saveSquad, squadOutlook } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { arrivals, callers, candidates, chosenSquad, cost, others, progress, proposal, selectable, someAreHere, withMember } from "../../src/officorama/buero/adapters/static/squads.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const SONNET = { modell: "sonnet", aufwand: "medium" };
const plain = (text) => text.replaceAll("\u00a0", " ");
const role = (name, aufgabe = `macht ${name}`) => ({ name, aufgabe, ausgeblendet: false });
const member = (rolle, values = {}) => ({ rolle, mit: null, fortsetzen: false, auftrag: "", ...values });
const person = (rolle, zustand = "arbeitet") => ({ rolle, zustand });
const squad = (name, ...mitglieder) => ({ name, mitglieder });
const ALL = squad("Alle", member("Leitung"), member("Spiel", { fortsetzen: true, auftrag: "Bau den Kran" }), member("Ton", { mit: SONNET }));
const office = (values = {}) => ({
  id: "hafen",
  name: "Hafen",
  gefunden: true,
  rollen: [role("Leitung"), role("Spiel"), role("Ton")],
  rollen_ausgeblendet: [],
  modelle: { alle: { modell: "opus", aufwand: "xhigh" }, rollen: [] },
  personen: [],
  teams: [ALL],
  teamstart: null,
  ...values,
});
const state = (place, values = {}) => ({ zeit: NOW, bueros: [place], rechner: null, limits: null, ...values });
const OUTLOOK = { ram_mb: { Leitung: 512, Spiel: 2048 }, ram_mb_sonst: 1024, gespraeche: { Spiel: { titel: "Greifer", zeit: "2026-12-28T11:20:00+01:00" } }, macht_weiter: {}, karten: {} };
const look = (place, { off = [], outlook = OUTLOOK, which = ALL } = {}) => candidates(state(place), place, which, new Set(off), outlook);

test("gemeint ist das gewählte Team, sonst das erste", () => {
  const few = squad("Wenige", member("Ton"));
  const place = office({ teams: [ALL, few] });
  assert.equal(chosenSquad(place, "Wenige"), few);
  assert.equal(chosenSquad(place, "Gelöscht"), ALL);
  assert.equal(chosenSquad(office({ teams: [] }), "Alle"), null);
});

test("wer da ist, hat keinen Haken; abgewählt ist nur für heute", () => {
  const rows = look(office({ personen: [person("Leitung"), person("Spiel", "weg")] }), { off: ["Ton"] });
  assert.deepEqual(rows.map(({ id, state: where, ticked }) => [id, where, ticked]), [["Leitung", "here", false], ["Spiel", "free", true], ["Ton", "free", false]]);
  assert.equal(rows[0].about, "Ist schon da");
  assert.deepEqual(rows.map(({ ram }) => ram), [null, 2048, 1024]);
  assert.equal(rows[1].task, "Bau den Kran");
});

test("wessen Start scheiterte, lässt sich gleich wieder anhaken", () => {
  const place = office({ personen: [{ ...person("Leitung", "wartet_auf_dich"), ohne_sitzung: true }, { ...person("Spiel", "wartet_auf_dich"), ohne_sitzung: false }] });
  assert.deepEqual(look(place).map(({ state: where, ticked }) => [where, ticked]), [["free", true], ["here", false], ["free", true]]);
});

test("bei jedem steht, womit er beginnt", () => {
  const about = (outlook) => look(office(), { outlook }).map((row) => row.about);
  assert.match(about(OUTLOOK)[1], /„Greifer“ \(11:20\) · Opus, xhigh/);
  assert.equal(about(null)[2], "Beginnt neu · Sonnet, medium");
  assert.match(about({ ...OUTLOOK, gespraeche: {} })[1], /^Beginnt neu, denn ein letztes Gespräch gibt es nicht/);
  for (const unsure of [null, { ...OUTLOOK, gespraeche: null }]) assert.match(about(unsure)[1], /^Setzt das letzte Gespräch fort/);
  assert.deepEqual(look(office(), { outlook: null }).map(({ ram }) => ram), [null, null, null]);
});

test("ohne eigenen Auftrag steht da, wer von selbst weitermacht und wer auf den Nutzer wartet", () => {
  const macht_weiter = { Leitung: "2026-12-27T23:56:00+01:00", Spiel: "2026-12-28T08:10:00+01:00", Tester: "2026-12-28T08:10:00+01:00" };
  const outlook = { ...OUTLOOK, macht_weiter };
  const which = squad("Alle", member("Leitung"), member("Spiel", { fortsetzen: true }), member("Ton"));
  const about = (of) => look(office(), { outlook, which: of }).map((row) => row.about);
  assert.deepEqual(about(which), [
    "Macht weiter, Übergabe von gestern 23:56 · Opus, xhigh",
    "Macht weiter: „Greifer“ (11:20) · mit der Übergabe von 08:10 · Opus, xhigh",
    "Wartet auf dich · Opus, xhigh",
  ]);
  // Ein eigener Auftrag geht vor und steht in der Zeile darunter.
  assert.equal(about(squad("Alle", member("Leitung", { auftrag: "Räum auf" })))[0], "Beginnt neu · Opus, xhigh");
  assert.match(look(office(), { outlook: { ...OUTLOOK, macht_weiter: { Leitung: "2026-12-24T18:00:00+01:00" } } })[0].about, /Übergabe von 24\.12\. 18:00/);
});

test("welche Karte mitkommt, steht auch bei eigenem Auftrag da", () => {
  const which = squad("Alle", member("Leitung", { auftrag: "Räum auf" }), member("Spiel", { fortsetzen: true, auftrag: "Bau" }), member("Ton"));
  const outlook = { ...OUTLOOK, karten: { Leitung: [12], Spiel: [7, 9], Tester: [3] } };
  const about = () => look(office(), { outlook, which }).map((row) => row.about);
  assert.deepEqual(about(), [
    "Beginnt neu · Karte 12 kommt mit · Opus, xhigh",
    "Macht weiter: „Greifer“ (11:20) · Karten 7 und 9 kommen mit · Opus, xhigh",
    "Wartet auf dich · Opus, xhigh",
  ]);
  speak("en");
  assert.match(about()[0], / · card 12 comes along · /i);
  assert.match(about()[1], / · cards 7 and 9 come along · /i);
  speak("de");
});

test("fehlende und ausgeblendete Rollen kommen nicht mit, und es steht da, was sie machen", () => {
  const which = squad("Alle", member("Ton"), member("Netze"), member("Tester"), member("Unbekannt"));
  const place = office({ rollen: [role("Leitung")], rollen_ausgeblendet: [role("Ton")] });
  const club = office({ id: "verein", rollen: [role("netze", "flickt Netze")] });
  const rows = candidates(state(place, { bueros: [place, club] }), place, which, new Set(), OUTLOOK);
  assert.deepEqual(rows.map((row) => row.state), ["hidden", "missing", "missing", "missing"]);
  assert.ok(rows.every(({ ticked, ram }) => !ticked && ram === null));
  assert.deepEqual([rows[0].duty, rows[1].duty, rows[3].duty], ["", "flickt Netze", ""]);
  assert.ok(rows[2].duty, "was Tester machen, weiß das Büro");
});

test("vor dem Start steht da, was es braucht und ob es reicht", () => {
  const limits = { stand: NOW, woche: { prozent: 43, neu_um: "2026-12-31T09:00:00+01:00" } };
  const say = (values, options) => {
    const { lines, short } = cost(state(office(), values), look(office(), options), options?.outlook === undefined ? OUTLOOK : options.outlook);
    return [short, ...lines.map(plain)];
  };
  const machine = (free) => ({ rechner: { ram_gesamt_mb: 32_768, ram_mb: 32_768 - free } });
  assert.deepEqual(say({ ...machine(10_240), limits }), [
    false,
    "Das braucht etwa 3,5 GB Arbeitsspeicher. Frei sind 10,0 GB.",
    "Vom Wochenlimit sind 43 % verbraucht, neu beginnt es 31.12. 09:00 Uhr.",
  ]);
  const [short, , why] = say(machine(2048));
  assert.deepEqual([short, why], [true, "So viel ist nicht frei. Lass jemanden weg oder schließ vorher ein anderes Programm."]);
  assert.deepEqual(say(machine(2048), { off: ["Spiel"] })[0], false);
  assert.match(say({})[1], /Wie viel frei ist, lässt sich gerade nicht messen/);
  const unmeasured = { ...OUTLOOK, ram_mb: {}, ram_mb_sonst: null };
  assert.match(say(machine(2048), { outlook: unmeasured })[1], /noch nicht gemessen\. Frei sind 2,0 GB/);
  assert.match(say({}, { outlook: unmeasured })[1], /noch nicht gemessen\.$/);
  assert.deepEqual(say(machine(2048), { outlook: null }), [false]);
  assert.deepEqual(say(machine(2048), { off: ["Leitung", "Spiel", "Ton"] }), [false]);
});

const start = (laeuft, ...rows) => office({ teamstart: { name: "Alle", laeuft, mitglieder: rows.map(([rolle, stand, grund = null, fresh = false]) => ({ rolle, stand, grund, neu_begonnen: fresh })) } });

test("wie weit der Start ist, steht bei jedem und in der Überschrift", () => {
  const coming = start(true, ["Leitung", "da"], ["Spiel", "startet", null, true], ["Ton", "wartet"]);
  assert.equal(progress(coming), "„Alle“ kommt: 1 von 3");
  assert.equal(callers(coming).bar, "Team: 1 von 3");
  assert.deepEqual(arrivals(coming).map(({ about }) => about), ["Ist da", "Startet … · Ihr letztes Gespräch gibt es nicht mehr, sie beginnt neu.", "Kommt gleich dran"]);
  const failed = start(false, ["Leitung", "war_da"], ["Spiel", "gescheitert", "Kein Terminal."]);
  assert.equal(progress(failed), "„Alle“ ist nicht ganz da");
  assert.deepEqual(arrivals(failed).map(({ about, failed: again }) => [about, again]), [["War schon da", false], ["Kein Terminal.", true]]);
  assert.equal(progress(start(false, ["Leitung", "da"], ["Spiel", "abgebrochen"])), "„Alle“ ist abgebrochen");
  assert.equal(progress(start(false, ["Leitung", "da"], ["Spiel", "war_da"])), "„Alle“ ist da");
  assert.equal(progress(start(false, ["Leitung", "da"], ["Spiel", "still"])), "„Alle“ ist gestartet, aber noch nicht ganz da");
  assert.equal(progress(start(false, ["Leitung", "gescheitert"], ["Spiel", "still"])), "„Alle“ ist nicht ganz da");
});

test("im leeren Büro steht der Knopf groß in der Mitte, sonst in der Leiste", () => {
  assert.deepEqual(callers(office()), { bar: "", middle: "Team starten", note: "„Alle“, 3 Rollen", resumes: false });
  assert.equal(callers(office({ teams: [] })).middle, "Team zusammenstellen");
  assert.deepEqual(callers(office({ personen: [person("Spiel")] })), { bar: "Team starten", middle: "", note: "", resumes: false });
  assert.equal(callers(office({ personen: [person("Spiel", "weg")] })).bar, "");
  for (const nowhere of [null, office({ gefunden: false }), office({ rollen: [] })]) assert.deepEqual(callers(nowhere), { bar: "", middle: "", note: "", resumes: false });
});

test("nach einem Feierabend macht der große Knopf dort weiter, und das feste Team startet man in der Leiste", () => {
  const evening = { tagesabschluss: { tag: "2026-12-28", fertig: true, weiter: ["Leitung", "Spiel"], modelle: [] }, feierabend: { vorbei: NOW } };
  assert.deepEqual(callers(office(evening)), {
    bar: "Team starten", middle: "Weitermachen", note: "Mit frischen Sitzungen und ihrem nächsten Schritt: Leitung und Spiel", resumes: true,
  });
  assert.equal(callers(office({ ...evening, personen: [person("Spiel")] })).resumes, false);
});

test("vorgeschlagen ist, wer da ist, sonst alle Rollen", () => {
  const names = ({ mitglieder }) => mitglieder.map(({ rolle }) => rolle);
  const some = office({ personen: [person("Ton"), person(null), person("Spiel", "weg")] });
  assert.deepEqual(names(proposal(some)), ["Ton"]);
  assert.deepEqual(names(proposal(some, true)), ["Leitung", "Spiel", "Ton"]);
  assert.deepEqual(names(proposal(office())), ["Leitung", "Spiel", "Ton"]);
  assert.equal(proposal(office()).name, "Alle");
  assert.deepEqual([someAreHere(some), someAreHere(office())], [true, false]);
});

test("zur Wahl stehen die Rollen und wen das Team außerdem nennt", () => {
  assert.deepEqual(selectable(office(), squad("Alle", member("Netze"), member("Ton"))), ["Leitung", "Spiel", "Ton", "Netze"]);
  const club = office({ id: "verein", name: "Verein" });
  const gone = office({ id: "weg", gefunden: false });
  assert.deepEqual(others({ bueros: [office(), club, gone] }, office()), [{ id: "verein", name: "Verein" }]);
});

test("jeder Knopf fragt den Server genau das", async () => {
  const asked = [];
  const server = {
    token: "k",
    fetch: async (path, { body } = {}) => {
      asked.push([decodeURIComponent(path), body && JSON.parse(body)]);
      return { ok: true, status: body ? 204 : 200, json: async () => OUTLOOK };
    },
  };
  await saveSquad(server, "häfen", ALL, "Früher");
  await removeSquad(server, "häfen", "Alle");
  await preferSquad(server, "häfen", "Alle");
  await copySquad(server, "häfen", "Alle", "turm");
  await beginSquad(server, "häfen", "Alle", ["Ton"]);
  await cancelSquad(server, "häfen");
  await retrySquad(server, "häfen", "Ton");
  await dismissSquad(server, "häfen");
  assert.deepEqual((await squadOutlook(server, "häfen")).answer, OUTLOOK);
  assert.deepEqual(asked.map(([path, body]) => [path.split("/teams")[1], body]), [
    ["", { ...ALL, bisher: "Früher" }],
    ["/loeschen", { name: "Alle" }],
    ["/standard", { name: "Alle" }],
    ["/kopieren", { name: "Alle", nach: "turm" }],
    ["/starten", { name: "Alle", rollen: ["Ton"] }],
    ["/abbrechen", {}],
    ["/nochmal", { rolle: "Ton" }],
    ["/gesehen", {}],
    ["/bedarf", undefined],
  ]);
});

test("eine neue Rolle kommt ans Ende des Teams, und das Team bleibt sonst, wie es ist", () => {
  const before = { name: "Alle", mitglieder: [{ rolle: "Spiel", mit: { modell: "sonnet", aufwand: "low" }, fortsetzen: true, auftrag: "x" }] };
  assert.deepEqual(withMember(before, "Ton"), {
    name: "Alle",
    mitglieder: [...before.mitglieder, { rolle: "Ton", mit: null, fortsetzen: false, auftrag: "" }],
  });
  assert.equal(before.mitglieder.length, 1);
});
