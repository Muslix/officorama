// Einstellungen: was dieses Fenster sofort beachtet, was früher nur der Browser wusste, und die Suche (ADR 0046). Reine Logik.

/** Was sich früher der Browser merkte: wie es dort hieß und heute heißt. Die Voreinstellungen ziehen nicht um. */
const OLD = {
  helligkeit: { hell: "hell", dunkel: "dunkel" },
  bewegung: { aus: false },
  ton: { an: true },
};
/** Gilt, solange der Server nichts anderes sagt. */
const AT_FIRST = { helligkeit: "system", bewegung: true, ton: false, lautstaerke: 70, mitteilungen: false };

/**
 * Hält die Werte dieses Fensters. Ein Klick gilt sofort; was ein anderes Fenster ändert, kommt mit dem Stand.
 * @param {object} world
 * @param {object} world.first was der Server in die Seite schrieb
 * @param {(key: string, value: unknown) => Promise<{answer: {aenderung: number} | null, trouble: string | null}>} world.save
 * @param {(key: string, value: unknown) => void} world.apply bekommt jede Änderung, auch die eigene
 */
export class Preferences {
  #values;
  #save;
  #apply;
  /** Bis zu welcher Änderung der Stand schon gilt. */
  #seen;
  /** Der neueste Stand, auch wenn davon noch etwas wartet. */
  #latest = null;
  /** Je Einstellung, wie viele eigene Änderungen noch unterwegs sind: Bis dahin gilt, was der Nutzer sieht. */
  #busy = new Map();
  /** Je Einstellung die letzte eigene Änderung. Ein Stand von davor kann noch nach der Antwort ankommen. */
  #mine = new Map();

  constructor({ first, save, apply }) {
    this.#values = { ...AT_FIRST, ...first };
    this.#seen = first.aenderung ?? -1;
    this.#save = save;
    this.#apply = apply;
  }

  get(key) {
    return this.#values[key];
  }

  /** @returns {Promise<string | null>} warum es sich nicht merken ließ; bis zum Neuladen gilt es trotzdem */
  async set(key, value) {
    this.#take(key, value);
    this.#busy.set(key, (this.#busy.get(key) ?? 0) + 1);
    const { answer, trouble } = await this.#save(key, value);
    this.#busy.set(key, this.#busy.get(key) - 1);
    // Ließ es sich nicht merken, nennt die Antwort keine Nummer: Dann gilt der nächste Stand.
    if (answer?.aenderung !== undefined) {
      this.#mine.set(key, answer.aenderung);
      if (this.#latest) this.#follow(this.#latest);
    }
    return trouble;
  }

  /** @param {object | null | undefined} given `einstellungen` aus dem Stand */
  see(given) {
    if (!given || given.aenderung <= this.#seen) return;
    this.#seen = given.aenderung;
    this.#latest = given;
    this.#follow(given);
  }

  /** Nach einem Neustart zählt der Server wieder von vorn. */
  forget() {
    this.#seen = -1;
    this.#latest = null;
    this.#mine.clear();
  }

  #follow(given) {
    for (const key of Object.keys(this.#values)) {
      const waits = this.#busy.get(key) || given.aenderung < (this.#mine.get(key) ?? 0);
      if (key in given && key !== "aenderung" && !waits) this.#take(key, given[key]);
    }
  }

  #take(key, value) {
    if (this.#values[key] === value) return;
    this.#values[key] = value;
    this.#apply(key, value);
  }
}

/**
 * Bringt zum Server, was sich dieser Browser früher selbst merkte, und nimmt es hier erst weg, wenn es dort steht.
 * Hat der Nutzer dort schon etwas gewählt, gilt das.
 * @param {() => Storage} storage wirft, wenn der Browser ihn blockiert
 * @param {Preferences} preferences
 */
export async function moveIn(storage, preferences) {
  for (const [key, values] of Object.entries(OLD)) {
    try {
      const old = storage().getItem(key);
      if (old === null) continue;
      const wanted = Object.hasOwn(values, old) && preferences.get(key) === AT_FIRST[key];
      const trouble = wanted ? await preferences.set(key, values[old]) : null;
      if (!trouble) storage().removeItem(key);
    } catch {
      return; // Ohne Speicher gibt es nichts umzuziehen.
    }
  }
}

const plain = (words) => words.toLocaleLowerCase().normalize("NFD").replace(/\p{M}/gu, "");

/** Ob jedes Wort der Suche in Name, Erklärung oder einer Möglichkeit vorkommt. @param {string} area Überschrift, unter der es steht */
export function matches(setting, area, search) {
  const all = plain([area, setting.name, setting.erklaerung, setting.hinweis ?? "", ...setting.auswahl.map(({ name }) => name)].join(" "));
  return plain(search).split(/\s+/).every((word) => all.includes(word));
}

/**
 * Was die Ansicht zeigt: ein Bereich, oder mit einer Suche alles, was passt.
 * @param {{id: string, title: string, settings: object[]}[]} areas
 */
export function shownAreas(areas, chosen, search) {
  if (!search.trim()) return areas.filter(({ id }) => id === chosen);
  return areas
    .map((area) => ({ ...area, settings: area.settings.filter((each) => matches(each, area.title, search)) }))
    .filter(({ settings }) => settings.length);
}

/** Wie viele Einstellungen eines Bereichs von der Voreinstellung abweichen. */
export const changedIn = ({ settings }) => settings.filter(({ abweichend }) => abweichend).length;

/** Was in einem Feld steht, als Wert für den Server. */
export function valueOf({ art }, text) {
  if (art === "zahl") return /^\s*-?\d+\s*$/.test(text) ? Number(text) : text;
  if (art === "liste") return text.split("\n").map((line) => line.trim()).filter(Boolean);
  if (art === "ordner") return text.trim() || null;
  return text;
}

/** Umgekehrt: der Wert, wie er im Feld steht. */
export const fieldOf = ({ wert }) => (Array.isArray(wert) ? wert.join("\n") : `${wert ?? ""}`);
