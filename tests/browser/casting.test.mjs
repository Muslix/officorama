import assert from "node:assert/strict";
import { test } from "node:test";

import { addRole, changeRole, hideRole, showRole, takeTable } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { deletes, errand, hiddenRows, letter, rewritten, roomForTask, rows, vacated, wanted } from "../../src/officorama/buero/adapters/static/casting.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const OPUS = { modell: "opus", aufwand: "xhigh" };
const role = (name, values = {}) => ({ name, aufgabe: `macht ${name}`, tisch: null, zuletzt: null, ausgeblendet: false, ...values });
const person = (name, rolle, values = {}) => ({ id: name, name, rolle, zustand: "arbeitet", seit: NOW, steuerbar: true, ...values });
const office = (rollen, values = {}) => ({ id: "hafen", rollen, rollen_ausgeblendet: [], personen: [], team: { ablauf: true }, modelle: { alle: OPUS, rollen: [] }, ...values });
const table = (values = {}) => ({ uebernommen_am: "2026-12-28T13:00:00+01:00", rollen: ["Leitung", "Ton"], ausgelassen: [], anders: [], alte_uebergaben: false, ...values });
const listed = (values = {}, more = {}) => office([role("Leitung"), role("Ton")], { team: { ablauf: true, rollentabelle: table(values) }, ...more });

test("bei jeder Rolle steht, wer sie hat oder seit wann niemand mehr", () => {
  const held = (values, personen = []) => rows(office([role("Ton", values)], { personen }), NOW)[0].held;
  assert.equal(held({}, [person("Kran", "Ton"), person("Leuchtturm", "Ton"), person("Nebel", "Spiel")]), "hat gerade „Kran“ und „Leuchtturm“");
  const gone = person("Kran", "Ton", { zustand: "weg", seit: "2026-12-28T11:20:00+01:00" });
  const earlier = person("Alt", "Ton", { zustand: "weg", seit: "2026-12-28T09:05:00+01:00" });
  assert.equal(held({ zuletzt: "2026-12-28" }, [gone, earlier]), "hat niemand mehr seit 11:20 Uhr");
  assert.equal(held({ zuletzt: "2026-12-28" }), "hatte heute schon jemand");
  assert.equal(held({ zuletzt: "2026-12-27" }), "hatte zuletzt gestern jemand");
  assert.equal(held({ zuletzt: "2026-12-22" }), "hatte zuletzt jemand am Dienstag, 22. Dezember");
  assert.equal(held({}), "hat gerade niemand");
});

test("beim Ändern steht in den Feldern, was gilt", () => {
  const draft = (values, name = "Ton") => rows(office([role(name, values)]), NOW)[0].draft;
  assert.deepEqual(draft({}), { name: "Ton", task: "macht Ton" });
  assert.deepEqual(draft({ aufgabe: null }, "Regatten"), { name: "Regatten", task: "" });
  assert.match(draft({ aufgabe: null }, "Spiel").task, /^programmiert das Spiel/);
  assert.equal(draft({ aufgabe: null }).task, "macht Klänge und Musik");
});

test("ausblenden lässt sich nur, wen gerade niemand hat, und die Leitung behält ihren Namen", () => {
  const personen = [person("Kran", "Spiel"), person("Alt", "Ton", { zustand: "weg" })];
  const all = rows(office([role("Leitung"), role("Spiel", { ausgeblendet: true }), role("Ton")], { personen }), NOW);
  assert.deepEqual(all.map(({ taken }) => taken), [false, true, false]);
  assert.deepEqual(all.map(({ lead }) => lead), [true, false, false]);
  assert.deepEqual(all.map(({ hidden }) => hidden), [false, true, false]);
  const { zuletzt, ...away } = role("Grafik");
  const [grafik] = hiddenRows(office([], { rollen_ausgeblendet: [{ ...away, zuletzt }] }), NOW);
  assert.deepEqual([grafik.name, grafik.held], ["Grafik", "hat gerade niemand"]);
});

test("je Rolle steht da, ob sie mitprüft, wenn der Tester nicht kann", () => {
  const along = [role("Grafik", { prueft_mit: "ja" }), role("Ton", { prueft_mit: "nein" }), role("Prüfer", { prueft_mit: "nie" }), role("Tester", { prueft_mit: null })];
  assert.deepEqual(rows(office(along), NOW).map(({ checks }) => checks), ["ja", "nein", "nie", null]);
});

test("nur eine eigene Rolle sucht sich aus, was auf ihrem Tisch steht", () => {
  const outfit = (name, ausstattung) => rows(office([role(name, { ausstattung })]), NOW)[0].outfit;
  assert.equal(outfit("Regatten", "texte"), "texte");
  assert.equal(outfit("Regatten", null), "");
  // Umbenannt aus „Spiel“: Sie behält das Kranmodell und darf es jetzt ablösen.
  assert.equal(outfit("Bau", "spiel"), "spiel");
  for (const [name, brought] of [["Ton", "ton"], ["Leitung", "leitung"], ["Prüfer", null]]) assert.equal(outfit(name, brought), null);
  for (const [name, brought] of [["Lead", "leitung"], ["lead", "leitung"], ["Sound", "ton"], ["Examiner", null]]) assert.equal(outfit(name, brought), null, name);
  // „Design“ war einmal eine eigene Rolle: Was der Nutzer ihr damals gab, gilt weiter, also kann er es auch ändern.
  assert.equal(outfit("Design", "ton"), "ton");
  // Die Rollen der fertigen Vorlagen kennt das Büro, auf ihrem Tisch steht aber nichts.
  assert.equal(outfit("Ideen", null), "");
});

test("steht die Tabelle noch in der Datei, liegt eine Nachricht an die Leitung bereit", () => {
  const { title, notes, words, press } = errand(listed(), NOW);
  assert.match(words, /docs\/team\/ABLAUF\.md/);
  assert.match(words, /Die Rollen stehen in Officorama/);
  assert.equal(words, letter(listed()));
  assert.ok(title);
  assert.match(notes[0], /„Leitung“ und „Ton“/);
  assert.equal(notes.length, 2);
  // Schreiben kann das Büro nur einer Leitung, die es selbst gestartet hat.
  assert.equal(press, "copy");
  assert.equal(errand(listed({}, { personen: [person("Chef", "Leitung")] }), NOW).press, "lead");
  assert.equal(errand(listed({}, { personen: [person("Chef", "Leitung", { steuerbar: false })] }), NOW).press, "copy");
});

test("was nicht zu übernehmen war, steht dabei; ohne Übernahme steht nichts davon da", () => {
  assert.match(errand(listed({ ausgelassen: ["Ton: laut"] }), NOW).notes[1], /„Ton: laut“/);
  assert.equal(errand(listed({ uebernommen_am: null, rollen: [] }), NOW).notes.length, 1);
});

test("nennt die Tabelle andere Rollen, bietet das Büro an, sie zu übernehmen", () => {
  const { words, press } = errand(listed({ anders: [{ name: "Ton", aufgabe: "macht Krach" }, { name: "Licht", aufgabe: null }] }), NOW);
  assert.equal(press, "take");
  assert.match(words, /^„?Ton.*macht Krach.*\n„Licht“$/);
  assert.equal(letter(listed({ anders: [{ name: "Licht", aufgabe: null }] })), "");
});

test("solange alte Übergaben da sind, bleibt die Tabelle stehen", () => {
  const waits = errand(listed({ alte_uebergaben: true }), NOW);
  assert.deepEqual([waits.words, waits.press, waits.notes.length], ["", null, 2]);
  assert.equal(letter(listed({ alte_uebergaben: true })), "");
});

test("ohne Tabelle ist nichts zu tun", () => {
  for (const team of [null, { ablauf: false, rollentabelle: null }, { ablauf: true, rollentabelle: null }]) {
    const here = errand(office([role("Ton")], { team }), NOW);
    assert.deepEqual([here.words, here.press, here.notes.length], ["", null, 1]);
  }
});

test("ohne eigenen Satz bekommt eine neue Rolle den üblichen", () => {
  assert.deepEqual(wanted(office([]), "Ton", " "), { name: "Ton", aufgabe: "macht Klänge und Musik" });
  assert.deepEqual(wanted(office([]), "Licht", " leuchtet "), { name: "Licht", aufgabe: "leuchtet" });
  assert.deepEqual(wanted(office([]), "Licht", ""), { name: "Licht", aufgabe: "" }); // Was dann fehlt, sagt der Server.
});

test("ein eingebauter Satz wird erst fest, wenn sich etwas ändert", () => {
  const here = office([role("Spiel", { aufgabe: null }), role("Ton")]);
  const { task } = rows(here, NOW)[0].draft;
  assert.deepEqual(rewritten(here, "Spiel", "Spiel", task), { name: "Spiel", aufgabe: "" });
  assert.deepEqual(rewritten(here, "Spiel", "Bau", task), { name: "Bau", aufgabe: task });
  assert.deepEqual(rewritten(here, "Ton", "Ton", "macht Ton"), { name: "Ton", aufgabe: "macht Ton" });
  assert.deepEqual(rewritten(here, "weg", "Ton", "x"), { name: "Ton", aufgabe: "x" });
});

test("ein englisches Büro sagt es seiner Leitung auf Englisch, auch wenn die Oberfläche deutsch ist", () => {
  const here = { ...listed({}, { personen: [person("Kai", "Lead")] }), sprache: "en" };
  assert.match(letter(here), /ABLAUF\.md/);
  assert.doesNotMatch(letter(here), /[„äöüß]/);
  assert.equal(errand(here, NOW).press, "lead");
  // Zu lesen ist die Seite auf Deutsch, ins Feld kommt, was die Rolle in ihrem Büro liest.
  const [lead] = rows({ ...here, rollen: [role("Lead", { aufgabe: null })] }, NOW);
  assert.deepEqual(rows({ ...here, rollen: [role("lead"), role("leading")] }, NOW).map(({ lead: leads }) => leads), [true, false]);
  assert.deepEqual([lead.lead, lead.does, lead.draft.task], [true, "verteilt Aufgaben und leitet den Rückblick", "hands out tasks and leads the review"]);
  const game = { ...here, rollen: [role("Game", { aufgabe: null })] };
  assert.deepEqual(rewritten(game, "Game", "Game", "programs the game: rules, controls and what happens in it"), { name: "Game", aufgabe: "" });
  assert.equal(wanted(here, "Ton", "").aufgabe, "makes sounds and music");
});

test("ist nur die Oberfläche englisch, bleibt die Nachricht an die Sitzung deutsch", () => {
  const here = listed();
  const german = letter(here);
  speak("en");
  assert.equal(letter(here), german);
  assert.equal(rows(here, NOW)[0].held, "nobody has it right now");
  speak("de");
});

test("jede Änderung geht mit dem Kennzeichen an das Büro", async () => {
  const calls = [];
  const fetch = async (path, { body, headers }) => {
    calls.push([path, JSON.parse(body), headers["X-Officorama-Kennzeichen"]]);
    return { ok: true, status: 204 };
  };
  const server = { fetch, token: "geheim" };
  await addRole(server, "a b", { name: "Ton", aufgabe: "x" });
  await changeRole(server, "a", "Ton", { name: "Klang", aufgabe: "y" });
  await hideRole(server, "a", "Ton");
  await showRole(server, "a", "Ton");
  await takeTable(server, "a");
  assert.deepEqual(calls, [
    ["/api/bueros/a%20b/rollen", { name: "Ton", aufgabe: "x" }, "geheim"],
    ["/api/bueros/a/rollen/aendern", { rolle: "Ton", name: "Klang", aufgabe: "y" }, "geheim"],
    ["/api/bueros/a/rollen/ausblenden", { rolle: "Ton" }, "geheim"],
    ["/api/bueros/a/rollen/zurueckholen", { rolle: "Ton" }, "geheim"],
    ["/api/bueros/a/rollen/uebernehmen", {}, "geheim"],
  ]);
});

test("je Rolle steht da, womit sie startet, ohne eigene Wahl wie alle", () => {
  const sonnet = { modell: "sonnet", aufwand: "medium" };
  const here = office([role("Ton"), role("Spiel")], { modelle: { alle: OPUS, rollen: [{ rolle: "Ton", ...sonnet }] } });
  const [ton, spiel] = rows(here, NOW).map(({ model }) => model);
  assert.deepEqual([ton.modell, ton.aufwand, spiel], ["sonnet", "medium", null]);
});

test("klingt eine Aufgabe nach Löschen, fällt es auf, in beiden Sprachen", () => {
  const yes = [
    "löscht alte Branches", "Löschen, was niemand braucht", "entfernt tote Dateien", "aufräumen", "räumt auf", "räumt danach wieder auf", "hilft, den Hafen aufzuräumen",
    "bereinigt die Daten", "deletes old branches", "Removes dead code", "cleans up", "keeps the harbour tidy", "clean-up", "wipes the disk", "prunes branches",
  ];
  for (const task of yes) assert.equal(deletes(task), true, task);
  for (const task of ["", "misst Entfernungen", "räumt Preise ab", "macht Klänge", "swipes cards", "räumt die Aufgaben ein"]) assert.equal(deletes(task), false, task);
});

test("dass sie vor dem Löschen fragt, steht in ihrer Aufgabe, in der Sprache des Büros", () => {
  assert.equal(wanted(office([]), "Putzkraft", "löscht Altes. ", true).aufgabe, "löscht Altes. Vor jedem Löschen den Nutzer fragen");
  assert.equal(wanted({ ...office([]), sprache: "en" }, "Cleaner", "deletes old files", true).aufgabe, "deletes old files. Ask the user before every deletion");
  assert.equal(wanted(office([]), "Putzkraft", "löscht Altes", false).aufgabe, "löscht Altes");
  // Mit dem Zusatz bleibt die Aufgabe so lang, wie der Server sie nimmt.
  const longest = "ö".repeat(roomForTask(office([]), true));
  assert.equal(wanted(office([]), "Putzkraft", longest, true).aufgabe.length, 200);
  assert.equal(roomForTask(office([]), false), 200);
});

test("vor dem Rollenwechsel steht da, wenn die alte Rolle danach niemand mehr hat", () => {
  const checker = person("Kran", "Prüfer");
  const told = (...others) => vacated(office([], { personen: [checker, ...others] }), checker);
  assert.match(told(person("Nebel", "Spiel"), person("Alt", "Prüfer", { zustand: "weg" })), /hat „Prüfer“ danach niemand mehr\. .*neue Sitzung/);
  assert.equal(told(person("Zweite", "Prüfer")), "");
  assert.equal(vacated(office([]), person("Gast", null)), "");
  assert.equal(vacated(office([]), person("Kran", "Prüfer", { zustand: "weg" })), "");
});
