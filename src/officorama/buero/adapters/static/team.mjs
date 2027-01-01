// Was auf Aufgabenwand, schwarzem Brett und an den Testrechnern steht, aus dem Stand abgeleitet. Reine Logik; wie es
// aussieht, steht in `panels/boards.mjs` und `room/signs.mjs`.

import { text as phrase } from "./texts.mjs";

/** Wie oft eine Karte vom Prüfen zurückkam und wie oft sie schon fertig war und wieder geöffnet wurde. */
export function again({ wieder_offen: reopened, war_fertig: done }) {
  const back = reopened - done;
  return [back > 0 && phrase("tasks.sent_back", { count: back }), done > 0 && phrase("tasks.again", { count: done })].filter(Boolean).join(" · ");
}

/** Was im letzten Rückblick beschlossen wurde, als Karte für das schwarze Brett; `null`, solange keiner etwas beschloss. */
export function decisionNote(office) {
  const review = office?.team?.rueckblick;
  if (!review?.aenderung) return null;
  const speech = review.beitraege.find(({ art }) => art === "aenderung");
  return {
    id: `aenderung:${review.nummer}`, decision: true, title: review.aenderung, who: speech?.rolle ?? "", person: speech?.person ?? null, date: review.datum,
    lines: [{ label: phrase("board.since"), text: phrase("board.review", { number: `${review.nummer}` }) }],
  };
}

/** Worauf der Nutzer in diesem Büro noch nicht geantwortet hat. */
export const countOfQuestions = ({ board }) => board?.fragen ?? 0;

/** „2 Fragen an dich“; leer, wenn keine offen ist. */
export function openQuestions(office) {
  const count = countOfQuestions(office);
  return count ? phrase("tasks.open_questions", { count }) : "";
}

/** Wer an welchem Testrechner ist. Ohne Godot-Plätze gibt es keine. */
export function testPlaces({ godot, personen }) {
  return godot.map(({ platz, person }) => ({
    number: platz, free: person === null, person: personen.find(({ id }) => id === person) ?? null,
    text: person === null ? phrase("person.free") : (personen.find(({ id }) => id === person)?.name ?? phrase("testing.taken")),
  }));
}

const QUEUES = {
  ein_platz: "testing.queue",
  beide_plaetze: "testing.queue_both",
};

/** Ob jemand ansteht. Wer es ist, steht nirgends (Spec 3.6). */
export const testQueue = ({ godot, godot_schlange: queue }) => (godot.length && Object.hasOwn(QUEUES, queue) ? phrase(QUEUES[queue]) : "");
