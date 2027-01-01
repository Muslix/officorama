// Texte, die sich einzeln ganz aufklappen lassen: Nachrichten, eigene Zettel und Titel von Commits.
// Sie stammen aus Protokollen, sind also nie HTML: Hier kommt alles als `textContent` hinein.

import { button, create, keyed, write } from "../dom.mjs";
import { Unfolded } from "../unfolded.mjs";

/** So lange könnte nach einem Klick noch ein zweiter kommen, der ein Wort markiert, in Millisekunden. */
const SECOND_CLICK = 250;

/**
 * @typedef {import("../unfolded.mjs").Row & {who?: string, label: string, folds: boolean}} TextRow
 * `who` steht davor, `label` steht über dem ganzen Text, wenn es kein `who` gibt. Ohne `folds` steht er schon ganz da.
 */

/**
 * @param {HTMLElement} list
 * @param {object} how
 * @param {(id: string) => Promise<{text: string | null, trouble: string | null}>} how.read holt einen Text ganz
 * @param {(row: TextRow, text: HTMLElement) => HTMLElement} how.make die Zeile, in der `text` steht
 * @param {(node: HTMLElement, row: TextRow) => void} [how.update]
 * @param {boolean} [how.keep] siehe `Unfolded`
 * @param {() => void} [how.turned] eine Zeile ging auf oder zu, und die Liste ist jetzt anders hoch
 * @param {() => void} [how.lost] eine Zeile verschwand, und mit ihr der Fokus
 */
export function unfoldingList(list, { read, make, update = () => {}, keep = true, turned = () => {}, lost = () => {} }) {
  const opened = new Unfolded(keep);
  const texts = new WeakMap();
  let given = [];

  function show(rows) {
    given = rows;
    const within = list.contains(document.activeElement);
    keyed(list, opened.among(rows), begin, (node, row) => {
      texts.get(node).show(row, opened.of(row.id));
      update(node, row);
    });
    list.hidden = !list.children.length;
    if (within && !list.contains(document.activeElement)) lost();
  }

  function begin(row) {
    const text = row.folds ? foldingText(() => flip(node)) : wholeText();
    const node = make(row, text.root);
    texts.set(node, text);
    return node;
  }

  async function flip(node) {
    const { row } = texts.get(node);
    const entry = opened.toggle(row);
    turn(node);
    if (!entry) return;
    opened.arrived(entry, await read(row.id));
    if (opened.of(row.id) === entry) turn(node);
  }

  /** Zeigt es neu und holt es ins Bild: Ein langer Text beginnt oben, und wer ihn unten zuklappt, sieht seinen Anfang. */
  function turn(node) {
    show(given);
    turned();
    if (node.isConnected) node.scrollIntoView({ block: "nearest" });
  }

  return {
    show,
    isOpen: (id) => opened.of(id) !== null,
    /** Klappt alles zu, ohne es neu zu zeigen. */
    clear: opened.clear,
  };
}

/** Vorn eine Zeile mit dem Anfang, sie ist der Knopf. Darunter, wenn aufgeklappt, der ganze Text. */
function foldingText(flip) {
  const root = create("div", "", "fold");
  const head = button("", "unfold", flip);
  const [who, start] = [create("span", "", "who"), create("span", "", "start")];
  head.append(who, " ", start);
  const whole = create("p", "", "whole");
  const trouble = create("p", "", "trouble");
  trouble.setAttribute("role", "status");
  root.append(head, whole, trouble);
  let closing;
  let selecting = false;
  // Auch ein Klick auf den Text klappt zu, aber nicht, wenn der Nutzer etwas markiert oder die Markierung aufhebt.
  whole.addEventListener("pointerdown", () => (selecting = !getSelection().isCollapsed));
  whole.addEventListener("click", ({ detail }) => {
    clearTimeout(closing);
    if (detail === 1 && !selecting && getSelection().isCollapsed) closing = setTimeout(() => whole.checkVisibility() && flip(), SECOND_CLICK);
  });

  return {
    root,
    row: null,
    show(row, open) {
      this.row = row;
      const all = open?.text ?? null;
      root.classList.toggle("unfolded", all !== null);
      head.setAttribute("aria-expanded", String(open !== null));
      write(who, row.who ?? (all === null ? "" : row.label));
      write(start, row.text);
      start.hidden = all !== null;
      write(whole, all ?? "");
      whole.hidden = all === null;
      write(trouble, open?.trouble ?? "");
    },
  };
}

/** Kurz genug: Er steht immer ganz da. */
function wholeText() {
  const root = create("p", "", "whole");
  const [who, text] = [create("span", "", "who"), create("span")];
  root.append(who, text);
  return {
    root,
    show(row) {
      write(who, row.who ?? "");
      write(text, row.who ? ` ${row.text}` : row.text);
    },
  };
}

/** Der Browser rollt nur um ganze Punkte. Was je Text dabei übrig blieb, gleicht das nächste Mal aus, sonst wandert er mit jeder Nachricht ein wenig. */
const owed = new WeakMap();

/**
 * Ändert etwas, ohne dass der aufgeklappte Text, den der Nutzer gerade liest, seinen Platz verlässt. Sind mehrere zu
 * sehen, ist es der, der am meisten Platz einnimmt. Steht nichts offen, hält der Browser die Stelle selbst.
 * @param {HTMLElement} roller
 * @param {() => void} change
 */
export function keepReading(roller, change) {
  const open = [...roller.querySelectorAll(".unfolded")];
  roller.classList.toggle("reading", open.length > 0);
  const read = mostVisible(open, roller.getBoundingClientRect());
  const place = () => read.getBoundingClientRect().top;
  const wanted = read && place() - (owed.get(read) ?? 0);
  change();
  if (!read?.isConnected) return;
  roller.scrollTop += place() - wanted;
  const rest = place() - wanted;
  // Mehr als ein Punkt ist kein Rest: Dann war oben oder unten Schluss, und nachzuholen gibt es nichts.
  owed.set(read, Math.abs(rest) < 1 ? rest : 0);
}

/** @returns {HTMLElement | undefined} von gleich viel zu sehenden der obere */
function mostVisible(nodes, { top, bottom }) {
  let [most, found] = [0, undefined];
  for (const node of nodes) {
    const box = node.getBoundingClientRect();
    const seen = Math.min(box.bottom, bottom) - Math.max(box.top, top);
    if (seen > most) [most, found] = [seen, node];
  }
  return found;
}
