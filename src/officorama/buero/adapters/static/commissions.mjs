// Aufträge am Board (Spec 2 und 3.9): was der Nutzer in Auftrag gab, wie weit es ist und wo er selbst dran ist. Reine Logik.

import { titleOf } from "./kanban.mjs";
import { text } from "./texts.mjs";

/** Was in der Zeile eines Auftrags steht. */
function stateOf({ stand, fertig, karten, aufgeteilt }) {
  if (stand === "neu") return text("commissions.new");
  const state = karten.length
    ? text(stand === "fertig" ? "commissions.done" : "commissions.running", { done: fertig, count: karten.length })
    : text("commissions.no_cards_left");
  return aufgeteilt === null ? text("commissions.splitting", { state }) : state;
}

/** Womit er verschwindet. Solange Karten daraus laufen, gibt es nichts abzulegen: Sie gehen weiter. */
function wayOut({ stand, karten }) {
  if (stand === "fertig") return "commissions.put_away";
  return karten.length ? null : "commissions.withdraw";
}

/**
 * Die Aufträge eines Büros. Zuerst, wo der Nutzer dran ist, dann was läuft, zuletzt das Fertige; darin das Neueste zuerst.
 * @param {object | null} kanban das Board, wie es der Server liefert
 */
export function commissionsOf(kanban) {
  const cards = new Map((kanban?.karten ?? []).map((card) => [card.nummer, card]));
  const questions = new Map((kanban?.fragen ?? []).map((question) => [question.nummer, question]));
  const rows = (kanban?.auftraege ?? []).map((each) => ({
    id: String(each.nummer),
    number: each.nummer,
    title: each.text.split("\n", 1)[0],
    words: each.text,
    state: stateOf(each),
    /** Welcher Wunsch welche Karte ist, in den Worten der Leitung. */
    report: each.aufgeteilt === null ? "" : text("commissions.report", { words: each.aufgeteilt }),
    kind: each.wartet_auf_dich.length ? "yours" : each.stand,
    cards: each.karten.filter((nr) => cards.has(nr)).map((nr) => {
      const { titel, spalte } = cards.get(nr);
      return { id: String(nr), number: nr, title: titel, column: titleOf(spalte), done: spalte === "fertig" };
    }),
    waits: each.wartet_auf_dich.map((nr) => {
      const question = questions.get(nr) ?? null;
      return { id: String(nr), number: nr, question, words: text(question ? "commissions.question" : "commissions.idea", { number: String(nr) }) };
    }),
    putAway: wayOut(each),
  }));
  const order = ["yours", "neu", "laeuft", "fertig"];
  return rows.toSorted((one, other) => order.indexOf(one.kind) - order.indexOf(other.kind) || other.number - one.number);
}

const TOLD = { benachrichtigt: "commissions.lead_knows", keine: "commissions.no_lead", nicht_erreicht: "commissions.lead_not_reached" };

/** Was nach dem Abschicken dasteht. @param {string} told ob die Leitung davon weiß */
export const sentLine = ({ nummer }, told) => text(TOLD[told], { number: String(nummer) });

/** Was nach dem Zurückziehen oder Ablegen dasteht. */
export function awayLine({ nummer, stand }, told) {
  const said = text(stand === "fertig" ? "commissions.gone" : "commissions.withdrawn", { number: String(nummer) });
  return told === "nicht_erreicht" ? `${said} ${text("ideas.lead_not_reached")}` : said;
}
