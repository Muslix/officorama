// Die Suche am Board (Spec 2): Nummer, Titel und „Fertig, wenn …“ filtert `kanban.mjs` sofort, den Rest der Karte kennt nur der Server. Hier steht, wann die
// Seite ihn fragt, welche Antwort gilt und wie eine Fundstelle heißt. Reine Logik (ADR 0076).

import { isYou, keyOf, lookedFor, nameOf } from "./kanban.mjs";
import { wordsOf } from "./markdown.mjs";
import { text } from "./texts.mjs";

/** Pause beim Tippen, bevor die Seite den Server fragt. */
const TYPED = 250;
/** Mehr nimmt der Server nicht. */
export const LONGEST = 200;

const FIELDS = {
  fertig_wenn: "kanban.found_done_when", beschreibung: "kanban.found_description", dateien: "kanban.found_files", nutzen: "kanban.found_benefit",
  erster_schritt: "kanban.found_first_step", uebergabe: "kanban.found_handover", kommentar: "kanban.found_comment",
};

/** @typedef {{feld: string, text: string, wer: object | null, kommentar: number | null}} Place eine Fundstelle, wie der Server sie nennt */

/** Ohne die Zeichen, mit denen Markdown auszeichnet. Verweise behalten ihr Ziel: Vielleicht steht das Wort dort. */
const bare = (words, target = (address) => ` (${address})`) =>
  words.map((word) => (typeof word === "string" ? word : word.kind === "code" ? word.text : `${bare(word.words, target)}${word.kind === "link" ? target(word.address) : ""}`)).join("");

/** Was auf der Karte steht: „Kommentar von Tester: … die dritte Kiste …“. @param {Place} place */
export function placeLine({ feld, text: excerpt, wer }) {
  const words = feld === "dateien" ? excerpt : bare(wordsOf(excerpt));
  if (feld === "kommentar" && isYou(wer.id)) return text("kanban.found_own_comment", { words });
  return text(FIELDS[feld], { words, who: wer ? nameOf(wer) : "" });
}

/** Nur Buchstaben und Ziffern: So ist gleich, was der Server als Text kennt und die Karte als Markdown zeichnet. */
const letters = (words) => words.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

/** Der erste Text, in dem die meisten Wörter stehen. @returns {number} -1: in keinem eines */
function fullest(texts, words) {
  const counts = texts.map((each) => words.filter((word) => word && each.includes(word)).length);
  const most = Math.max(0, ...counts);
  return most ? counts.indexOf(most) : -1;
}

/**
 * In welchem Absatz der offenen Karte die Fundstelle steht, die der Nutzer angeklickt hat.
 * @param {string[]} texts die Absätze eines Felds, von oben nach unten, ohne dass einer in einem anderen steckt
 * @param {Place} place
 * @param {string} typed was im Suchfeld steht
 * @returns {number} -1: in keinem, etwa weil die Karte statt eines Pfads nur den Namen zeigt
 */
export function paragraphOf(texts, { text: excerpt }, typed) {
  // Der Rest steht an einer anderen Fundstelle.
  const words = lookedFor(typed).filter((word) => excerpt.toLowerCase().includes(word));
  const [wanted, known] = [letters(bare(wordsOf(excerpt), () => "")), texts.map(letters)];
  const start = known.join("").indexOf(wanted);
  if (wanted && start >= 0) {
    // Von jedem Absatz nur, was der Ausschnitt zeigt: Darüber oder darunter kann dasselbe Wort noch einmal stehen.
    let at = 0;
    const shown = known.map((each) => {
      const part = each.slice(Math.max(0, start - at), Math.max(0, start + wanted.length - at));
      at += each.length;
      return part;
    });
    // „%“ und andere Zeichen für sich zählen in den Absätzen, die er berührt.
    const found = [fullest(shown, words.map(letters)), fullest(texts.map((each, index) => (shown[index] ? each.toLowerCase() : "")), words)].find((index) => index >= 0);
    if (found !== undefined) return found;
  }
  // Gezeichnet steht dort etwas anderes, etwa ohne die Ziffern einer Liste. Der Server nennt das erste Vorkommen.
  return fullest(texts.map((each) => each.toLowerCase()), words);
}

/** Was der Server zu dem gefunden hat, was gerade im Suchfeld steht. */
export class BoardSearch {
  /** @type {Map<string, Place[]>} je Karte (`keyOf`) die Fundstellen */
  hits = new Map();
  /** Ob zu diesen Wörtern noch keine Antwort da war, auch nur aus einem der Büros. */
  waiting = false;
  /** Warum es nur der Filter der Seite ist, als Satz; sonst `null`. */
  trouble = null;
  /** Zählt mit jeder Antwort, die gilt. */
  version = 0;
  #words = "";
  #offices = [];
  /** Welche Boards in welcher Fassung zuletzt gefragt waren. */
  #wanted = "";
  #timer = null;
  /** Die Fragen sind gezählt: Was vor der letzten gültigen Antwort gefragt wurde, kommt zu spät. */
  #asked = 0;
  #shown = 0;
  #load;
  #changed;
  #clock;

  /**
   * @param {(office: string, words: string) => Promise<{answer: object | null, trouble: string | null}>} load
   * @param {() => void} changed eine Antwort ist da
   * @param {{after: (step: () => void, milliseconds: number) => unknown, stop: (timer: unknown) => void}} clock
   */
  constructor(load, changed, clock) {
    this.#load = load;
    this.#changed = changed;
    this.#clock = clock;
  }

  /** Bei jedem Zeichnen. Gefragt wird nur, wenn Wörter, Büros oder ein Board andere sind als zuletzt. @param {object[]} offices je mit `kanban` */
  look(offices, typed) {
    const words = typed.trim();
    const there = offices.filter(({ kanban }) => kanban);
    const wanted = JSON.stringify([words, there.map(({ id, kanban }) => [id, kanban.aenderung])]);
    if (wanted === this.#wanted) return;
    const another = words !== this.#words;
    if (another || there.some(({ id }) => !this.#offices.includes(id))) [this.waiting, this.trouble] = [words !== "", null];
    [this.#wanted, this.#words, this.#offices] = [wanted, words, there.map(({ id }) => id)];
    if (another) {
      this.hits = new Map();
      this.#clock.stop(this.#timer);
      this.#timer = null;
    }
    if (words && this.#timer === null) this.#timer = this.#clock.after(() => this.#ask(), TYPED);
  }

  async #ask() {
    this.#timer = null;
    this.#asked += 1;
    const [turn, words, offices] = [this.#asked, this.#words, this.#offices];
    const answers = await Promise.all(offices.map((office) => this.#load(office, words)));
    // Kam inzwischen ein Büro dazu, ist die Frage nach allen schon unterwegs.
    if (words !== this.#words || turn < this.#shown || this.#offices.some((id) => !offices.includes(id))) return;
    this.#shown = turn;
    this.hits = new Map(answers.flatMap(({ answer }, index) => (answer?.treffer ?? []).map(({ nummer, stellen }) => [keyOf(offices[index], nummer), stellen])));
    this.trouble = answers.find(({ trouble }) => trouble)?.trouble ?? null;
    this.waiting = false;
    this.version += 1;
    this.#changed();
  }
}
