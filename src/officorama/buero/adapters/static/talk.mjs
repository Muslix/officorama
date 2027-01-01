// Das Gespräch einer Person, wie es die Seite Stück für Stück bekommt (Spec 5), und welche Antworten der Nutzer schon kennt. Reine Logik.

import { between } from "./amounts.mjs";
import { lookThere } from "./steering.mjs";
import { text } from "./texts.mjs";

/**
 * @typedef {object} Part ein Teil aus `/gespraech`
 * @property {string} id
 * @property {"du" | "sitzung" | "schritte" | "frage" | "abgebrochen" | "fehler" | "neubeginn"} art
 * @property {string | null} zeit
 * @property {string | null} bis
 * @property {string} text
 * @property {number} anzahl
 */

export class Talk {
  #parts = [];
  /** Bis wohin gelesen ist; `null` vor der ersten Seite. */
  newer = null;
  /** Ab wo es Älteres gibt; `null`, wenn der Anfang schon dasteht. */
  older = null;

  /** Die neueste Seite, oder was seitdem dazukam. */
  follow({ teile, aelter, neuer, von_vorn: afresh }) {
    if (afresh || this.newer === null) [this.#parts, this.older] = [teile, aelter];
    else this.#parts = [...this.#parts, ...teile];
    this.newer = neuer;
  }

  /** Eine Seite von weiter oben. Fing das Gespräch inzwischen neu an, passt sie nicht mehr. @param {string} asked ab wo gefragt war */
  precede({ teile, aelter }, asked) {
    if (this.older !== asked) return;
    this.#parts = [...teile, ...this.#parts];
    this.older = aelter;
  }

  /**
   * Was dasteht. Eine Seite kann mitten in der Arbeit enden: Schritte, die aufeinander folgen, sind wieder eine Zeile.
   * @returns {(Part & {follows: boolean})[]} `follows`: Dieselbe Seite spricht einfach weiter
   */
  get rows() {
    const rows = [];
    let speaker = null;
    for (const part of this.#parts) {
      const last = rows.at(-1);
      if (part.art === "schritte" && last?.art === "schritte") rows[rows.length - 1] = together(last, part);
      else if (part.art !== "neubeginn" || last?.art !== "neubeginn") rows.push({ ...part, follows: part.art === "sitzung" && speaker === "sitzung" });
      if (part.art !== "schritte") speaker = part.art;
    }
    return rows;
  }
}

const together = (one, other) => ({ ...one, zeit: one.zeit ?? other.zeit, bis: other.bis ?? one.bis, anzahl: one.anzahl + other.anzahl });

/** „12 Schritte, 3 min“ */
export function stepsOf({ anzahl: count, zeit, bis }) {
  const duration = zeit && bis ? between(zeit, bis) : "";
  return duration ? text("talk.steps_during", { count, duration }) : text("talk.steps", { count });
}

/** Was nur im Fenster der Sitzung geht (ADR 0003); `null`, wenn sie nicht auf den Nutzer wartet ihre Frage hier schon Antworten hat oder oben in der Karte der Knopf zum Terminal steht. */
export function needOf({ fuer_dich: forYou }, person) {
  const { id, zustand, rueckfrage } = person;
  if (zustand !== "wartet_auf_dich" || rueckfrage || lookThere(person)) return null;
  const approves = forYou.some(({ art, person }) => art === "freigabe" && person === id);
  return approves ? text("talk.needs_approval") : text("talk.needs_answer");
}

/** So viele Personen merkt sich der Browser. */
const MOST = 200;

/**
 * Welche Antworten der Nutzer schon gesehen hat. Beim ersten Öffnen ist alles Bisherige gelesen, sonst stünde an jedem eine Marke.
 */
export class Reading {
  #kept;
  #begin;
  #seen;

  /** @param {{value: string | null, set: (value: string) => void}} kept siehe `remembered` */
  constructor(kept) {
    this.#kept = kept;
    [this.#begin, this.#seen] = restored(kept.value);
  }

  /** @returns {Set<string>} wessen Antwort er noch nicht gesehen hat */
  unread({ bueros, zeit: now }) {
    // Liegt der Beginn vor uns, ging die Uhr zurück, etwa in der Vorführung am nächsten Morgen.
    if (this.#begin === null || Date.parse(this.#begin) > Date.parse(now)) {
      [this.#begin, this.#seen] = [now, new Map()];
      this.#keep();
    }
    const fresh = ({ id, geantwortet: at }) => at && Date.parse(at) > Date.parse(this.#seen.get(id) ?? this.#begin);
    return new Set(bueros.flatMap(({ personen }) => personen.filter(fresh).map(({ id }) => id)));
  }

  see({ id, geantwortet: at }) {
    this.#seen.delete(id);
    this.#seen.set(id, at);
    this.#keep();
  }

  #keep() {
    this.#seen = new Map([...this.#seen].slice(-MOST));
    this.#kept.set(JSON.stringify({ begin: this.#begin, seen: [...this.#seen] }));
  }
}

function restored(value) {
  try {
    const { begin, seen } = JSON.parse(value);
    if (!Number.isNaN(Date.parse(begin))) return [begin, new Map(seen)];
  } catch {
    // Nichts gemerkt oder nichts Lesbares.
  }
  return [null, new Map()];
}
