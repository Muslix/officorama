import assert from "node:assert/strict";
import { test } from "node:test";

import { Arrivals, forYou, others } from "../../src/officorama/buero/adapters/static/foryou.mjs";

const at = (clock) => `2026-12-28T${clock}:00+01:00`;
const plain = (value) => JSON.parse(JSON.stringify(value).replaceAll("\u00a0", " "));
const person = (id, steuerbar = true) => ({ id, name: `Name ${id}`, steuerbar });
const office = (id, ...personen) => ({ id, name: `Büro ${id}`, personen });
const notice = (id, art, more = {}) => ({ id, art, buero: "x", person: null, text: `Text ${id}`, seit: at("14:50"), vorschlag: null, ...more });
const stand = (fuer_dich, bueros = [office("x", person("a")), office("y", person("b", false))]) => ({ zeit: at("15:02"), bueros, fuer_dich });
const only = (...stands) => stands.map((state) => forYou(state)[0]);

test("eine Rückfrage nennt Person und Büro und führt zur Person", () => {
  assert.deepEqual(plain(forYou(stand([notice("1", "frage", { person: "b", buero: "y" })]))), [{
    id: "1", kind: "Rückfrage", warning: false, urgent: true, name: "Name b", office: "Büro y", since: "seit 12 min", text: "Text 1", inquiry: null, parts: [], onBoard: null, ruling: null, guideline: false, convene: null,
    target: { person: "b" }, look: "", suggestion: null, toLead: false, steerable: false, unfold: "Paare zeigen", fix: "", dismiss: "",
  }]);
});

test("lässt sich die Rückfrage hier beantworten, steht ihr Text nur bei den Antworten", () => {
  const rueckfrage = { id: "9", fragen: [] };
  const asks = [office("x", { ...person("a"), rueckfrage })];
  const [question, warning] = forYou(stand([notice("1", "frage", { person: "a" }), notice("2", "warnung", { person: "a" })], asks));
  assert.deepEqual([question.inquiry, question.text], [rueckfrage, ""]);
  assert.deepEqual([warning.inquiry, warning.text], [null, "Text 2"], "nur die Rückfrage selbst");
});

test("gibt es nur ein Büro, steht es nicht dabei", () => {
  const [entry] = only(stand([notice("1", "freigabe", { person: "a", text: "" })], [office("x", person("a"))]));
  assert.deepEqual([entry.kind, entry.office, entry.text], ["Freigabe", "", "Siehe Terminal."]);
});

test("eine Frage am Board führt zu den Aufgaben ihres Büros", () => {
  const [entry] = only(stand([notice("1", "aufgabe", { buero: "y" })]));
  assert.deepEqual([entry.name, entry.office, entry.target], ["Büro y", "", { office: "y", tasks: true, ideas: false, media: false }]);
});

test("eine Änderung aus dem Meeting bringt alles für ein Ja oder Nein mit und eilt nicht", () => {
  const regel = { meeting: 3, was: "Hol zuerst main.", fuer: ["Grafik"], gemessen: "Gemessen an: Dauer." };
  const place = { ...office("x"), rollen: [{ name: "Leitung" }, { name: "Grafik" }], kanban: { fragen: [{ nummer: 4, frage: "Eine andere", antwort: null }] } };
  const [entry] = only(stand([notice("1", "regel", { text: regel.was, nummer: 4, regel })], [place]));
  assert.deepEqual(entry.ruling, { office: "x", number: 4, change: regel.was, roles: ["Grafik"], measured: regel.gemessen, byLead: false, crew: ["Leitung", "Grafik"] });
  const [left] = only(stand([notice("1", "regel", { text: regel.was, nummer: 4, regel: { ...regel, entscheidet: "leitung" } })], [place]));
  assert.equal(left.ruling.byLead, true);
  assert.equal(entry.onBoard, null, "Frage 4 ist etwas anderes als Änderung 4");
  assert.deepEqual([entry.kind, entry.urgent, entry.target.numbers, entry.convene], ["Änderung aus dem Meeting", false, 4, null]);
});

test("eine vorgeschlagene Arbeitsregel eilt nicht und führt zur Tafel", () => {
  const regel = { meeting: null, was: "Erst fragen.", fuer: [], gemessen: null };
  const place = { ...office("x"), rollen: [{ name: "Leitung" }], kanban: { fragen: [{ nummer: 4, frage: "Eine andere", antwort: null }] } };
  const [entry] = only(stand([notice("1", "arbeitsregel", { text: regel.was, nummer: 4, regel })], [place]));
  assert.deepEqual([entry.kind, entry.urgent, entry.guideline, entry.onBoard, entry.target.rules], ["Arbeitsregel, vorgeschlagen", false, true, null, true]);
  assert.deepEqual([entry.ruling.number, entry.ruling.measured], [4, null]);
});

test("ist ein Meeting fällig, lässt es sich gleich dort einberufen", () => {
  const state = stand([notice("1", "meeting")]);
  const [entry] = forYou(state);
  assert.deepEqual([entry.kind, entry.urgent, entry.convene, entry.ruling], ["Meeting fällig", false, "x", null]);
  const arrivals = new Arrivals();
  arrivals.fresh({ zeit: at("14:00"), fuer_dich: [] });
  assert.equal(arrivals.fresh(state).length, 0, "kein Ton");
});

test("eine Frage vom Board kommt über ihre Nummer, nicht über ihren Text", () => {
  const asked = { nummer: 11, frage: "Text 1", antwort: null };
  const of = (kanban) => forYou(stand([notice("1", "aufgabe", { nummer: 11 })], [{ ...office("x"), board: {}, kanban }]))[0];
  assert.deepEqual(of({ fragen: [asked] }).onBoard, { office: "x", question: asked });
  for (const kanban of [null, { fragen: [] }, { fragen: [{ ...asked, antwort: "Ja" }] }]) assert.deepEqual([of(kanban).onBoard, of(kanban).text], [null, "Text 1"]);
});

test("eine Warnung bringt ihren Vorschlag mit, und ob die Person sich steuern lässt", () => {
  const of = (id, buero) => notice(id, "warnung", { person: id, buero, vorschlag: "Schau nach" });
  const [mine, foreign] = forYou(stand([of("a", "x"), of("b", "y")]));
  assert.deepEqual([mine.warning, mine.suggestion, mine.steerable], [true, "Schau nach", true]);
  assert.deepEqual([foreign.suggestion, foreign.steerable], ["Schau nach", false]);
});

test("eine Warnung ohne Person führt ins Büro, eine für den ganzen PC nirgendwohin", () => {
  const [there, everywhere, gone] = only(
    stand([notice("1", "warnung")]),
    stand([notice("1", "warnung", { buero: null })]),
    stand([notice("1", "warnung", { person: "weg", vorschlag: "Schau nach" })]),
  );
  assert.deepEqual([there.name, there.target], ["Büro x", { office: "x", tasks: false, ideas: false, media: false }]);
  assert.deepEqual([everywhere.name, everywhere.target], ["Alle Büros", null]);
  assert.deepEqual([gone.target, gone.suggestion], [{ office: "x", tasks: false, ideas: false, media: false }, null], "wer nicht da ist, lässt sich nicht anstupsen");
});

test("ein Vorschlag an die Leitung braucht keine Person, aber ihr Büro", () => {
  const ask = { vorschlag: "Wer wartet?", an: "leitung" };
  const [there, closed, nudge] = only(
    stand([notice("1", "warnung", ask)]),
    stand([notice("1", "warnung", { ...ask, buero: "zu" })]),
    stand([notice("1", "warnung", { ...ask, person: "a", an: "person" })]),
  );
  assert.deepEqual([there.name, there.target, there.suggestion, there.toLead], ["Büro x", { office: "x", tasks: false, ideas: false, media: false }, "Wer wartet?", true]);
  assert.deepEqual([closed.target, closed.suggestion, closed.toLead], [null, null, false]);
  assert.deepEqual([nudge.suggestion, nudge.toLead], ["Wer wartet?", false]);
});

test("für den Fenstertitel zählen Fragen und Warnungen einzeln", () => {
  const state = stand([notice("1", "frage"), notice("2", "aufgabe"), notice("3", "warnung"), notice("4", "warnung")]);
  assert.deepEqual(others(state), { questions: 1, warnings: 2 });
});

test("neu ist, was dazukommt, jedes nur einmal", () => {
  const arrivals = new Arrivals();
  const see = (clock, ...ids) => arrivals.fresh({ zeit: at(clock), fuer_dich: ids.map((id) => ({ id })) }).length > 0;
  assert.equal(see("14:00", "alt"), false, "stand schon da");
  assert.equal(see("14:01", "alt"), false);
  assert.equal(see("14:02", "alt", "neu"), true);
  assert.equal(see("14:03", "alt", "neu"), false);
  assert.equal(see("14:04"), false);
  assert.equal(see("14:05", "neu"), false, "nach einem Abriss dasselbe noch einmal");
});

test("was die Quellen gleich nach dem Öffnen nachreichen, ist nicht neu", () => {
  const arrivals = new Arrivals();
  const see = (second, ...ids) => arrivals.fresh({ zeit: `2026-12-28T14:00:${second}+01:00`, fuer_dich: ids.map((id) => ({ id })) }).length > 0;
  assert.deepEqual([see("00"), see("02", "a"), see("29", "a", "b"), see("31", "a", "b"), see("32", "a", "b", "c")], [false, false, false, false, true]);
});

test("wer im Terminal wartet, bringt den Knopf dorthin mit, eine Warnung nicht", () => {
  const waits = [office("x", { ...person("a", false), zustand: "wartet_auf_dich", terminal: "versteckt" })];
  const entries = forYou(stand([notice("1", "terminal", { person: "a" }), notice("2", "freigabe", { person: "a" }), notice("3", "warnung", { person: "a" })], waits));
  assert.deepEqual(entries.map(({ kind, look }) => [kind, look]), [["Terminal braucht dich", "Terminal zeigen"], ["Freigabe", "Terminal zeigen"], ["Warnung", ""]]);
});

test("wer etwas abgeholt hat und sich nicht rührt, bringt den Knopf zum Fenster auch mit", () => {
  const post = [{ id: "1", ohne_zug: true }];
  const [entry] = forYou(stand([notice("1", "terminal", { person: "a" })], [office("x", { ...person("a", true), zustand: "frei", terminal: "sichtbar", post })]));
  assert.deepEqual([entry.look, entry.urgent], ["Fenster nach vorn", true]);
});

test("steht eine Warnung für mehrere, bringt sie jede davon mit", () => {
  const [several, one] = forYou(stand([notice("1", "warnung", { einzeln: ["a und b: kai.gd", "a und c: kai.gd"] }), notice("2", "warnung", { einzeln: [] })]));
  assert.deepEqual(several.parts, ["a und b: kai.gd", "a und c: kai.gd"]);
  assert.deepEqual(one.parts, []);
});

test("neue Ideen führen zum Durchgehen und eilen nicht: kein Bernstein, kein „Verstanden“, kein Ton, nichts im Fenstertitel", () => {
  const ideas = notice("ideen:x", "ideen", { text: "2 neue Ideen" });
  const [entry] = forYou(stand([ideas]));
  assert.deepEqual([entry.kind, entry.text, entry.urgent, entry.warning], ["Zum Durchgehen", "2 neue Ideen", false, false]);
  assert.deepEqual(entry.target, { office: "x", tasks: false, ideas: true, media: false });
  assert.deepEqual(others(stand([ideas])), { questions: 0, warnings: 0 });
  assert.deepEqual(forYou(stand([notice("1", "warnung"), notice("2", "aufgabe")])).map(({ urgent }) => urgent), [false, true]);
  const arrivals = new Arrivals();
  arrivals.fresh({ zeit: at("14:00"), fuer_dich: [] });
  assert.equal(arrivals.fresh({ zeit: at("14:05"), fuer_dich: [ideas] }).length, 0);
  assert.equal(arrivals.fresh({ zeit: at("14:06"), fuer_dich: [ideas, { id: "neu", art: "frage" }] }).length, 1);
});

test("Pull Requests, die auf dich warten, führen in die Git-Ansicht und eilen nicht", () => {
  const waiting = notice("pull_requests:x:9", "pull_requests", { text: "2 Pull Requests warten auf dich", teile: ["#9 Kai", "#7 Kran"] });
  const [entry] = forYou(stand([waiting]));
  assert.deepEqual([entry.kind, entry.urgent, entry.warning, entry.unfold], ["Pull Request", false, false, "Alle zeigen"]);
  assert.deepEqual(entry.target, { office: "x", tasks: false, ideas: false, media: false, requests: true });
  assert.deepEqual(others(stand([waiting])), { questions: 0, warnings: 0 });
});

test("ist der Hauptbranch rot, führt die Warnung zu den Prüfungen", () => {
  const [entry] = forYou(stand([notice("hauptbranch:abc", "warnung", { text: "main ist rot" })]));
  assert.deepEqual([entry.warning, entry.target.requests], [true, true]);
});

test("Neues in der Mediathek führt zu ihrem Filter und eilt so wenig wie Ideen", () => {
  const pictures = notice("mediathek:x", "mediathek", { text: "4 neue Bilder in der Mediathek" });
  const [entry] = forYou(stand([pictures]));
  assert.deepEqual([entry.kind, entry.text, entry.urgent, entry.warning], ["Zum Ansehen", "4 neue Bilder in der Mediathek", false, false]);
  assert.deepEqual(entry.target, { office: "x", tasks: false, ideas: false, media: true });
  assert.deepEqual(others(stand([pictures])), { questions: 0, warnings: 0 });
  const arrivals = new Arrivals();
  arrivals.fresh({ zeit: at("14:00"), fuer_dich: [] });
  assert.equal(arrivals.fresh({ zeit: at("14:05"), fuer_dich: [pictures] }).length, 0);
});

test("was am Board nicht zusammenpasst, eilt nicht, hat einen Knopf und lässt sich für in Ordnung erklären", () => {
  const found = (art, knopf = true) => notice("8", "fund", { fund: { art, knopf }, einzeln: [{ text: "Nr. 7" }, { text: "Nr. 9" }] });
  const state = stand([found("schon_im_hauptbranch")]);
  const [entry] = forYou(state);
  assert.deepEqual([entry.kind, entry.fix, entry.dismiss, entry.unfold, entry.urgent], ["Passt nicht zusammen", "Abschließen", "In Ordnung so", "Alle zeigen", false]);
  assert.equal(entry.parts.length, 2);
  assert.deepEqual(others(state), { questions: 0, warnings: 0 });
  const kinds = ["ohne_session", "liegt", "antwort_unterwegs", "wartet_auf_ausgeblendetes", "uebergabe_alt"];
  assert.deepEqual(only(...kinds.map((art) => stand([found(art)]))).map(({ fix }) => fix),
    ["Neu vergeben", "Nachfragen", "Leitung schreiben", "Nicht mehr warten", "Um neue bitten"]);
  assert.equal(only(stand([found("liegt", false)]))[0].fix, "", "ohne Empfänger bleibt nur „In Ordnung so“");
});

test("eine Warnung nimmt „Verstanden“ weg, sonst nichts", () => {
  const entries = only(stand([notice("2", "warnung", { person: "a" })]), stand([notice("1", "frage", { person: "a" })]));
  assert.deepEqual(entries.map(({ dismiss }) => dismiss), ["Verstanden", ""]);
});
