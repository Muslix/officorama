// Zeichnet, was Menschen und Sitzungen als Markdown schreiben. Elemente entstehen nur aus den festen Bausteinen von `markdown.mjs`, nie aus HTML (ADR 0031).
// Aussehen: `.prose` in `talk.css`.

import { create } from "../dom.mjs";
import { blocksOf } from "../markdown.mjs";

/**
 * @param {string} words
 * @param {boolean} typed ob der Nutzer das im Gespräch tippte: Dann bleibt, was nur zufällig wie Markdown aussieht
 * @returns {HTMLElement[]}
 */
export const drawn = (words, typed = false) => blocksOf(words, typed).map(element);

/** @param {import("../markdown.mjs").Block} block */
function element(block) {
  if (block.kind === "paragraph") return filled("p", block.words);
  // Die Karte und ihre Abschnitte haben schon Überschriften bis zur dritten Stufe.
  if (block.kind === "heading") return filled(`h${Math.min(6, block.level + 3)}`, block.words);
  if (block.kind === "code") return create("pre", block.text);
  if (block.kind === "line") return create("hr");
  if (block.kind === "quote") return holding(create("blockquote"), block.blocks);
  if (block.kind === "table") return tableOf(block);
  const list = create(block.start === null ? "ul" : "ol");
  if (block.start !== null) list.start = block.start;
  list.append(...block.items.map((item) => holding(create("li"), item)));
  return list;
}

function holding(node, blocks) {
  node.append(...blocks.map(element));
  return node;
}

function tableOf({ head, rows }) {
  const frame = create("div", "", "table");
  const table = create("table");
  const [top, body] = [create("thead"), create("tbody")];
  top.append(rowOf("th", head));
  body.append(...rows.map((row) => rowOf("td", row)));
  table.append(top, body);
  frame.append(table);
  return frame;
}

function rowOf(tag, cells) {
  const row = create("tr");
  row.append(...cells.map((words) => filled(tag, words)));
  return row;
}

function filled(tag, words) {
  const node = create(tag);
  node.append(...words.map(inline));
  return node;
}

/** @param {import("../markdown.mjs").Word} word */
function inline(word) {
  if (typeof word === "string") return word;
  if (word.kind === "code") return create("code", word.text);
  if (word.kind !== "link") return filled(word.kind, word.words);
  // Kein Verweis: Aus dem Büro führt nichts hinaus (ADR 0002). Das Ziel steht dabei, zum Kopieren.
  const link = filled("span", word.words);
  if (word.address && link.textContent !== word.address) link.append(" ", create("span", `(${word.address})`, "address"));
  return link;
}
