import assert from "node:assert/strict";
import { test } from "node:test";

import { chooseSlim, lookSlim } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { asked, audience, begin, counted, differs, isSaved, proposed, shelves, toggled } from "../../src/officorama/buero/adapters/static/slim.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const kept = (values = {}) => ({ plugins: [], server: [], skills: [], werkzeuge: [], ...values });
const there = (art, name, benutzt = 0) => ({ art, name, benutzt });
const facts = (values = {}) => ({
  an: false, gewaehlt: false, bleibt: kept(), rollen: [], seit: "2026-12-22T00:00:00+01:00", vorschlag: null, unlesbar: [],
  vorhanden: [there("plugins", "karten@laden", 3), there("server", "blender", 40), there("werkzeuge", "helfer", 1), there("werkzeuge", "internet")],
  ...values,
});
const PROPOSAL = { bleibt: kept({ plugins: ["karten@laden"], werkzeuge: ["helfer"] }), rollen: [{ rolle: "Grafik", bleibt: kept({ server: ["blender"] }) }] };
const ticked = (shown) => shown.flatMap(({ rows }) => rows.filter(({ on }) => on).map(({ id }) => id));

test("beim ersten Mal steht der Vorschlag da, der Schalter ist aus", () => {
  const known = facts({ vorschlag: PROPOSAL });
  const draft = begin(known);
  assert.deepEqual(asked(draft), { an: false, ...PROPOSAL });
  assert.deepEqual([isSaved(known, draft), differs(known, draft)], [false, false]);
  assert.match(counted(known), /^Angehakt ist ein Vorschlag/);
});

test("ohne Vorschlag bleibt erst einmal alles an", () => {
  const known = facts({ seit: null });
  assert.equal(ticked(shelves(known, begin(known), null)).length, 4);
  assert.match(counted(known), /noch.*nicht gezählt/i);
  assert.deepEqual(shelves(known, begin(known), null).flatMap(({ rows }) => rows.map(({ used }) => used)), ["", "", "", ""]);
});

test("was der Nutzer gespeichert hat, geht vor, und der Vorschlag lässt sich übernehmen", () => {
  const known = facts({ an: true, gewaehlt: true, bleibt: kept({ werkzeuge: ["internet"] }), vorschlag: PROPOSAL });
  const draft = begin(known);
  assert.deepEqual(asked(draft), { an: true, bleibt: known.bleibt, rollen: [] });
  assert.deepEqual([isSaved(known, draft), differs(known, draft)], [true, true]);
  const taken = proposed(known, draft);
  assert.deepEqual(asked(taken), { an: true, ...PROPOSAL });
  assert.deepEqual([isSaved(known, taken), differs(known, taken)], [false, false]);
  assert.equal(counted(known), "Gezählt seit 22.12. in diesem Büro. Was du selbst mit / aufrufst, zählt nicht mit.");
});

test("ein Häkchen gilt für alle oder nur für eine Rolle, zweimal gedrückt ist es weg", () => {
  const known = facts({ gewaehlt: true });
  const start = begin(known);
  const all = toggled(start, null, "werkzeuge/helfer");
  const role = toggled(all, "Grafik", "server/blender");
  assert.deepEqual(asked(role), { an: false, bleibt: kept({ werkzeuge: ["helfer"] }), rollen: [{ rolle: "Grafik", bleibt: kept({ server: ["blender"] }) }] });
  assert.deepEqual(asked(toggled(toggled(role, "Grafik", "server/blender"), null, "werkzeuge/helfer")), asked(start));
  assert.equal(isSaved(known, toggled(role, "Grafik", "server/blender")), false);
});

test("bei einer Rolle steht fest, was schon alle behalten", () => {
  const known = facts({ vorschlag: PROPOSAL });
  const draft = begin(known);
  const rows = (role) => Object.fromEntries(shelves(known, draft, role).flatMap(({ rows: all }) => all.map(({ id, on, fixed }) => [id, [on, fixed]])));
  assert.deepEqual(rows("Grafik"), { "plugins/karten@laden": [true, true], "server/blender": [true, false], "werkzeuge/helfer": [true, true], "werkzeuge/internet": [false, false] });
  assert.deepEqual(rows("Neu")["server/blender"], [false, false]);
  assert.deepEqual(rows(null)["server/blender"], [false, false]);
  const office = { rollen: [{ name: "Grafik" }, { name: "Spiel" }] };
  assert.deepEqual(audience(office, draft).map(({ name, note }) => [name, note]), [["Alle", "behalten 2 davon"], ["Grafik", "behält 1 dazu"], ["Spiel", "wie alle"]]);
  // Behalten es inzwischen alle, ist es für die Rolle nichts Zusätzliches mehr.
  assert.equal(audience(office, toggled(draft, null, "server/blender"))[1].note, "wie alle");
});

test("jede Zeile sagt, was es ist und wie oft es gebraucht wurde", () => {
  const known = facts({
    vorhanden: [there("plugins", "karten@laden", 3), there("plugins", "alt"), there("plugins", "brief@synced", 1), there("werkzeuge", "helfer"), there("werkzeuge", "ganz_neu")],
  });
  const lines = shelves(known, begin(known), null).map(({ title, rows }) => [title, ...rows.map(({ name, about, used }) => [name, about, used])]);
  assert.deepEqual(lines, [
    ["Plugins", ["alt", "", "nie benutzt"], ["brief", "aus deinem Claude-Konto", "1-mal benutzt"], ["karten", "aus laden", "3-mal benutzt"]],
    ["Eingebaute Werkzeuge", ["ganz_neu", "", "nie benutzt"], ["Helfer", "Arbeit an eigene Helfer abgeben", "nie benutzt"]],
  ]);
});

test("was an bleiben soll und gerade fehlt, lässt sich noch abwählen", () => {
  const known = facts({ gewaehlt: true, bleibt: kept({ server: ["karten/alt"] }) });
  const draft = begin(known);
  const [, server] = shelves(known, draft, null);
  assert.deepEqual(server.rows.map(({ name, used, on }) => [name, used, on]), [["blender", "40-mal benutzt", false], ["karten/alt", "gerade nicht da", true]]);
  assert.deepEqual(asked(toggled(draft, null, server.rows[1].id)).bleibt, kept());
});

test("nicht lesbare Dateien werden genannt", () => {
  assert.match(counted(facts({ unlesbar: ["settings.json", ".mcp.json"] })), /Nicht lesbar: settings\.json, \.mcp\.json\./);
  speak("en");
  assert.match(counted(facts({ unlesbar: ["settings.json"] })), /^Counted since 22 Dec.*Not readable: settings\.json\./);
  speak("de");
});

test("gelesen wird ohne, gespeichert mit dem Kennzeichen", async () => {
  const calls = [];
  const fetch = async (path, { body, headers } = {}) => {
    calls.push([path, body && JSON.parse(body), headers?.["X-Officorama-Kennzeichen"]]);
    return { ok: true, status: 200, json: async () => ({ an: true }) };
  };
  const server = { fetch, token: "geheim" };
  assert.deepEqual((await lookSlim(server, "a b")).answer, { an: true });
  await chooseSlim(server, "a", { an: true });
  assert.deepEqual(calls, [["/api/bueros/a%20b/schlank", undefined, undefined], ["/api/bueros/a/schlank", { an: true }, "geheim"]]);
});
