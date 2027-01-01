// Kleine Helfer für HTML. Texte kommen aus Protokollen und Katalogen, also nie als HTML einsetzen.

import { language, text } from "./texts.mjs";

export function create(tag, words = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = words;
  node.className = className;
  return node;
}

/**
 * Ein fester Text aus dem Katalog. Beim Umschalten schreibt ihn `translate` neu; was Werte braucht, schreibt `show`.
 * @param {{text?: string, title?: string, label?: string, example?: string}} keys Schlüssel; `label` ist für Vorleseprogramme, `example` steht im leeren Feld
 */
export function say(node, keys) {
  Object.assign(node.dataset, keys);
  const { text: words, title, label, example } = node.dataset;
  if (words) write(node, text(words));
  if (title) node.title = text(title);
  if (label) node.setAttribute("aria-label", text(label));
  if (example) node.placeholder = text(example);
  return node;
}

/** Alle festen Texte in der Sprache, die jetzt gilt, auch die aus index.html. */
export function translate(root) {
  for (const node of root.querySelectorAll("[data-text], [data-title], [data-label], [data-example]")) say(node, {});
}

/** Ein Knopf, dessen Aufschrift aus dem Katalog kommt. @param {string | object} keys Schlüssel des Textes oder alles, was `say` nimmt */
export const sayingButton = (keys, className, pressed) => say(button("", className, pressed), typeof keys === "string" ? { text: keys } : keys);

export function button(words, className, pressed) {
  const node = create("button", words, className);
  node.type = "button";
  node.addEventListener("click", pressed);
  return node;
}

/** Der Punkt an einer Person, deren Antwort der Nutzer noch nicht gesehen hat. */
export function newsMark() {
  const mark = say(create("span", "", "news-dot"), { title: "talk.new_answer", label: "talk.new_answer" });
  mark.role = "img";
  mark.hidden = true;
  return mark;
}

/** Bis `work` fertig ist, zählt kein zweiter Klick. Anders als mit `disabled` behält der Knopf dabei den Fokus. */
export async function once(node, work) {
  if (node.ariaDisabled === "true") return;
  node.ariaDisabled = "true";
  try {
    await work();
  } finally {
    node.ariaDisabled = null;
  }
}

/** Der Stand kommt zweimal je Sekunde: Nur anfassen, was sich ändert, sonst geht eine Markierung verloren. */
export function write(node, words) {
  if (node.textContent !== words) node.textContent = words;
}

/**
 * Bringt die Kinder von `parent` auf den Stand von `items`. Wer bleibt, behält sein Element: So gehen weder der Fokus
 * verloren noch ein Klick, der gerade geschieht.
 * @param {{id: string}[]} items
 * @param {(item: object) => HTMLElement} make
 * @param {(node: HTMLElement, item: object) => void} update
 */
export function keyed(parent, items, make, update) {
  const before = new Map([...parent.children].map((node) => [node.dataset.key, node]));
  const nodes = items.map((item) => {
    const node = before.get(item.id) ?? make(item);
    node.dataset.key = item.id;
    update(node, item);
    return node;
  });
  const focused = document.activeElement;
  for (const node of before.values()) if (!nodes.includes(node)) node.remove();
  nodes.forEach((node, index) => {
    if (parent.children[index] !== node) parent.insertBefore(node, parent.children[index] ?? null);
  });
  // Wer beim Umsortieren den Platz wechselt, verliert den Fokus und bekommt ihn hier zurück.
  if (focused !== document.activeElement && parent.contains(focused)) focused.focus({ preventScroll: true });
}

/** Baut `node` nur neu, wenn sich `facts` oder die Sprache geändert haben. `build` liefert die neuen Kinder. */
export function refill(node, facts, build) {
  const key = JSON.stringify([language(), facts]);
  if (node.dataset.facts === key) return;
  node.dataset.facts = key;
  node.replaceChildren(...build(facts));
}
