// Was vom letzten Meeting zu lesen ist und wann das nächste kommt, aus dem Stand abgeleitet. Reine Logik; wie es aussieht,
// steht in `panels/meeting.mjs`, wie es sich abspielt, in `room/meeting.mjs`.

import { meeting } from "./facts.mjs";
import { byLead } from "./ruling.mjs";
import { text as phrase } from "./texts.mjs";

const KINDS = { urteil: "meeting.verdict", zusammenfassung: "meeting.summary", rueckblick: "meeting.review", aenderung: "meeting.change" };

const titleOf = ({ nummer, datum }) => (datum ? phrase("meeting.numbered_on", { number: `${nummer}`, date: datum }) : phrase("meeting.numbered", { number: `${nummer}` }));

/**
 * Das letzte Meeting als Text; `null`, wenn es in diesem Büro noch keines gab.
 * @param {object[]} notices was gerade unter „Für dich“ steht
 */
export function minutes(office, notices = []) {
  const review = office?.team?.rueckblick;
  if (!review) return null;
  return {
    title: titleOf(review),
    decision: review.aenderung,
    /** Darüber ist noch nicht entschieden. */
    proposal: review.vorschlag ?? "",
    /** Wer über ihn entscheidet. */
    decides: phrase(notices.some(({ buero, regel }) => buero === office.id && regel && byLead(regel)) ? "ruling.lead_decides" : "meeting.proposed_hint"),
    conflicts: review.widersprueche ?? "",
    // Eine Rolle kann zweimal vorkommen: Die Leitung spricht oft erst als Rolle und am Ende noch einmal.
    speeches: review.beitraege.map(({ rolle, person, art, text }, index) => ({ id: `${index}`, role: rolle, person, kind: Object.hasOwn(KINDS, art) ? phrase(KINDS[art]) : "", text: text ?? phrase("meeting.nothing_new"), silent: text === null })),
  };
}

/** Was die Liste hinter „Meeting …“ sagt; `null` für ein Büro ohne Team. */
export function invitation(office) {
  if (!office?.team) return null;
  const { fertig_seit_rueckblick: done, rueckblick_ab: from, rueckblick: review } = office.team;
  // Nur nach einer Zahl von Aufgaben wird es von selbst Zeit; sonst entscheidet der Nutzer beim Feierabend.
  const advice = office.team.meeting;
  const counts = advice.rhythmus === "aufgaben";
  const due = counts && done >= from;
  const running = office.board?.meeting ?? null;
  return {
    label: meeting(office),
    due,
    next: !counts
      ? advice.grund
      : due
      ? phrase("meeting.ready", { count: done })
      : `${phrase("meeting.due_every", { count: from })} ${done ? phrase("meeting.so_far", { count: done }) : phrase("meeting.so_far_none")}`,
    last: review ? titleOf(review) : null,
    playable: Boolean(review?.beitraege.length),
    /** Der Prüfer wertet gerade aus. */
    running: running && phrase("meeting.running", { number: `${running.nummer}` }),
    callable: !running,
  };
}

/** Was in der Leiste steht, während das Meeting läuft. `status` kommt aus `room/meeting.mjs`. */
export function progress({ number, turn, turns, role, paused }) {
  const title = phrase("meeting.numbered", { number: `${number}` });
  if (paused) return { title, text: turn ? phrase("meeting.paused_at", { turn, turns }) : phrase("meeting.pause") };
  return { title, text: turn ? phrase("meeting.speaks", { role, turn, turns }) : phrase("meeting.gathering") };
}

/** Das Ende als letztes Ereignis unter dem Raum. */
export function outcome({ aenderung, vorschlag }) {
  if (vorschlag) return phrase("meeting.over_proposing", { change: vorschlag });
  return aenderung ? phrase("meeting.over_with", { change: aenderung }) : phrase("meeting.over");
}
