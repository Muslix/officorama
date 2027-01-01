import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { connectDesk, deskOf, signInDesk } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { Desks, freshness, hostOf, marks, nothingOpen, requests, runs, tabName, terms } from "../../src/officorama/buero/adapters/static/desks.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-29T15:00:00+01:00";
const at = (clock) => `2026-12-29T${clock}:00+01:00`;
const plain = (value) => JSON.parse(JSON.stringify(value).replaceAll("\u00a0", " "));
const pull = (more = {}) => ({
  nummer: 7, titel: "Kran", branch: "kran", person: null, von: "hafenmeister", seit: at("13:00"), entwurf: false,
  pruefungen: { stand: "gruen", rot: [] }, konflikt: false, freigabe: null, wartet_auf_dich: false, seite: "https://nas/7", ...more,
});
const answer = (more = {}) => ({ verbunden: true, bisher: null, gelesen: at("14:58"), stand: { offen: 1, je: true, hauptbranch: "main", pull_requests: [pull()], laeufe: [] }, ...more });
const office = (id, verbunden = true) => ({ id, git: { offen: 0, aenderung: "1", verbunden } });

beforeEach(() => speak("de"));

/** Ein Server, der erst antwortet, wenn der Test es will. */
function world() {
  const waiting = [];
  const seen = { time: 0, visible: true, changed: 0, asked: [] };
  const desks = new Desks({
    ask: (id) => {
      seen.asked.push(id);
      return new Promise((resolve) => waiting.push(resolve));
    },
    now: () => seen.time,
    visible: () => seen.visible,
    changed: () => (seen.changed += 1),
  });
  const reply = async (given, index = 0) => {
    waiting.splice(index, 1)[0](given);
    await new Promise((resolve) => setImmediate(resolve));
  };
  return { desks, seen, reply };
}

test("gefragt wird nur nach verbundenen Büros, nur solange das Fenster zu sehen ist, und höchstens jede Minute", async () => {
  const { desks, seen, reply } = world();
  const offices = [office("a"), office("b", false), { id: "c", git: null }];
  seen.visible = false;
  desks.look(offices);
  assert.deepEqual(seen.asked, []);
  seen.visible = true;
  desks.look(offices);
  desks.look(offices);
  assert.deepEqual(seen.asked, ["a"], "auch nicht noch einmal, solange die Antwort aussteht");
  await reply({ answer: answer(), trouble: null });
  assert.equal(seen.changed, 1);
  seen.time = 59_999;
  desks.look(offices);
  assert.equal(seen.asked.length, 1);
  seen.time = 60_000;
  seen.visible = false;
  desks.look(offices);
  assert.equal(seen.asked.length, 1);
  seen.visible = true;
  desks.look(offices);
  assert.equal(seen.asked.length, 2);
});

test("die offene Ansicht fragt auch ohne Verbindung, damit dasteht, womit sich verbinden lässt", () => {
  const { desks, seen } = world();
  desks.peek(office("a", false));
  assert.deepEqual(seen.asked, ["a"]);
  assert.deepEqual(desks.of("b"), { answer: null, trouble: null });
});

test("steht die Ansicht offen und das Fenster ist verdeckt, fragt niemand, danach genau einmal", async () => {
  const { desks, seen, reply } = world();
  desks.peek(office("a"));
  await reply({ answer: answer(), trouble: null });
  seen.visible = false;
  for (let minute = 1; minute <= 5; minute += 1) {
    seen.time = minute * 60_000;
    desks.look([office("a")]);
    desks.peek(office("a"));
  }
  desks.peek(office("b", false)); // Auch nicht zum ersten Mal.
  assert.deepEqual(seen.asked, ["a"]);
  seen.visible = true;
  desks.look([office("a")]);
  desks.peek(office("a"));
  assert.deepEqual(seen.asked, ["a", "a"]);
});

test("klappt es nicht, bleibt das Alte stehen", async () => {
  const { desks, reply } = world();
  desks.refresh("a");
  await reply({ answer: answer(), trouble: null });
  desks.refresh("a");
  await reply({ answer: null, trouble: "Weg" });
  assert.deepEqual([desks.of("a").answer, desks.of("a").trouble], [answer(), "Weg"]);
});

test("kommen zwei Antworten vertauscht an, zählt die zur letzten Frage", async () => {
  const { desks, seen, reply } = world();
  desks.refresh("a");
  desks.refresh("a");
  await reply({ answer: answer({ verbunden: false }), trouble: null }, 1);
  await reply({ answer: answer(), trouble: null });
  assert.equal(desks.of("a").answer.verbunden, false);
  assert.equal(seen.changed, 1);
});

test("wurde in einem anderen Fenster verbunden oder getrennt, sieht es gleich nach, aber nur einmal", async () => {
  const { desks, seen, reply } = world();
  desks.peek(office("a", false));
  await reply({ answer: answer({ verbunden: false }), trouble: null });
  desks.peek(office("a", false));
  assert.equal(seen.asked.length, 1);
  desks.peek(office("a"));
  assert.equal(seen.asked.length, 2);
  // Was auch immer zurückkommt: bis zum nächsten Mal vergeht eine Minute.
  await reply({ answer: null, trouble: "Weg" });
  seen.time = 59_999;
  desks.peek(office("a"));
  assert.equal(seen.asked.length, 2);
  seen.time = 60_000;
  desks.peek(office("a"));
  assert.equal(seen.asked.length, 3);
});

for (const [when, bisher] of [["zeigt origin woandershin", "https://alt"], ["fehlt origin", null]]) {
  test(`${when}, fragt es trotzdem nur jede Minute`, async () => {
    const { desks, seen, reply } = world();
    for (let minute = 0; minute < 3; minute += 1) {
      for (let second = 0; second < 60; second += 2) {
        seen.time = (minute * 60 + second) * 1000;
        desks.look([office("a")]);
        if (!second) await reply({ answer: answer({ dienst: null, verbunden: false, bisher, stand: null }), trouble: null });
      }
    }
    assert.equal(seen.asked.length, 3);
  });
}

test("solange eine Antwort aussteht, fragt es nicht noch einmal, außer der Nutzer drückt etwas", async () => {
  const { desks, seen, reply } = world();
  desks.peek(office("a", false));
  await reply({ answer: answer({ verbunden: false }), trouble: null });
  // Er verbindet, und der Server braucht länger als eine Minute.
  desks.refresh("a");
  for (let second = 0; second <= 90; second += 2) {
    seen.time = second * 1000;
    desks.look([office("a")]);
    desks.peek(office("a"));
  }
  assert.equal(seen.asked.length, 2);
  desks.refresh("a");
  assert.equal(seen.asked.length, 3);
  // Die überholte Antwort gibt den Weg nicht frei.
  await reply({ answer: answer(), trouble: null });
  desks.look([office("a")]);
  assert.equal(seen.asked.length, 3);
  await reply({ answer: answer(), trouble: null });
  seen.time = 200_000;
  desks.look([office("a")]);
  assert.equal(seen.asked.length, 4);
});

test("an einem Pull Request steht das Wichtigste zuerst, und jede Farbe hat ihr Wort", () => {
  const all = marks(pull({ wartet_auf_dich: true, entwurf: true, konflikt: true, freigabe: "abgelehnt", pruefungen: { stand: "rot", rot: ["Tests", "Bau"] } }));
  assert.deepEqual(all.map(({ words, tone }) => [words, tone]), [
    ["Wartet auf dich", "yours"], ["Entwurf", ""], ["Konflikt", "bad"], ["Rot: Tests, Bau", "bad"], ["Änderungen gewünscht", "bad"],
  ]);
  const checks = (stand) => marks(pull({ pruefungen: { stand, rot: [] } })).map(({ words, tone }) => [words, tone]);
  assert.deepEqual(["laeuft", "gruen", "rot", "abgebrochen", null].flatMap(checks), [
    ["Prüfungen laufen", ""], ["Prüfungen grün", "good"], ["Prüfungen rot", "bad"], ["Prüfungen abgebrochen", ""], ["Keine Prüfungen", ""],
  ]);
  const approval = (freigabe) => marks(pull({ freigabe })).slice(1).map(({ words, tone }) => [words, tone]);
  assert.deepEqual([...approval("erteilt"), ...approval("steht_aus")], [["Freigegeben", "good"], ["Freigabe steht aus", ""]]);
});

test("die Person ist, wer hier am Branch sitzt, sonst der Name beim Dienst", () => {
  const nora = { id: "p1", name: "Nora" };
  const rows = [pull({ person: "p1" }), pull({ nummer: 8 }), pull({ nummer: 9, von: null })];
  const found = plain(requests({ stand: { pull_requests: rows } }, { personen: [nora] }, NOW));
  assert.deepEqual(found.map(({ number, person, by }) => [number, person, by]), [["#7", nora, "Nora, seit 2 h"], ["#8", null, "hafenmeister, seit 2 h"], ["#9", null, "seit 2 h"]]);
  assert.equal(found[0].page, "https://nas/7");
});

test("die letzten Commits auf dem Hauptbranch", () => {
  const run = (stand, rot = []) => ({ commit: "abc", satz: "Kran", zeit: at("14:30"), pruefungen: { stand, rot }, seite: "https://nas/c" });
  const found = runs({ stand: { laeufe: [run("rot", ["Tests", "Bau"]), run(null)] } }, NOW);
  assert.deepEqual(found.map(({ state, tone, failed }) => [state, tone, failed]), [["Rot", "bad", "Tests, Bau"], ["Ungeprüft", "", ""]]);
});

test("ist nichts offen, steht da, ob es hier überhaupt Pull Requests gibt", () => {
  assert.equal(nothingOpen({ stand: { offen: 1, je: true } }), "");
  assert.equal(nothingOpen({ stand: { offen: 0, je: true } }), "Gerade ist kein Pull Request offen.");
  assert.equal(nothingOpen({ stand: { offen: 0, je: false } }), "Hier wird direkt zusammengeführt.");
});

test("der Reiter zählt nur, was er kennt", () => {
  assert.equal(tabName(answer()), "Pull Requests · 1");
  for (const nothing of [null, answer({ verbunden: false }), answer({ stand: null }), answer({ stand: { offen: 0 } })]) assert.equal(tabName(nothing), "Pull Requests");
});

test("vor dem Verbinden steht da, wohin etwas geht und womit", () => {
  assert.equal(hostOf("http://nas:3000/git"), "nas:3000/git");
  assert.match(terms({ art: "github", server: "https://github.com", projekt: "hafen/mond" }), /api\.github\.com .*hafen\/mond.*gh auf diesem PC/);
  assert.match(terms({ art: "forgejo", server: "https://nas:3000", projekt: "hafen/mond" }), /fragt das Büro nas:3000 .*hafen\/mond.*nur dein Token/);
  assert.equal(freshness({ gelesen: at("14:58") }), "Stand 14:58");
  assert.equal(freshness({ gelesen: null }), "");
});

test("das Token geht nur in die Anfrage, nie in eine Adresse", async () => {
  const asked = [];
  const server = { token: "k", fetch: async (path, options = {}) => (asked.push([path, options.method ?? "GET", options.body ?? null]), { ok: true, status: 204, json: async () => ({}) }) };
  await deskOf(server, "a b");
  await connectDesk(server, "a b", "https://nas");
  await connectDesk(server, "a b", null);
  await signInDesk(server, "a b", "geheim");
  assert.deepEqual(asked, [
    ["/api/bueros/a%20b/pull-requests", "GET", null],
    ["/api/bueros/a%20b/verbindung", "POST", '{"adresse":"https://nas"}'],
    ["/api/bueros/a%20b/verbindung", "POST", '{"adresse":null}'],
    ["/api/bueros/a%20b/verbindung/token", "POST", '{"token":"geheim"}'],
  ]);
});
