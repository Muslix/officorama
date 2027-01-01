// Das Meeting (Spec 6): wer wann am Besprechungstisch spricht und wie lange. Reine Logik über den Menschen aus
// `crew.mjs`, wie `errands.mjs`: Zeit und Wege kommen von dort. Die Sätze stehen schon im Stand, hier werden sie vorgespielt.

import { text as phrase } from "../texts.mjs";
import { MEETING_SEATS } from "./floorplan.mjs";
import { OUTSIDE } from "./paths.mjs";

/** Länger dauert ein Meeting nicht, vom Aufstehen bis alle wieder an ihrem Platz sind (Spec 6), in Sekunden. */
export const LONGEST = 90;
/** So lange wartet der Erste höchstens, bis alle sitzen; ebenso viel bleibt am Ende für den Heimweg. */
export const GATHERING = 7;
/** Kopfschütteln bei „nichts Neues“. */
export const SHAKE = 1.6;
/** Zwischen zwei Sätzen ist es kurz still, damit man sieht, dass jemand anderes spricht. */
export const BREATH = 0.5;

/** Zum Hinsehen und je Zeichen: rund 17 Zeichen in der Sekunde, wie bei Untertiteln. */
const NOTICE = 1.5;
const PER_LETTER = 1 / 17;
/** Wer sich meldet oder angehalten ist, bleibt auch am Besprechungstisch dabei. */
const UNMOVED = new Map([["meldet", "meldet"], ["haelt", "haelt"], ["haelt_inne", "haelt"]]);
/** Zuerst die Hocker, von denen man das Gesicht sieht. Der erste ist der Kopf des Tischs, dort sitzt die Leitung. */
const SEATS = [5, 1, 2, 3, 4, 7, 8, 9, 10, 6].map((number) => `besprechung_${number}`);
const STOOLS = new Set(MEETING_SEATS.map(({ id }) => id));

/** Wie lange man für einen Satz braucht. */
export const readingTime = (text) => NOTICE + text.length * PER_LETTER;

/**
 * Wer der Reihe nach dran ist. Dauert es zusammen zu lange, bekommt jeder Satz entsprechend weniger.
 * @param {{beitraege: {rolle: string, person: string | null, text: string | null}[]} | null | undefined} review `rueckblick` aus dem Stand
 */
export function programme(review) {
  const turns = (review?.beitraege ?? []).map(({ rolle, person, art, text }) => ({ role: rolle, person, kind: art, text, lasts: (text ? readingTime(text) : SHAKE) + BREATH }));
  const share = Math.min(1, (LONGEST - 2 * GATHERING) / turns.reduce((sum, { lasts }) => sum + lasts, 0));
  return turns.map((turn) => ({ ...turn, lasts: turn.lasts * share }));
}

export class Meeting {
  paused = false;
  /** Alles ist gesagt, oder es ist niemand mehr da. */
  over = false;
  #members;
  #turns;
  /** Wer gerade dran ist; -1, solange noch alle zum Tisch gehen. */
  #turn = -1;
  /** Sekunden seit Beginn dieses Satzes. */
  #time = 0;
  /** Je Person ihr Hocker. Wer keinen mehr bekommt, hört von seinem Platz aus zu; wer keinen eigenen hat, wartet vor der Tür. */
  #seats = new Map();

  /**
   * @param {object} review `rueckblick` aus dem Stand. Es gilt, was jetzt darin steht, auch wenn sich die Dateien danach ändern.
   * @param {Map<string, object>} members die Menschen im Raum, wie `crew.mjs` sie führt
   */
  constructor(review, members) {
    this.number = review.nummer;
    this.#members = members;
    this.#turns = programme(review);
    this.seat();
  }

  /** Gibt jedem, der da ist, einen Hocker. Wer schon einen hat, behält ihn; wer später kommt, setzt sich dazu. */
  seat() {
    const here = [...this.#members.values()].filter(present);
    for (const id of this.#seats.keys()) if (!here.some((member) => member.id === id)) this.#seats.delete(id);
    const taken = (seat) => [...this.#seats.values()].includes(seat);
    // Wer keinen Tisch hat, sitzt ohnehin schon hier.
    for (const { id, goal } of here) if (STOOLS.has(goal.seat) && !this.#seats.has(id) && !taken(goal.seat)) this.#seats.set(id, goal.seat);
    const free = SEATS.filter((seat) => !taken(seat));
    // Wer etwas zu sagen hat, bekommt zuerst einen Platz, allen voran die Leitung.
    const speakers = this.#turns.map(({ person }) => person).reverse();
    const rank = ({ id }) => (speakers.includes(id) ? speakers.indexOf(id) : Infinity);
    for (const { id } of here.sort((a, b) => (rank(a) === rank(b) ? 0 : rank(a) - rank(b)))) {
      if (!this.#seats.has(id) && free.length) this.#seats.set(id, free.shift());
    }
  }

  /** @param {number} seconds @param {string | null} reading wessen Sprechblase der Nutzer gerade liest: Sie bleibt so lange stehen */
  step(seconds, reading) {
    this.over ||= ![...this.#members.values()].some(present);
    if (this.paused || this.over) return;
    if (this.#turn >= 0 && reading !== null && reading === this.#voice()) return;
    this.#time += seconds;
    if (this.#turn < 0 ? this.#time >= GATHERING || this.#gathered() : this.#time >= this.#turns[this.#turn].lasts) this.#next();
  }

  /** Der Hocker einer Person; `OUTSIDE`, wenn auch auf ihrem eigenen schon jemand sitzt, und `null`, wenn sie an ihrem Platz bleibt. */
  place = (id) => this.#seats.get(id) ?? (STOOLS.has(this.#members.get(id)?.goal?.seat) ? OUTSIDE : null);

  /** Was jemand dabei tut und zu wem er schaut; `null` für Besuch und für alle, die ohne Hocker noch auf den Anfang warten. */
  act(member) {
    const { id, goal } = member;
    if (!present(member)) return null;
    if (this.place(id) === OUTSIDE) return { act: "ruht", towards: null };
    if (UNMOVED.has(goal.act)) return { act: UNMOVED.get(goal.act), towards: null };
    const voice = this.#turn < 0 ? null : this.#voice();
    if (!voice && !this.#seats.has(id)) return null;
    if (voice !== id) return voice ? { act: "hoert_zu", towards: this.place(voice) ?? this.#members.get(voice).goal.place } : { act: "ruht", towards: null };
    const { text } = this.#turns[this.#turn];
    return { act: this.paused || this.#breathing() ? "ruht" : text ? "spricht" : "verneint", towards: null };
  }

  /** Was gerade gesagt wird, je Person, die spricht. */
  speeches() {
    const turn = this.#turns[this.#turn];
    if (!turn?.text || this.#breathing()) return new Map();
    const voice = this.#voice();
    return new Map(voice ? [[voice, voice === turn.person ? turn.text : phrase("meeting.sends_word", { role: turn.role, words: turn.text })]] : []);
  }

  /** Für die Leiste und die Schilder. `turn` zählt ab 1 und ist 0, solange noch alle kommen; `person` spricht gerade. */
  status() {
    const turn = this.#turns[this.#turn];
    return { number: this.number, turn: this.#turn + 1, turns: this.#turns.length, role: turn?.role ?? "", person: turn ? this.#voice() : null, paused: this.paused };
  }

  #gathered = () => [...this.#seats].every(([id, seat]) => this.#members.get(id).state === "here" && this.#members.get(id).place === seat);

  #breathing = () => this.#time >= this.#turns[this.#turn].lasts - BREATH;

  /** Wer spricht: die Person selbst. Ist sie nicht da, liest für sie vor, wer das Meeting leitet, sonst irgendwer am Tisch. */
  #voice() {
    const here = (id) => Boolean(id) && present(this.#members.get(id)) && this.place(id) !== OUTSIDE;
    const { person, text } = this.#turns[this.#turn];
    if (here(person)) return person;
    if (!text) return null;
    const lead = LEADS.map((wanted) => this.#turns.find(({ kind }) => kind === wanted)?.person).find(here);
    return lead ?? ([...this.#seats.keys()].find(here) ?? null);
  }

  /** Der Nächste, der etwas zu sagen hat. Wer nicht da ist, schüttelt auch nicht den Kopf. */
  #next() {
    this.#time = 0;
    do this.#turn += 1;
    while (this.#turn < this.#turns.length && !this.#voice());
    this.over = this.#turn >= this.#turns.length;
  }
}

/** Woran man erkennt, wer das Meeting leitet. In einem von früher ist es, wer die Änderung ansagt. */
const LEADS = ["zusammenfassung", "aenderung"];

/** Ob jemand im Raum ist, um hier zu arbeiten: Der Nutzer kommt nur zu Besuch, Helfer bleiben auf ihrem Hocker, und wer geht, hat kein Ziel mehr. */
const present = (member) => Boolean(member?.goal) && !member.visitor && !member.helper;
