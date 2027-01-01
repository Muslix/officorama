// Mitteilungen von Windows, wenn jemand auf den Nutzer wartet und er gerade woanders ist (Spec 11, ADR 0084). Der Browser reicht sie weiter.

import { spoken } from "./inquiry.mjs";
import { inOneWindow } from "./one-window.mjs";
import { text } from "./texts.mjs";

/** Solange eine Seite eine Sperre hält, legt Edge sie nicht schlafen. Sonst erführe sie im Hintergrund nichts mehr. */
const AWAKE = "mitteilungen-wach";

/**
 * Was darin steht. @param {object} entry aus `forYou`
 * @returns {{title: string, body: string}}
 */
export function noticeOf({ name, kind, inquiry, text: words }) {
  return { title: text("notices.who", { name, kind }), body: inquiry ? spoken({ rueckfrage: inquiry }) : words };
}

export class Notices {
  #world;
  #on = false;
  /** Lässt die Sperre los, die das Fenster wach hält. */
  #release = null;
  /** Ohne Verweis räumte der Browser sie weg, und ein Klick täte nichts. */
  #open = new Set();

  /**
   * @param {object} world
   * @param {typeof Notification | undefined} world.Notification fehlt, wo es keine gibt
   * @param {LockManager} world.locks
   * @param {() => boolean} world.clicked ob der Nutzer eben hier etwas tat: Nur dann darf die Seite fragen
   * @param {() => boolean} world.watched ob er dieses Fenster vor sich hat
   * @param {(entry: object) => void} world.open nach dem Klick darauf
   */
  constructor(world) {
    this.#world = world;
  }

  get #permission() {
    return this.#world.Notification?.permission ?? "denied";
  }

  turn(on) {
    this.#on = on;
    if (on && this.#permission === "default" && this.#world.clicked()) this.#world.Notification.requestPermission();
    this.settle();
  }

  /** Nach jeder Änderung der Erlaubnis: Wach bleibt das Fenster nur, wenn es auch etwas sagen darf. */
  settle() {
    const wanted = this.#on && this.#permission === "granted";
    if (wanted && !this.#release) {
      const { promise, resolve } = Promise.withResolvers();
      this.#release = resolve;
      this.#world.locks.request(AWAKE, { mode: "shared" }, () => promise);
    } else if (!wanted && this.#release) {
      this.#release();
      this.#release = null;
    }
  }

  /** Was eingeschaltet noch fehlt oder fehlen kann, sonst leer. Ob Windows sie wirklich zeigt, erfährt die Seite nie. */
  hint() {
    if (!this.#on) return "";
    if (this.#permission === "granted") return text("notices.windows");
    return this.#permission === "default" ? text("notices.unasked") : text("notices.blocked");
  }

  #wanted() {
    return this.#on && this.#permission === "granted" && !this.#world.watched();
  }

  /** @param {object[]} entries was dazugekommen ist, aus `forYou` */
  tell(entries) {
    if (!this.#wanted()) return;
    // Je Eintrag eine eigene Sperre: Mit einer für alle ginge verloren, was kurz nach dem ersten kommt.
    for (const entry of entries) inOneWindow(`mitteilung:${entry.id}`, () => this.#show(entry), this.#world.locks);
  }

  #show(entry) {
    // Die Sperre kommt etwas später. Bis dahin kann der Nutzer es ausgeschaltet haben oder schon hinsehen.
    if (!this.#wanted()) return;
    const { title, body } = noticeOf(entry);
    // Stumm: Ob es klingt, sagt allein die Einstellung „Ton“.
    const notice = new this.#world.Notification(title, { body, tag: entry.id, silent: true });
    notice.addEventListener("click", () => {
      notice.close();
      this.#world.open(entry);
    });
    notice.addEventListener("close", () => this.#open.delete(notice));
    this.#open.add(notice);
  }
}
