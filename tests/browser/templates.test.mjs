import assert from "node:assert/strict";
import { test } from "node:test";

import { removeTemplate, saveTemplate } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { LONGEST_TASK, replaced, savedId, startable, templatesOf, withRole, withTopic, written } from "../../src/officorama/buero/adapters/static/templates.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const SONNET = { modell: "sonnet", aufwand: "medium" };
const NIGHT = { name: "Nachts prüfen", rolle: "Tester", mit: SONNET, auftrag: "Spiel eine Nacht durch." };
const role = (name) => ({ name, aufgabe: null, tisch: null });
const office = (values = {}) => ({ board: true, team: true, rollen: [role("Leitung"), role("Prüfer")], vorlagen: [NIGHT], ...values });
const ready = (place, id) => templatesOf(place).find((each) => each.id === id);

test("die fertigen stehen zuerst, dann die eigenen", () => {
  const all = templatesOf(office());
  assert.deepEqual(all.map(({ name, own }) => [name, own]), [["Ideen sammeln", false], ["Projekt durchsehen", false], ["Erklär mir den Stand", false], ["Nachts prüfen", true]]);
  assert.deepEqual(all.map(({ rolle }) => rolle), ["Ideen", "Durchsicht", "Auskunft", "Tester"]);
  assert.deepEqual(all[3], { ...NIGHT, id: savedId(" Nachts   prüfen "), own: true });
  assert.equal(new Set(templatesOf(office({ vorlagen: [{ ...NIGHT, name: "ideas" }] })).map(({ id }) => id)).size, 4);
});

test("jede fertige bittet darum, keine Dateien zu ändern, in der Sprache des Büros", (t) => {
  t.after(() => speak("de"));
  for (const [sprache, page, asks] of [["de", "en", /Ändere keine Dateien/], ["en", "de", /(do not|don['’]t) change any files/i]]) {
    speak(page);
    for (const { auftrag, own } of templatesOf(office({ sprache }))) {
      if (own) continue;
      assert.match(auftrag, asks);
      assert.ok(auftrag.length < LONGEST_TASK / 2, "Es bleibt Platz für das, was der Nutzer dazuschreibt.");
      assert.doesNotMatch(auftrag, /\{|undefined/);
    }
  }
});

test("in einem englischen Büro heißen ihre Rollen englisch, außer das Team hat schon eine", () => {
  const roles = (values) => templatesOf(office({ sprache: "en", vorlagen: [], ...values })).map(({ rolle }) => rolle);
  assert.deepEqual(roles(), ["Ideas", "Review", "Guide"]);
  assert.deepEqual(roles({ rollen: [role("Leitung"), role("Ideen")] }), ["Ideen", "Review", "Guide"]);
  assert.deepEqual(roles({ rollen: [role("lead"), role("review")] }), ["Ideas", "review", "Guide"]);
  assert.equal(startable(office({ sprache: "en" }), "Review"), "Review");
  assert.equal(withTopic(office({ sprache: "en" }), "", "", "graphics"), "What it is about: graphics");
});

test("„Ideen sammeln“ läuft sparsam und nennt, was zu jeder Idee gehört", () => {
  const { mit, auftrag } = ready(office(), "ideas");
  assert.deepEqual(mit, SONNET);
  for (const part of ["README", "Verlauf", "fünf bis zehn", "Nutzen", "Aufwand", "erste Schritt", "abgelehnt", "Spalte „Ideen“"]) assert.ok(auftrag.includes(part), part);
  assert.equal(ready(office(), "review").mit, null);
});

test("jedes Büro hat ein Board, darum kommt jede Idee als eigene Karte dorthin", () => {
  for (const place of [office(), office({ team: false })]) assert.match(ready(place, "ideas").auftrag, /als eigene Karte/);
});

test("eine fertige Vorlage bringt ihre Rolle mit, eine eigene nimmt, was es gibt", () => {
  const place = office();
  assert.equal(startable(place, "Ideen"), "Ideen");
  assert.equal(startable(place, "prüfer"), "Prüfer");
  assert.equal(startable(place, "Weg"), "Leitung");
  assert.deepEqual(withRole(place, "Ideen").rollen, [role("Ideen")]);
  assert.equal(withRole(place, "Prüfer"), place);
  // Hat das Team selbst eine Rolle „Ideen“, ist sie eine von vielen.
  const own = office({ rollen: [role("Leitung"), role("Ideen")] });
  assert.equal(withRole(own, "Ideen"), own);
});

test("worum es geht, steht als eigene Zeile am Ende und lässt sich ändern", () => {
  const task = "Such Ideen.\n\nÄndere keine Dateien.";
  const about = withTopic(office(), task, "", "nur Grafik");
  assert.ok(about.startsWith(`${task}\n\n`));
  assert.ok(about.includes("nur Grafik"));
  assert.equal(withTopic(office(), about, "nur Grafik", "nur Ton"), withTopic(office(), task, "", "nur Ton"));
  assert.equal(withTopic(office(), about, "nur Grafik", ""), task);
  assert.equal(withTopic(office(), task, "", ""), task);
  assert.equal(withTopic(office(), "", "", "nur Grafik"), about.slice(task.length + 2));
  assert.equal(withTopic(office(), withTopic(office(), "", "", "x"), "x", ""), "");
});

test("was der Nutzer am Text geändert hat, bleibt", () => {
  const about = withTopic(office(), "Such Ideen.", "", "nur Grafik");
  assert.equal(withTopic(office(), `${about}\n\nUnd zwar schnell.`, "nur Grafik", ""), "Such Ideen.\n\nUnd zwar schnell.");
  // Hat er die Zeile umgeschrieben, ist sie seine. Eine neue kommt dazu.
  const own = about.replace("nur Grafik", "Grafik und Ton");
  assert.equal(withTopic(office(), own, "nur Grafik", ""), own);
  assert.ok(withTopic(office(), own, "nur Grafik", "$& Kräne").startsWith(`${own}\n\n`));
  assert.ok(withTopic(office(), about, "nur Grafik", "$& Kräne").includes("$& Kräne"));
});

test("nur was der Nutzer selbst schrieb, soll beim Schließen bleiben", () => {
  const all = templatesOf(office());
  const { auftrag } = ready(office(), "ideas");
  const own = savedId(NIGHT.name);
  const keeps = (topic, ...drafts) => written(all, new Map(drafts), topic);
  assert.equal(keeps(""), false);
  assert.equal(keeps("", ["", " \n"], ["ideas", auftrag], [own, NIGHT.auftrag]), false);
  assert.equal(keeps("nur Grafik", ["ideas", auftrag]), true);
  assert.equal(keeps("", ["", "Mein Text"], ["ideas", auftrag]), true);
  assert.equal(keeps("", ["ideas", `${auftrag} Schnell.`]), true);
  // Auch ein geleerter Auftrag ist eine Änderung, und der Text einer gelöschten Vorlage gehört jetzt ihm.
  assert.equal(keeps("", ["ideas", ""]), true);
  assert.equal(keeps("", [savedId("Weg"), "Spiel."]), true);
});

test("beim Speichern wird nur die gewählte eigene ersetzt", () => {
  const picked = { ...NIGHT, own: true };
  assert.equal(replaced(picked, " nachts PRÜFEN "), "Nachts prüfen");
  assert.equal(replaced(picked, "Nachts prufen"), null);
  assert.equal(replaced({ ...picked, own: false }, "Nachts prüfen"), null);
  assert.equal(replaced(null, "Nachts prüfen"), null);
});

test("speichern und löschen gehen an den Server", async () => {
  const calls = [];
  const server = { token: "geheim", fetch: async (address, { body }) => (calls.push([address, JSON.parse(body)]), { ok: true, status: 204 }) };
  await saveTemplate(server, "a/b", NIGHT, null);
  await saveTemplate(server, "a", NIGHT, "Alt");
  await removeTemplate(server, "a/b", "Nachts prüfen");
  assert.deepEqual(calls, [
    ["/api/bueros/a%2Fb/vorlagen", { ...NIGHT, bisher: null }],
    ["/api/bueros/a/vorlagen", { ...NIGHT, bisher: "Alt" }],
    ["/api/bueros/a%2Fb/vorlagen/loeschen", { name: "Nachts prüfen" }],
  ]);
});
