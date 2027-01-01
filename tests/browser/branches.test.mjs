import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { branchesOf, catchUpOf, changeOf, commitOf, pictureOf } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { canCatchUp, cardOf, catchingUp, catchQueue, changed, cleanOrder, facts, further, groups, lanes, lines, mainline, makerOf, mergeOrder, merging, MOST_LANES, nameOf, overdue, written } from "../../src/officorama/buero/adapters/static/branches.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const branch = (name, more = {}) => ({
  name, letzter: { id: `${name}1`, titel: "Kran", zeit: "2026-12-28T14:00:00+01:00" }, vor: 1, hinter: 0, ungepusht: 0, hinter_origin: 0, person: null, wer: null,
  stand: "wartet", da: false, uebernommen: null, worktree: null, nicht_committet: 0, zusammenfuehren: { stand: "glatt", dateien: [], weitere: 0 }, karte: null, ...more,
});
const taken = (name, uebernommen = "ganz", more = {}) => branch(name, { stand: "fertig", uebernommen, zusammenfuehren: null, ...more });
const main = { name: "main", letzter: { id: "m", titel: "", zeit: NOW }, vor: null, hinter: null, ungepusht: 0, hinter_origin: 0 };
const viewOf = (branches, more = {}) => ({ haupt: main, nicht_committet: 0, branches, commits: [], mehr: false, ...more });
const clash = (...dateien) => ({ zusammenfuehren: { stand: "konflikt", dateien, weitere: 0 } });

const OFFICE = { sprache: "de" };

beforeEach(() => speak("de"));

test("drei Gruppen, jede mit dem Neuesten zuerst", () => {
  const late = { letzter: { id: "x", titel: "", zeit: "2026-12-28T14:30:00+01:00" } };
  const found = groups(viewOf([branch("a"), branch("b", late), branch("c", { stand: "arbeit" }), taken("d")]));
  assert.deepEqual(found.map(({ id, branches }) => [id, branches.map(({ name }) => name)]), [["arbeit", ["c"]], ["wartet", ["b", "a"]], ["fertig", ["d"]]]);
  assert.deepEqual(found.map(({ title }) => title), ["In Arbeit", "Wartet aufs Zusammenführen", "Kann weg"]);
});

test("ohne Branch steht dort der Worktree, und beide verwechselt niemand", () => {
  const loose = branch(null, { worktree: { name: "kran", hauptordner: false, fehlt: false } });
  assert.equal(nameOf(loose), "Worktree kran ohne Branch");
  const [, { branches }] = groups(viewOf([loose, branch("kran")]));
  assert.equal(new Set(branches.map(({ id }) => id)).size, 2);
  assert.equal(makerOf(loose), "Team");
  assert.equal(makerOf({ wer: "Grafik" }), "Grafik");
});

test("was an einem Branch offen ist; was niemand weiß, fehlt", () => {
  const worktree = { name: "kran", hauptordner: false, fehlt: false };
  assert.deepEqual(facts(branch("a", { vor: 2, hinter: 5, ungepusht: 1, hinter_origin: 3, nicht_committet: 21, worktree }), viewOf([])), [
    "21 Dateien nicht committet", "1 Commit nicht gepusht", "auf origin 3 Commits mehr", "2 Commits vor main", "5 dahinter", "Worktree kran",
  ]);
  assert.deepEqual(facts(branch("a", { vor: null, hinter: null, ungepusht: null, hinter_origin: null }), viewOf([])), []);
  assert.deepEqual(facts(taken("a", "inhaltlich", { vor: 3, hinter: 9, worktree: { ...worktree, fehlt: true } }), viewOf([])), ["als ein Commit in main übernommen", "Ordner des Worktrees kran fehlt"]);
  assert.deepEqual(facts(taken("a", "ganz", { hinter: 9, worktree: { ...worktree, hauptordner: true } }), viewOf([])), ["im Hauptordner"]);
});

test("geht es glatt oder nicht, und mit welchen Dateien", () => {
  const view = viewOf([], { haupt: { ...main, name: "master" } });
  assert.deepEqual(merging(branch("a"), view), { kind: "smooth", words: "Lässt sich glatt mit master zusammenführen", files: "" });
  assert.equal(merging(taken("a"), view), null);
  assert.equal(merging(branch("a", clash("a.gd", "b.gd")), view).words, "Konflikt in a.gd, b.gd");
  const many = merging({ zusammenfuehren: { stand: "konflikt", dateien: ["a", "b", "c", "d"], weitere: 7 } }, view);
  assert.deepEqual(many, { kind: "clash", words: "Konflikt in a, b, c und 8 weiteren Dateien", files: "a\nb\nc\nd" });
  for (const stand of ["unverwandt", "unbekannt"]) assert.equal(merging({ zusammenfuehren: { stand, dateien: [], weitere: 0 } }, view).kind, "unsure");
});

const turn = (name, more = {}) => ({ branch: name, wer: "Spiel", stand: "wartet", grund: null, karten: 0, ...more });
const queued = (...aufholen) => ({ git: { aufholen } });

test("aufholen lässt sich, wer zurückliegt und noch nicht an der Reihe ist", () => {
  const office = queued(turn("a"), turn("b", { stand: "gebeten" }), turn("c", { stand: "liegen_geblieben" }));
  const late = ["a", "b", "c", "d"].map((name) => branch(name, { aufholen: "noetig" }));
  assert.deepEqual(late.map((each) => canCatchUp(each, office)), [false, false, true, true]);
  assert.equal(overdue(viewOf([...late, branch("e", { aufholen: "moeglich" }), branch("f", { aufholen: null })]), office), 2);
  assert.equal(canCatchUp(branch("e", { aufholen: "moeglich" }), queued()), true);
  assert.equal(canCatchUp(branch("f", { aufholen: null }), queued()), false);
});

test("wie es mit dem Aufholen steht und warum es stockt", () => {
  const words = (more) => catchingUp(branch("a"), queued(turn("a", more)));
  assert.equal(words({}), "Holt auf, sobald er an der Reihe ist");
  assert.equal(words({ karten: 2 }), "Holt auf, sobald er an der Reihe ist · 2 Karten warten auf seine");
  assert.equal(words({ karten: 1, grund: "nicht_da" }), "Holt auf, sobald jemand da ist: Spiel · 1 Karte wartet auf seine");
  assert.equal(words({ grund: "nicht_frei" }), "Holt auf, sobald Spiel Zeit hat");
  assert.match(words({ grund: "ohne_rolle", wer: null }), /^Aufholen kann ihn niemand/);
  assert.equal(words({ stand: "gebeten", karten: 2 }), "Spiel ist gebeten aufzuholen");
  assert.match(words({ stand: "liegen_geblieben" }), /^Spiel hat ihn nicht aufgeholt\./);
  assert.equal(catchingUp(branch("a"), queued(turn("b"))), null);
  assert.equal(catchingUp(branch("a"), { git: null }), null);
});

test("die Reihe in einem Satz", () => {
  assert.equal(catchQueue(queued()), "");
  assert.equal(catchQueue({ git: null }), "");
  assert.equal(catchQueue(queued(turn("a"))), "1 Branch soll aufholen.");
  assert.match(catchQueue(queued(turn("a"), turn("b"))), /^2 Branches sollen aufholen, einer nach dem anderen/);
});

test("um das Aufholen bittet das Büro, die Seite nennt nur die Branches", async () => {
  const asked = [];
  const server = { fetch: async (path, { body }) => (asked.push([path, JSON.parse(body)]), { ok: true, status: 204, json: async () => null }) };
  const catchUp = catchUpOf(server);
  await catchUp.ask("mein hafen", ["kran"]);
  await catchUp.stop("hafen");
  assert.deepEqual(asked, [["/api/bueros/mein%20hafen/git/aufholen", { branches: ["kran"] }], ["/api/bueros/hafen/git/aufholen/abbrechen", {}]]);
});

test("der Hauptbranch in einem Satz", () => {
  assert.equal(mainline(viewOf([])), "main ist gepusht.");
  assert.equal(mainline(viewOf([], { nicht_committet: 21, haupt: { ...main, ungepusht: 279, hinter_origin: 1 } })), "main: 279 Commits sind nicht gepusht. Auf origin ist 1 Commit mehr. Im Hauptordner sind 21 Dateien nicht committet.");
  assert.equal(mainline(viewOf([], { haupt: { ...main, ungepusht: null, hinter_origin: null } })), "main liegt nur auf diesem PC, es gibt kein origin.");
  assert.equal(mainline(viewOf([], { haupt: null })), "Es gibt weder main noch master, darum lässt sich nichts vergleichen.");
});

test("die Nachricht zum Zusammenführen nennt nur, was wartet und zusammengehört", () => {
  const unrelated = branch("gh-pages", { zusammenfuehren: { stand: "unverwandt", dateien: [], weitere: 0 } });
  const words = mergeOrder(viewOf([branch("kran"), branch("licht", clash("a.gd")), branch("jetzt", { stand: "arbeit" }), taken("alt"), unrelated]), OFFICE);
  assert.match(words, /^Bitte führe diese Branches mit main zusammen, einen nach dem anderen: `kran` und `licht`\. Bei `licht` gibt es Konflikte\./);
  for (const name of ["jetzt", "alt", "gh-pages"]) assert.ok(!words.includes(name), name);
  assert.equal(mergeOrder(viewOf([unrelated, taken("alt")]), OFFICE), "");
});

test("die Nachricht zum Aufräumen trennt, was Git selbst als übernommen kennt", () => {
  const worktree = { name: "probe", hauptordner: false, fehlt: false };
  const words = cleanOrder(viewOf([taken("kran", "ganz", { worktree }), taken("licht", "inhaltlich"), taken(null, "ganz", { worktree }), branch("offen")]), OFFICE);
  assert.match(words, /^Bitte räum auf\. Dieser Branch ist ganz in main, lösch ihn auf diesem PC mit `git branch -d`: `kran`\. `licht` kam/);
  assert.match(words, /`git worktree remove`, ohne `--force`/);
  assert.match(words, /Das wird nicht mehr gebraucht: Worktree probe ohne Branch\./);
  assert.match(words, /`licht` kam als ein einziger Commit nach main, darum lehnt `git branch -d` ab/);
  assert.match(words, /Auf origin lösch nichts, ohne mich zu fragen\.$/);
  assert.ok(!words.includes("offen"));
  const plain = cleanOrder(viewOf([taken("kran")]), OFFICE);
  assert.ok(!plain.includes("worktree") && !plain.includes("-D"), plain);
  assert.equal(cleanOrder(viewOf([branch("offen")]), OFFICE), "");
  const squashed = cleanOrder(viewOf([taken("licht", "inhaltlich")]), OFFICE);
  assert.match(squashed, /^Bitte räum auf\. `licht` kam/);
  assert.ok(!squashed.includes("ist ganz in main, lösch"), squashed);
});

test("was im Hauptordner ausgecheckt ist, lässt sich erst nach einem Wechsel löschen", () => {
  const home = { name: "Hafen", hauptordner: true, fehlt: false };
  const words = cleanOrder(viewOf([taken("kran", "ganz", { worktree: home }), taken("licht")]), OFFICE);
  assert.match(words, /Im Hauptordner ist `kran` ausgecheckt, wechsle dort vorher auf main\./);
  assert.ok(!words.includes("worktree remove"), words);
});

test("„Ältere zeigen“ hört dort auf, wo der Server nichts mehr herausgibt", () => {
  assert.equal(further(0), 200);
  assert.equal(further(200, { mehr: true }), 400);
  assert.equal(further(200, { mehr: false }), null);
  assert.equal(further(4900, { mehr: true }), 5000);
  assert.equal(further(5000, { mehr: true }), null);
});

test("auch hundert Branches passen in eine Nachricht", () => {
  const many = Array.from({ length: 100 }, (_, index) => taken(`agent/TB-${index}-ein-ziemlich-langer-name-fuer-einen-branch`));
  const words = cleanOrder(viewOf(many), OFFICE);
  assert.match(words, /und 70 weitere/);
  assert.ok(words.length < 4000, String(words.length));
});

test("die Leitung bekommt den Auftrag in der Sprache ihres Büros, nicht in der der Seite", () => {
  const worktree = { name: "probe", hauptordner: false, fehlt: false };
  const waiting = viewOf([branch("kran"), branch("licht", clash("a.gd"))]);
  const done = viewOf([taken("kran"), taken("licht"), taken(null, "ganz", { worktree })]);
  const many = viewOf(Array.from({ length: 1031 }, (_, index) => taken(`b${index}`)));

  speak("en");
  assert.match(mergeOrder(waiting, { sprache: "de" }), /^Bitte führe .*: `kran` und `licht`\. Bei `licht` gibt es Konflikte\..* sag es mir\.$/);
  assert.match(cleanOrder(done, { sprache: "de" }), /^Bitte räum auf\. .*: `kran` und `licht`\. .*: Worktree probe ohne Branch\. Auf origin/);
  assert.match(cleanOrder(many, { sprache: "de" }), / und 1\.001 weitere\./);
  assert.equal(mergeOrder(waiting, {}), mergeOrder(waiting, { sprache: "de" }), "ein Büro von früher ist deutsch");

  speak("de");
  assert.match(mergeOrder(waiting, { sprache: "en" }), /^Please merge .*: `kran` and `licht`\. There are conflicts in `licht`\..* tell me\.$/);
  assert.match(cleanOrder(done, { sprache: "en" }), /^Please tidy up\. .*: `kran` and `licht`\. .*: Worktree probe without a branch\. .*Don’t delete/);
  assert.match(cleanOrder(many, { sprache: "en" }), / and 1,001 more\./);
});

test("die Karte steht nur da, wenn es sie am Board gibt", () => {
  const office = { kanban: { karten: [{ nummer: 12, titel: "Kran" }] } };
  assert.equal(cardOf({ karte: 12 }, office).titel, "Kran");
  assert.equal(cardOf({ karte: 13 }, office), null);
  assert.equal(cardOf({ karte: null }, office), null);
  assert.equal(cardOf({ karte: 12 }, { kanban: null }), null);
});

test("eine Änderung beginnt nach dem Kopf, und eine Zeile aus Strichen bleibt eine Zeile", () => {
  const diff = "diff --git a/x b/x\nindex 1..2\n--- a/x\n+++ b/x\n@@ -1,2 +1,2 @@\n gleich\n--- weg\n+++ dazu\n\\ No newline at end of file\n";
  assert.deepEqual(changed(diff).map(({ kind }) => kind), ["place", "same", "remove", "add", "same"]);
  assert.deepEqual(changed("Binary files differ\n"), []);
  assert.equal(lines({ dazu: 1200, weg: 3 }), "+1.200 −3");
  assert.equal(lines({ dazu: null, weg: null }), "kein Text");
  assert.equal(lines({ dazu: null, weg: null, bild: true }), "Bild");
  assert.equal(written({ wer: "Grafik", zeit: "2026-12-28T14:00:00+01:00" }, NOW).replace(/\u00a0/g, " "), "Grafik, vor 1 h");
});

const commit = (id, ...eltern) => ({ id, eltern });

/** Was unten aus einer Zeile herauskommt, muss oben in der nächsten ankommen. */
function connected(rows) {
  rows.forEach(({ lane, above, below }, index) => {
    const ends = new Set(rows[index - 1]?.below.map(([, to]) => to));
    assert.deepEqual(new Set(above.map(([from]) => from)), ends, `Zeile ${index}`);
    for (const [from] of below) assert.ok(from === lane || above.some(([, to]) => to === from), `Zeile ${index}`);
  });
}

test("der Hauptbranch liegt links, ein Branch wächst daneben und kommt zurück", () => {
  const rows = lanes([commit("b2", "b1"), commit("m3", "m2", "c1"), commit("c1", "m1"), commit("m2", "m1"), commit("b1", "m1"), commit("m1")], "m3");
  assert.deepEqual(rows.map(({ lane }) => lane), [1, 0, 2, 0, 1, 0]);
  assert.deepEqual(rows[1].below, [[1, 1], [0, 0], [0, 2]], "beim Zusammenführen zweigt eine Linie ab");
  assert.deepEqual(rows[5].above.sort(), [[0, 0], [1, 0], [2, 0]], "am gemeinsamen Anfang laufen alle zusammen");
  assert.deepEqual(rows[5].below, []);
  connected(rows);
});

test("ohne Hauptbranch, mit zwei Anfängen und einer falschen Uhr bleibt das Bild ganz", () => {
  connected(lanes([commit("a2", "a1"), commit("b1"), commit("a1")], null));
  const skewed = lanes([commit("m1"), commit("b1", "m1"), commit("m2", "m1")], "m2");
  assert.deepEqual(skewed.map(({ below }) => below), [[], [], []]);
  assert.deepEqual(lanes([], null), []);
});

test("zwanzig offene Branches bleiben schmal, und jede Spur wird wieder frei", () => {
  const many = Array.from({ length: 20 }, (_, index) => commit(`b${index}`, "m1"));
  const rows = lanes([...many, commit("m2", "m1"), commit("m1", "m0"), commit("c1", "m0"), commit("m0")], "m2");
  assert.ok(rows.every(({ lane }) => lane < MOST_LANES));
  assert.equal(rows[20].lane, 0);
  assert.equal(rows[22].lane, 1, "danach beginnt es wieder links");
});

test("die Seite fragt nur nach dem, was sie zeigt, auch mit Sonderzeichen im Pfad", async () => {
  const asked = [];
  const server = { fetch: async (path) => (asked.push(path), { ok: true, json: async () => ({}) }) };
  await branchesOf(server, "hafen", 200);
  await commitOf(server, "hafen", "abc");
  await changeOf(server, "hafen", "abc", "docs/ä & b.md");
  assert.deepEqual(asked, ["/api/bueros/hafen/git?anzahl=200", "/api/bueros/hafen/git/commits/abc", "/api/bueros/hafen/git/commits/abc/aenderung?datei=docs%2F%C3%A4%20%26%20b.md"]);
  assert.equal(pictureOf("hafen", "abc", "art/ä & b.png"), "/api/bueros/hafen/git/commits/abc/bild?datei=art%2F%C3%A4%20%26%20b.png");
  const { trouble } = await branchesOf({ fetch: async () => ({ ok: false, json: async () => null }) }, "hafen", 1);
  assert.equal(trouble, "Die Branches lassen sich gerade nicht lesen.");
});
