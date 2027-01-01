// „Während du weg warst“: wann der Nutzer weg war und was davon oben steht. Reine Logik.

import { duration, moment, tokens } from "./amounts.mjs";
import { wish } from "./facts.mjs";
import { isYou } from "./kanban.mjs";
import { clock } from "./sentences.mjs";
import { text } from "./texts.mjs";

/** Wer kürzer weg war, sieht im Raum selbst, was geschah. */
const LONG = 30 * 60_000;
/** Kommt so lange kein Stand an, stand die Seite still, etwa weil der PC schlief. */
const STILL = 5 * 60_000;
/** Der Stand kommt zweimal je Sekunde; so oft muss es niemand aufschreiben. */
const WRITTEN = 10_000;

/** Merkt sich, wann der Nutzer die Seite zuletzt sah. Er kommt zurück, wenn sie neu geladen, wieder sichtbar oder wieder verbunden ist. */
export class Presence {
  #last;
  #here = false;
  #seen = -Infinity;
  #since = null;

  /** @param {{value: string | null, set: (time: string) => void}} last aus `choice.mjs` */
  constructor(last) {
    this.#last = last;
  }

  /**
   * Bei jedem Stand. Vergleicht nur Zeiten des Servers; die Uhr des Browsers zeigt nur, ob die Seite stillstand.
   * @param {string} time `zeit` des Stands
   * @param {boolean} visible ob das Fenster zu sehen ist
   * @param {number} now Millisekunden der Browser-Uhr
   * @returns {string | null} seit wann er weg war, bis er es gelesen hat
   */
  look(time, visible, now) {
    if (now - this.#seen > STILL) this.#here = false;
    this.#seen = now;
    if (!visible) this.#here = false;
    else if (!this.#here) {
      this.#here = true;
      if (Date.parse(time) - Date.parse(this.#last.value ?? time) > LONG) this.#since ??= this.#last.value;
    }
    // Solange es ungelesen dasteht, steht es auch nach dem Neuladen wieder da.
    if (this.#here && this.#since === null) this.#keep(time);
    return this.#since;
  }

  /** Die Verbindung ist weg: Danach gilt er als zurückgekommen. */
  leave() {
    this.#here = false;
  }

  /** „Verstanden“ */
  read(time) {
    this.#since = null;
    this.#keep(time);
  }

  /** Auch eine Zeit in der Zukunft oder etwas Unlesbares wird überschrieben. */
  #keep(time) {
    const past = Date.parse(time) - Date.parse(this.#last.value ?? "");
    if (!(past >= 0 && past < WRITTEN)) this.#last.set(time);
  }
}

/** „seit 12:22 Uhr, 2 h 40 min“, an einem anderen Tag mit Datum. */
export function awaySince(since, now) {
  return text("absence.since", { time: moment(since, now), duration: duration((Date.parse(now) - Date.parse(since)) / 1000) });
}

/**
 * Was seitdem geschah, in Spalten. Leere fehlen.
 * @param {object} absence `GET /api/abwesenheit`
 * @param {object} state
 * @param {Map<string, string>} here Name zu jeder Kennung im Stand
 */
export function absenceView({ fertig, fragen, warnungen, verbrauch, namen }, state, here) {
  // Wer inzwischen gegangen ist, steht nur noch in der Antwort.
  const known = new Map([...Object.entries(namen), ...here]);
  const office = new Map(state.bueros.length > 1 ? state.bueros.map(({ id, name }) => [id, name]) : []);
  const from = (...parts) => parts.filter(Boolean).join(", ");
  const row = ({ buero, person }, index, words, more = "") => ({
    // Zwei Aufgaben dürfen gleich heißen und zur selben Zeit fertig werden.
    id: `${index}`,
    text: words,
    from: from(more, known.get(person), office.get(buero)),
    // Was der Nutzer selbst baute, führt ins Büro: Eine Karte zu sich hat er nicht.
    person: here.has(person) && !isYou(person) ? person : null,
    office: buero,
  });
  const columns = [
    { id: "fertig", title: text("absence.done", { count: fertig.length }), rows: fertig.map((each, index) => row(each, index, each.titel, text("time.clock", { time: clock(each.zeit) }))) },
    { id: "fragen", title: text("absence.questions", { count: fragen.length }), rows: fragen.map((each, index) => row(each, index, wish(each.art, each.text))) },
    { id: "warnungen", title: text("window.warnings", { count: warnungen.length }), rows: warnungen.map((each, index) => row(each, index, each.text, each.vorbei ? text("absence.over") : "")) },
  ].filter(({ rows }) => rows.length);
  return {
    columns,
    nothing: columns.length ? "" : text("absence.nothing"),
    spent: verbrauch ? text("absence.spent", { tokens: tokens(verbrauch.gewichtet), count: verbrauch.antworten }) : text("absence.spent_unknown"),
  };
}
