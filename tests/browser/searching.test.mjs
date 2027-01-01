import assert from "node:assert/strict";
import { test } from "node:test";

import { columnsOf, NO_FILTER } from "../../src/officorama/buero/adapters/static/kanban.mjs";
import { BoardSearch, paragraphOf, placeLine } from "../../src/officorama/buero/adapters/static/searching.mjs";

const office = (id, aenderung = 1) => ({ id, kanban: { aenderung, karten: [], fragen: [] } });
const hit = (nummer, ...stellen) => ({ nummer, stellen });
const place = (feld, words, more = {}) => ({ feld, text: words, wer: null, kommentar: null, ...more });
const settle = () => new Promise((resolve) => setImmediate(resolve));

/** Eine Suche, bei der der Test sagt, wann die Pause um ist und wann der Server antwortet. */
function desk() {
  const asked = [];
  let told = 0;
  let timer = null;
  const search = new BoardSearch(
    (id, words) => new Promise((resolve) => asked.push({ id, words, answer: (...treffer) => resolve({ answer: { treffer }, trouble: null }), fail: (trouble) => resolve({ answer: null, trouble }) })),
    () => { told += 1; },
    { after: (step) => (timer = step), stop: (which) => { if (timer === which) timer = null; } },
  );
  const pause = () => {
    const step = timer;
    timer = null;
    step?.();
  };
  return { search, asked, pause, told: () => told, words: () => asked.map((each) => each.words) };
}

test("gefragt wird erst, wenn der Nutzer kurz nicht tippt, und nur einmal", async () => {
  const { search, asked, pause, told, words } = desk();
  for (const typed of ["b", "br", "bremse", "bremse "]) search.look([office("a")], typed);
  assert.deepEqual([words(), search.waiting], [[], true]);
  pause();
  search.look([office("a")], "bremse");
  pause();
  assert.deepEqual(words(), ["bremse"]);
  asked[0].answer(hit(12, place("beschreibung", "bremse()")));
  await settle();
  assert.deepEqual([[...search.hits.keys()], search.waiting, told()], [["a:12"], false, 1]);
  search.look([office("a")], "");
  pause();
  assert.deepEqual([search.hits.size, search.waiting, asked.length], [0, false, 1], "ohne Wort fragt niemand");
});

test("eine alte Antwort ersetzt nie eine neuere", async () => {
  const { search, asked, pause } = desk();
  search.look([office("a")], "kran");
  pause();
  search.look([office("a")], "kiste");
  pause();
  asked[1].answer(hit(2));
  await settle();
  asked[0].answer(hit(1));
  await settle();
  assert.deepEqual([...search.hits.keys()], ["a:2"], "zu anderen Wörtern");
  search.look([office("a", 2)], "kiste");
  pause();
  search.look([office("a", 3)], "kiste");
  pause();
  asked[3].answer(hit(4));
  await settle();
  asked[2].answer(hit(3));
  await settle();
  assert.deepEqual([...search.hits.keys()], ["a:4"], "zu denselben Wörtern an einem älteren Board");
});

test("ändert sich das Board, fragt sie neu, und bis dahin bleibt stehen, was da ist", async () => {
  const { search, asked, pause } = desk();
  search.look([office("a")], "kran");
  pause();
  asked[0].answer(hit(1));
  await settle();
  search.look([office("a", 2)], "kran");
  assert.deepEqual([[...search.hits.keys()], search.waiting], [["a:1"], false]);
  pause();
  asked[1].answer(hit(1), hit(5));
  await settle();
  assert.deepEqual([...search.hits.keys()], ["a:1", "a:5"]);
});

test("zwei Büros haben jedes ihre Treffer, auch bei gleicher Nummer", async () => {
  const { search, asked, pause } = desk();
  search.look([office("a"), office("b"), { id: "c", kanban: null }], "kran");
  pause();
  assert.deepEqual(asked.map(({ id }) => id), ["a", "b"], "ohne Karten gibt es nichts zu suchen");
  asked[0].answer(hit(1, place("nutzen", "Kran a")));
  asked[1].answer(hit(1, place("nutzen", "Kran b")));
  await settle();
  assert.deepEqual([...search.hits].map(([id, [{ text }]]) => [id, text]), [["a:1", "Kran a"], ["b:1", "Kran b"]]);
});

test("antwortet der Server nicht, gilt der Filter der Seite, und sie sagt, warum", async () => {
  const { search, asked, pause, told } = desk();
  const card = (nummer, titel) => ({ nummer, titel, fertig_wenn: "", spalte: "fertig", hat: null, gebaut_von: [], fuer: null });
  const place = { id: "a", kanban: { aenderung: 1, karten: [card(1, "Kran"), card(2, "Kiste")], fragen: [] } };
  search.look([place], "kran");
  pause();
  asked[0].fail("Das Büro antwortet nicht.");
  await settle();
  assert.deepEqual([search.trouble, search.waiting, told()], ["Das Büro antwortet nicht.", false, 1]);
  const shown = columnsOf([place], { ...NO_FILTER, words: "kran" }, undefined, search.hits).flatMap(({ entries }) => entries);
  assert.deepEqual(shown.map(({ id }) => id), ["a:1"]);
  search.look([place], "kiste");
  assert.equal(search.trouble, null, "die nächste Suche beginnt von vorn");
});

test("die Fundstelle sagt, wo es steht und von wem", () => {
  const tester = { id: "t", name: "Tester", rolle: "Tester" };
  const lines = [
    [place("kommentar", "… die dritte Kiste …", { wer: tester, kommentar: 0 }), "Kommentar von Tester: … die dritte Kiste …"],
    [place("kommentar", "Bitte bald", { wer: { id: "du", name: "du", rolle: null }, kommentar: 1 }), "Dein Kommentar: Bitte bald"],
    [place("uebergabe", "Es fehlt der Greifer", { wer: tester }), "Übergabe von Tester: Es fehlt der Greifer"],
    [place("beschreibung", "wenn er **dabei** `bremse()` aufruft, siehe [hier](kran.md)"), "Beschreibung: wenn er dabei bremse() aufruft, siehe hier (kran.md)"],
    [place("dateien", "game/__init__.py"), "Datei: game/__init__.py"],
    [place("fertig_wenn", "50 Kisten …"), "Fertig, wenn 50 Kisten …"],
    [place("nutzen", "Ruhe"), "Nutzen: Ruhe"],
    [place("erster_schritt", "Messen"), "Erster Schritt: Messen"],
  ];
  for (const [found, line] of lines) assert.equal(placeLine(found), line);
});

const PARAGRAPHS = [
  "Der Kran verliert die Kiste, sobald er sich dreht und dabei bremst.", "Das passiert nur bei Wind von vorn und nur dann, wenn der Haken schon ganz oben ist.",
  "Kiste prüfen", "Haken 90 % senken", "Danach 50 % Last",
];

test("in der offenen Karte trifft es den Absatz, den die Fundstelle zeigt", () => {
  const at = (excerpt, typed) => paragraphOf(PARAGRAPHS, place("beschreibung", excerpt), typed);
  assert.equal(at("Der Kran verliert die Kiste, sobald er sich dreht …", "kiste"), 0, "nicht der kürzere darunter");
  assert.equal(at("… **ganz oben** ist. - Kiste prüfen - Haken 90 % …", "KISTE"), 2, "auch wenn der Ausschnitt darüber beginnt und Zeichen von Markdown hat");
  assert.equal(at("… Kiste prüfen - Haken 90 % senken - Danach …", "haken"), 3, "das Wort steht auch weiter oben");
  assert.equal(at("… Danach 50 % Last", "%"), 4, "ein Zeichen ohne Buchstaben");
  assert.equal(at("[Kiste prüfen](kiste.md) - Haken …", "kiste"), 2, "das Ziel eines Verweises steht nicht im Absatz");
});

test("von mehreren Wörtern zählt an jeder Fundstelle, was sie zeigt", () => {
  const typed = "kran haken";
  assert.equal(paragraphOf(PARAGRAPHS, place("beschreibung", "Der Kran verliert die Kiste, sobald …"), typed), 0);
  assert.equal(paragraphOf(PARAGRAPHS, place("beschreibung", "… Kiste prüfen - Haken 90 % senken …"), typed), 3);
});

test("findet es den Ausschnitt so nicht, zählt der erste Absatz mit den meisten Wörtern", () => {
  const at = (excerpt, typed, texts = PARAGRAPHS) => paragraphOf(texts, place("beschreibung", excerpt), typed);
  assert.equal(at("1. Kiste prüfen 2. Haken 90 % senken", "haken kiste", ["Haken", "Haken der Kiste", "Kiste und Haken"]), 1, "die Karte zeichnet die Ziffern einer Liste nicht als Text");
  assert.equal(at("Wie bei Karte 12, siehe [hier", "#12", ["Vorher", "Wie bei Karte 12, siehe da"]), 1, "die Raute steht nicht dort");
  assert.equal(at("game/hafen/kran.gd", "hafen", ["kran.gd"]), -1);
  assert.equal(at("…", "möwe"), -1);
});

test("kommt ein Büro dazu, wartet sie auch auf dessen Antwort", async () => {
  const { search, asked, pause } = desk();
  search.look([office("a")], "kran");
  pause();
  asked[0].answer(hit(1));
  await settle();
  search.look([office("a"), office("b")], "kran");
  assert.deepEqual([search.waiting, [...search.hits.keys()]], [true, ["a:1"]], "was da ist, bleibt stehen");
  pause();
  asked[1].fail("Das Büro antwortet nicht.");
  asked[2].answer(hit(2));
  await settle();
  assert.deepEqual([search.waiting, search.trouble, [...search.hits.keys()]], [false, "Das Büro antwortet nicht.", ["b:2"]]);
  search.look([office("a")], "kran");
  assert.equal(search.waiting, false, "eines weniger braucht keine neue Antwort");
});

test("eine Antwort ohne das neue Büro gilt nicht für alle", async () => {
  const { search, asked, pause, told } = desk();
  search.look([office("a")], "kran");
  pause();
  search.look([office("a"), office("b")], "kran");
  asked[0].answer(hit(1));
  await settle();
  assert.deepEqual([search.waiting, told()], [true, 0]);
  pause();
  asked[1].answer(hit(1));
  asked[2].answer();
  await settle();
  assert.deepEqual([search.waiting, [...search.hits.keys()], told()], [false, ["a:1"], 1]);
});
