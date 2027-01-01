import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { ago, asOf, gigabytes, moment, percent, since, tokens, weekday, whole } from "../../src/officorama/buero/adapters/static/amounts.mjs";
import { forYou } from "../../src/officorama/buero/adapters/static/foryou.mjs";
import { Drafts, fileSize, LARGEST, MOST, steering } from "../../src/officorama/buero/adapters/static/steering.mjs";
import { condition, meaning, names, sentence, windowTitle } from "../../src/officorama/buero/adapters/static/sentences.mjs";
import { compare, language, list, number, Speaker, speak, text } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const plain = (words) => words.replaceAll("\u00a0", " ");

function speaker(wanted) {
  const made = new Speaker({
    de: {
      files: { one: "eine Datei", other: "{count} Dateien" },
      hello: "Hallo {name}",
      only_german: "Nur hier, {name}",
      wrong_placeholder: "{name} geht",
      half_plural: { one: "einer", other: "{count} Leute" },
    },
    en: {
      files: { one: "one file", other: "{count} files" },
      hello: "Hello {name}",
      wrong_placeholder: "{nmae} leaves",
      half_plural: { one: "one" },
    },
  });
  made.language = wanted;
  return made;
}

afterEach(() => speak("de"));

test("Einzahl und Mehrzahl, mit den Zahlen der Sprache", () => {
  const cases = [
    [0, "0 Dateien", "0 files"],
    [1, "eine Datei", "one file"],
    [2, "2 Dateien", "2 files"],
    [12_345, "12.345 Dateien", "12,345 files"],
  ];
  for (const [count, german, english] of cases) {
    assert.equal(speaker("de").text("files", { count }), german);
    assert.equal(speaker("en").text("files", { count }), english);
  }
});

test("fehlt die Übersetzung oder passt ihr Platzhalter nicht, steht der deutsche Satz da", () => {
  const english = speaker("en");
  assert.equal(english.text("hello", { name: "Kai" }), "Hello Kai");
  assert.equal(english.text("only_german", { name: "Kai" }), "Nur hier, Kai");
  assert.equal(english.text("wrong_placeholder", { name: "Kai" }), "Kai geht");
  assert.equal(english.text("half_plural", { count: 3 }), "3 Leute");
  assert.equal(english.text("hello"), "Hallo –");
});

test("einen unbekannten Schlüssel sieht niemand, er steht nur in der Konsole", (t) => {
  const complaints = t.mock.method(console, "error", () => {});
  assert.equal(speaker("en").text("nowhere"), "");
  assert.equal(speaker("de").text("toString"), "");
  assert.deepEqual(complaints.mock.calls.map(({ arguments: [words] }) => words), ["Im Katalog fehlt nowhere", "Im Katalog fehlt toString"]);
});

test("was Menschen schrieben, bleibt Zeichen für Zeichen stehen", () => {
  assert.equal(speaker("en").text("hello", { name: "{count} $& <b>Übergabe</b>" }), "Hello {count} $& <b>Übergabe</b>");
});

test("die Seite spricht Deutsch, bis man umschaltet, und bleibt bei dem, was sie kann", () => {
  assert.equal(language(), "de");
  assert.equal(text("bar.nobody_waits"), "Niemand wartet auf dich");
  speak("en");
  assert.equal(text("bar.nobody_waits"), "Nobody is waiting for you");
  speak("fr");
  assert.equal(language(), "en");
});

test("Zahlen auf Englisch", () => {
  speak("en");
  assert.equal(percent(12.4), "12%");
  assert.equal(gigabytes(2100), "2.1\u00a0GB");
  assert.equal(whole(32_640), "32\u00a0GB");
  assert.equal(number(1234.5), "1,234.5");
  const cases = [[999, "999"], [335_400, "335k"], [999_500, "1.0m"], [17_940_000, "17.9m"], [999_950_000, "1.0bn"]];
  for (const [count, expected] of cases) assert.equal(tokens(count), expected);
});

test("Zeiten auf Englisch, mit britischem Datum", () => {
  speak("en");
  assert.equal(plain(since("2026-12-28T12:57:00+01:00", NOW)), "for 2 h 5 min");
  assert.equal(since("2026-12-27T15:02:00+01:00", NOW), "for a day");
  assert.equal(since(NOW, NOW), "just now");
  assert.equal(ago("2026-12-25T10:00:00+01:00", NOW), "3 days ago");
  assert.equal(moment("2026-12-28T09:05:00+01:00", NOW), "09:05");
  assert.equal(moment("2026-12-27T23:59:00+01:00", NOW), "27 Dec, 23:59");
  assert.equal(asOf("2026-12-28T09:05:00+01:00", NOW), "as of 09:05");
  assert.equal(weekday(NOW), "Monday");
});

test("Listen und Reihenfolge nach der Sprache", () => {
  assert.equal(list(["Kai", "Mia", "Tom"]), "Kai, Mia und Tom");
  assert.ok(compare("Ärger", "Zeit") < 0);
  speak("en");
  assert.equal(list(["Kai", "Mia", "Tom"]), "Kai, Mia and Tom");
  assert.ok(compare("Ärger", "Zeit") < 0);
});

test("„Für dich“ auf Englisch, was jemand fragt, bleibt", () => {
  speak("en");
  const notice = { id: "1", buero: null, person: null, seit: "2026-12-28T14:50:00+01:00", vorschlag: null };
  const state = { zeit: NOW, bueros: [], fuer_dich: [{ ...notice, art: "warnung", text: "Mehr als vier" }, { ...notice, art: "freigabe", text: "" }] };
  const [warning, approval] = forYou(state);
  assert.deepEqual([warning.kind, warning.name, plain(warning.since), warning.text], ["Warning", "All offices", "for 12 min", "Mehr als vier"]);
  assert.deepEqual([approval.kind, approval.text], ["Approval", "See the terminal."]);
});

test("Schilder, Ereignisse und Fenstertitel auf Englisch, Namen und Nachrichten bleiben", () => {
  speak("en");
  const known = names({ bueros: [{ personen: [{ id: "kai", name: "Kräne steuern" }] }] });
  assert.equal(condition({ zustand: "wartet_auf_dich" }), "waiting for you");
  assert.equal(sentence({ art: "nachricht", von: "kai", an: "du", text: "Übergabe ist fertig" }, known), "Kräne steuern to You: “Übergabe ist fertig”");
  assert.equal(sentence({ art: "geht", person: "weg" }, known), "Someone has left");
  assert.equal(meaning({ name: "WSL", sitzung: null }), "Everything running in Linux on this PC");
  assert.equal(windowTitle(1, { questions: 0, warnings: 0 }), "● 1 is waiting for you · Officorama");
  assert.equal(windowTitle(3, { questions: 1, warnings: 2 }), "● 3 are waiting for you, 1 question, 2 warnings · Officorama");
  assert.equal(windowTitle(0, {}), "Officorama");
});

test("Anhänge auf Englisch, Dateinamen bleiben", () => {
  speak("en");
  const letter = (id, anhaenge, words = "") => ({ id, text: words, gekuerzt: false, anhaenge, geschrieben: NOW, zugestellt: null });
  const { letters } = steering({ steuerbar: true, zustand: "arbeitet", hold: null, post: [letter("2", 1), letter("1", 3, "Sieh mal")] }, NOW);
  assert.deepEqual(letters.map(({ text: words }) => words), ["Sieh mal", "No text"]);
  assert.deepEqual(letters.map(({ note }) => note.split(", ")[1]), ["3 attachments", "1 attachment"]);
  const drafts = new Drafts();
  const file = (name, size) => ({ name, size });
  drafts.enclose("a", { files: [file("Menü.mp4", LARGEST + 1), file("leer.txt", 0)], folders: true });
  assert.equal(plain(drafts.note("a").text), "Whole folders cannot be attached. “Menü.mp4” is 26 MB. The limit is 25 MB. “leer.txt” is empty.");
  drafts.enclose("a", { files: Array.from({ length: MOST + 1 }, () => file("a.png", 1)) });
  assert.equal(drafts.note("a").text, "A message can carry at most 5 attachments.");
  assert.equal(plain(fileSize(2000)), "2 KB");
});
