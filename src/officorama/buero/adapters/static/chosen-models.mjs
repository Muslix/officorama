// Was der Nutzer eben als Modell und Aufwand gewählt hat, bis der Stand es auch sagt. Der kommt bis zu eine halbe Sekunde später, und wer dazwischen
// startete, bekäme sonst das alte (ADR 0025). Kennt weder Server noch Uhr, beides kommt von außen.

import { forEveryone, sameChoice } from "./models.mjs";

/** So lange nach der Antwort gilt die Wahl höchstens noch vor dem Stand: Hat inzwischen ein anderes Fenster etwas anderes gewählt, sagt er sie nie. */
export const GRACE = 10_000;

/**
 * `modelle` eines Büros nach einer Wahl, wie der Server sie rechnet (`OfficeModels.chosen`). Ändert sie nichts, kommt dasselbe Objekt zurück.
 * @param {string | null} role `null`: für alle im Büro, auch für die mit einer eigenen Wahl
 */
export function withChoice(modelle, role, { modell, aufwand }) {
  const choice = { modell, aufwand };
  const { alle, rollen } = modelle;
  if (role === null) return forEveryone(modelle, choice) ? modelle : { ...modelle, alle: choice, rollen: [] };
  const own = rollen.find(({ rolle }) => rolle === role);
  const usual = sameChoice(alle, choice);
  if (usual ? !own : own && sameChoice(own, choice)) return modelle;
  const others = rollen.filter((each) => each !== own);
  return { ...modelle, rollen: usual ? others : [...others, { rolle: role, ...choice }] };
}

const applied = (modelle, picks) => picks.reduce((now, { role, choice }) => withChoice(now, role, choice), modelle);

export class ChosenModels {
  #send;
  #now;
  #changed;
  /** Je Büro und Rolle die letzte Wahl, die älteste zuerst. `until`: `null`, solange die Antwort aussteht. */
  #picks = new Map();
  /** Je Büro und Rolle, was gerade hinausgeht. */
  #sending = new Map();

  /**
   * @param {object} world
   * @param {(office: string, role: string | null, choice: object) => Promise<{trouble: string | null}>} world.send
   * @param {() => number} world.now in Millisekunden
   * @param {() => void} world.changed `onto` gibt jetzt etwas anderes
   */
  constructor({ send, now, changed }) {
    [this.#send, this.#now, this.#changed] = [send, now, changed];
  }

  /**
   * Gilt auf der Seite sofort. Wählt der Nutzer weiter, bevor die Antwort da ist, geht danach nur das Letzte hinaus.
   * @returns {Promise<{trouble: string | null}>} was der Server zur letzten Wahl sagt; lehnt er sie ab, gilt wieder, was im Stand steht
   */
  choose(office, role, choice) {
    const key = JSON.stringify([office, role]);
    // „Für alle“ ersetzt auch, was eben erst für eine Rolle gewählt wurde.
    for (const [each, pick] of this.#picks) if (each === key || (role === null && pick.office === office)) this.#picks.delete(each);
    this.#picks.set(key, { office, role, choice, until: null });
    if (!this.#sending.has(key)) this.#sending.set(key, this.#deliver(key));
    const answered = this.#sending.get(key);
    this.#changed();
    return answered;
  }

  async #deliver(key) {
    for (;;) {
      const pick = this.#picks.get(key);
      const answer = await this.#send(pick.office, pick.role, pick.choice);
      const latest = this.#picks.get(key);
      if (latest && latest !== pick) continue;
      this.#sending.delete(key);
      if (answer.trouble) this.#picks.delete(key);
      else pick.until = this.#now() + GRACE;
      this.#changed();
      return answer;
    }
  }

  /** Ein neuer Stand vom Server: Was er schon sagt, muss sich hier niemand mehr merken. */
  see({ bueros }) {
    for (const id of new Set([...this.#picks.values()].map(({ office }) => office))) {
      const mine = this.#of(id);
      if (mine.some(({ until }) => until === null)) continue;
      const told = bueros.find((office) => office.id === id)?.modelle;
      // Nur zusammen: Eine Wahl für alle nähme sonst die spätere für eine Rolle wieder weg.
      if ((told && applied(told, mine) === told) || mine.every(({ until }) => until <= this.#now()))
        for (const [key, { office }] of this.#picks) if (office === id) this.#picks.delete(key);
    }
  }

  /** Der Stand, in dem schon gilt, was eben gewählt wurde. */
  onto(state) {
    if (!this.#picks.size) return state;
    return {
      ...state,
      bueros: state.bueros.map((office) => {
        const modelle = applied(office.modelle, this.#of(office.id));
        return modelle === office.modelle ? office : { ...office, modelle };
      }),
    };
  }

  #of(id) {
    return [...this.#picks.values()].filter(({ office }) => office === id);
  }
}
