import assert from "node:assert/strict";
import { test } from "node:test";

import { blocksOf, plain, wordsOf } from "../../src/officorama/buero/adapters/static/markdown.mjs";

const paragraph = (...words) => ({ kind: "paragraph", words });
const strong = (...words) => ({ kind: "strong", words });
const em = (...words) => ({ kind: "em", words });
const code = (text) => ({ kind: "code", text });

test("Absätze trennt eine Leerzeile, ein Zeilenumbruch bleibt einer", () => {
  assert.deepEqual(blocksOf("Eins\nzwei\r\n\r\n\n  Drei  "), [paragraph("Eins\nzwei"), paragraph("Drei")]);
  assert.deepEqual(blocksOf(""), []);
  assert.deepEqual(blocksOf("\n \n"), []);
});

test("HTML und Skript bleiben Text", () => {
  const nasty = '<script>alert(1)</script> <img src=x onerror="alert(2)"> <b>fett</b> &lt;';
  assert.deepEqual(blocksOf(nasty), [paragraph(nasty)]);
  assert.deepEqual(blocksOf("<div>\n<a href='https://example.org'>x</a>\n</div>"), [paragraph("<div>\n<a href='https://example.org'>x</a>\n</div>")]);
});

test("Fettes, Kursives, Gestrichenes und Code, auch ineinander", () => {
  assert.deepEqual(wordsOf("Der **Kran** ist *fast* fertig, ~~morgen~~ `heute`."), [
    "Der ", strong("Kran"), " ist ", em("fast"), " fertig, ", { kind: "del", words: ["morgen"] }, " ", code("heute"), ".",
  ]);
  assert.deepEqual(wordsOf("**ganz *sicher* da**"), [strong("ganz ", em("sicher"), " da")]);
  assert.deepEqual(wordsOf("***beides***"), [strong(em("beides"))]);
  assert.deepEqual(wordsOf("*erst **dann***"), [em("erst ", strong("dann"))]);
  assert.deepEqual(wordsOf("**erst *dann***"), [strong("erst ", em("dann"))]);
  assert.deepEqual(wordsOf("__fett__ und _kursiv_"), [strong("fett"), " und ", em("kursiv")]);
  assert.deepEqual(wordsOf("**`npm test`:** läuft"), [strong(code("npm test"), ":"), " läuft"]);
});

test("was nur so aussieht, bleibt Text", () => {
  for (const text of ["2 * 3 * 4", "ein_name_hier", "*.mjs und windows*.py", "src/**/a und b**", "**offen", "a ** b", "`offen", "~~~", "*****", "[nur Klammern]", "[x] (y)", "!", "\\"]) {
    assert.deepEqual(wordsOf(text), [text], text);
  }
  assert.deepEqual(wordsOf("\\*kein Kursiv\\* und C:\\Spiele\\x"), ["*kein Kursiv* und C:\\Spiele\\x"]);
  assert.deepEqual(wordsOf("**fett *offen** da"), [strong("fett *offen"), " da"]);
});

test("Code behält, was in ihm steht", () => {
  assert.deepEqual(wordsOf("`**nicht fett**`"), [code("**nicht fett**")]);
  assert.deepEqual(wordsOf("`` a`b `` und ` x `"), [code("a`b"), " und ", code("x")]);
  assert.deepEqual(wordsOf("``a` `b`"), ["``a", code(" "), "b`"]);
  assert.deepEqual(blocksOf("Davor\n```js\nconst a = `<b>`;\n\n  **x**\n```\nDanach"), [
    paragraph("Davor"), { kind: "code", text: "const a = `<b>`;\n\n  **x**" }, paragraph("Danach"),
  ]);
  assert.deepEqual(blocksOf("~~~~\n~~~\n~~~~"), [{ kind: "code", text: "~~~" }]);
  assert.deepEqual(blocksOf("```\nabgebrochen"), [{ kind: "code", text: "abgebrochen" }]);
});

test("ein Link ist nur sein Text und sein Ziel, ein Bild auch", () => {
  assert.deepEqual(wordsOf("Siehe [die **Seite**](https://example.org/a_(b)) dort"), [
    "Siehe ", { kind: "link", words: ["die ", strong("Seite")], address: "https://example.org/a_(b)" }, " dort",
  ]);
  assert.deepEqual(wordsOf("![Kran](https://example.org/kran.png \"Titel\")"), [{ kind: "link", words: ["Kran"], address: "https://example.org/kran.png" }]);
  assert.deepEqual(wordsOf("[`app.mjs:12`](<src/mit leer/app.mjs:12>)"), [{ kind: "link", words: [code("app.mjs:12")], address: "src/mit leer/app.mjs:12" }]);
  assert.deepEqual(wordsOf("[böse](javascript:alert)"), [{ kind: "link", words: ["böse"], address: "javascript:alert" }]);
});

test("Überschriften und Trennlinien", () => {
  assert.deepEqual(blocksOf("# Eins\n### Drei ##\n---\n#kein Titel\n#"), [
    { kind: "heading", level: 1, words: ["Eins"] }, { kind: "heading", level: 3, words: ["Drei"] }, { kind: "line" },
    paragraph("#kein Titel"), { kind: "heading", level: 1, words: [] },
  ]);
  assert.deepEqual(blocksOf("* * *"), [{ kind: "line" }]);
});

test("Listen, auch ineinander, mit Absätzen und Code darin", () => {
  assert.deepEqual(blocksOf("Offen:\n- Kran\n- Halle\n  hinten\n\n- Tor\n\nDanach"), [
    paragraph("Offen:"),
    { kind: "list", start: null, items: [[paragraph("Kran")], [paragraph("Halle\nhinten")], [paragraph("Tor")]] },
    paragraph("Danach"),
  ]);
  assert.deepEqual(blocksOf("3. Drei\n  - innen\n  - noch eins\n4. Vier\n\n   ```\n   x\n   ```"), [{
    kind: "list", start: 3,
    items: [
      [paragraph("Drei"), { kind: "list", start: null, items: [[paragraph("innen")], [paragraph("noch eins")]] }],
      [paragraph("Vier"), { kind: "code", text: "x" }],
    ],
  }]);
  assert.deepEqual(blocksOf("- eins\n1. zwei").map(({ start }) => start), [null, 1]);
  assert.deepEqual(blocksOf("-\n- a"), [{ kind: "list", start: null, items: [[], [paragraph("a")]] }]);
});

test("eine Zahl am Zeilenanfang mitten im Satz ist keine Liste", () => {
  assert.deepEqual(blocksOf("Gebaut im Jahr\n1987. Danach nie"), [paragraph("Gebaut im Jahr\n1987. Danach nie")]);
});

test("eine Zeile ohne Einzug gehört noch zum Punkt, ein neuer Baustein nicht", () => {
  assert.deepEqual(blocksOf("- eins\nweiter\n## Neu"), [
    { kind: "list", start: null, items: [[paragraph("eins\nweiter")]] }, { kind: "heading", level: 2, words: ["Neu"] },
  ]);
});

test("Zitate enthalten wieder alles", () => {
  assert.deepEqual(blocksOf("> Sie sagt:\n> - ja\n>\n> gut\nEnde"), [
    { kind: "quote", blocks: [paragraph("Sie sagt:"), { kind: "list", start: null, items: [[paragraph("ja")]] }, paragraph("gut")] }, paragraph("Ende"),
  ]);
});

test("eine Tabelle hat in jeder Zeile gleich viele Zellen", () => {
  assert.deepEqual(blocksOf("Stand:\n| Teil | Zeit |\n|:--|--:|\n| **Kran** | 3 |\n| a \\| b |\n| 1 | 2 | 3 |\n\nfertig"), [
    paragraph("Stand:"),
    { kind: "table", head: [["Teil"], ["Zeit"]], rows: [[[strong("Kran")], ["3"]], [["a | b"], []], [["1"], ["2"]]] },
    paragraph("fertig"),
  ]);
  assert.deepEqual(blocksOf("a | b\n--|--\n1 | 2"), [{ kind: "table", head: [["a"], ["b"]], rows: [[["1"], ["2"]]] }]);
  assert.deepEqual(blocksOf("a | b\n---"), [paragraph("a | b"), { kind: "line" }]);
  assert.deepEqual(blocksOf("a || b\nund"), [paragraph("a || b\nund")]);
});

test("auch Unsinn ist schnell gelesen", () => {
  const hard = ["[", "[a", "*a ", "**a", "`", "` a ``", "_a*", ">", "> ", "- ", "  - x\n", "|", "|-", "a|b\n-|-\n", "# #", " ", "- - ", "\\", "![](", "[](a(b)", "~~a "];
  for (const piece of hard) {
    const begin = performance.now();
    blocksOf(piece.repeat(20_000));
    assert.ok(performance.now() - begin < 1500, `${JSON.stringify(piece)}: ${Math.round(performance.now() - begin)} ms`);
  }
});

test("nichts geht verloren", () => {
  const flat = (word) => (typeof word === "string" ? word : (word.text ?? word.words.map(flat).join("")));
  for (const text of ["a *b **c* d** e", "**a _b** c_", "*a `b*` c*", "a~~b*c~~d*", "[a *b](c) d*"]) {
    const letters = (value) => value.replaceAll(/[^a-z]/g, "");
    assert.equal(letters(wordsOf(text).map(flat).join("")), letters(text).replace(text.includes("](c)") ? "c" : "", ""), text);
  }
});

// Ab hier: was der Nutzer selbst tippte.
const typed = (text) => blocksOf(text, true);
const bullets = (...items) => ({ kind: "list", start: null, items: items.map((words) => [paragraph(...words)]) });

test("ohne Auszeichnung bleibt der Text, mit Punkten, Zahlen und Zielen", () => {
  assert.equal(plain("**Melden:** Erst `npm test`, *dann* ~~nie~~ schreiben."), "Melden: Erst npm test, dann nie schreiben.");
  assert.equal(plain("Ohne alles, 2 * 3.\nZweite Zeile"), "Ohne alles, 2 * 3.\nZweite Zeile");
  assert.equal(plain("## Vorher\n\n- **eins**\n- zwei\n\n3. drei\n4. vier"), "Vorher\n- eins\n- zwei\n3. drei\n4. vier");
  assert.equal(plain("> **Zitat**\n\n---\n\n```\n**Code**\n```"), "Zitat\n\n**Code**");
  assert.equal(plain("| **a** | b |\n| --- | --- |\n| 1 | 2 |"), "a | b\n1 | 2");
  assert.equal(plain("[Seite](docs/a.md) und [docs/a.md](docs/a.md), <b>x</b>"), "Seite (docs/a.md) und docs/a.md, <b>x</b>");
  assert.equal(plain(""), "");
});

test("Getipptes: Liste, Fettes, Code und Absätze sehen aus wie in einer Antwort", () => {
  assert.deepEqual(typed("Bitte **heute**:\n- der *Kran*\n- `npm test`, ~~die Halle~~\n\nDanach\nweiter\n\n```\nx = 1\n```"), [
    paragraph("Bitte ", strong("heute"), ":"),
    bullets(["der *Kran*"], [code("npm test"), ", ", { kind: "del", words: ["die Halle"] }]),
    paragraph("Danach\nweiter"),
    { kind: "code", text: "x = 1" },
  ]);
  assert.deepEqual(typed("## Plan\n> so sagte sie\n---\n(**ganz** sicher)"), [
    { kind: "heading", level: 2, words: ["Plan"] }, { kind: "quote", blocks: [paragraph("so sagte sie")] }, { kind: "line" }, paragraph("(", strong("ganz"), " sicher)"),
  ]);
});

test("Getipptes: was nur zufällig wie Markdown aussieht, bleibt Zeichen für Zeichen", () => {
  for (const text of [
    "E:\\Projekte\\Mein Spiel", "E:\\Projekte\\.claude\\_alt\\[neu]\\", "\\\\rechner\\kran", "\\*kein Kursiv\\*",
    "ein_name_hier und _ready()", "__init__.py und __main__", "_physics_process_", "Name:\n____",
    "*.gd", "*.gd und *.tscn", "src/*_test.gd, lib/*_test.gd", "*_alt.gd und temp*", "src/**/kran/**", "2*3*4 = 24", "2**3**4", "f(**kwargs, **mehr)",
    "/clear", "/model opus", "#34 ist fertig", "#34\n#35", "#", "liste[i](x)", "[Seite](https://example.org)", "![Bild](bild.png)",
    ">5 MB sind zu viel", ">>> import kran", ">", "+ schnell", "3) ja", "007. Auftrag", "2026. Das Jahr", "-5 Grad", "geht`s und gibt`s", "a || b\nund",
    "Eins\nzwei", "func _ready():\n\tprint(1)\n    pass", "a    b", "<b>fett</b> &lt; <script>alert(1)</script>",
  ]) {
    assert.deepEqual(typed(text), [paragraph(text)], text);
  }
});

test("Getipptes: Leerzeilen bleiben, die erste ist der Abstand", () => {
  assert.deepEqual(typed("Eins\n\nZwei"), [paragraph("Eins"), paragraph("Zwei")]);
  assert.deepEqual(typed("Eins\r\n\r\n\r\n\r\nZwei\n\n\n- a"), [paragraph("Eins"), paragraph("\n\n"), paragraph("Zwei"), paragraph("\n"), bullets(["a"])]);
  assert.deepEqual(typed(""), []);
});

test("Getipptes: Zahlen vor einer Liste bleiben die, die da stehen", () => {
  const starts = (text) => typed(text).map(({ start, items }) => [start, items.length]);
  assert.deepEqual(starts("1. a\n2. b\n3. c"), [[1, 3]]);
  assert.deepEqual(starts("2. ja\n5. nein\n6. ja"), [[2, 1], [5, 2]]);
  assert.deepEqual(starts("1. a\n1. b"), [[1, 1], [1, 1]]);
  assert.deepEqual(typed("Dazu:\n2. ja"), [paragraph("Dazu:"), { kind: "list", start: 2, items: [[paragraph("ja")]] }]);
});

test("Getipptes: eine Zeile ohne Einzug gehört nicht mehr zum Punkt", () => {
  assert.deepEqual(typed("- Kran\n  am Kai\n- Halle\nBitte bis heute"), [bullets(["Kran\nam Kai"], ["Halle"]), paragraph("Bitte bis heute")]);
});

test("Getipptes: in Code und Tabelle fällt nichts weg", () => {
  assert.deepEqual(typed("```Fehler: Kran fehlt\nZeile 3\n```"), [{ kind: "code", text: "Fehler: Kran fehlt\nZeile 3" }]);
  assert.deepEqual(typed("```\nnie zu"), [{ kind: "code", text: "```\nnie zu" }]);
  assert.deepEqual(typed("`a\nb`"), [paragraph(code("a\nb"))]);
  assert.deepEqual(typed("## Frage zu C #"), [{ kind: "heading", level: 2, words: ["Frage zu C #"] }]);
  assert.deepEqual(typed("a | b\n--|--\n1 | 2 | c \\| d"), [{ kind: "table", head: [["a"], ["b"], []], rows: [[["1"], ["2"], ["c \\| d"]]] }]);
});

/** Alles, was von einem Baustein auf der Seite steht. */
function shown(block) {
  const flat = (word) => (typeof word === "string" ? word : (word.text ?? word.words.map(flat).join("")));
  const { kind, words, text, head, rows, blocks: within, items } = block;
  if (kind === "table") return [head, ...rows].flat().map((cell) => cell.map(flat).join("")).join("");
  return text ?? words?.map(flat).join("") ?? (within ?? items?.flat() ?? []).map(shown).join("");
}

test("Getipptes: egal, was zusammenkommt, weg sind höchstens Zeichen, die etwas auszeichnen", () => {
  const pieces = ["Kran", " ", " ", "\n", "\n", "\n\n", "**", "*", "_", "__", "~~", "`", "```", "\\", "|", "-|-", "- ", "+ ", "> ", "# ", "#3", "[x](y)", "!", "<b>", "&amp;", "/", ".gd", "  ", "\t", "(", ")", "ß"];
  let seed = 7;
  const next = () => (seed = (seed * 48271) % 2147483647);
  for (let round = 0; round < 20_000; round += 1) {
    const text = Array.from({ length: 1 + (next() % 14) }, () => pieces[next() % pieces.length]).join("");
    const kept = (value) => value.replaceAll(/[\s*~`#>|-]/g, "");
    assert.equal(kept(typed(text).map(shown).join("")), kept(text), JSON.stringify(text));
  }
});

test("Getipptes: auch Unsinn ist schnell gelesen", () => {
  for (const piece of ["`", "` a ``", "a`b` ", "**a ", "**a", "~~a ", "> ", "- ", "  - x\n", "1. a\n", "```a\n", "\n", "a|b\n-|-\n", "\\", "- a\n\n\n"]) {
    const begin = performance.now();
    typed(piece.repeat(20_000));
    assert.ok(performance.now() - begin < 1500, `${JSON.stringify(piece)}: ${Math.round(performance.now() - begin)} ms`);
  }
});
