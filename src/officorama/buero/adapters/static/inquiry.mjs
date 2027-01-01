// Eine Rückfrage im Büro beantworten (Spec 8): was gewählt ist, ob es reicht, und was die Person im Raum fragt. Reine Logik.

import { text } from "./texts.mjs";

/** Eine einzige Frage mit einer Antwort: Der Klick auf sie genügt. */
export const oneClick = ({ fragen }) => fragen.length === 1 && !fragen[0].mehrere;

/** Was die Person dem Nutzer zuruft, leer ohne Rückfrage. */
export function spoken({ rueckfrage }) {
  if (!rueckfrage) return "";
  const [first, ...more] = rueckfrage.fragen;
  return more.length ? text("inquiry.several", { count: more.length + 1, first: first.frage }) : first.frage;
}

const FRESH = { sent: false, arrived: false, overdue: false, trouble: null };

/**
 * Was der Nutzer schon gewählt hat, je Rückfrage. Karte und „Für dich“ teilen es sich: Wer in der Liste beginnt, macht in
 * der Karte dort weiter.
 */
export class Replies {
  #drafts = new Map();

  static key = (person, { id }) => JSON.stringify([person, id]);

  /**
   * `sent` heißt unterwegs oder angekommen: Dann ändert sich nichts mehr.
   * @returns {{answers: {chosen: Set<number>, text: string}[], sent: boolean, arrived: boolean, overdue: boolean, trouble: string | null}}
   */
  of(key, { fragen }) {
    if (!this.#drafts.has(key)) this.#drafts.set(key, { answers: fragen.map(() => ({ chosen: new Set(), text: "" })), ...FRESH });
    return this.#drafts.get(key);
  }

  /** Was unter den Antworten steht, in der Sprache von jetzt. */
  note(key, inquiry) {
    const { arrived, overdue, trouble } = this.of(key, inquiry);
    if (trouble) return trouble;
    if (overdue) return text("inquiry.not_taken");
    return arrived ? text("inquiry.sent") : "";
  }

  /** Wählt eine Antwort oder nimmt sie zurück. Ist nur eine erlaubt, geht dafür die andere weg, auch ein eigener Text. */
  choose(key, inquiry, question, option) {
    const answer = this.#change(key, inquiry, question);
    if (!answer) return;
    const { chosen } = answer;
    const had = chosen.delete(option);
    if (!inquiry.fragen[question].mehrere) {
      chosen.clear();
      answer.text = "";
    }
    if (!had) chosen.add(option);
  }

  write(key, inquiry, question, text) {
    const answer = this.#change(key, inquiry, question);
    if (!answer) return;
    answer.text = text;
    if (text.trim() && !inquiry.fragen[question].mehrere) answer.chosen.clear();
  }

  /** Ob zu jeder Frage eine Antwort da ist und noch nichts unterwegs. */
  ready(key, inquiry) {
    const { answers, sent } = this.of(key, inquiry);
    return !sent && answers.every(({ chosen, text }) => chosen.size > 0 || text.trim() !== "");
  }

  /** Nimmt die Antworten zum Abschicken; `null`, wenn eine fehlt oder sie schon unterwegs sind. So geht nichts doppelt hinaus. */
  take(key, inquiry) {
    if (!this.ready(key, inquiry)) return null;
    const draft = this.of(key, inquiry);
    Object.assign(draft, FRESH, { sent: true });
    return draft.answers.map(({ chosen, text }) => ({ gewaehlt: [...chosen].sort((a, b) => a - b), text: text.trim() }));
  }

  /** Sie liegt für die Sitzung bereit, oder `trouble` sagt, warum nicht. Dann darf der Nutzer es noch einmal versuchen. */
  arrived(key, inquiry, trouble) {
    const draft = this.of(key, inquiry);
    Object.assign(draft, { sent: !trouble, arrived: !trouble, trouble });
    // Sonst nähme der nächste Klick auf dieselbe Antwort sie zurück.
    if (trouble && oneClick(inquiry)) draft.answers[0].chosen.clear();
  }

  /** Die Rückfrage steht lange danach immer noch da: Niemand wartet mehr auf die Antwort. */
  overdue(key, inquiry) {
    const draft = this.of(key, inquiry);
    if (draft.sent) draft.overdue = true;
  }

  /** Vergisst, was nicht mehr gefragt ist. */
  keep({ bueros }) {
    const open = new Set(bueros.flatMap(({ personen }) => personen).filter(({ rueckfrage }) => rueckfrage).map(({ id, rueckfrage }) => Replies.key(id, rueckfrage)));
    for (const key of this.#drafts.keys()) if (!open.has(key)) this.#drafts.delete(key);
  }

  /** Die Antwort, die sich gerade ändert; `undefined`, wenn sie schon abgeschickt ist. */
  #change(key, inquiry, question) {
    const draft = this.of(key, inquiry);
    if (draft.sent) return undefined;
    draft.trouble = null;
    return draft.answers[question];
  }
}
