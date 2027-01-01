import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { crash, fit, own, sources, troubles } from "../../src/officorama/buero/adapters/static/diagnosis.mjs";
import { forYou } from "../../src/officorama/buero/adapters/static/foryou.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const at = (clock) => `2026-12-28T${clock}:00+01:00`;
const plain = (value) => JSON.parse(JSON.stringify(value).replaceAll("\u00a0", " "));
const claude = (version, neuer = false, befunde = [], nachgesehen = neuer) => fit({ claude: { version, geprueft: "2.1.358", neuer, nachgesehen, befunde } });

beforeEach(() => speak("de"));

test("ein Satz sagt, ob Claude Code noch passt", () => {
  assert.deepEqual(claude("2.1.358"), { trouble: false, text: "Version 2.1.358 läuft. Mit 2.1.358 ist alles geprüft.", findings: [] });
  assert.match(claude("2.2.0", true).text, /versteht auch die neue/);
  assert.equal(claude("2.2.0", true, [], false).text, "Version 2.2.0 läuft, aber in keinem deiner Büros. Nachgesehen hat das Büro darum nicht. Geprüft ist 2.1.358.");
  assert.match(claude(null).text, /keine Sitzung, die ihre Version nennt/);
  const unfit = claude("2.2.0", true, [{ teil: "tokens", text: "Es fehlt: input_tokens" }]);
  assert.deepEqual([unfit.trouble, unfit.findings], [true, ["Es fehlt: input_tokens"]]);
  assert.match(claude(null, true, [{ teil: "tokens", text: "…" }]).text, /^Version – läuft/);
});

test("ein Absturz nennt seine Zeit, und wenn sie niemand kennt, den Start", () => {
  assert.equal(crash({ absturz: null, zeit: NOW }), null);
  const known = { begonnen: at("08:00"), zeit: at("09:12"), art: "MemoryError", stellen: ["officorama/a.py:3"] };
  assert.deepEqual(crash({ absturz: known, zeit: NOW }), {
    text: "Das Büro ist beim vorigen Mal abgestürzt: heute, 09:12.",
    details: ["MemoryError", "officorama/a.py:3"],
  });
  const silent = crash({ absturz: { begonnen: at("08:00"), zeit: null, art: "", stellen: [] }, zeit: NOW });
  assert.deepEqual([silent.details, silent.text.includes("heute, 08:00")], [[], true]);
});

test("Quellen mit Kummer stehen zuerst, und was noch nie las, hat keine Zeit", () => {
  const row = (name, more) => ({ name, ok: true, hinweis: null, gelesen: at("15:01"), dauer_ms: 12, ...more });
  const quellen = [row("Last"), row("Git", { dauer_ms: 0 }), row("Protokolle", { ok: false, hinweis: "nichts lesbar", gelesen: null, dauer_ms: null }), row("Limit", { dauer_ms: 1530 })];
  assert.deepEqual(sources({ quellen }).map(({ id, state, read, took }) => [id, state, read, took]), [
    ["Protokolle", "nichts lesbar", "–", "–"],
    ["Last", "in Ordnung", "15:01:00", "12 ms"],
    ["Git", "in Ordnung", "15:01:00", "< 1 ms"],
    ["Limit", "in Ordnung", "15:01:00", "1,5 s"],
  ]);
});

test("derselbe Fehler steht einmal da, mit einer Zahl", () => {
  const each = (anzahl) => ({ text: "Fehler in der Seite", zuletzt: at("14:41"), anzahl, art: "TypeError", stellen: ["app.mjs:3:9"] });
  assert.deepEqual(troubles({ fehler: [each(1), each(3)], zeit: NOW }), [
    { text: "Fehler in der Seite", when: "heute, 14:41", details: ["TypeError", "app.mjs:3:9"] },
    { text: "Fehler in der Seite", when: "heute, 14:41, 3 Mal", details: ["TypeError", "app.mjs:3:9"] },
  ]);
});

test("was das Büro selbst braucht, steht in der Sprache der Oberfläche", () => {
  const facts = { fassung: "", verbrauch: { cpu: 0.4, ram_mb: 1118, seit: at("08:00") }, zeit: NOW };
  assert.deepEqual(plain(own(facts)).map((each) => each.text), ["–", "0,4 %", "1.118 MB", "heute, 08:00"]);
  speak("en");
  assert.deepEqual(plain(own(facts)).map((each) => each.text), ["–", "0.4%", "1,118 MB", "today, 08:00"]);
});

test("die Meldung über den Absturz führt zur Diagnose, auch ohne Büro", () => {
  const alert = { id: "absturz:20261228T081200", art: "warnung", buero: null, person: null, text: "…", seit: at("09:12"), vorschlag: null };
  const [entry] = forYou({ zeit: NOW, bueros: [], fuer_dich: [alert] });
  assert.deepEqual(entry.target, { diagnosis: true });
});
