// Welche Texte der Nutzer gerade ganz liest. Reine Logik; wie es aussieht, steht in `panels/unfolding.mjs`.

/**
 * Eine Zeile mit einem Text.
 * @typedef {object} Row
 * @property {string} id
 * @property {string} text im Stand steht davon vielleicht nur der Anfang
 * @property {boolean} cut ob der Rest fehlt und erst zu holen ist
 */

export class Unfolded {
  /** Je Kennung `{row, text, trouble}`. `text` ist `null`, solange der Rest unterwegs oder nicht zu bekommen ist. */
  #open = new Map();
  /** Die Kennungen, wie sie zuletzt untereinander standen. */
  #order = [];
  #keep;

  /** @param {boolean} keep ob eine offene Zeile bleibt, die nicht mehr dabei ist */
  constructor(keep = true) {
    this.#keep = keep;
  }

  /**
   * Klappt auf oder zu.
   * @param {Row} row
   * @returns {object | null} was jetzt offen ist und dessen Rest noch zu holen ist
   */
  toggle(row) {
    if (this.#open.delete(row.id)) return null;
    const entry = { row, text: row.cut ? null : row.text, trouble: "" };
    this.#open.set(row.id, entry);
    return row.cut ? entry : null;
  }

  /** Die Antwort zu `toggle`. Wer inzwischen wieder zuklappt, hat nichts mehr davon. */
  arrived(entry, { text, trouble }) {
    Object.assign(entry, { text, trouble: trouble ?? "" });
  }

  /** @returns {{text: string | null, trouble: string} | null} `null`, wenn die Zeile zu ist */
  of = (id) => this.#open.get(id) ?? null;

  /**
   * Was zu zeigen ist. Wer etwas ganz liest, dem verschwindet es nicht, nur weil genug Neueres da ist: Es bleibt hinten
   * stehen, bis er es zuklappt, und zwar in der Reihenfolge, in der es schon stand.
   * @param {Row[]} rows
   */
  among(rows) {
    // Zwei gleiche Zeilen wären in der Liste dasselbe Element.
    const shown = new Map(rows.map((row) => [row.id, row]));
    for (const id of new Set([...this.#order, ...this.#open.keys()])) {
      const entry = this.#open.get(id);
      if (!entry) continue;
      if (shown.has(id)) entry.row = shown.get(id);
      else if (this.#keep) shown.set(id, entry.row);
      else this.#open.delete(id);
    }
    this.#order = [...shown.keys()];
    return [...shown.values()];
  }

  clear = () => {
    this.#open.clear();
    this.#order = [];
  };
}
