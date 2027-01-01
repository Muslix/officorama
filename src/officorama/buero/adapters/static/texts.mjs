// Texte in zwei Sprachen (ADR 0024). Sie stehen in `texts/`, hier wird daraus ein Satz. Ein Text kommt nie als HTML auf die Seite.

import de from "./texts/de.json" with { type: "json" };
import en from "./texts/en.json" with { type: "json" };

/** In dieser Sprache entstehen die Texte. Sie steht da, wo eine Übersetzung fehlt. */
const FIRST = "de";
/** Englisch in britischer Schreibweise. */
const LOCALES = { de: "de-DE", en: "en-GB" };
const PLACEHOLDER = /\{(\w+)\}/g;
const UNKNOWN = "–";

/** Einmal je Sprache und Art gebaut: Ein Stand braucht Dutzende, und das zweimal je Sekunde. */
const formats = new Map();
function formatter(kind, locale, options) {
  const id = JSON.stringify([kind.name, locale, options]);
  if (!formats.has(id)) formats.set(id, new kind(locale, options));
  return formats.get(id);
}

/** Ein Katalog hat je Schlüssel einen Text oder, mit Mehrzahl, einen für `one` und einen für `other`. */
export class Speaker {
  #catalogues;
  language = FIRST;

  constructor(catalogues) {
    this.#catalogues = catalogues;
  }

  /**
   * @param {string} key steht im Code immer ausgeschrieben, sonst hält ihn die Prüfung für unbenutzt
   * @param {Record<string, string | number>} [values] für die Platzhalter; `count` entscheidet über Einzahl und Mehrzahl
   * @param {"de" | "en"} [wanted] in welcher Sprache, wenn nicht in der der Oberfläche
   */
  text(key, values = {}, wanted = this.language) {
    for (const language of new Set([wanted, FIRST])) {
      const template = this.#template(language, key, values.count);
      if (template === undefined) continue;
      const missing = [...template.matchAll(PLACEHOLDER)].some(([, name]) => !Object.hasOwn(values, name));
      if (!missing || language === FIRST) return template.replace(PLACEHOLDER, (_, name) => (Object.hasOwn(values, name) ? this.#written(values[name], language) : UNKNOWN));
    }
    console.error(`Im Katalog fehlt ${key}`); // kein Text: Das steht nur in der Konsole.
    return "";
  }

  number(value, options = {}, language = this.language) {
    return formatter(Intl.NumberFormat, LOCALES[language], options).format(value);
  }

  /** @param {Date} date gelesen als UTC, siehe `wall` in `amounts.mjs` */
  date(date, options) {
    return formatter(Intl.DateTimeFormat, LOCALES[this.language], { ...options, timeZone: "UTC" }).format(date);
  }

  /** „Kai, Mia und Tom“ */
  list(names, language = this.language) {
    return formatter(Intl.ListFormat, LOCALES[language], { type: "conjunction" }).format(names);
  }

  /** „Kai, Mia oder Tom“ */
  either(names) {
    return formatter(Intl.ListFormat, LOCALES[this.language], { type: "disjunction" }).format(names);
  }

  compare(one, other) {
    return one.localeCompare(other, LOCALES[this.language]);
  }

  #template(language, key, count) {
    const catalogue = this.#catalogues[language];
    if (!Object.hasOwn(catalogue, key)) return undefined;
    const entry = catalogue[key];
    return typeof entry === "string" ? entry : entry[formatter(Intl.PluralRules, LOCALES[language]).select(count)];
  }

  #written = (value, language) => (typeof value === "number" ? this.number(value, {}, language) : value);
}

const page = new Speaker({ de, en });

/** In einem Modul nie schon beim Laden aufrufen: Der Text bliebe beim Umschalten stehen. */
export const text = (key, values) => page.text(key, values);
/** Was in das Projekt geht, in Dateien und an Sitzungen, steht in der Sprache des Büros (ADR 0061). @param {{sprache: "de" | "en"}} office */
export const textFor = ({ sprache = FIRST }, key, values) => page.text(key, values, sprache);
export const number = (value, options) => page.number(value, options);
export const numberFor = ({ sprache = FIRST }, value) => page.number(value, {}, sprache);
export const date = (value, options) => page.date(value, options);
export const list = (names) => page.list(names);
export const either = (names) => page.either(names);
export const listFor = ({ sprache = FIRST }, names) => page.list(names, sprache);
export const compare = (one, other) => page.compare(one, other);
export const language = () => page.language;
export function speak(next) {
  if (Object.hasOwn(LOCALES, next)) page.language = next;
}
