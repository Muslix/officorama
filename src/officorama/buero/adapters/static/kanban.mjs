// Das Board (Spec 2 und 3.9), aus dem abgeleitet, was der Server liefert: Spalten, Filter, wohin eine Karte darf und wer neben ihr liegt.
// Reine Logik; wie es aussieht, steht in `panels/kanban.mjs`. Was wirklich gilt, entscheidet immer der Server.

import { moment, wall } from "./amounts.mjs";
import { needsLine } from "./dispatch.mjs";
import { isExaminer, sameRole } from "./roles.mjs";
import { list, text } from "./texts.mjs";

/** Durch diese Spalten geht eine Karte, von links nach rechts. Davor stehen die Fragen. */
export const STAGES = ["ideen", "als_naechstes", "in_arbeit", "pruefen", "fertig"];
export const COLUMNS = ["fragen", ...STAGES];
const TITLES = {
  fragen: "kanban.questions", ideen: "kanban.ideas", als_naechstes: "kanban.next", in_arbeit: "kanban.running", pruefen: "kanban.checking", fertig: "kanban.done",
};
const EMPTY = {
  fragen: "kanban.no_questions", ideen: "kanban.no_ideas", als_naechstes: "kanban.no_next", in_arbeit: "kanban.no_running", pruefen: "kanban.no_checking", fertig: "kanban.no_done",
};
/** Das Dringendste zuerst, wie der Server sie nennt. */
export const PRIORITIES = ["dringend", "hoch", "normal", "niedrig"];
const URGENCY = { dringend: "kanban.urgent", hoch: "kanban.high", normal: "kanban.normal", niedrig: "kanban.low" };
/** Immer nur ein Schritt (Spec 3.9). */
const STEPS = { ideen: ["als_naechstes"], als_naechstes: ["ideen", "in_arbeit"], in_arbeit: ["als_naechstes", "pruefen"], pruefen: ["als_naechstes", "fertig"], fertig: ["als_naechstes"] };
/** So heißt der Nutzer am Board. */
const YOU = "du";

export const titleOf = (column) => text(TITLES[column]);
export const emptyOf = (column) => text(EMPTY[column]);
export const urgencyOf = (priority) => text(URGENCY[priority]);
/** Wie jemand heißt, der am Board etwas getan hat. */
export const nameOf = ({ id, name }) => (id === YOU ? text("person.you") : name);
export const isYou = (id) => id === YOU;
/** Die Nummer, und wie sie in `AUFGABEN.md` hieß, wenn sie dort anders war: „23 (5a)“. */
export const calledOf = ({ nummer, bisher }) => (bisher ? `${nummer} (${bisher})` : String(nummer));

const WAYS = { wartet: "kanban.answer_waits", unterwegs: "kanban.answer_underway", zugestellt: "kanban.answer_delivered", nicht_zustellbar: "kanban.answer_blocked", nur_am_board: "kanban.answer_stays" };

/** Wohin die Antwort geht oder wo sie jetzt ist (Spec 8). Leer bei Antworten von früher: Damals merkte es sich niemand. */
export function wayOf({ antwort, geht_an, zustellung }, now) {
  if (antwort === null) return text("kanban.answer_goes_to", { who: geht_an });
  if (!zustellung) return "";
  const { stand, an, zeit } = zustellung;
  return text(WAYS[stand], { who: an, time: zeit ? moment(zeit, now) : "" });
}

/** Die Übergabe, die gilt: die neueste. `undefined`, wenn noch niemand eine geschrieben hat. */
export const handoverOf = ({ verlauf }) => verlauf.findLast(({ was }) => was === "uebergabe");

/** Was zuletzt dazu gesagt wurde, dass sie hier liegt: beim Abgeben zum Prüfen, sonst warum sie zurückkam. Ließ sie sich seitdem nicht zusammenführen, sagt `returnedOf`, warum. @returns {object | undefined} ihr Eintrag im Verlauf */
export const arrivalOf = ({ spalte, verlauf }) => {
  const deeds = ["pruefen", "fertig"].includes(spalte) ? ["zum_pruefen"] : ["zurueckgegeben", "wieder_offen", "nicht_zusammengefuehrt"];
  const last = verlauf.findLast(({ was }) => deeds.includes(was));
  return last?.was === "nicht_zusammengefuehrt" ? undefined : last;
};

const LANDING = ["gut", "wieder_offen", "nicht_zusammengefuehrt", "erneut_pruefen", "zusammengefuehrt"];

/** Warum das Büro sie nicht zusammenführte, solange danach niemand anders darüber entschied. */
export function returnedOf({ verlauf }) {
  const last = verlauf.findLast(({ was }) => LANDING.includes(was));
  return ["nicht_zusammengefuehrt", "erneut_pruefen"].includes(last?.was) ? last : undefined;
}

/** Wohin sie von hier aus kann, von links nach rechts. */
export const stepsFrom = (column) => STEPS[column];

/** „Wieder offen“ sagt immer, warum. */
export const needsReason = (from, to) => to === "als_naechstes" && (from === "pruefen" || from === "fertig");

/** In welche Spalte sie nach links (-1) oder rechts (1) geht; `null`, wenn dort keine ist. */
export function towards(column, direction) {
  const place = STAGES.indexOf(column);
  return STEPS[column].find((each) => Math.sign(STAGES.indexOf(each) - place) === direction) ?? null;
}

/**
 * Warum eine Karte nicht in diese Spalte kann, als Satz; `null`, wenn von hier aus nichts dagegen spricht. So sagt es das Board schon beim Ziehen.
 * Was erst beim Loslassen auffällt, etwa dass sie gerade jemand nahm, sagt der Server.
 */
export function refusal({ nummer, spalte, wartet_auf, nur_bei }, column, office) {
  if (column === "fragen") return text("kanban.no_place_for_cards");
  if (column === spalte) return column === "fertig" ? text("kanban.done_keeps_order") : null;
  if (!STEPS[spalte].includes(column)) {
    return text("kanban.one_step", { number: String(nummer), column: titleOf(spalte), targets: list(STEPS[spalte].map((each) => text("kanban.quoted", { words: titleOf(each) }))) });
  }
  if (column === "in_arbeit" && wartet_auf.length) return text("kanban.still_waits", { number: String(nummer), needs: needsLine(wartet_auf, office, nur_bei) });
  return null;
}

/**
 * Warum sie nicht an einen anderen Platz derselben Spalte kann, solange dort eine Nummer oben steht, die woanders liegt: Ihre Nachbarn sind dann nicht die,
 * die der Nutzer sieht. @param {{id: string, reordered: boolean}} column
 */
export const unsortable = ({ spalte }, { id, reordered }) => (reordered && spalte === id ? text("kanban.order_after_search") : null);

/** Wem sie gehört, danach hat sie ihre Farbe: wer sie hat, wer sie gebaut hat, sonst für wen sie ist. */
export function ownerOf({ spalte, hat, gebaut_von, fuer }) {
  const actor = hat ?? (spalte === "pruefen" || spalte === "fertig" ? gebaut_von.at(-1) : null);
  if (actor) return { id: actor.id, name: nameOf(actor), role: actor.rolle ?? "" };
  return fuer && { id: fuer.person, name: fuer.name, role: fuer.person ? "" : fuer.name };
}

/** Alle, die mit einer Karte zu tun haben. */
const around = ({ hat, gebaut_von, fuer }) => [
  ...[...(hat ? [hat] : []), ...gebaut_von].map(({ id, name, rolle }) => ({ id, name: nameOf({ id, name }), role: rolle ?? "" })),
  ...(fuer ? [{ id: fuer.person, name: fuer.name, role: fuer.person ? "" : fuer.name }] : []),
];
const asker = ({ von }) => [{ id: von.id, name: nameOf(von), role: von.rolle ?? "" }];

export const NO_FILTER = { person: "", role: "", words: "" };
export const isFiltered = ({ person, role, words }) => Boolean(person || role || words.trim());

/** Die einzelnen Suchwörter. „#12“ meint die Nummer 12, wie beim Server (`searching.py`). */
export const lookedFor = (words) => words.toLowerCase().trim().split(/\s+/).map((word) => word.replace(/^#(?=\d+$)/, ""));

/** @param {boolean} elsewhere ob der Server die Wörter anderswo an der Karte fand */
function matches({ person, role, words }, people, content, elsewhere = false) {
  if (person && !people.some(({ id }) => id === person)) return false;
  if (role && !people.some((each) => each.role && sameRole(each.role, role))) return false;
  const known = content.toLowerCase();
  return elsewhere || lookedFor(words).every((word) => known.includes(word));
}

/** Sucht der Nutzer nur eine Zahl, steht das mit genau dieser Nummer oben, alles andere danach wie immer. */
function numberFirst(entries, { words }) {
  const [word, ...more] = lookedFor(words);
  if (more.length || !/^\d+$/.test(word)) return entries;
  const isIt = ({ card, question }) => (card ?? question).nummer === Number(word);
  return entries.toSorted((one, other) => isIt(other) - isIt(one));
}

/** Kennung einer Karte oder Frage über alle Büros hinweg. */
export const keyOf = (office, number) => `${office}:${number}`;

/**
 * Die Spalten mit allem, was hineingehört. Von den Fragen nur die offenen und die, an denen der Nutzer noch schreibt.
 * @param {object[]} offices Büros aus dem Stand, je mit `kanban`
 * @param {{person: string, role: string, words: string}} filter
 * @param {(key: string) => boolean} writing ob der Nutzer dazu gerade eine eigene Antwort schreibt
 * @param {Map<string, object[]>} hits was der Server zu denselben Wörtern fand, je Karte die Fundstellen (`searching.mjs`)
 * @returns {{id: string, entries: {id: string, office: object, card?: object, question?: object, places?: object[]}[], reordered: boolean}[]} `reordered`:
 *   Sie steht nicht so da, wie sie wirklich liegt
 */
export function columnsOf(offices, filter, writing = () => false, hits = new Map()) {
  const found = new Map(COLUMNS.map((id) => [id, []]));
  for (const office of offices) {
    for (const question of office.kanban?.fragen ?? []) {
      const id = keyOf(office.id, question.nummer);
      if (question.antwort !== null && !writing(id)) continue;
      if (matches(filter, asker(question), [calledOf(question), question.frage, question.hintergrund, ...question.antworten].join("\n"))) found.get("fragen").push({ id, office, question });
    }
    for (const card of office.kanban?.karten ?? []) {
      const id = keyOf(office.id, card.nummer);
      const places = hits.get(id);
      if (matches(filter, around(card), `${calledOf(card)} ${card.titel} ${card.fertig_wenn}`, Boolean(places))) found.get(card.spalte).push({ id, office, card, places: places ?? [] });
    }
  }
  return [...found].map(([id, entries]) => {
    const shown = numberFirst(entries, filter);
    return { id, entries: shown, reordered: shown.some((entry, index) => entry !== entries[index]) };
  });
}

/** Wer im Filter zur Wahl steht: alle, die am Board vorkommen oder im Büro sind. */
export function choicesOf(offices) {
  const people = new Map();
  const roles = [];
  const note = ({ id, name, role }) => {
    if (id && !people.has(id)) people.set(id, name);
    if (role && !roles.some((known) => sameRole(known, role))) roles.push(role);
  };
  for (const { personen, kanban } of offices) {
    // Zuerst, wer da ist: Seinen Namen kennt das Büro am besten.
    for (const { id, name, rolle } of personen) note({ id, name, role: rolle ?? "" });
    for (const card of kanban?.karten ?? []) around(card).forEach(note);
    for (const question of kanban?.fragen ?? []) asker(question).forEach(note);
  }
  const byName = (one, other) => one.localeCompare(other, "de");
  return {
    people: [...people].map(([id, name]) => ({ id, name })).toSorted((one, other) => byName(one.name, other.name)),
    roles: roles.toSorted(byName),
  };
}

/** Für wen eine Karte dieses Büros sein kann: seine Rollen und alle am Board, und wer da ist oder sie schon hat. Nie der Prüfer. */
export function receiversOf(office, card = null) {
  const { people, roles } = choicesOf([office]);
  const here = new Map(office.personen.map(({ id, rolle }) => [id, rolle]));
  return {
    roles: [...new Set([...office.rollen.map(({ name }) => name), ...roles])].filter((name) => !isExaminer(name)),
    people: people.filter(({ id }) => (here.has(id) && !isExaminer(here.get(id))) || id === card?.fuer?.person),
  };
}

/**
 * Zwischen welche Karten desselben Büros sie kommt, wenn sie in der Spalte an der Stelle `index` liegen soll. Beide zu nennen heißt: Geht eine inzwischen
 * woandershin, gilt die andere.
 * @param {{office: object, card: object}[]} entries was in der Spalte zu sehen ist, ohne die Karte selbst
 */
export function spotAt(entries, office, index) {
  const own = ({ office: place }) => place.id === office;
  const [above, below] = [entries.slice(0, index).findLast(own), entries.slice(index).find(own)];
  return { nach: above?.card.nummer ?? null, vor: below?.card.nummer ?? null };
}

/** Wo sie eine Stelle weiter oben (-1) oder unten (1) läge; `null`, wenn sie dort schon am Rand ist. */
export function shifted(entries, id, direction) {
  const at = entries.findIndex((entry) => entry.id === id);
  const others = entries.filter((entry) => entry.id !== id);
  const { office } = entries[at];
  // Karten anderer Büros zählen dabei nicht, sonst rückte sie, ohne dass sich etwas ändert.
  const next = direction < 0 ? others.slice(0, at).findLastIndex((entry) => entry.office.id === office.id) : others.findIndex((entry, index) => index >= at && entry.office.id === office.id);
  return next < 0 ? null : spotAt(others, office.id, direction < 0 ? next : next + 1);
}

const ARROWS = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };

/** @returns {[number, number] | null} Spalten nach rechts und Karten nach unten */
export const arrow = (key) => ARROWS[key] ?? null;

/** Welche Karte mit einer Pfeiltaste als Nächstes dran ist; seitwärts möglichst auf derselben Höhe. `null`: dort ist keine. */
export function beside(columns, id, [across, down]) {
  const from = columns.findIndex(({ entries }) => entries.some((entry) => entry.id === id));
  if (from < 0) return null;
  const at = columns[from].entries.findIndex((entry) => entry.id === id);
  if (down) return columns[from].entries[at + down]?.id ?? null;
  for (let next = from + across; columns[next]; next += across) {
    const { entries } = columns[next];
    if (entries.length) return entries[Math.min(at, entries.length - 1)].id;
  }
  return null;
}

const HOUR = 60 * 60_000;
const LATELY = 5;

/**
 * Fragen, bei denen der Nutzer noch sehen will, wo seine Antwort ist: alle, die noch niemand hat, und die der letzten Stunde. Die neueste zuerst.
 * @returns {{id: string, office: object, question: object}[]}
 */
export function answeredOf(offices, filter, now) {
  const found = offices.flatMap((office) => (office.kanban?.fragen ?? []).map((question) => ({ id: `beantwortet:${keyOf(office.id, question.nummer)}`, office, question })));
  const wanted = found.filter(({ question }) => {
    if (question.antwort === null || !question.zustellung || !matches(filter, asker(question), `${calledOf(question)} ${question.frage} ${question.antwort}`)) return false;
    return ["wartet", "nicht_zustellbar"].includes(question.zustellung.stand) || wall(now) - wall(question.beantwortet) < HOUR;
  });
  const newest = wanted.toSorted((one, other) => wall(other.question.beantwortet) - wall(one.question.beantwortet));
  return numberFirst(newest, filter).slice(0, LATELY);
}

/** Was an der Aufgabenwand im Raum hängt, wenn das Büro ein Board hat; sonst `null`. */
export function wallOf({ board, kanban }) {
  if (!board) return null;
  const pins = columnsOf([{ id: "", kanban }], NO_FILTER).map(({ id: column, entries }) => [
    column,
    entries.map(({ card, question }) => {
      if (question) return { key: `frage:${question.nummer}`, column, who: "", person: null };
      const owner = ownerOf(card);
      return { key: `karte:${card.nummer}`, column, who: owner?.role ?? "", person: owner?.id ?? null };
    }),
  ]);
  return new Map(pins);
}

/** Die Texte, die der Nutzer an einer Karte ändern kann, so wie sie in den Feldern stehen. */
const FIELDS = ["titel", "beschreibung", "fertig_wenn", "nutzen", "aufwand", "erster_schritt", "dateien", "braucht", "nur_bei"];
/** Je Zeile eine Frage und eine Antwort, die freigibt: „12: Ja“. */
const gatesIn = (gates = []) => gates.flatMap(({ nummer, antworten }) => antworten.map((each) => `${nummer}: ${each}`)).join("\n");
/** Zurück in den Aufbau der Schnittstelle, je Frage alle Antworten. */
export function gatesOf(words) {
  const found = new Map();
  for (const line of linesOf(words)) {
    const at = line.indexOf(": ");
    const number = Number(line.slice(0, at));
    found.set(number, [...(found.get(number) ?? []), line.slice(at + 2)]);
  }
  return [...found].map(([nummer, antworten]) => ({ nummer, antworten }));
}

/** Wählt eine Antwort, die freigibt, oder nimmt sie weg. @returns {string} was danach im Feld steht */
export function gated(words, number, answer, wanted) {
  const line = `${number}: ${answer}`;
  const others = linesOf(words).filter((each) => each !== line);
  return (wanted ? [...others, line] : others).join("\n");
}

/** Zu welchen Fragen unter „Braucht“ sich sagen lässt, welche Antwort freigibt. @param {{braucht: string}} values was in den Feldern steht */
export function gateChoices({ braucht }, { kanban }) {
  const needed = numbersOf(braucht);
  return (kanban?.fragen ?? []).filter(({ nummer, antworten }) => antworten.length && needed.includes(nummer)).map(({ nummer, frage, antworten }) => ({ nummer, frage, antworten }));
}

/** Nummern stehen in einer einzigen Zeile, und dort wirft der Browser jeden Umbruch weg: Aus 1 und 2 würde 12. */
const inField = (card, name) => ({ nur_bei: () => gatesIn(card.nur_bei), dateien: () => card.dateien.join("\n"), braucht: () => card.braucht.join(", "), aufwand: () => card.aufwand ?? "" })[name]?.() ?? card[name];
const linesOf = (words) => words.split("\n").map((line) => line.trim()).filter(Boolean);
/** „12, 13“, „12 13“ oder je Zeile eine: Es sind immer dieselben Nummern. */
const numbersOf = (words) => [...new Set((words.match(/\d+/g) ?? []).map(Number))];

/**
 * Was der Nutzer an einer Karte ändert. Ändert sie inzwischen jemand anderes, bleibt sein Text stehen, und was er nicht angefasst hat, folgt.
 */
export class Draft {
  #base;

  constructor(card) {
    this.#base = card;
    this.values = Object.fromEntries(FIELDS.map((name) => [name, inField(card, name)]));
  }

  #touched = (name) => this.values[name] !== inField(this.#base, name);

  /** Was abzuschicken ist; `null`, wenn alles noch so dasteht. */
  changes() {
    const mine = FIELDS.filter(this.#touched);
    if (!mine.length) return null;
    const { values } = this;
    const sent = { ...values, dateien: linesOf(values.dateien), braucht: numbersOf(values.braucht), nur_bei: gatesOf(values.nur_bei) };
    return { fassung: this.#base.fassung, ...Object.fromEntries(mine.map((name) => [name, sent[name]])) };
  }

  /**
   * Von jetzt an gilt eine neuere Fassung.
   * @returns {{name: string, text: string}[]} was beide geändert haben und wie es jetzt dasteht: Das muss der Nutzer sehen, bevor er es überschreibt
   */
  rebase(card) {
    const clashes = [];
    for (const name of FIELDS) {
      const now = inField(card, name);
      if (!this.#touched(name)) this.values[name] = now;
      else if (now !== inField(this.#base, name) && now !== this.values[name]) clashes.push({ name, text: now });
    }
    this.#base = card;
    return clashes;
  }

  /**
   * Der Server hat es angenommen. Was der Nutzer inzwischen weitergeschrieben hat, bleibt als neuer Entwurf stehen.
   * @param {object} card wie sie jetzt ist
   * @param {Record<string, string>} sent was in den Feldern stand, als es hinausging
   * @returns {boolean} ob noch etwas übrig ist
   */
  saved(card, sent) {
    for (const name of FIELDS) if (this.values[name] === sent[name]) this.values[name] = inField(card, name);
    this.#base = card;
    return this.changes() !== null;
  }
}

/**
 * Die Boards, wie die Seite sie zuletzt geholt hat. Im Stand steht nur, wie viele Karten wo liegen und welche Änderung die letzte war.
 */
export class KnownBoards {
  #known = new Map();
  /** Wo gerade eine Frage an den Server läuft, ob danach gleich noch eine nötig ist und wann alles da ist. */
  #asking = new Map();
  /** Welche Änderung der Stand je Büro zuletzt nannte, und welche, als die Frage hinausging, deren Antwort gilt. */
  #told = new Map();
  #askedAt = new Map();
  #load;
  #changed;

  /**
   * @param {(office: string) => Promise<{answer: object | null, trouble: string | null}>} load
   * @param {() => void} changed ein Board ist neu da
   */
  constructor(load, changed) {
    this.#load = load;
    this.#changed = changed;
  }

  /** Der Stand, in dem jedes Büro mit Board auch seine Karten hat (`kanban`). Bis sie zum ersten Mal da sind, ist es `null`. Was fehlt, holt es. */
  enrich(state) {
    return {
      ...state,
      bueros: state.bueros.map((office) => {
        if (!office.board) return office;
        const known = this.#known.get(office.id) ?? null;
        const { aenderung } = office.board;
        this.#told.set(office.id, aenderung);
        // Eine Antwort ist oft neuer als der Stand. Solange der dasselbe sagt wie bei der Frage, brächte noch eine nichts.
        const news = known?.aenderung !== aenderung && this.#askedAt.get(office.id) !== aenderung;
        if (news && !this.#asking.has(office.id)) this.refresh(office.id);
        return { ...office, kanban: known };
      }),
    };
  }

  /** Holt ein Board, auch wenn der Stand noch nichts Neues meldet: Der Nutzer hat selbst eben etwas geändert. Fertig ist es erst, wenn das Neue da ist. */
  refresh(office) {
    const running = this.#asking.get(office);
    if (running) {
      running.again = true;
      return running.done;
    }
    const asking = { again: false, done: null };
    this.#asking.set(office, asking);
    asking.done = this.#fetch(office, asking);
    return asking.done;
  }

  async #fetch(office, asking) {
    do {
      asking.again = false;
      const told = this.#told.get(office);
      const { answer } = await this.#load(office);
      if (answer) {
        this.#known.set(office, answer);
        this.#askedAt.set(office, told);
      }
      // Vor dem Melden: Kam unterwegs ein neuerer Stand, fragt `enrich` dabei gleich noch einmal. Sonst täte das erst der nächste Stand.
      if (!asking.again) this.#asking.delete(office);
      // Klappt es nicht, bleibt das Alte stehen. Der nächste Stand versucht es wieder.
      if (answer) this.#changed();
    } while (asking.again);
  }
}
