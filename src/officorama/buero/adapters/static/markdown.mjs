// Was Sitzungen und der Nutzer schreiben, als Baum aus wenigen festen Bausteinen (ADR 0031). Reine Logik, gezeichnet wird in `panels/prose.mjs`.
// Alles, was hier keinen Baustein hat, bleibt Text, auch HTML: Es gibt keinen Weg von einem Text zu einem Element eigener Wahl.
// Eine Sitzung schreibt Markdown. Der Nutzer tippt, und manches sieht nur so aus: Für ihn gelten strengere Regeln (`TYPED`), damit nichts davon verschwindet.

/**
 * @typedef {string | {kind: "strong" | "em" | "del", words: Words} | {kind: "code", text: string} | {kind: "link", words: Words, address: string}} Word
 * @typedef {Word[]} Words
 * @typedef {{kind: "paragraph", words: Words} | {kind: "heading", level: number, words: Words} | {kind: "code", text: string}
 *   | {kind: "quote", blocks: Block[]} | {kind: "list", start: number | null, items: Block[][]}
 *   | {kind: "table", head: Words[], rows: Words[][]} | {kind: "line"}} Block
 */

/** Tiefer verschachtelt niemand zum Lesen. Was darüber hinausgeht, bleibt Text. */
const DEEPEST = 8;
const FENCE = /^ {0,3}(`{3,}|~{3,})([^`]*)$/;
const HEADING = /^ {0,3}(#{1,6})(?:\s+|$)/;
const RULE = /^ {0,3}([-*_])(?:\s*\1){2,}\s*$/;
const QUOTE = /^ {0,3}> ?/;
const ITEM = /^(\s*)([-*+]|(\d{1,9})[.)])(\s+|$)/;
const ALIGNMENT = /^:?-+:?$/;

/** @typedef {{typed: boolean, heading: RegExp, rule: RegExp, quote: RegExp, item: RegExp}} Rules */
/** @type {Rules} */
const WRITTEN = { typed: false, heading: HEADING, rule: RULE, quote: QUOTE, item: ITEM };
/**
 * Kein Zitat ist „>5 MB“, keine Überschrift ein einzelnes „#“, keine Linie „____“ zum Ausfüllen. Mit „+ schnell“ oder „3) ja“ meint er das Zeichen selbst,
 * und eine lange Zahl passt nicht in den Rand vor der Liste.
 * @type {Rules}
 */
const TYPED = {
  typed: true,
  heading: /^ {0,3}(#{1,6})\s+(?=\S)/,
  rule: /^ {0,3}([-*])(?:\s*\1){2,}\s*$/,
  quote: /^ {0,3}>(?: |$)/,
  item: /^(\s*)([-*]|(0|[1-9]\d?)\.)(\s+|$)/,
};

/**
 * @param {string} text
 * @param {boolean} typed ob der Nutzer das tippte
 * @returns {Block[]}
 */
export const blocksOf = (text, typed = false) => blocks(text.replaceAll("\r\n", "\n").split("\n"), 0, typed ? TYPED : WRITTEN);

/** Derselbe Text ohne die Zeichen, die nur auszeichnen: für Vorleseprogramme und mitten in einem Satz. @param {string} text */
export const plain = (text) => blocksOf(text).map(plainBlock).join("\n");

/** @param {Block} block @returns {string} */
function plainBlock(block) {
  if (block.kind === "code") return block.text;
  if (block.kind === "line") return "";
  if (block.kind === "quote") return block.blocks.map(plainBlock).join("\n");
  if (block.kind === "table") return [block.head, ...block.rows].map((row) => row.map(plainWords).join(" | ")).join("\n");
  if (block.kind !== "list") return plainWords(block.words);
  return block.items.map((item, at) => `${block.start === null ? "-" : `${block.start + at}.`} ${item.map(plainBlock).join("\n")}`).join("\n");
}

/** @param {Words} words @returns {string} */
const plainWords = (words) =>
  words.map((word) => {
    if (typeof word === "string") return word;
    if (word.kind === "code") return word.text;
    const within = plainWords(word.words);
    return word.kind === "link" && word.address && word.address !== within ? `${within} (${word.address})` : within;
  }).join("");

/** @returns {Block[]} */
function blocks(lines, depth, rules) {
  const found = [];
  let paragraph = [];
  let empty = 0;
  const close = () => {
    if (paragraph.length) found.push({ kind: "paragraph", words: wordsOf(paragraph.join("\n"), rules.typed) });
    paragraph = [];
  };
  for (let at = 0; at < lines.length; ) {
    const line = lines[at];
    const part = line.trim() ? special(lines, at, depth, paragraph.length > 0, rules) : null;
    if (part || !line.trim()) close();
    // Die erste Leerzeile ist der Abstand zwischen zwei Absätzen. Tippte er mehr, bleiben sie.
    if (line.trim() && rules.typed && empty > 1 && found.length) found.push({ kind: "paragraph", words: ["\n".repeat(empty - 1)] });
    empty = line.trim() ? 0 : empty + 1;
    if (!part && line.trim()) paragraph.push(rules.typed ? line : line.trim());
    if (part) found.push(part.block);
    at = part?.next ?? at + 1;
  }
  close();
  return found;
}

/** Alles, was kein Absatz ist: der Baustein ab dieser Zeile und die erste Zeile danach, sonst `null`. */
function special(lines, at, depth, within, rules) {
  const line = lines[at];
  const fence = FENCE.exec(line);
  if (fence) return codeBlock(lines, at, fence, rules);
  const heading = rules.heading.exec(line);
  if (heading) {
    const words = line.slice(heading[0].length).trimEnd();
    return { block: { kind: "heading", level: heading[1].length, words: wordsOf(rules.typed ? words : words.replace(/(?:^|\s)#+$/, ""), rules.typed) }, next: at + 1 };
  }
  if (rules.rule.test(line)) return { block: { kind: "line" }, next: at + 1 };
  if (isTable(lines, at)) return table(lines, at, rules);
  if (depth >= DEEPEST) return null;
  if (rules.quote.test(line) && !(rules.typed && line.trim() === ">")) return quote(lines, at, depth, rules);
  const item = rules.item.exec(line);
  // Mitten im Satz bricht oft eine Zeile vor einer Zahl um: „… im Jahr\n1987. Danach“ ist keine Liste.
  const wrapped = !rules.typed && within && item?.[3] && item[3] !== "1";
  return item && !wrapped ? list(lines, at, item, depth, rules) : null;
}

/**
 * Bis zum Zaun, der ihn schließt. Fehlt er, weil die Antwort abbrach, geht der Code bis zum Ende.
 * Was der Nutzer hinter den Zaun tippte, ist oft schon die erste Zeile.
 */
function codeBlock(lines, at, [, fence, behind], { typed }) {
  const indent = lines[at].indexOf(fence);
  let next = at + 1;
  while (next < lines.length && !closes(lines[next].trim(), fence)) next += 1;
  const text = lines.slice(at + 1, next).map((line) => line.slice(Math.min(indent, leading(line))));
  if (typed && next === lines.length) text.unshift(lines[at]);
  else if (typed && behind.trim()) text.unshift(behind.trim());
  return { block: { kind: "code", text: text.join("\n") }, next: next + 1 };
}

const closes = (line, fence) => line.length >= fence.length && line === fence[0].repeat(line.length);
const leading = (line) => line.length - line.trimStart().length;

function quote(lines, at, depth, rules) {
  let next = at;
  while (next < lines.length && rules.quote.test(lines[next])) next += 1;
  return { block: { kind: "quote", blocks: blocks(lines.slice(at, next).map((line) => line.replace(rules.quote, "")), depth + 1, rules) }, next };
}

function list(lines, at, first, depth, rules) {
  const [indent, numbered] = [first[1].length, first[3] !== undefined];
  const items = [];
  let next = at;
  // Beantwortet er Frage 2 und 5, bleiben es 2 und 5: Springt die Zahl, beginnt eine neue Liste.
  const goesOn = (number) => (number !== undefined) === numbered && !(rules.typed && numbered && Number(number) !== Number(first[3]) + items.length);
  for (let item = first; item && item[1].length <= indent + 1 && goesOn(item[3]) && !rules.rule.test(lines[next]); item = rules.item.exec(lines[next] ?? "")) {
    const own = itemLines(lines, next, item, rules);
    items.push(blocks(own.lines, depth + 1, rules));
    next = own.next;
  }
  return { block: { kind: "list", start: numbered ? Number(first[3]) : null, items }, next };
}

/**
 * Die Zeilen eines Punktes, ohne seinen Einzug, und die erste Zeile, die nicht mehr zu ihm gehört.
 * Der Nutzer bricht keine Zeilen um: Ohne Einzug schreibt er schon wieder etwas anderes.
 */
function itemLines(lines, at, [marker, { length: indent }], rules) {
  const found = [lines[at].slice(marker.length)];
  let next = at + 1;
  for (; next < lines.length; next += 1) {
    const line = lines[next];
    const deeper = leading(line) >= indent + 2;
    if (!line.trim()) {
      const after = lines.slice(next + 1, next + 3).find((each) => each.trim());
      if (after === undefined || leading(after) < indent + 2) break;
    } else if (!deeper && (rules.typed || !lines[next - 1].trim() || rules.item.test(line) || special(lines, next, DEEPEST, true, rules))) break;
    found.push(line.slice(Math.min(marker.length, leading(line))));
  }
  // Eine Leerzeile zwischen zwei Punkten trennt sie nicht.
  while (next < lines.length && !lines[next].trim() && rules.item.test(lines[next + 1] ?? "")) next += 1;
  return { lines: found, next };
}

const isTable = (lines, at) => {
  if (!lines[at].includes("|") || !lines[at + 1]?.includes("-")) return false;
  const below = cells(lines[at + 1]);
  return below.every((cell) => ALIGNMENT.test(cell)) && below.length === cells(lines[at]).length;
};

function table(lines, at, { typed }) {
  const [head, ...rows] = [cells(lines[at], typed)];
  let next = at + 2;
  for (; next < lines.length && lines[next].includes("|"); next += 1) rows.push(cells(lines[next], typed));
  // Was in einer Antwort über den Kopf hinausgeht, fällt weg, beim Nutzer wird die Tabelle breiter.
  const width = typed ? rows.reduce((most, { length }) => Math.max(most, length), head.length) : head.length;
  const filled = (row) => Array.from({ length: width }, (_, index) => wordsOf(row[index] ?? "", typed));
  return { block: { kind: "table", head: filled(head), rows: rows.map(filled) }, next };
}

/** `\|` steht für den Strich selbst. */
function cells(line, typed = false) {
  const found = line.trim().replace(/^\|/, "").split(/(?<!\\)\|/);
  if (found.length > 1 && !found.at(-1).trim()) found.pop();
  return found.map((cell) => (typed ? cell.trim() : cell.trim().replaceAll("\\|", "|")));
}

const MARKS = { "**": "strong", __: "strong", "*": "em", _: "em", "~~": "del" };
/** Einzelne Sterne und jeder Unterstrich gehören bei ihm zu Dateien und Namen: `*_alt.gd`, `__init__.py`. */
const TYPED_MARKS = { "**": "strong", "~~": "del" };
/** Text ohne Zeichen, ein Zeichen mit Schrägstrich davor, der Anfang von Code, eine Auszeichnung oder ein einzelnes Zeichen. */
const TOKEN = /[^\\`*_~[\]!]+|\\[!-/:-@[-`{-~]|`+|\*+|_+|~~|[^]/y;
/** `[Text](Ziel)`, auch als Bild. Im Text steht höchstens ein weiteres Paar Klammern. */
const LINK = /!?\[((?:[^[\]\\]|\\[^]|\[[^[\]]*\])*)\]\((?:<([^<>\n]*)>|([^()\s]*(?:\([^()\s]*\)[^()\s]*)*))(?:\s+"[^"\n]*")?\)/y;
const SPACE = /^\s?$/;
const PUNCTUATION = /^[\p{P}\p{S}]$/u;
const LETTER = /^[\p{L}\p{N}]$/u;

/**
 * @param {string} text
 * @param {boolean} typed ob der Nutzer das tippte: Dann bleiben Pfade, Klammern und jedes Zeichen, das nichts auszeichnet
 * @returns {Words}
 */
export function wordsOf(text, typed = false) {
  const marks = typed ? TYPED_MARKS : MARKS;
  /** Was offen ist, je mit seinem Zeichen; ganz unten der Satz selbst. */
  const open = [{ mark: "", words: [] }];
  /** So lange Reihen von „`“ schließt danach nichts mehr. */
  const unclosed = new Set();
  const add = (word) => {
    const { words } = open.at(-1);
    if (typeof word === "string" && typeof words.at(-1) === "string") words.push(words.pop() + word);
    else if (word !== "") words.push(word);
  };
  /** Schließt nichts mehr, war das Zeichen nur ein Zeichen. */
  const drop = () => {
    const { mark, words } = open.pop();
    add(mark);
    words.forEach(add);
  };
  for (let at = 0; at < text.length; ) {
    const link = !typed && "![".includes(text[at]) ? stickAt(LINK, text, at) : null;
    if (link) {
      add({ kind: "link", words: wordsOf(link[1]), address: link[2] ?? link[3] });
      at += link[0].length;
      continue;
    }
    const [token] = stickAt(TOKEN, text, at);
    if (token[0] === "`") {
      let end = unclosed.has(token.length) ? -1 : endOfCode(text, at + token.length, token);
      if (end < 0) unclosed.add(token.length);
      // „Geht`s“ ist kein Code.
      if (typed && (LETTER.test(text[at - 1] ?? "") || LETTER.test(text[end + token.length] ?? ""))) end = -1;
      const within = text.slice(at + token.length, end);
      add(end < 0 ? token : { kind: "code", text: typed ? within : codeWithin(within) });
      at = end < 0 ? at + token.length : end + token.length;
    } else {
      if ("*_~".includes(token[0])) emphasis(token, (typed ? typedSides : sides)(token, text[at - 1] ?? "", text[at + token.length] ?? ""));
      else add(!typed && token.length === 2 && token[0] === "\\" ? token[1] : token);
      at += token.length;
    }
  }
  while (open.length > 1) drop();
  return open[0].words;

  function emphasis(run, { opens, closing }) {
    let left = run;
    while (closing && left) {
      const top = open.findLast(({ mark }) => mark === left) ?? open.findLast(({ mark }) => mark && left.startsWith(mark));
      if (!top) break;
      while (open.at(-1) !== top) drop();
      open.pop();
      add({ kind: marks[top.mark], words: top.words });
      left = left.slice(top.mark.length);
    }
    if (left.length > 3 || !opens) return add(left);
    for (; left; left = left.slice(2)) {
      const mark = left.slice(0, 2);
      if (!marks[mark] || open.some((each) => each.mark === mark)) add(mark);
      else open.push({ mark, words: [] });
    }
  }
}

function stickAt(pattern, text, at) {
  pattern.lastIndex = at;
  return pattern.exec(text);
}

function endOfCode(text, from, ticks) {
  for (let at = text.indexOf(ticks, from); at >= 0; ) {
    let end = at;
    while (text[end] === "`") end += 1;
    if (end - at === ticks.length) return at;
    at = text.indexOf(ticks, end);
  }
  return -1;
}

/** „`` `a` ``“: Die Leerzeichen am Rand trennen nur. */
function codeWithin(text) {
  const line = text.replaceAll("\n", " ");
  return /^ .*[^ ].* $/.test(line) ? line.slice(1, -1) : line;
}

/** Ob eine Reihe von Zeichen etwas öffnen oder schließen kann. So bleiben `*.mjs`, `2 * 3` und `ein_name_hier`, was sie sind. */
function sides(run, before, after) {
  const [gapBefore, gapAfter] = [SPACE.test(before), SPACE.test(after)];
  const [markBefore, markAfter] = [PUNCTUATION.test(before), PUNCTUATION.test(after)];
  const left = !gapAfter && (!markAfter || gapBefore || markBefore);
  const right = !gapBefore && (!markBefore || gapAfter || markAfter);
  // Vor einem Punkt oder Schrägstrich steht der Stern für Dateien.
  if (run[0] !== "_") return { opens: left && !"./".includes(after || " "), closing: right };
  return { opens: left && (!right || markBefore), closing: right && (!left || markAfter) };
}

/** Er setzt Auszeichnungen um ganze Wörter. `2**3**4` und `src/**` bleiben, was sie sind. */
function typedSides(run, before, after) {
  const { opens, closing } = sides(run, before, after);
  const path = "/\\".includes(before || " ");
  return { opens: opens && !path && !LETTER.test(before), closing: closing && !path && !LETTER.test(after) };
}
