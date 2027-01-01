import assert from "node:assert/strict";
import { test } from "node:test";

import { carriesFiles, crowd, curtain, Drafts, fileSize, filesIn, isPicture, LARGEST, LONGEST, lookThere, missed, MOST, reach, standstill, steering, stillHeld, strangers } from "../../src/officorama/buero/adapters/static/steering.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const at = (clock, day = 28) => `2026-12-${day}T${clock}:00+01:00`;
const person = (id, more = {}) => ({ id, name: `Name ${id}`, zustand: "arbeitet", steuerbar: true, hold: null, post: [], ...more });
const stand = (...bueros) => ({ zeit: NOW, bueros: bueros.map((personen, index) => ({ id: `b${index}`, name: `Büro ${index}`, personen })) });
const letter = (id, zugestellt = null, more = {}) => ({ id, text: `Text ${id}`, gekuerzt: false, anhaenge: 0, geschrieben: at("15:00"), zugestellt, ...more });
const file = (name, size = 10) => ({ name, size });
const just = (text) => ({ text, enclosures: [] });

test("die Karte zeigt, was wartet, und davor, was zuletzt ankam", () => {
  // Im Stand steht das Neueste vorn.
  const post = [letter("4"), letter("3"), letter("2", at("14:03")), letter("1", at("13:00"))];
  const { letters } = steering(person("a", { post }), NOW);
  assert.deepEqual(letters.map(({ id, text, waits, note }) => ({ id, text, waits, note })), [
    { id: "2", text: "Text 2", waits: false, note: "zugestellt um 14:03" },
    { id: "3", text: "Text 3", waits: true, note: "wartet" },
    { id: "4", text: "Text 4", waits: true, note: "wartet" },
  ]);
  const [old] = steering(person("a", { post: [letter("1", at("23:10", 27))] }), NOW).letters;
  assert.equal(old.note, "zugestellt am 27.12. 23:10");
  assert.deepEqual(steering(person("a"), NOW).letters, []);
});

test("was jemand abgeholt hat, ohne danach etwas zu tun, heißt nicht zugestellt, und jede davon steht da", () => {
  const idle = { ohne_zug: true };
  const post = [letter("4"), letter("3", at("14:59"), idle), letter("2", at("14:58"), idle), letter("1", at("13:00"))];
  const notes = steering(person("a", { post }), NOW).letters.map(({ id, note }) => [id, note]);
  assert.deepEqual(notes, [["2", "abgeholt um 14:58, rührt sich nicht"], ["3", "abgeholt um 14:59, rührt sich nicht"], ["4", "wartet"]]);
  const [old] = steering(person("a", { post: [letter("1", at("23:10", 27), idle)] }), NOW).letters;
  assert.equal(old.note, "abgeholt am 27.12. 23:10, rührt sich nicht");
});

test("wer still steht, bringt den Knopf zum Fenster mit, auch in einem gewöhnlichen", () => {
  const idle = [letter("1", at("14:59"), { ohne_zug: true })];
  const of = (more) => [standstill(person("a", more)), lookThere(person("a", more))];
  assert.deepEqual(of({ terminal: "versteckt" }), [null, ""]);
  assert.deepEqual(of({ markiert: true, terminal: "versteckt", post: idle }), ["markiert", "Terminal zeigen"]);
  assert.deepEqual(of({ markiert: true, terminal: "sichtbar" }), ["markiert", "Fenster nach vorn"]);
  assert.deepEqual(of({ post: idle }), ["ohne_zug", "Fenster nach vorn"]);
  assert.deepEqual(of({ post: idle, terminal: "fehlt" }), ["ohne_zug", ""]);
  assert.deepEqual(of({ post: idle, zustand: "weg" }), [null, ""]);
});

test("die Karte sagt, was an einer Nachricht hängt, auch wenn kein Wort darin steht", () => {
  const post = [letter("2", null, { text: "", anhaenge: 3 }), letter("1", at("14:03"), { anhaenge: 1 })];
  const shown = steering(person("a", { post }), NOW).letters.map(({ text, note }) => [text, note]);
  assert.deepEqual(shown, [["Text 1", "zugestellt um 14:03, ein Anhang"], ["Ohne Text", "wartet, 3 Anhänge"]]);
});

test("wer eine eigene Nachricht ganz liest, dem nimmt die nächste sie nicht weg", () => {
  const post = [letter("4"), letter("3", at("14:30")), letter("2", at("14:03")), letter("1", at("13:00"))];
  const { letters } = steering(person("a", { post }), NOW, (id) => id === "1" || id === "4");
  assert.deepEqual(letters.map(({ id }) => id), ["1", "3", "4"]);
});

test("aufklappen lässt sich, was nicht in eine Zeile passt", () => {
  const folds = (more) => steering(person("a", { post: [{ ...letter("1"), ...more }] }), NOW).letters[0];
  assert.deepEqual([folds({}).folds, folds({}).cut], [false, false]);
  assert.deepEqual([folds({ text: "Erst\ndann" }).folds, folds({ text: "x".repeat(41) }).folds], [true, true]);
  assert.deepEqual([folds({ gekuerzt: true }).folds, folds({ gekuerzt: true }).cut], [true, true]);
});

test("Hold sagt zuerst, dass noch etwas läuft, und dann, was mit Nachrichten geschieht", () => {
  const of = (hold) => steering(person("a", { hold }), NOW);
  assert.deepEqual([null, "haelt_an", "angehalten"].map((hold) => of(hold).held), [false, true, true]);
  assert.equal(of(null).hold, "");
  assert.match(of("haelt_an").hold, /laufende Schritt/);
  assert.match(of("angehalten").hold, /wenn es weitergeht/);
});

test("lässt sich jemand nicht steuern, steht da, warum und was hilft", () => {
  const { able, joins, why, way } = steering(person("a", { steuerbar: false }), NOW);
  assert.deepEqual([able, joins], [false, true]);
  // Wer weg ist oder vom Büro gestartet wurde, braucht keinen Befehl im Terminal.
  assert.deepEqual([{ steuerbar: false, zustand: "weg" }, {}].map((more) => steering(person("a", more), NOW).joins), [false, false]);
  assert.equal(why, "Nicht vom Büro gestartet");
  assert.match(way, /im Terminal und setze sie im Büro fort/);
  const gone = steering(person("a", { steuerbar: false, zustand: "weg" }), NOW);
  assert.equal(gone.why, "Läuft gerade nicht");
  assert.match(gone.way, /hier fortsetzen/);
  assert.equal(steering(person("a"), NOW).why, "");
  assert.deepEqual([gone.away, steering(person("a", { steuerbar: false }), NOW).away], [true, false]);
});

test("zusammen steuern lässt sich, wer da ist und vom Büro gestartet wurde, je Büro oder überall", () => {
  const state = stand(
    [person("a", { hold: "angehalten" }), person("b", { steuerbar: false }), person("c", { steuerbar: false, zustand: "weg" })],
    [person("d", { hold: "haelt_an" }), person("e")],
  );
  assert.deepEqual(crowd(state, "b0"), { able: ["Name a"], others: ["Name b"], held: ["Name a"] });
  assert.deepEqual(crowd(state), { able: ["Name a", "Name d", "Name e"], others: ["Name b"], held: ["Name a", "Name d"] });
  assert.deepEqual(crowd(state, "fort"), { able: [], others: [], held: [] });
});

test("vor dem Schreiben an alle steht da, wen es erreicht und wen nicht", () => {
  const why = "Das Büro kann nur steuern, was es selbst gestartet hat.";
  const cases = [
    [[], [], "Hier ist gerade niemand."],
    [[], ["A"], `Hier ist niemand zu erreichen. ${why}`],
    [["A"], [], "Erreicht A."],
    [["A", "B"], [], "Erreicht alle 2."],
    [["A", "B"], ["C", "D"], `Erreicht 2 von 4, nicht C und D. ${why}`],
    [["A"], ["B", "C", "D", "E", "F"], `Erreicht 1 von 6, nicht 5 Personen. ${why}`],
  ];
  for (const [able, others, expected] of cases) assert.equal(reach({ able, others }), expected);
});

test("wer nicht erreicht wurde, steht mit Namen da, auch aus einem geschlossenen Büro", () => {
  const state = stand([person("a"), person("b")]);
  assert.equal(missed(state, []), "");
  assert.equal(missed(state, ["a", "k-7"]), "Nicht erreicht: Name a und eine Sitzung aus einem geschlossenen Büro.");
  assert.deepEqual(strangers(state, ["a", "k-7"]), ["k-7"]);
});

test("beim Schließen steht da, wer angehalten bleibt", () => {
  assert.equal(stillHeld(["Grafik"]), "Grafik steht auf Hold. Das bleibt so, auch wenn das Büro zu ist.");
  assert.match(stillHeld(["A", "B", "C"]), /^A, B und C stehen auf Hold\./);
  assert.match(stillHeld(["A", "B", "C", "D", "E"]), /^5 Personen stehen auf Hold\./);
});

test("jeder hat seinen eigenen Entwurf, und der bleibt, bis er abgeschickt ist", () => {
  const drafts = new Drafts();
  drafts.write("a", "Nimm Grün");
  drafts.write("b", "Nimm Rot");
  assert.deepEqual(["a", "b", "c"].map(drafts.text), ["Nimm Grün", "Nimm Rot", ""]);
  assert.deepEqual(drafts.take("a"), just("Nimm Grün"));
  assert.equal(drafts.take("a"), null, "kein zweites Mal, solange er unterwegs ist");
  drafts.sent("a", just("Nimm Grün"));
  assert.deepEqual([drafts.text("a"), drafts.text("b"), drafts.ready("a"), drafts.ready("b")], ["", "Nimm Rot", false, true]);
});

test("leer ist ein Entwurf erst ohne Text und ohne Anhang", () => {
  const drafts = new Drafts();
  assert.equal(drafts.isEmpty("a"), true);
  drafts.enclose("a", { files: [file("a.png")] });
  assert.deepEqual([drafts.isEmpty("a"), drafts.isEmpty("b")], [false, true]);
  drafts.drop("a", drafts.enclosures("a")[0].id);
  assert.equal(drafts.isEmpty("a"), true);
  drafts.write("a", "Sieh mal");
  assert.equal(drafts.isEmpty("a"), false);
});

test("eine vorbereitete Datei ersetzt ihre frühere Fassung, andere Anhänge bleiben", () => {
  const drafts = new Drafts();
  drafts.enclose("a", { files: [file("AUFGABEN.md"), file("Kran.png")] });
  drafts.replaceEnclosures("a", [file("AUFGABEN.md")]);
  assert.deepEqual(drafts.enclosures("a").map(({ file: { name } }) => name), ["Kran.png", "AUFGABEN.md"]);
  drafts.replaceEnclosures("a", []);
  assert.equal(drafts.enclosures("a").length, 2);
  drafts.take("a");
  drafts.replaceEnclosures("a", [file("AUFGABEN.md"), file("neu.md")]);
  assert.equal(drafts.enclosures("a").length, 2, "was unterwegs ist, bleibt, wie es ist");
});

test("geht etwas schief, bleibt der Entwurf mit dem Grund stehen, bis der Nutzer weiterschreibt", () => {
  const drafts = new Drafts();
  drafts.write("a", "  Nimm Grün\n");
  assert.deepEqual(drafts.take("a"), just("Nimm Grün"));
  drafts.sent("a", just("Nimm Grün"), { trouble: "Das Büro antwortet nicht." });
  assert.equal(drafts.text("a"), "  Nimm Grün\n");
  assert.deepEqual(drafts.note("a"), { text: "Das Büro antwortet nicht.", trouble: true });
  assert.deepEqual(drafts.note("b"), { text: "", trouble: false });
  drafts.write("a", "Nimm Rot");
  assert.deepEqual(drafts.note("a"), { text: "", trouble: false });
  assert.equal(drafts.ready("a"), true);
});

test("was der Nutzer während des Abschickens weiterschreibt, geht nicht verloren", () => {
  const drafts = new Drafts();
  drafts.write("a", "eins");
  drafts.take("a");
  drafts.write("a", "zwei");
  drafts.sent("a", just("eins"), { said: "Geht an 3 Personen." });
  assert.equal(drafts.text("a"), "zwei");
  assert.deepEqual(drafts.note("a"), { text: "Geht an 3 Personen.", trouble: false });
});

test("leer geht nichts hinaus, und zu Langes sagt, um wie viel", () => {
  const drafts = new Drafts();
  drafts.write("a", " \n ");
  assert.deepEqual([drafts.ready("a"), drafts.take("a")], [false, null]);
  drafts.write("a", "x".repeat(LONGEST));
  assert.equal(drafts.ready("a"), true);
  // Ein Emoji zählt wie beim Server zwei Zeichen.
  drafts.write("a", `${"x".repeat(LONGEST - 1)}🙂`);
  assert.equal(drafts.take("a"), null);
  assert.deepEqual(drafts.note("a"), { text: "1 Zeichen zu lang. Mehr als 8.000 kommen nicht an.", trouble: true });
});

test("Anhänge gehören zum Entwurf ihres Empfängers und gehen auch ohne Text hinaus", () => {
  const drafts = new Drafts();
  drafts.enclose("a", { files: [file("eins.png"), file("zwei.log")] });
  drafts.enclose("a", { files: [file("drei.png")] });
  const names = (to) => drafts.enclosures(to).map((each) => each.file.name);
  assert.deepEqual([names("a"), names("b"), drafts.ready("a"), drafts.ready("b")], [["eins.png", "zwei.log", "drei.png"], [], true, false]);
  drafts.drop("a", drafts.enclosures("a")[1].id);
  assert.deepEqual(names("a"), ["eins.png", "drei.png"]);
  const message = drafts.take("a");
  assert.deepEqual([message.text, message.enclosures.length], ["", 2]);
  drafts.sent("a", message);
  assert.deepEqual([names("a"), drafts.ready("a")], [[], false]);
});

test("was während des Abschickens dazukommt, bleibt; was schon unterwegs ist, lässt sich nicht mehr entfernen", () => {
  const drafts = new Drafts();
  drafts.enclose("a", { files: [file("eins.png")] });
  const message = drafts.take("a");
  drafts.drop("a", message.enclosures[0].id);
  assert.equal(drafts.enclosures("a").length, 1);
  drafts.enclose("a", { files: [file("zwei.png")] });
  drafts.sent("a", message);
  assert.deepEqual(drafts.enclosures("a").map((each) => each.file.name), ["zwei.png"]);
});

test("geht etwas schief, bleiben die Anhänge am Entwurf", () => {
  const drafts = new Drafts();
  drafts.enclose("a", { files: [file("eins.png")] });
  drafts.sent("a", drafts.take("a"), { trouble: "Das Büro antwortet nicht." });
  assert.deepEqual([drafts.enclosures("a").length, drafts.ready("a")], [1, true]);
});

test("was sich nicht anhängen lässt, steht mit dem Grund da, der Rest bleibt", () => {
  const drafts = new Drafts();
  const refuses = (more, expected) => {
    drafts.enclose("a", more);
    assert.deepEqual(drafts.note("a"), { text: expected, trouble: expected !== "" });
  };
  refuses({ files: [file("gut.png", LARGEST)] }, "");
  refuses({ files: [file("film.mp4", LARGEST + 1), file("leer.txt", 0)] }, "„film.mp4“ hat 26\u00a0MB. Mehr als 25\u00a0MB gehen nicht. „leer.txt“ ist leer.");
  refuses({ files: [], folders: true }, "Ganze Ordner lassen sich nicht anhängen.");
  refuses({ files: Array.from({ length: MOST + 2 }, (_, index) => file(`${index}.png`)) }, "Mehr als 5 Anhänge gehen nicht an eine Nachricht.");
  assert.equal(drafts.enclosures("a").length, MOST);
  drafts.drop("a", drafts.enclosures("a")[0].id);
  assert.deepEqual(drafts.note("a"), { text: "", trouble: false });
});

test("aus Zwischenablage und Zeiger kommen nur Dateien, keine Ordner", () => {
  const item = (name, isDirectory) => ({ kind: "file", getAsFile: () => file(name), webkitGetAsEntry: () => ({ isDirectory }) });
  const pasted = { kind: "file", getAsFile: () => file("image.png"), webkitGetAsEntry: () => null };
  const gone = { kind: "file", getAsFile: () => null };
  const items = [{ kind: "string" }, item("bild.png", false), item("docs", true), pasted, gone];
  assert.deepEqual(filesIn({ items }), { files: [file("bild.png"), file("image.png")], folders: true });
  assert.deepEqual(filesIn({ items: [] }), { files: [], folders: false });
});

test("kopierter Text bleibt Text, auch wenn ein Bild davon daneben liegt", () => {
  const cases = [
    [["Files"], true, true],
    [["text/html", "Files"], true, true],
    [["text/plain", "text/html", "Files"], true, false],
    [["text/plain"], false, false],
  ];
  for (const [types, files, picture] of cases) assert.deepEqual([carriesFiles({ types }), isPicture({ types })], [files, picture]);
  assert.equal(carriesFiles(null), false);
});

test("die Größe steht in KB oder MB da, aufgerundet", () => {
  assert.deepEqual([1, 1024, 1025, 1024 ** 2 - 1, 1024 ** 2, 3.2 * 1024 ** 2].map((size) => fileSize(size)), ["1\u00a0KB", "1\u00a0KB", "2\u00a0KB", "1\u00a0MB", "1\u00a0MB", "4\u00a0MB"]);
});

test("ein verstecktes Terminal lässt sich zeigen, ein sichtbares verstecken, und fremde Fenster bleiben, wie sie sind", () => {
  const of = (more) => {
    const { front, hides } = steering(person("a", more), NOW);
    return [front?.plain ?? null, front?.copies ?? null, hides];
  };
  assert.deepEqual(of({ terminal: "versteckt" }), ["Terminal zeigen", "Text kopieren und Terminal zeigen", false]);
  assert.deepEqual(of({ terminal: "sichtbar" }), ["Fenster nach vorn", "Text kopieren und Fenster nach vorn", true]);
  assert.deepEqual(of({ terminal: null }), ["Fenster nach vorn", "Text kopieren und Fenster nach vorn", false]);
  assert.deepEqual(of({ terminal: "fehlt" }), [null, null, false]);
  assert.deepEqual(of({ zustand: "weg", terminal: null }), [null, null, false]);
});

test("wer sich noch nicht gemeldet hat, ist nicht von Hand gestartet", () => {
  const { able, joins, why, way } = steering(person("a", { steuerbar: false, zustand: "wartet_auf_dich", terminal: "versteckt" }), NOW);
  assert.deepEqual([able, joins, why], [false, false, "Noch nicht bereit"]);
  assert.match(way, /steht im Terminal/);
});

test("der Knopf steht dort, wo jemand im Terminal wartet, und nicht, wenn es hier geht", () => {
  const waits = { zustand: "wartet_auf_dich", terminal: "versteckt" };
  const of = (more) => lookThere(person("a", { ...waits, ...more }));
  assert.equal(of({}), "Terminal zeigen");
  assert.equal(of({ terminal: "sichtbar" }), "Fenster nach vorn");
  assert.deepEqual([of({ rueckfrage: { id: "1" } }), of({ terminal: null }), of({ terminal: "fehlt" }), of({ zustand: "arbeitet" })], ["", "", "", ""]);
});

test("gezählt werden die Terminals aller Büros", () => {
  const state = stand([person("a", { terminal: "versteckt" }), person("b", { terminal: "sichtbar" })], [person("c", { terminal: "versteckt" }), person("d")]);
  assert.deepEqual(curtain(state), { hidden: 2, visible: 1 });
});

test("melden sich die Hooks nicht, steht das da und kein Befehl fürs Terminal", () => {
  const { able, joins, why, way } = steering(person("a", { steuerbar: false, stumm: true }), NOW);
  assert.deepEqual([able, joins, why], [false, false, "Hooks melden sich nicht"]);
  assert.match(way, /neuer als geprüft/);
});

test("ein Hinweis aus dem Team sieht nicht aus wie eine Nachricht des Nutzers", () => {
  const { letters } = steering(person("a", { post: [letter("2", null, { hinweis: true }), letter("1")] }), NOW);
  assert.deepEqual(letters.map(({ label, note }) => [label, note]), [["Deine Nachricht", "wartet"], ["Hinweis aus dem Team", "kommt mit, sobald sie arbeitet"]]);
});
