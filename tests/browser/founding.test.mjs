import assert from "node:assert/strict";
import { test } from "node:test";

import { chooseOutfit, foundTeam, previewTeam, proposeTeam } from "../../src/officorama/buero/adapters/static/actions.mjs";
import {
  canChooseOutfit,
  chosenOutfits,
  crew,
  described,
  furnished,
  inTwo,
  isChosen,
  kindName,
  nextSteps,
  NOTHING_YET,
  obstacle,
  offers,
  outfits,
  picked,
  reason,
  renewed,
  ruled,
  rules,
  suggestedOutfit,
  taskOf,
  ticked,
  usualOutfit,
  wantedRules,
  withRole,
} from "../../src/officorama/buero/adapters/static/founding.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const source = (values) => ({ quellen: [{ name: "Team", ok: true, hinweis: "", zuletzt: null, ...values }] });
const without = { id: "verein", gefunden: true, team: null };

test("angeboten wird es, solange das Büro kein Team hat", () => {
  assert.equal(offers(source(), without), true);
  assert.equal(offers(source(), { ...without, team: { rueckblick: null } }), false);
  assert.equal(offers(source(), { ...without, gefunden: false }), false);
  assert.equal(offers(source(), null), false);
});

test("bevor das Büro im Projekt nachgesehen hat, bietet es nichts an", () => {
  assert.equal(offers(source({ ok: false }), without), false);
  assert.equal(offers({ quellen: [] }, without), false);
  // Eine unlesbare Datei in einem anderen Projekt ist kein Grund.
  assert.equal(offers(source({ ok: false, zuletzt: "2026-12-28T15:02:00+01:00" }), without), true);
});

test("geht es nicht, steht da, warum", () => {
  assert.equal(obstacle(without), "");
  for (const office of [null, { ...without, gefunden: false }, { ...without, team: { rueckblick: null } }]) assert.match(obstacle(office), /^[A-Z].*\.$/);
});

const website = {
  art: "programm",
  weil: "package.json",
  leer: false,
  arten: [
    { art: "spiel", rollen: ["Leitung", "Spiel", "Grafik", "Ton", "Prüfer"], zu_zweit: ["Leitung", "Spiel"] },
    { art: "programm", rollen: ["Leitung", "Programmierung", "Gestaltung", "Prüfer"], zu_zweit: ["Leitung", "Programmierung"] },
    { art: "texte", rollen: ["Leitung", "Recherche", "Texte", "Prüfer"], zu_zweit: ["Leitung", "Texte"] },
    { art: "unklar", rollen: ["Leitung", "Programmierung", "Prüfer"], zu_zweit: ["Leitung", "Programmierung"] },
  ],
};
const start = renewed(NOTHING_YET, website);
const names = (choice) => crew(choice).map(({ name }) => name);
const all = ({ rows }) => rows.map(({ name }) => name);

test("vorgeschlagen ist, was zur Art passt, angehakt und mit einem Satz", () => {
  assert.deepEqual(crew(start), [
    { name: "Leitung", aufgabe: "verteilt Aufgaben und leitet den Rückblick" },
    { name: "Programmierung", aufgabe: "baut, was in den Aufgaben steht" },
    { name: "Gestaltung", aufgabe: "entwirft Aussehen und Bedienung" },
    { name: "Prüfer", aufgabe: "kommt nur zum Rückblick und misst, ob die letzte Änderung am Ablauf geholfen hat" },
  ]);
  for (const { art } of website.arten) for (const { aufgabe } of crew(picked(start, website, art))) assert.ok(aufgabe.length > 10);
});

test("bis der Server etwas vorschlägt, ist nichts gewählt, und ohne Vorschlag gehen eigene Rollen trotzdem", () => {
  assert.deepEqual(crew(NOTHING_YET), []);
  const without = renewed(withRole(NOTHING_YET, "Ton", "macht Krach"), { art: null, weil: null, leer: false, arten: [] });
  assert.deepEqual(crew(without), [{ name: "Ton", aufgabe: "macht Krach" }]);
  assert.equal(reason({ art: null }, without), "");
});

test("stellt der Nutzer die Art um, wechselt der Vorschlag", () => {
  assert.deepEqual(names(picked(start, website, "texte")), ["Leitung", "Recherche", "Texte", "Prüfer"]);
  assert.deepEqual(names(picked(picked(start, website, "spiel"), website, "programm")), names(start));
});

test("was der Nutzer selbst geändert hat, bleibt beim Umstellen stehen", () => {
  let mine = ticked(start, "Prüfer", false);
  mine = described(mine, "Leitung", "hält alles zusammen");
  mine = described(mine, "Gestaltung", "zeichnet die Boote");
  mine = withRole(mine, "Regatten", "pflegt die Termine");
  const texts = picked(mine, website, "texte");
  assert.deepEqual(all(texts), ["Leitung", "Recherche", "Texte", "Prüfer", "Gestaltung", "Regatten"]);
  assert.deepEqual(names(texts), ["Leitung", "Recherche", "Texte", "Gestaltung", "Regatten"]);
  assert.equal(crew(texts)[0].aufgabe, "hält alles zusammen");
  assert.deepEqual(crew(texts).slice(-2), [
    { name: "Gestaltung", aufgabe: "zeichnet die Boote" },
    { name: "Regatten", aufgabe: "pflegt die Termine" },
  ]);
  assert.deepEqual(crew(picked(texts, website, "programm")), crew(mine));
  // Eine eigene Rolle, die zur neuen Art gehört, kommt nicht zweimal.
  const sound = picked(withRole(start, "ton", "macht Krach"), website, "spiel");
  assert.deepEqual(all(sound), ["Leitung", "Spiel", "Grafik", "ton", "Prüfer"]);
});

test("beim zweiten Öffnen passt der Vorschlag zum Ordner von jetzt, außer der Nutzer hat die Art gewählt", () => {
  const empty = renewed(NOTHING_YET, { ...website, art: "unklar", weil: null, leer: true });
  assert.deepEqual(names(renewed(empty, website)), names(start));
  assert.deepEqual(names(renewed(picked(empty, website, "texte"), website)), ["Leitung", "Recherche", "Texte", "Prüfer"]);
});

test("zu zweit anfangen heißt die Leitung und eine Rolle, und zurück geht es auch", () => {
  const own = withRole(described(start, "Prüfer", "misst"), "Regatten", "pflegt die Termine");
  const two = inTwo(ticked(own, "Prüfer", true), true);
  assert.deepEqual(names(two), ["Leitung", "Programmierung"]);
  assert.deepEqual(all(two), all(own));
  assert.deepEqual(names(picked(two, website, "texte")), ["Leitung", "Texte"]);
  // Wer danach noch jemanden anhakt oder dazunimmt, bekommt ihn auch.
  assert.deepEqual(names(withRole(ticked(two, "Gestaltung", true), "Ton", "macht Krach")), ["Leitung", "Programmierung", "Gestaltung", "Ton"]);
  assert.deepEqual(crew(inTwo(two, false)), crew(own));
  // Abgewählt und dann die Art gewechselt: Mit dem ganzen Team kommt sie nicht zurück, denn hier gehört sie nicht hin.
  const moved = picked(ticked(start, "Gestaltung", false), website, "texte");
  assert.deepEqual(names(inTwo(moved, false)), ["Leitung", "Recherche", "Texte", "Prüfer"]);
});

test("ein geleertes Feld heißt der übliche Satz, bei einer eigenen Rolle fehlt er", () => {
  const cleared = described(start, "Leitung", " ");
  assert.equal(taskOf(cleared, cleared.rows[0]), " ");
  assert.equal(crew(cleared)[0].aufgabe, "verteilt Aufgaben und leitet den Rückblick");
  assert.equal(crew(withRole(start, "Regatten", " ")).at(-1).aufgabe, "");
  assert.equal(crew(withRole(start, "tester", "")).at(-1).aufgabe, "probiert fertige Aufgaben aus und meldet Fehler");
});

test("eine Rolle, die schon dasteht, kommt nicht zweimal, sondern wird angehakt", () => {
  const off = ticked(start, "Prüfer", false);
  assert.equal(isChosen(off, off.rows.at(-1)), false);
  const again = withRole(off, " prüfer ", "");
  assert.deepEqual(crew(again), crew(start));
  assert.equal(crew(withRole(off, "Prüfer", "misst")).at(-1).aufgabe, "misst");
  assert.deepEqual(names(withRole(start, "  Ton  und Musik ", "macht Krach")).at(-1), "Ton und Musik");
  // „Prufer“ ist ein anderes Wort.
  assert.equal(all(withRole(start, "Prufer", "")).length, all(start).length + 1);
});

test("nur eine eigene Rolle sucht sich ihren Tisch aus, und gemerkt wird es für alle, die dazugehören", () => {
  const own = withRole(withRole(start, "Regatten", "pflegt die Termine"), "Ton", "macht Krach");
  assert.deepEqual(own.rows.filter(canChooseOutfit).map(({ name }) => name), ["Regatten"]);
  assert.deepEqual(chosenOutfits(own), [{ name: "Regatten", outfit: null }]);
  const books = furnished(own, "Regatten", "texte");
  assert.deepEqual(chosenOutfits(books), [{ name: "Regatten", outfit: "texte" }]);
  assert.deepEqual(chosenOutfits(furnished(books, "Regatten", "")), [{ name: "Regatten", outfit: null }]);
  assert.deepEqual(chosenOutfits(ticked(books, "Regatten", false)), []);
  assert.deepEqual(crew(books), crew(own), "an den Rollen ändert es nichts");
  // Der Tisch bleibt, wenn sich nur der Satz oder die Art ändert.
  assert.equal(chosenOutfits(picked(withRole(books, "regatten", "neu"), website, "texte"))[0].outfit, "texte");
});

test("jede Ausstattung hat einen eigenen Namen, der neutrale Tisch steht vorn", (t) => {
  t.after(() => speak("de"));
  for (const [language, plain] of [["de", "Neutraler Tisch"], ["en", "Plain desk"]]) {
    speak(language);
    assert.deepEqual(outfits()[0], { id: "", name: plain });
    assert.equal(new Set(outfits().map(({ name }) => name)).size, 13);
  }
});

test("wer nach Putzen klingt, bekommt Mopp und Eimer vorgeschlagen, und es lässt sich ändern", () => {
  for (const name of ["Putzkraft", "reinigung", "Hausmeister", "Cleaner"]) {
    const choice = withRole(NOTHING_YET, name, "");
    assert.deepEqual(chosenOutfits(choice), [{ name, outfit: "reinigung" }]);
    assert.deepEqual(chosenOutfits(furnished(choice, name, "")), [{ name, outfit: null }]);
  }
  assert.equal(suggestedOutfit("Putzkräfte"), null);
});

test("die Begründung nennt, woran es zu erkennen war", () => {
  const because = (found) => reason({ weil: null, leer: false, ...found }, renewed(NOTHING_YET, { ...website, ...found }));
  assert.equal(because({ art: "spiel", weil: "project.godot" }), "Vorschlag für ein Spiel, weil hier „project.godot“ liegt.");
  assert.equal(because({ art: "programm", weil: "app/package.json" }), "Vorschlag für eine Webseite oder ein Programm, weil hier „app/package.json“ liegt.");
  assert.match(because({ art: "texte" }), /fast nur Dokumente/);
  assert.match(because({ art: "unklar", leer: true }), /noch leer/);
  assert.match(because({ art: "unklar" }), /nicht zu erkennen/);
  assert.match(reason(website, picked(start, website, "texte")), /hast du gewählt/);
  assert.deepEqual(website.arten.map(({ art }) => kindName(art)), ["Spiel", "Webseite oder Programm", "Texte oder Recherche", "Noch offen"]);
});

const OFFERED = [{ text: "Eine andere Rolle prüft.", fuer: [] }, { text: "Zahlen, keine Eindrücke.", fuer: ["Prüfer"] }];

test("vorgeschlagene Regeln sind angehakt und sagen, für wen sie sind", () => {
  assert.deepEqual(rules(start, OFFERED).map(({ on, words, whom }) => [on, words, whom]), [
    [true, "Eine andere Rolle prüft.", ""],
    [true, "Zahlen, keine Eindrücke.", "Nur für Prüfer"],
  ]);
  assert.deepEqual(wantedRules(start, OFFERED), OFFERED);
  assert.deepEqual(wantedRules(start, []), []);
});

test("ans Board kommt, was er stehen lässt, in seinen Worten, auch wenn er danach noch Rollen ändert", () => {
  const [first, second] = OFFERED.map(({ text }) => text);
  const mine = ruled(ruled(start, first, { words: " Ich prüfe selbst. " }), second, { on: false });
  assert.deepEqual(wantedRules(mine, OFFERED), [{ text: "Ich prüfe selbst.", fuer: [] }]);
  assert.deepEqual(wantedRules(ticked(mine, "Gestaltung", false), OFFERED), [{ text: "Ich prüfe selbst.", fuer: [] }]);
  assert.deepEqual(wantedRules(ruled(mine, second, { on: true }), OFFERED).length, 2);
  assert.deepEqual(wantedRules(ruled(start, first, { words: "  " }), OFFERED), [OFFERED[1]], "ein leeres Feld ist keine Regel");
});

test("danach steht da, wie das Team anfängt", () => {
  assert.deepEqual(nextSteps(start), { greeting: "Du bist „Leitung“.", unknown: "" });
  const mixed = withRole(withRole(ticked(ticked(start, "Leitung", false), "Programmierung", false), "Ton", "a"), "Text", "b");
  assert.match(nextSteps(mixed).greeting, /„Gestaltung“/);
  assert.match(nextSteps(mixed).unknown, /^„Ton“ und „Text“ erkennt das Büro nicht am ersten Satz\./);
  const only = nextSteps(withRole(NOTHING_YET, "Ton", "a"));
  assert.match(only.greeting, /„Ton“/);
  assert.match(only.unknown, /^„Ton“ erkennt/);
});

test("ob das Büro eine Rolle erkennt, hängt nicht daran, wer sie vorschlug", () => {
  assert.equal(nextSteps(withRole(start, "tester", "")).unknown, "");
  assert.match(nextSteps(picked(start, website, "texte")).unknown, /^„Recherche“ und „Texte“ erkennt/);
});

test("was ans Board und an die Sitzung geht, folgt dem Büro, nicht der Oberfläche", (t) => {
  const mine = described(start, "Prüfer", "misst");
  speak("en");
  t.after(() => speak("de"));
  const { greeting, unknown } = nextSteps(withRole(withRole(mine, "Ton", "a"), "Text", "b"));
  assert.equal(greeting, "Du bist „Leitung“.");
  assert.equal(unknown, "The office cannot tell “Ton” and “Text” from the first sentence. Started at an empty desk, the role is right at once; otherwise set it on the session’s card.");
  assert.equal(crew(mine)[0].aufgabe, "verteilt Aufgaben und leitet den Rückblick");
  const english = { ...mine, sprache: "en" };
  assert.equal(nextSteps(english).greeting, "You are “Leitung”.");
  assert.equal(crew(english)[0].aufgabe, "hands out tasks and leads the review");
  assert.equal(crew(english).at(-1).aufgabe, "misst");
  assert.equal(crew(mine).at(-1).aufgabe, "misst");
  assert.equal(described({ ...start, sprache: "en" }, "Leitung", "hands out tasks and leads the review").rows[0].task, null);
  assert.equal(obstacle(null), "No office is open yet.");
});

function world(status, content) {
  const calls = [];
  return {
    calls,
    token: "geheim",
    fetch: async (...call) => {
      calls.push(call);
      if (status === null) throw new TypeError("Failed to fetch");
      return { ok: status < 400, status, json: async () => content };
    },
  };
}

test("Vorschau und Einrichten gehen mit dem Kennzeichen hinaus, die Regeln erst am Ende", async () => {
  const crewOf = [{ name: "Ton", aufgabe: "a" }];
  for (const [action, path, sent] of [
    [(server, office) => previewTeam(server, office, crewOf), "/api/bueros/a%2Fb/team/vorschau", { rollen: crewOf }],
    [(server, office) => foundTeam(server, office, crewOf, OFFERED), "/api/bueros/a%2Fb/team", { rollen: crewOf, regeln: OFFERED }],
  ]) {
    const good = world(200, {});
    assert.equal((await action(good, "a/b")).trouble, null);
    const [[address, { method, headers, body }]] = good.calls;
    assert.deepEqual([address, method, headers["X-Officorama-Kennzeichen"], JSON.parse(body)], [path, "POST", "geheim", sent]);
    assert.equal((await action(world(409, { detail: "Gibt es schon." }), "a")).trouble, "Gibt es schon.");
  }
});

test("was eine bekannte Rolle mitbringt, gilt in jeder Schreibweise", () => {
  assert.deepEqual(["ton", "Test", "prüfer", "Regatten", ""].map(usualOutfit), ["ton", "tester", "", null, null]);
  assert.deepEqual(["Sound", "lead", "Examiner", "Performance"].map(usualOutfit), ["ton", "leitung", "", "performance"]);
});

test("die Ausstattung geht einzeln hinaus", async () => {
  const good = world(200, {});
  await chooseOutfit(good, "a/b", "Regatten", "texte");
  assert.deepEqual([good.calls[0][0], good.calls[0][1].body], ["/api/bueros/a%2Fb/ausstattung", '{"rolle":"Regatten","ausstattung":"texte"}']);
});

test("ohne Antwort gibt es keinen Vorschlag, aber auch keinen Absturz", async () => {
  const good = world(200, website);
  assert.deepEqual(await proposeTeam(good, "a/b"), website);
  assert.deepEqual(good.calls, [["/api/bueros/a%2Fb/team/vorschlag"]]);
  for (const status of [404, null]) assert.deepEqual((await proposeTeam(world(status, {}), "a")).arten, []);
});
