import assert from "node:assert/strict";
import { test } from "node:test";

import {
  audience, barWords, bystanders, eveningSign, headline, homeFacts, isRunning, meetingOffer, meetingProgress, prepared, progress,
} from "../../src/officorama/buero/adapters/static/evening.mjs";

const way = (more = {}) => ({
  stufe: null, fehlt: [], uebergabe: true, unklar: [], haelt_auf: null, bis: null,
  ueberfaellig: false, von_hand: false, geht: false, warum: null, ...more,
});
const person = (id, heimweg = {}, more = {}) => ({
  id, name: id, rolle: id, zustand: "arbeitet", satz: "", steuerbar: true, heimweg: way(heimweg), ...more,
});
const office = (...personen) => ({ board: null, feierabend: null, personen });
const evening = (...personen) => ({ ...office(...personen), feierabend: { seit: "x", nach_hause: true, vorbei: null } });
const clock = (time) => `[${time}]`;

test("der Knopf nennt, wie viele fertig sind, und fehlt, wo niemand da ist", () => {
  assert.equal(barWords(null), "");
  assert.equal(barWords(office(person("Spiel", {}, { zustand: "weg", heimweg: null }))), "");
  assert.equal(barWords(office(person("Spiel"))), "Feierabend");
  const running = evening(
    person("Spiel", { stufe: "macht_fertig" }), person("Grafik", { stufe: "geht" }), person("Tester", { stufe: "zu_hause" }),
    person("Ton", { stufe: "ohne" }), person("Prüfer"),
  );
  assert.equal(barWords(running), "Feierabend: 2 von 3 fertig");
  running.feierabend.vorbei = "x";
  assert.equal(barWords(running), "Feierabend ist vorbei");
  running.personen = [person("Tester", { stufe: "zu_hause" }, { zustand: "weg" })];
  assert.equal(barWords(running), "Feierabend: alle zu Hause");
  assert.deepEqual([isRunning(null), isRunning(office()), isRunning(running)], [false, false, true]);
});

test("vorher steht da, wer Bescheid bekommt und für wen nur der Text zum Kopieren bleibt", () => {
  const { reached, foreign } = audience(office(
    person("Leitung", { uebergabe: false }), person("Spiel", { fehlt: ["Arbeitet noch."] }, { satz: "Baut den Kran" }),
    person("Grafik"), person("Kran", { unklar: ["Vielleicht von anderen."] }), person("Ton", {}, { steuerbar: false }), person("Weg", {}, { zustand: "weg", heimweg: null }),
  ), new Set(["Spiel"]));
  assert.deepEqual(reached.map(({ id, ticked, leads }) => [id, ticked, leads]), [["Leitung", true, true], ["Spiel", false, false], ["Grafik", true, false], ["Kran", true, false]]);
  assert.deepEqual(reached.map(({ about }) => about), ["Ist gerade frei", "Baut den Kran", "Ist schon fertig und wird nicht geweckt", "Ist gerade frei"]);
  assert.deepEqual(foreign, [{ id: "Ton", name: "Ton" }]);
});

test("der Text nennt die Zeit und sagt, wohin die Übergabe kommt", () => {
  const { all, lead } = prepared({ board: {} }, 45);
  assert.ok([all, lead].every((words) => words.includes("45 Minuten")));
  assert.match(all, /Committe und pushe alles\. Schreib erst danach .*`uebergabe`/);
  assert.match(lead, /Verteil nichts Neues mehr[^]*als Letzte fertig/);
  // Auch wo noch AUFGABEN.md gilt, gehört die Übergabe ans Board.
  assert.deepEqual(prepared({ board: null }, 45), { all, lead });
});

test("in einem englischen Büro ist der Text englisch, auch wenn die Oberfläche deutsch ist", () => {
  const { all, lead } = prepared({ board: null, sprache: "en" }, 45);
  assert.ok([all, lead].every((words) => /45 minutes/.test(words) && !/[äöüß]/.test(words)), `${all}\n${lead}`);
});

test("wer den Abend aufhält, steht oben und sagt, warum", () => {
  const rows = progress(evening(
    person("Zuhause", { stufe: "zu_hause" }), person("Fertig", { stufe: "fertig" }), person("Arbeitet", { stufe: "macht_fertig", fehlt: ["Arbeitet noch."] }),
    person("Spät", { stufe: "schreibt_uebergabe", ueberfaellig: true, bis: "18:30", fehlt: ["Die Übergabe fehlt noch."] }),
    person("Fragt", { stufe: "macht_fertig", haelt_auf: "Wartet auf dich.", ueberfaellig: true, fehlt: ["Wartet auf dich.", "Nicht gepusht."] }),
    person("Unbeteiligt"),
  ), clock);
  assert.deepEqual(rows.map(({ id }) => id), ["Fragt", "Spät", "Arbeitet", "Fertig", "Zuhause"]);
  assert.deepEqual(rows[0].missing, ["Nicht gepusht."]);
  assert.deepEqual(rows.slice(0, 3).map(({ why }) => why), ["Wartet auf dich.", "Sollte um [18:30] fertig sein.", ""]);
  assert.deepEqual(rows.map(({ choices }) => choices.map(({ kind }) => kind)), [
    ["mehr_zeit", "schluss", "ohne"], ["mehr_zeit", "schluss", "ohne"], [], ["heim"], [],
  ]);
});

test("wer fertig ist und nicht von selbst geht, lässt sich schicken oder zurücklassen", () => {
  const kinds = (heimweg) => progress(evening(person("Spiel", heimweg)), clock)[0].choices.map(({ kind }) => kind);
  assert.deepEqual(kinds({ stufe: "fertig", haelt_auf: "Vielleicht von anderen.", unklar: ["Vielleicht von anderen."] }), ["heim", "ohne"]);
  // Hält beides auf, steht das Zweite darunter: Der Nutzer soll nicht nur die Hälfte wissen.
  const both = { stufe: "fertig", haelt_auf: "Nicht committet.", unklar: ["Nicht committet.", "Nicht gepusht."] };
  assert.deepEqual(progress(evening(person("Spiel", both)), clock)[0].missing, ["Nicht gepusht."]);
  assert.deepEqual(kinds({ stufe: "fertig", haelt_auf: "Tipp /exit.", von_hand: true }), ["ohne"]);
  assert.deepEqual(kinds({ stufe: "ohne" }), ["mehr_zeit"]);
  assert.equal(progress(evening(person("Spiel", { stufe: "fertig", warum: "Text in der Zeile." })), clock)[0].why, "Text in der Zeile.");
});

test("die Überschrift sagt, worauf noch gewartet wird", () => {
  const busy = person("Spiel", { stufe: "macht_fertig" });
  assert.match(headline(evening(busy, person("Grafik", { stufe: "fertig" }))), /1|ein/i);
  const done = evening(person("Grafik", { stufe: "fertig" }), person("Ton", { stufe: "ohne" }));
  assert.equal(headline(done), "Alle sind fertig und gehen nach Hause");
  done.feierabend.nach_hause = false;
  assert.equal(headline(done), "Alle sind fertig");
  done.feierabend.vorbei = "x";
  done.personen = [person("Grafik", { stufe: "zu_hause" }, { zustand: "weg" }), person("Ton", { stufe: "ohne" })];
  assert.equal(headline(done), "Der Feierabend ist vorbei, eine Person ist noch da");
  done.personen.push(person("Prüfer"));
  assert.match(headline(done), /2 Personen sind noch da/);
  done.personen.length = 1;
  assert.equal(headline(done), "Alle sind zu Hause");
});

test("das Meeting wird vorgeschlagen, und danach steht da, wie weit es ist", () => {
  assert.equal(meetingOffer({ team: null }), null);
  assert.equal(meetingOffer({ team: { meeting: null } }), null);
  assert.deepEqual(meetingOffer({ team: { meeting: { vorschlag: false, grund: "Erst 2 Aufgaben fertig." } } }), { hold: false, why: "Erst 2 Aufgaben fertig." });

  const held = (stufe, more = {}) => {
    const office = evening(person("Spiel", { stufe: "fertig" }));
    Object.assign(office.feierabend, { meeting: stufe && { stufe, warum: null }, ...more });
    return office;
  };
  assert.equal(meetingProgress(held(null)), null);
  const stages = ["wartet", "prueft", "gehalten", "ausgefallen", "gescheitert"].map((stage) => meetingProgress(held(stage)));
  assert.deepEqual(stages.map(({ open, skippable }) => [open, skippable]), [[true, true], [true, true], [false, false], [false, false], [false, false]]);
  assert.equal(new Set(stages.map(({ words }) => words)).size, 5);
  assert.equal(meetingProgress(held("gescheitert", { meeting: { stufe: "gescheitert", warum: "Der Prüfer kam nicht." } })).why, "Der Prüfer kam nicht.");
  assert.equal(meetingProgress(held("prueft", { vorbei: "x" })).skippable, false);

  const checking = held("prueft");
  checking.personen.push(person("Prüfer", { stufe: "macht_fertig" }));
  assert.equal(headline(checking), "Alle haben übergeben, jetzt ist Meeting", "auf den Prüfer wartet niemand mehr");
  assert.equal(headline(held("gehalten")), "Alle sind fertig und gehen nach Hause");
});

test("wen der Feierabend nicht betrifft, der steht darunter", () => {
  const rows = bystanders(evening(
    person("Spiel", { stufe: "fertig" }), person("Grafik"), person("Ton", { fehlt: ["Arbeitet noch."] }), person("Hand", {}, { steuerbar: false }),
  ));
  assert.deepEqual(rows.map(({ about }) => about), ["Hat keinen Bescheid bekommen", "Arbeitet noch.", "Tipp in ihrem Terminal /exit, wenn sie fertig ist"]);
});

test("das Schild im Raum nennt die Stufe, außer jemand wartet auf den Nutzer", () => {
  assert.equal(eveningSign(person("Spiel", { stufe: "schreibt_uebergabe" })), "Übergibt gerade");
  assert.equal(eveningSign(person("Spiel", { stufe: "macht_fertig" }, { zustand: "wartet_auf_nutzer" })), "");
  assert.equal(eveningSign(person("Spiel", { stufe: "ohne" })), "");
  assert.equal(eveningSign(person("Spiel")), "");
  assert.equal(eveningSign({ zustand: "frei", heimweg: null }), "");
});

test("in der Karte gibt es den Knopf nur, wenn nichts verloren geht", () => {
  const free = (heimweg, more) => homeFacts(person("Spiel", heimweg, { zustand: "frei", ...more }));
  assert.equal(free({}).button, true);
  assert.equal(homeFacts(person("Spiel")), null);
  assert.equal(homeFacts(person("Spiel", {}, { zustand: "weg" })), null);
  assert.equal(free({}, { steuerbar: false }), null);
  assert.equal(homeFacts({ zustand: "frei", steuerbar: true, heimweg: null }), null);
  assert.deepEqual(free({ geht: true }).button, false);
  const missing = free({ fehlt: ["Nicht gepusht."], warum: "Sie läuft noch." });
  assert.deepEqual([missing.button, missing.missing, missing.lines[0]], [false, ["Nicht gepusht."], "Sie läuft noch."]);
  assert.match(free({ von_hand: true }).lines[0], /\/exit/);
  const unclear = free({ unklar: ["Drei Dateien sind vielleicht von anderen."] });
  assert.deepEqual([unclear.button, unclear.lines[0]], [true, "Drei Dateien sind vielleicht von anderen."]);
  const byHand = free({ unklar: ["Drei Dateien sind vielleicht von anderen."], von_hand: true });
  assert.equal(byHand.button, false);
  assert.match(byHand.lines.join(" "), /von anderen.*\/exit/);
  assert.doesNotMatch(byHand.lines.join(" "), /Alles ist gesichert/);
});
