// Ideen durchgehen (Spec 2): welche als Nächstes dran ist, was der Nutzer schon entschieden hat und was eine Taste bedeutet. Reine Logik.

import { text } from "./texts.mjs";

const EFFORTS = { klein: "ideas.small", mittel: "ideas.medium", gross: "ideas.large" };
export const EFFORT_CHOICES = Object.keys(EFFORTS);
/** Wie viel Arbeit eine Idee macht. Sagt es niemand, steht auch das da. */
export const effortOf = (effort) => text(EFFORTS[effort] ?? "ideas.unknown_effort");

const KEYS = { m: "machen", s: "spaeter", n: "nein", z: "zurueck" };

/**
 * @param {KeyboardEvent} event
 * @param {boolean} typing ob gerade in ein Feld geschrieben wird
 * @returns {"machen" | "spaeter" | "nein" | "zurueck" | null} Wer die Taste hält, entscheidet nur einmal
 */
export function decisionOf({ key, ctrlKey, altKey, metaKey, repeat, defaultPrevented }, typing) {
  if (typing || ctrlKey || altKey || metaKey || repeat || defaultPrevented) return null;
  return KEYS[key.toLowerCase()] ?? null;
}

/** Was zu einer Idee schon gesagt wurde: die Sätze zu früheren Entscheidungen und die Kommentare, das Älteste zuerst. */
export const saidAbout = ({ verlauf, kommentare }) =>
  [...verlauf.filter(({ was, text: words }) => words && ["spaeter", "abgelehnt", "zurueckgestellt"].includes(was)), ...kommentare]
    .map(({ wer, zeit, text: words, medien = [] }) => ({ wer, zeit, words, medien }))
    .toSorted((one, other) => Date.parse(one.zeit) - Date.parse(other.zeit));

const ideasOf = (office) => (office?.kanban?.karten ?? []).filter(({ spalte }) => spalte === "ideen");

/** Einmal durch die Ideen eines Büros: erst die neuen, auf Wunsch danach die zurückgestellten. */
export class Round {
  #handled = new Set();
  #past = [];
  #current = null;
  #shelved = false;

  /** Was noch zu entscheiden ist, in der Reihenfolge der Spalte. */
  left(office) {
    const open = ideasOf(office).filter(({ nummer }) => !this.#handled.has(nummer));
    const fresh = open.filter(({ entschieden }) => entschieden === null);
    return this.#shelved ? [...fresh, ...open.filter(({ entschieden }) => entschieden !== null)] : fresh;
  }

  /** Die Idee, die groß zu sehen ist; `null` am Ende. Kommt inzwischen eine dazu, bleibt sie, bis der Nutzer entschieden hat. */
  current(office) {
    const left = this.left(office);
    const card = left.find(({ nummer }) => nummer === this.#current) ?? left[0] ?? null;
    this.#current = card?.nummer ?? null;
    return card;
  }

  /** Wie viele schon einmal „Später“ hießen und noch nicht dran waren. */
  waiting(office) {
    return this.#shelved ? 0 : ideasOf(office).filter(({ nummer, entschieden }) => entschieden !== null && !this.#handled.has(nummer)).length;
  }

  withShelved() {
    this.#shelved = true;
  }

  /** Der Server hat die Entscheidung angenommen. */
  decided({ nummer, titel, entschieden }) {
    this.#handled.add(nummer);
    this.#past.push({ number: nummer, title: titel, before: entschieden ?? "offen" });
  }

  /** Was sich zurücknehmen lässt: die letzte Entscheidung, mit dem, was vorher galt. */
  get last() {
    return this.#past.at(-1) ?? null;
  }

  /** Sie ist zurückgenommen und gleich wieder dran. */
  undone() {
    const { number } = this.#past.pop();
    this.#handled.delete(number);
    this.#current = number;
  }
}

const TOLD = { benachrichtigt: "ideas.lead_knows", keine: "ideas.no_lead", nicht_erreicht: "ideas.lead_not_reached" };
const DONE = { machen: "ideas.done_do", spaeter: "ideas.done_later", nein: "ideas.done_no" };

/** Was nach einer Entscheidung dasteht. @param {string | null} told ob die Leitung davon weiß */
export function outcomeOf(decision, title, told) {
  const said = text(DONE[decision], { title });
  return told ? `${said} ${text(TOLD[told])}` : said;
}

/** Was nach dem Zurücknehmen dasteht. */
export const undoneOf = (title, told) => {
  const said = text("ideas.undone", { title });
  return told === "nicht_erreicht" ? `${said} ${text("ideas.lead_not_reached")}` : said;
};
