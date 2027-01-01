// Wo der Nutzer gerade ist: in einem Büro oder vor dem ganzen Gebäude. Reine Logik.
// Nicht in der Adresse: Ein Fenster, das zurückblättern kann, darf sich nicht selbst schließen (ADR 0014).

export class Place {
  #chosen;
  #last = null;
  #outside = false;

  /** @param {{value: string | null, set: (id: string) => void}} chosen das gemerkte Büro, aus `choice.mjs` */
  constructor(chosen) {
    this.#chosen = chosen;
  }

  enter(office) {
    this.#chosen.set(office);
    this.#outside = false;
  }

  /** Vor das Gebäude oder zurück ins Büro. */
  step(outside = !this.#outside) {
    this.#outside = outside;
  }

  /**
   * Ein eben eröffnetes Büro steht erst im nächsten Stand; bis dahin bleibt das vorige zu sehen. Ist das gewählte
   * nicht mehr da, gilt das erste.
   * @param {{id: string}[]} offices
   * @returns {{office: object | null, outside: boolean}}
   */
  look(offices) {
    const at = (id) => offices.find((office) => office.id === id);
    const office = at(this.#chosen.value) ?? at(this.#last) ?? offices[0] ?? null;
    this.#last = office?.id ?? null;
    return { office, outside: this.#outside && office !== null };
  }
}
