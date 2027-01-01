import assert from "node:assert/strict";
import { test } from "node:test";

import { acknowledge, addMediaFolder, answerInquiry, askForHandover, boardCommand, boardOf, callOffMeeting, cancelHandover, chooseChecking, chooseFolder, chooseLanguage, chooseModel, closeOffice, conveneMeeting, decideReform, earlierSessions, endProgram, folders, giveRole, hideGroup, hideWindow, library, mediaDetails, mediaShelf, mergeOf, openOffice, queueOf, relieve, removeGroup, renameGroup, renameOffice, resumePerson, revealFile, showGroup, showWindow, startInBackground, startSession, talkWith, terminals, turnTerminals, wholeMessage, wholeText, writeTo, writeToOffice } from "../../src/officorama/buero/adapters/static/actions.mjs";

function world(status) {
  const calls = [];
  return {
    calls,
    token: "geheim",
    fetch: async (...call) => {
      calls.push(call);
      if (status === null) throw new TypeError("Failed to fetch");
      return { ok: status < 400, status };
    },
  };
}

test("eine Rolle geht mit dem Kennzeichen an den Server", async () => {
  const good = world(204);
  assert.equal(await giveRole(good, "a/b", "Grafik"), null);
  const [[address, request]] = good.calls;
  assert.equal(address, "/api/personen/a%2Fb/rolle");
  assert.deepEqual([request.method, request.headers["X-Officorama-Kennzeichen"], request.body], ["POST", "geheim", '{"rolle":"Grafik"}']);
  await giveRole(good, "a", null);
  assert.equal(good.calls[1][1].body, '{"rolle":null}');
});

test("ob eine Rolle mitprüft, geht mit dem Kennzeichen an ihr Büro", async () => {
  const good = world(204);
  assert.equal((await chooseChecking(good, "a/b", "Grafik", false)).trouble, null);
  const [[address, request]] = good.calls;
  assert.equal(address, "/api/bueros/a%2Fb/mitpruefen");
  assert.deepEqual([request.headers["X-Officorama-Kennzeichen"], request.body], ["geheim", '{"rolle":"Grafik","an":false}']);
});

test("geht es schief, steht da, warum", async () => {
  for (const status of [403, 404, 422, 500, 503, null]) {
    const trouble = await giveRole(world(status), "a", "Grafik");
    assert.match(trouble, /^[A-ZÄÖÜ].+\.$/, `${status}`);
  }
  assert.match(await giveRole(world(503), "a", "Grafik"), /nicht speichern/);
  assert.match(await giveRole(world(500), "a", "Grafik"), /500/);
});

test("die Sprache geht mit dem Kennzeichen an den Server", async () => {
  const good = world(204);
  await chooseLanguage(good, "en");
  const [[address, request]] = good.calls;
  assert.deepEqual([address, request.method, request.headers["X-Officorama-Kennzeichen"], request.body], ["/api/sprache", "POST", "geheim", '{"sprache":"en"}']);
  assert.match((await chooseLanguage(world(null), "en")).trouble, /\S/);
});

test("„Büro schließen“ geht mit dem Kennzeichen an den Server", async () => {
  const good = world(204);
  assert.equal(await endProgram(good), null);
  const [[address, request]] = good.calls;
  assert.deepEqual([address, request.method, request.headers["X-Officorama-Kennzeichen"]], ["/api/beenden", "POST", "geheim"]);
});

test("wer schon weg ist, ist geschlossen, eine Absage ist es nicht", async () => {
  assert.equal(await endProgram(world(null)), null);
  assert.match(await endProgram(world(403)), /neu laden/);
  assert.match(await endProgram(world(500)), /500/);
});

function answering(status, body) {
  const calls = [];
  const fetch = async (...call) => {
    calls.push(call);
    if (status === null) throw new TypeError("Failed to fetch");
    return { ok: status < 400, status, json: async () => (body === undefined ? JSON.parse("") : body) };
  };
  return { calls, token: "geheim", fetch };
}

test("Büros eröffnen, umbenennen und schließen geht mit dem Kennzeichen an den Server", async () => {
  const server = answering(200, { id: "neu" });
  assert.deepEqual(await openOffice(server, "E:\\Häfen"), { answer: { id: "neu" }, trouble: null });
  await chooseFolder(server);
  await renameOffice(server, "a/b", "Süd");
  await closeOffice(server, "a/b");
  await acknowledge(server, "kreis:a/b:1");
  assert.deepEqual(server.calls.map(([address, { body }]) => [address, body]), [
    ["/api/bueros", '{"ordner":"E:\\\\Häfen"}'],
    ["/api/ordner/waehlen", "{}"],
    ["/api/bueros/a%2Fb/name", '{"name":"Süd"}'],
    ["/api/bueros/a%2Fb/schliessen", "{}"],
    ["/api/warnungen/kreis%3Aa%2Fb%3A1/verstanden", "{}"],
  ]);
  assert.ok(server.calls.every(([, { method, headers }]) => method === "POST" && headers["X-Officorama-Kennzeichen"] === "geheim"));
  assert.deepEqual(await closeOffice(answering(204), "a"), { answer: null, trouble: null });
});

test("eine Antwort nennt die Person und ihre Rückfrage", async () => {
  const server = answering(204);
  const answers = [{ gewaehlt: [0, 2], text: "und mehr" }];
  assert.equal((await answerInquiry(server, "a/b", "0a-1", answers)).trouble, null);
  const [[address, { method, body }]] = server.calls;
  assert.deepEqual([address, method, JSON.parse(body)], ["/api/personen/a%2Fb/rueckfrage/0a-1", "POST", { antworten: answers }]);
  const taken = await answerInquiry(answering(409, { detail: "Diese Frage ist schon beantwortet." }), "a", "1", answers);
  assert.equal(taken.trouble, "Diese Frage ist schon beantwortet.");
});

test("sagt der Server, warum nicht, steht genau das da", async () => {
  const trouble = async (...answer) => (await openOffice(answering(...answer), "x")).trouble;
  assert.equal(await trouble(422, { detail: "Das ist kein ganzer Pfad." }), "Das ist kein ganzer Pfad.");
  assert.match(await trouble(403, { detail: "Forbidden" }), /neu laden/);
  // Eine Liste kommt vom Prüfen der Eingabe und ist kein Satz.
  assert.match(await trouble(422, { detail: [{ msg: "x" }] }), /Fehler 422/);
  assert.match(await trouble(500), /Fehler 500/);
  assert.match(await trouble(null), /antwortet nicht/);
});

test("ohne Vorschläge lässt sich trotzdem ein Pfad einfügen", async () => {
  const some = { dialog: true, zuletzt: [{ ordner: "D:\\A" }] };
  assert.deepEqual(await folders(answering(200, some)), some);
  for (const status of [503, null]) assert.deepEqual(await folders(answering(status)), { dialog: false, zuletzt: [] });
});

test("starten, fortsetzen und Fenster holen gehen mit dem Kennzeichen an den Server", async () => {
  const server = answering(204);
  const model = { modell: "sonnet", aufwand: "medium" };
  await startSession(server, "a/b", "Prüfer", { session: null, model, anyway: false, task: "" });
  await startSession(server, "a", "Spiel", { session: "0a-1", model, anyway: true, task: 'Bau "den"\nKran' });
  await chooseModel(server, "a/b", "Spiel", model);
  await chooseModel(server, "a", null, model);
  await resumePerson(server, "p/1", false);
  await showWindow(server, "p");
  await boardCommand(server, "p/1");
  assert.deepEqual(server.calls.map(([address, { body }]) => [address, JSON.parse(body)]), [
    ["/api/bueros/a%2Fb/sitzungen", { rolle: "Prüfer", fortsetzen: null, trotzdem: false, mit: model, auftrag: "" }],
    ["/api/bueros/a/sitzungen", { rolle: "Spiel", fortsetzen: "0a-1", trotzdem: true, mit: model, auftrag: 'Bau "den"\nKran' }],
    ["/api/bueros/a%2Fb/modell", { rolle: "Spiel", ...model }],
    ["/api/bueros/a/modell", { rolle: null, ...model }],
    ["/api/personen/p%2F1/fortsetzen", { trotzdem: false }],
    ["/api/personen/p/fenster", {}],
    ["/api/personen/p%2F1/board", {}],
  ]);
  assert.ok(server.calls.every(([, { method, headers }]) => method === "POST" && headers["X-Officorama-Kennzeichen"] === "geheim"));
});

test("nur bei einer besetzten Rolle fragt die Seite nach, statt abzusagen", async () => {
  const detail = "Mit dieser Rolle läuft hier schon eine Sitzung.";
  assert.deepEqual(await startSession(answering(428, { detail }), "a", "Spiel", { session: null, model: {}, anyway: false }), { answer: null, trouble: detail, asks: true });
  assert.deepEqual(await startSession(answering(409, { detail }), "a", "Spiel", { session: null, model: {}, anyway: false }), { answer: null, trouble: detail });
});

test("frühere Sitzungen kommen je Rolle, oder es steht da, warum nicht", async () => {
  const sitzungen = [{ id: "0a", titel: "Tor", zeit: "2026-12-28T10:00:00+01:00" }];
  const server = answering(200, { sitzungen });
  assert.deepEqual(await earlierSessions(server, "a/b", "Prüfer"), { sessions: sitzungen, trouble: null });
  assert.equal(server.calls[0][0], "/api/bueros/a%2Fb/frueher?rolle=Pr%C3%BCfer");
  assert.deepEqual(await earlierSessions(answering(404, { detail: "Dieses Büro gibt es nicht." }), "a", "Spiel"), { sessions: [], trouble: "Dieses Büro gibt es nicht." });
  for (const status of [500, null]) assert.match((await earlierSessions(answering(status), "a", "Spiel")).trouble, /^[A-Z].+\.$/);
});

/** Antwortet der Reihe nach; das letzte gilt weiter. */
function inTurn(...answers) {
  const calls = [];
  const fetch = async (address, { headers, body }) => {
    const [status, content] = answers[Math.min(calls.length, answers.length - 1)];
    calls.push([address, headers["Content-Type"], typeof body === "string" ? JSON.parse(body) : Buffer.from(body).toString()]);
    return { ok: status < 400, status, json: async () => content };
  };
  return { calls, token: "geheim", fetch };
}
const enclosure = (name, content) => ({ id: name, file: new File([content], name) });

test("zuerst gehen die Anhänge hinaus, so wie sie sind, dann die Nachricht mit ihren Kennungen", async () => {
  const server = inTurn([201, { id: "1-a.png" }], [201, { id: "2-b.log" }], [201, { id: "7" }]);
  const message = { text: "Sieh mal", enclosures: [enclosure("Menü & Kran.png", "BILD"), enclosure("halb\ud83d.log", "ZEILE")] };
  assert.deepEqual(await writeTo(server, "p/1", message), { answer: { id: "7" }, trouble: null });
  assert.deepEqual(server.calls, [
    ["/api/anhaenge?name=Men%C3%BC%20%26%20Kran.png", "application/octet-stream", "BILD"],
    ["/api/anhaenge?name=halb%EF%BF%BD.log", "application/octet-stream", "ZEILE"],
    ["/api/personen/p%2F1/nachrichten", "application/json", { text: "Sieh mal", anhaenge: ["1-a.png", "2-b.log"] }],
  ]);
});

test("ohne Anhang geht nur die Nachricht hinaus", async () => {
  const server = inTurn([200, { nachrichten: {}, nicht_erreicht: [] }]);
  await writeToOffice(server, "a/b", { text: "Feierabend", enclosures: [] });
  assert.deepEqual(server.calls, [["/api/bueros/a%2Fb/nachrichten", "application/json", { text: "Feierabend", anhaenge: [] }]]);
});

test("lässt sich ein Anhang nicht ablegen, geht die Nachricht nicht hinaus", async () => {
  const server = inTurn([503, { detail: "Das ließ sich gerade nicht speichern." }]);
  const answer = await writeTo(server, "p", { text: "Sieh mal", enclosures: [enclosure("a.png", "A"), enclosure("b.png", "B")] });
  assert.deepEqual(answer, { answer: null, trouble: "Das ließ sich gerade nicht speichern." });
  assert.equal(server.calls.length, 1);
});

test("eine Datei, die inzwischen weg ist, wird beim Namen genannt", async () => {
  const server = inTurn([201, { id: "1" }]);
  const lost = { id: "1", file: { name: "a.png", arrayBuffer: () => Promise.reject(new DOMException("weg", "NotFoundError")) } };
  const { trouble } = await writeTo(server, "p", { text: "", enclosures: [lost] });
  assert.match(trouble, /^„a\.png“ lässt sich nicht mehr lesen\./);
  assert.deepEqual(server.calls, []);
});

test("beim zweiten Versuch geht kein Anhang noch einmal hinaus", async () => {
  const server = inTurn([201, { id: "1-a.png" }], [503, { detail: "Das ließ sich gerade nicht speichern." }], [201, { id: "7" }]);
  const message = { text: "", enclosures: [enclosure("a.png", "A")] };
  assert.ok((await writeTo(server, "p", message)).trouble);
  assert.equal((await writeTo(server, "p", message)).trouble, null);
  assert.deepEqual(server.calls.map(([address]) => address), ["/api/anhaenge?name=a.png", "/api/personen/p/nachrichten", "/api/personen/p/nachrichten"]);
});

test("ein Text kommt ganz, oder es steht da, warum nicht", async () => {
  const good = answering(200, { text: "Erst der Kran.\n\nDann die Kiste." });
  assert.deepEqual(await wholeText(good, "a/b", "1/2"), { text: "Erst der Kran.\n\nDann die Kiste.", trouble: null });
  assert.deepEqual(good.calls, [["/api/personen/a%2Fb/texte/1%2F2"]]);
  assert.deepEqual(await wholeText(answering(404, { detail: "Der Rest ist nicht mehr zu finden." }), "a", "1"), { text: null, trouble: "Der Rest ist nicht mehr zu finden." });
  const past = answering(200, { text: "Gestern." });
  assert.deepEqual(await wholeMessage(past, "17-a/b"), { text: "Gestern.", trouble: null });
  assert.deepEqual(past.calls, [["/api/verlauf/nachrichten/17-a%2Fb"]]);
  assert.match((await wholeText(answering(500, undefined), "a", "1")).trouble, /gerade nicht/);
  assert.match((await wholeText(answering(null), "a", "1")).trouble, /antwortet nicht/);
});

test("eine Seite des Gesprächs kommt von der Stelle, die der Server nannte", async () => {
  const page = { teile: [], aelter: null, neuer: "s:1", von_vorn: false };
  const good = answering(200, page);
  assert.deepEqual(await talkWith(good, "a/b", { vor: "s:4&x" }), { page, trouble: null });
  assert.equal(good.calls[0][0], "/api/personen/a%2Fb/gespraech?vor=s%3A4%26x");
  assert.deepEqual(await talkWith(answering(503, { detail: "Gerade nicht zu lesen." }), "a", {}), { page: null, trouble: "Gerade nicht zu lesen." });
  assert.match((await talkWith(answering(500, null), "a", {})).trouble, /\S/);
  assert.match((await talkWith(world(null), "a", {})).trouble, /antwortet nicht/);
});

test("am Board geht jeder Schritt an die eigene Karte, mit dem Kennzeichen", async () => {
  const server = answering(200, { nummer: 12 });
  const board = boardOf(server);
  await board.create("a/b", { titel: "Neu", spalte: "ideen", fuer: null });
  await board.edit("a/b", 12, { fassung: 3, titel: "Kran" });
  await board.comment("a/b", 12, "Gut so");
  await board.move("a/b", 12, { spalte: "ideen", vor: 7, nach: null });
  await board.prioritise("a/b", 12, "hoch");
  await board.assign("a/b", 12, { name: "Spiel", person: null });
  await board.answer("a/b", { nummer: 11, fassung: 2, frage: "?" }, "Ja");
  await board.answer("a/b", { nummer: 11, fassung: 3 }, "Nein", "Zu laut");
  await board.note("a/b", { art: "technik", titel: "Drehen" });
  await board.judge("a/b", 14, "ueberholt");
  await board.takeOver("a/b");
  assert.deepEqual(server.calls.map(([address, { body }]) => [address.replace("/api/bueros/a%2Fb/", ""), JSON.parse(body)]), [
    ["karten", { titel: "Neu", spalte: "ideen", fuer: null }],
    ["karten/12", { fassung: 3, titel: "Kran" }],
    ["karten/12/kommentare", { text: "Gut so" }],
    ["karten/12/verschieben", { spalte: "ideen", vor: 7, nach: null }],
    ["karten/12/prioritaet", { prioritaet: "hoch" }],
    ["karten/12/fuer", { fuer: { name: "Spiel", person: null } }],
    ["fragen/11/antwort", { antwort: "Ja", fassung: 2, festhalten: false, grund: "" }],
    ["fragen/11/antwort", { antwort: "Nein", fassung: 3, festhalten: true, grund: "Zu laut" }],
    ["wissen", { art: "technik", titel: "Drehen" }],
    ["wissen/14/ueberholt", {}],
    ["wissen/uebernehmen", {}],
  ]);
  assert.ok(server.calls.every(([, { method, headers }]) => method === "POST" && headers["X-Officorama-Kennzeichen"] === "geheim"));
});

test("ein Meeting gehört zu seinem Büro, eine Entscheidung zu ihrer Änderung", async () => {
  const server = world(204);
  await conveneMeeting(server, "a/b");
  await callOffMeeting(server, "a/b");
  await decideReform(server, "a/b", 4, { art: "ablehnen" });
  assert.deepEqual(server.calls.map(([address, { body }]) => [address, JSON.parse(body)]), [
    ["/api/bueros/a%2Fb/meeting", {}],
    ["/api/bueros/a%2Fb/meeting/abbrechen", {}],
    ["/api/bueros/a%2Fb/ablauf/4/entscheidung", { art: "ablehnen" }],
  ]);
});

test("Lesen am Board braucht kein Kennzeichen", async () => {
  const server = answering(200, { karten: [] });
  const board = boardOf(server);
  assert.deepEqual(await board.load("a/b"), { answer: { karten: [] }, trouble: null });
  await board.card("a", 12);
  await board.commits("a", 12);
  assert.deepEqual(server.calls, [["/api/bueros/a%2Fb/board"], ["/api/bueros/a/karten/12"], ["/api/bueros/a/karten/12/commits"]]);
});

test("beruht eine Änderung auf einer alten Fassung, kommt die geltende mit zurück", async () => {
  const stale = (more) => boardOf(answering(409, { detail: "Es gilt die neue Fassung.", ...more }));
  assert.deepEqual(await stale({ karte: { fassung: 4 } }).edit("a", 12, {}), { answer: null, trouble: "Es gilt die neue Fassung.", current: { fassung: 4 } });
  assert.deepEqual((await stale({ frage: { fassung: 2 } }).answer("a", { nummer: 1, fassung: 1 }, "Ja")).current, { fassung: 2 });
  assert.deepEqual(await stale({}).move("a", 12, {}), { answer: null, trouble: "Es gilt die neue Fassung." });
});

test("Terminals versteckt die Seite einzeln oder alle, und wie neue starten, fragt sie nur", async () => {
  const server = { ...world(204) };
  await hideWindow(server, "p/1");
  await startInBackground(server, false);
  await turnTerminals(server, "zeigen");
  assert.deepEqual(server.calls.map(([address, { body }]) => [address, JSON.parse(body)]), [
    ["/api/personen/p%2F1/verstecken", {}],
    ["/api/terminals", { hintergrund: false }],
    ["/api/terminals/zeigen", {}],
  ]);
  const asked = [];
  const answers = { fetch: async (...call) => (asked.push(call), { ok: true, json: async () => ({ hintergrund: true, versteckt: 2 }) }) };
  assert.deepEqual(await terminals(answers), { answer: { hintergrund: true, versteckt: 2 }, trouble: null });
  assert.deepEqual(asked, [["/api/terminals"]]);
});

test("bitten, abbrechen und ablösen gehen an die Person", async () => {
  const good = world(204);
  await askForHandover(good, "a/b", "Bitte übergib");
  await cancelHandover(good, "a");
  await relieve(good, "a", { anyway: false, model: null });
  await relieve(good, "a", { anyway: true, model: { modell: "opus", aufwand: "high" } });
  assert.deepEqual(good.calls.map(([address, { body }]) => [address, JSON.parse(body)]), [
    ["/api/personen/a%2Fb/uebergeben", { text: "Bitte übergib" }],
    ["/api/personen/a/uebergeben/abbrechen", {}],
    ["/api/personen/a/abloesen", { trotzdem: false, mit: null }],
    ["/api/personen/a/abloesen", { trotzdem: true, mit: { modell: "opus", aufwand: "high" } }],
  ]);
});

test("die Mediathek nennt den Stand, den die Seite schon hat, und 204 heißt: nichts geändert", async () => {
  const asked = [];
  const answers = (status, content) => ({ fetch: async (address) => (asked.push(address), { ok: status < 400, status, json: async () => content ?? JSON.parse("") }) });
  assert.deepEqual(await library(answers(200, { stand: "x" }), "a/b", null), { answer: { stand: "x" }, trouble: null });
  assert.deepEqual(await library(answers(204), "a/b", "x&y"), { answer: null, trouble: null });
  await mediaShelf(answers(204), "a/b");
  await mediaDetails(answers(200, {}), "a/b", "e/1");
  const path = "/api/bueros/a%2Fb/mediathek";
  assert.deepEqual(asked, [path, `${path}?stand=x%26y`, `${path}/regal`, `${path}/eintraege/e%2F1`]);
  assert.match((await library(answers(500), "a", null)).trouble, /Mediathek/);
  assert.equal((await library(answers(503, { detail: "Git schweigt." }), "a", null)).trouble, "Git schweigt.");
});

test("ordnen und im Ordner zeigen gehen mit dem Kennzeichen an den Server", async () => {
  const good = world(204);
  await revealFile(good, "a/b", "e/1", "d1");
  await renameGroup(good, "a", "g/1", "Einheiten");
  await hideGroup(good, "a", "g");
  await showGroup(good, "a", "g");
  await removeGroup(good, "a", "g");
  await addMediaFolder(good, "a", "D:\\Filme");
  assert.ok(good.calls.every(([, { method, headers }]) => method === "POST" && headers["X-Officorama-Kennzeichen"] === "geheim"));
  assert.deepEqual(good.calls.map(([address, { body }]) => [address.replace("/api/bueros/", ""), JSON.parse(body)]), [
    ["a%2Fb/mediathek/eintraege/e%2F1/zeigen", { datei: "d1" }],
    ["a/mediathek/gruppen/g%2F1/name", { name: "Einheiten" }],
    ["a/mediathek/gruppen/g/ausblenden", {}],
    ["a/mediathek/gruppen/g/einblenden", {}],
    ["a/mediathek/gruppen/g/entfernen", {}],
    ["a/mediathek/ordner", { ordner: "D:\\Filme" }],
  ]);
});

test("zusammenführen: ansehen, beginnen, abbrechen, und ohne Prüfbefehl fragt es nach", async () => {
  const good = world(204);
  const merge = mergeOf(good);
  await merge.begin("a/b", 12, false);
  await merge.begin("a/b", 12, true);
  await merge.cancel("a/b", 12);
  const path = "/api/bueros/a%2Fb/karten/12/zusammenfuehren";
  assert.deepEqual(good.calls.map(([address, { body }]) => [address, body]), [[path, '{"trotzdem":false}'], [path, '{"trotzdem":true}'], [`${path}/abbrechen`, "{}"]]);
  const says = (status, content) => mergeOf({ fetch: async () => ({ ok: status < 400, status, json: async () => content }) });
  assert.deepEqual(await says(200, { branch: "kran" }).look("a", 1), { answer: { branch: "kran" }, trouble: null });
  assert.match((await says(500, null).look("a", 1)).trouble, /Branches/);
  const asked = await says(428, { detail: "Ohne?" }).begin("a", 1, false);
  assert.deepEqual([asked.trouble, asked.asks], ["Ohne?", true]);
  assert.equal((await says(409, { detail: "Nein." }).begin("a", 1, false)).asks, undefined);
});

test("die Merge-Schlange anhalten und weitermachen", async () => {
  const good = world(204);
  await queueOf(good).halt("a/b");
  await queueOf(good).goOn("a/b");
  assert.deepEqual(good.calls.map(([address, { method }]) => [address, method]), [["/api/bueros/a%2Fb/schlange/anhalten", "POST"], ["/api/bueros/a%2Fb/schlange/weiter", "POST"]]);
});
