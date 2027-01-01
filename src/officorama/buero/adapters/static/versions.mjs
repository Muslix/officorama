// Welche Version läuft, was neu ist und wie weit das Aktualisieren ist (Spec 12). Kennt weder Browser noch Uhr.

import { text } from "./texts.mjs";

/** Millisekunden bis zur nächsten Frage: Solange etwas geschieht, jede Sekunde. */
const BUSY = 1000;
const QUIET = 600_000;

const STEPS = {
  laden: "update.step_laden",
  einrichten: "update.step_einrichten",
  ausprobieren: "update.step_ausprobieren",
  sichern: "update.step_sichern",
  umschalten: "update.step_umschalten",
};

const working = (facts) => Boolean(facts?.arbeit?.schritt);

/** Hält die Seite auf dem Stand von `GET /api/fassung`, auch über den Neustart hinweg. */
export class Versions {
  #world;
  #timer = null;
  #turn = 0;
  #lost = false;
  /** Was zuletzt galt; `null`, bis es da ist. */
  facts = null;

  /**
   * @param {object} world
   * @param {() => Promise<{answer: object | null}>} world.ask
   * @param {(step: () => void, milliseconds: number) => unknown} world.after
   * @param {(timer: unknown) => void} world.cancel
   * @param {() => void} world.reload lädt die Seite neu
   * @param {(facts: object) => void} world.changed
   */
  constructor(world) {
    this.#world = world;
  }

  /** Fragt gleich und danach von selbst immer wieder. */
  async see() {
    const mine = ++this.#turn;
    this.#world.cancel(this.#timer);
    const { answer } = await this.#world.ask();
    if (mine !== this.#turn) return;
    if (answer) {
      const before = this.facts;
      if (restarted(before, answer)) return this.#world.reload();
      this.facts = answer;
      this.#world.changed(answer);
    }
    const busy = working(this.facts) || this.facts?.sieht_nach;
    this.#timer = this.#world.after(() => this.see(), busy ? BUSY : QUIET);
  }

  /** Nach jedem Abbruch kann eine andere Version antworten, auch wenn ein anderes Fenster umgeschaltet hat. */
  connection(connected) {
    const back = connected && this.#lost;
    this.#lost = !connected;
    if (back) this.see();
  }

  /** Die Seite ist zu Ende. */
  end() {
    this.#turn += 1;
    this.#world.cancel(this.#timer);
  }
}

/** Ob inzwischen ein anderes Programm antwortet, weil umgeschaltet wurde. Ohne Update lädt sich die Seite nie neu. */
export function restarted(before, now) {
  return Boolean(before) && before.lauf !== now.lauf && (working(before) || before.laeuft !== now.laeuft);
}

/** Neues und Behobenes in einer Reihe. */
export const changesIn = ({ neues, behoben }) => [...neues, ...behoben];

/**
 * Was der Streifen über dem Raum zeigt. Es gilt immer nur eines: was gerade geschieht, dann, wie es ausging, dann,
 * was es Neues gibt.
 * @returns {{kind: "busy" | "trouble" | "done" | "news", title: string, words: string, news?: object} | null}
 */
export function notice(facts) {
  if (!facts) return null;
  const { arbeit: work, ergebnis: result, neu: news, vorige: before } = facts;
  const heading = (back) => text(back ? "update.before" : "update.works");
  if (work?.schritt) return { kind: "busy", title: heading(work.version === before?.version), words: text(STEPS[work.schritt], { version: work.version }) };
  if (work?.fehler) return { kind: "trouble", title: text("update.trouble", { version: work.version }), words: work.fehler };
  if (result?.gelungen) return { kind: "done", title: heading(result.zurueck), words: result.text };
  if (result) return { kind: "trouble", title: text("update.stayed"), words: result.text };
  if (!news || news.spaeter) return null;
  const [first, ...more] = changesIn(news);
  const words = [first, more.length && text("update.and_more", { count: more.length })].filter(Boolean).join(" ");
  return { kind: "news", title: text("update.news", { version: news.version }), words, news };
}

/** Wie es um neue Versionen steht, für „Über“. @param {(time: string) => string} when */
export function standing({ nachgesehen, sieht_nach: looking, hindernis, neu }, when) {
  if (looking) return text("update.looking");
  if (hindernis) return hindernis;
  if (!nachgesehen) return "";
  return [neu ? "" : text("update.latest"), text("update.checked", { date: when(nachgesehen) })].filter(Boolean).join(" ");
}
