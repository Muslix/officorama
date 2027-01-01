// Aufs Board holen, was in `AUFGABEN.md` und `BRETT.md` steht (Spec 3.13): was die Ansicht aus der Vorschau des Servers macht. Reine Logik; wie es
// aussieht, steht in `panels/moving.mjs`. Was wirklich geschieht, rechnet immer der Server aus.

import { calledOf, STAGES, titleOf } from "./kanban.mjs";
import { kindName } from "./knowledge.mjs";
import { list, text } from "./texts.mjs";
import { leaderOf } from "./starting.mjs";

/** Wohin ein Absatz außer zu einer Karte noch kann. So heißen die beiden auch in der Schnittstelle. */
export const STAYS = "datei";
export const IDEA = "idee";
/** So heißt der Anhang, von dem die Nachricht spricht. */
const SHEET = "AUFGABEN.md";
/** So viel vom Text eines Absatzes steht in einer Auswahl. */
const SHORT = 60;

/** Noch nichts geändert. `karten` je Kennung, `absaetze` je Absatz, genau wie sie der Server bekommt. */
export const NO_WISHES = { karten: {}, absaetze: {} };

/** @param {{spalte?: string, fuer?: string, braucht?: string}} change */
export const withCard = (wishes, id, change) => ({ ...wishes, karten: { ...wishes.karten, [id]: { ...wishes.karten[id], ...change } } });
export const withPassage = (wishes, id, target) => ({ ...wishes, absaetze: { ...wishes.absaetze, [id]: target } });

/** Neue Wünsche gelten nur für das, was es noch gibt: Steht in der Datei inzwischen etwas anderes, fällt weg, was dazu gehörte. */
export function known(wishes, { karten, fragen, bleibt }) {
  const items = [...karten, ...fragen];
  const cards = new Set(karten.map(({ kennung }) => kennung));
  const goals = new Set([STAYS, IDEA, ...items.map(({ kennung }) => kennung)]);
  const passages = new Set([...items.flatMap(({ absaetze }) => absaetze), ...bleibt].map(({ id }) => id));
  const kept = (all, fits) => Object.fromEntries(Object.entries(all).filter(fits));
  return {
    karten: kept(wishes.karten, ([id]) => cards.has(id)),
    absaetze: kept(wishes.absaetze, ([id, goal]) => passages.has(id) && goals.has(goal)),
  };
}

export const isSame = (one, other) => JSON.stringify(one) === JSON.stringify(other);

const row = (item, facts) => ({
  id: item.kennung,
  number: calledOf(item),
  title: item.titel,
  about: item.beschreibung,
  doubts: item.zweifel.map(({ text: words }) => words),
  passages: item.absaetze,
  isNew: item.neu,
  ...facts,
});

/**
 * Was ans Board kommt, wie es dort liegen wird: zuerst die Fragen, dann die Spalten. Leere fehlen.
 * @param {boolean} unclear nur, woran der Server zweifelt
 * @returns {{id: string, title: string, rows: object[]}[]}
 */
export function groups({ karten, fragen }, unclear = false) {
  const wanted = (rows) => (unclear ? rows.filter(({ doubts }) => doubts.length) : rows);
  const asked = fragen.map((each) => row(each, { facts: each.antworten.length ? text("moving.answers", { answers: each.antworten.join(" / ") }) : "" }));
  const all = [
    { id: "fragen", title: titleOf("fragen"), rows: asked },
    ...STAGES.map((id) => ({ id, title: titleOf(id), rows: karten.filter(({ spalte }) => spalte === id).map(cardRow) })),
  ];
  return all.map((each) => ({ ...each, rows: wanted(each.rows) })).filter(({ rows }) => rows.length);
}

function cardRow(card) {
  const facts = [card.hat ?? card.fuer, card.braucht && text("moving.needs", { needs: card.braucht })];
  return row(card, { facts: facts.filter(Boolean).join(" · "), card: { column: card.spalte, role: card.fuer ?? "", needs: card.braucht, doneWhen: card.fertig_wenn } });
}

export const doubtful = ({ karten, fragen }) => [...karten, ...fragen].filter(({ zweifel }) => zweifel.length).length;

/** Was aus den Dateien ans Board käme, in einem Satz. */
export function counted({ karten, fragen, wissen }) {
  const kinds = [["moving.cards", karten], ["moving.questions", fragen], ["moving.insights", wissen]];
  const found = kinds.filter(([, items]) => items.length).map(([key, items]) => text(key, { count: items.length }));
  return found.length ? text("moving.counted", { what: list(found) }) : text("moving.counted_none");
}

/** Was ins Wissen kommt, eine Zeile je Eintrag. Daran lässt sich hier nichts ändern, erst am Brett. */
export const learned = ({ wissen }) => wissen.map(({ art, titel }, at) => ({ id: `${at}`, kind: kindName(art), title: titel }));

/** Wohin ein Absatz kann, für eine Auswahl. */
export function targets({ karten, fragen }) {
  const items = [...fragen, ...karten].map((each) => ({ id: each.kennung, words: text("moving.to_item", { item: shortened(`${calledOf(each)} ${each.titel}`) }) }));
  return [{ id: STAYS, words: text("moving.to_file") }, { id: IDEA, words: text("moving.to_idea") }, ...items];
}

const shortened = (words) => (words.length > SHORT ? `${words.slice(0, SHORT - 1).trimEnd()}…` : words);

/** So heißt die Datei selbst. Unter ihr steht alles, das sagt nichts. */
const WHOLE = ["Aufgaben", "Tasks"]; // kein Text: Überschriften in der Datei.
/** Unter welchen Überschriften ein Absatz steht. */
export const under = ({ unter }) => (WHOLE.includes(unter[0]) ? unter.slice(1) : unter).join(" › ");

/** Wer noch arbeitet, liest vielleicht gerade die Datei, und wessen Zustand unbekannt ist, vielleicht auch. @returns {string} leer, wenn Ruhe ist */
export function busy({ personen }) {
  const those = (state) => personen.filter(({ zustand }) => zustand === state).map(({ name }) => text("founding.quoted", { name }));
  const [working, unknown] = [those("arbeitet"), those("unbekannt")];
  return [
    working.length && text("moving.busy", { count: working.length, names: list(working) }),
    unknown.length && text("moving.busy_unknown", { count: unknown.length, names: list(unknown) }),
  ].filter(Boolean).join(" ");
}

/** Ob am Board noch gar nichts hängt. Eines, das sich noch nie lesen ließ, ist nicht leer. */
export const isBlank = ({ board }) => Boolean(board) && ["fragen", ...STAGES].every((id) => !board[id]);

/**
 * Was nur in den Dateien steht. Zettel für sich zählen nur am leeren Board: Sonst bietet sie das schwarze Brett an.
 * @returns {{tasks: number, notes: number}}
 */
function waiting({ board }) {
  if (!board || board.umgestellt) return { tasks: 0, notes: 0 };
  return { tasks: board.nur_in_datei, notes: board.nur_in_datei || isBlank({ board }) ? board.noch_in_dateien : 0 };
}

const waits = (office) => Object.values(waiting(office)).some(Boolean);

/** Was in der Ansicht steht: die Vorschau (`there`), was danach zu tun ist (`after`) oder warum es nichts zu holen gibt. */
export function stageOf(office) {
  if (!office) return { stage: "none", why: text("view.no_office") };
  if (!office.board) return { stage: "none", why: text("kanban.unread") };
  if (office.board.umgestellt) return { stage: "after", why: "" };
  return waits(office) ? { stage: "there", why: "" } : { stage: "none", why: text("moving.nothing_left") };
}

/** Der Knopf über den Aufgaben. Leer, wo es nichts zu holen und nichts nachzuziehen gibt. */
export function invitation(office) {
  if (!office?.board) return "";
  const { tasks, notes } = waiting(office);
  if (tasks) return text("moving.open", { count: tasks });
  if (notes) return text("moving.open_notes", { count: notes });
  return office.board.datei_noch_alt ? text("moving.open_letter") : "";
}

/** Warum die Aufgabenwand leer ist, und was der Nutzer tun kann. Leer, solange etwas daran hängt. */
export function blankness(office) {
  if (!isBlank(office)) return "";
  const { tasks } = waiting(office);
  return tasks ? text("moving.blank_file", { count: tasks }) : text("moving.blank");
}

/** Je Büro öffnet sich das Angebot einmal von selbst. Danach findet es der Nutzer am Knopf über der Aufgabenwand. */
export class Offers {
  #kept;
  #made;

  /** @param {{value: string | null, set: (value: string) => void}} kept siehe `remembered` */
  constructor(kept) {
    this.#kept = kept;
    this.#made = new Set(kept.value?.split("\n").filter(Boolean));
  }

  /** Ob es sich jetzt öffnen soll. */
  isDue(office) {
    return Boolean(office) && waits(office) && !this.#made.has(office.id);
  }

  /** Er hat es gesehen, egal, wie es aufging. */
  made(office) {
    if (!office || !waits(office) || this.#made.has(office.id)) return;
    this.#made.add(office.id);
    this.#kept.set([...this.#made].join("\n"));
  }
}

/** Wohin eine Nachricht geht: ins Feld der Leitung oder in die Zwischenablage. */
export const pressOf = (office) => (leaderOf(office)?.steuerbar ? "lead" : "copy");

/** Die Nachricht und die Datei in einem, zum Einfügen von Hand. */
export const whole = ({ nachricht, datei }) => `${nachricht}\n\n===== ${SHEET} =====\n\n${datei}`; // kein Text: für die Leitung.

/** Die Datei als Anhang: Für das Nachrichtenfeld ist sie oft zu lang. */
export const enclosed = ({ datei }) => new File([datei], SHEET, { type: "text/markdown" });
