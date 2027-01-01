// Feierabend: wer Bescheid bekommt, wie weit jeder ist und wer den Abend aufhält (Spec 8). Reine Logik.
// Was bei wem noch fehlt, schickt der Server als ganze Sätze.

import { isLead } from "./roles.mjs";
import { text, textFor } from "./texts.mjs";

/** So viele Minuten gibt der Nutzer allen; dieselben Grenzen hat der Server. */
export const [LEAST, USUAL, MOST] = [5, 30, 240];

const here = (office) => office.personen.filter(({ zustand }) => zustand !== "weg");
const isLeader = ({ rolle }) => isLead(rolle);

/** Frei, alles gesichert, und eine Übergabe gibt es auch: Niemand muss sie wecken. */
const isDone = ({ heimweg }) => heimweg.fehlt.length === 0 && heimweg.unklar.length === 0 && heimweg.uebergabe;

export const isRunning = (office) => Boolean(office?.feierabend);

/** Wie der Knopf oben heißt; leer, wo es nichts zu beenden gibt. */
export function barWords(office) {
  if (!office) return "";
  if (!isRunning(office)) return here(office).length ? text("evening.title") : "";
  const those = office.personen.filter(({ heimweg }) => heimweg?.stufe && heimweg.stufe !== "ohne");
  const done = those.filter(({ heimweg }) => ["fertig", "geht", "zu_hause"].includes(heimweg.stufe)).length;
  if (office.feierabend.vorbei) return text(here(office).length ? "evening.bar_over_some" : "evening.bar_over");
  return text("evening.bar_running", { done, count: those.length });
}

/**
 * Wer da ist, vor dem Feierabend.
 * @param {Set<string>} off wen der Nutzer abgewählt hat
 * @returns `reached`: kann es vom Büro hören. `foreign`: Nur der Nutzer kann es ihm sagen
 */
export function audience(office, off) {
  const people = here(office);
  const rows = people.filter(({ steuerbar }) => steuerbar).map((person) => ({
    id: person.id, name: person.name, ticked: !off.has(person.id), leads: isLeader(person),
    about: isDone(person) ? text("evening.already_done") : person.satz || text("evening.is_free"),
  }));
  return { reached: rows, foreign: people.filter(({ steuerbar }) => !steuerbar).map(({ id, name }) => ({ id, name })) };
}

/** Der Text zum Ändern. @param {number} minutes so lange darf die laufende Aufgabe noch dauern */
export function prepared(office, minutes) {
  return { all: textFor(office, "evening.text", { minutes }), lead: textFor(office, "evening.text_lead", { minutes }) };
}

/** Zuerst, wer den Abend aufhält, dann, wer noch zu tun hat, zuletzt, wer schon weg ist. */
const ORDER = ["macht_fertig", "schreibt_uebergabe", "geht", "fertig", "ohne", "zu_hause"];
const holdsUp = ({ haelt_auf: why, ueberfaellig: late }) => Boolean(why) || late;

const STAGES = {
  macht_fertig: "evening.stage_finishing",
  schreibt_uebergabe: "evening.stage_handover",
  fertig: "evening.stage_done",
  geht: "evening.stage_leaving",
  zu_hause: "evening.stage_home",
  ohne: "evening.stage_without",
};

/** Wer dabei ist und wie weit. */
export function progress(office, clock) {
  return office.personen
    .filter(({ heimweg }) => heimweg?.stufe)
    .map((person) => {
      const { stufe: stage, fehlt, unklar, haelt_auf: why, ueberfaellig: late, warum: failed, bis } = person.heimweg;
      const holds = holdsUp(person.heimweg);
      return {
        id: person.id, name: person.name, stage, holds, words: text(STAGES[stage]),
        why: why ?? (late ? text("evening.late", { time: clock(bis) }) : failed ?? ""),
        // Was sie aufhält, steht schon darüber.
        missing: [...fehlt, ...(stage === "fertig" ? unklar : [])].filter((each) => each !== why),
        choices: choicesFor(stage, holds, person.heimweg),
      };
    })
    .sort((one, other) => other.holds - one.holds || ORDER.indexOf(one.stage) - ORDER.indexOf(other.stage));
}

/** Was der Nutzer mit jemandem machen kann, der nicht von selbst geht. */
function choicesFor(stage, holds, { von_hand: byHand }) {
  if (stage === "ohne") return [{ kind: "mehr_zeit", label: text("evening.wait_again") }];
  if (stage === "fertig") return [...(byHand ? [] : [{ kind: "heim", label: text("evening.send_home") }]), ...(holds ? [without()] : [])];
  if (!holds) return [];
  return [{ kind: "mehr_zeit", label: text("evening.more_time") }, { kind: "schluss", label: text("evening.wrap_up") }, without()];
}

const without = () => ({ kind: "ohne", label: text("evening.without") });

/** Was oben über der Liste steht. */
export function headline(office) {
  if (office.feierabend.vorbei) {
    // Etwa wen der Nutzer nicht gehen ließ oder wer nie Bescheid bekam.
    const count = here(office).length;
    return count ? text("evening.over_some", { count }) : text("evening.over");
  }
  const rows = office.personen.filter(({ heimweg }) => heimweg?.stufe);
  // Wer es leitet, muss danach auch übergeben. Darauf wartet aber niemand sonst.
  if (office.feierabend.meeting?.stufe === "prueft") return text("evening.now_meeting");
  const open = rows.filter(({ heimweg: { stufe } }) => !["fertig", "geht", "zu_hause", "ohne"].includes(stufe)).length;
  if (open) return text("evening.open", { count: open });
  return office.feierabend.nach_hause ? text("evening.going") : text("evening.all_done");
}

/** Was vorher zum Meeting vorgeschlagen wird; `null` für ein Büro ohne Team. */
export function meetingOffer(office) {
  const advice = office.team?.meeting;
  return advice ? { hold: advice.vorschlag, why: advice.grund } : null;
}

const MEETING = {
  wartet: "evening.meeting_waiting",
  prueft: "evening.meeting_checking",
  gehalten: "evening.meeting_held",
  ausgefallen: "evening.meeting_skipped",
  gescheitert: "evening.meeting_failed",
};

/** Wie weit das Meeting zum Feierabend ist; `null`, wenn keines verabredet war. */
export function meetingProgress({ feierabend: { meeting: held, vorbei } }) {
  if (!held) return null;
  const open = ["wartet", "prueft"].includes(held.stufe);
  return { words: text(MEETING[held.stufe]), why: held.warum ?? "", open, skippable: open && !vorbei };
}

/** Wer noch da ist und den der Feierabend nicht betrifft. */
export const bystanders = (office) => here(office).filter(({ heimweg }) => !heimweg.stufe).map(({ id, name, heimweg, steuerbar }) => ({
  id, name, about: heimweg.fehlt[0] ?? (steuerbar ? text("evening.stays") : text("evening.exit_yourself")),
}));

/** Was auf dem Schild steht, solange der Feierabend läuft, sonst leer. Wer auf den Nutzer wartet oder hält, sagt das selbst. */
export function eveningSign({ heimweg, zustand }) {
  if (!["arbeitet", "frei"].includes(zustand) || !heimweg?.stufe || heimweg.stufe === "ohne") return "";
  // „Schreibt Übergabe“ ist für ein Schild zu lang.
  return heimweg.stufe === "schreibt_uebergabe" ? text("evening.sign_handover") : text(STAGES[heimweg.stufe]);
}

/**
 * Der Abschnitt „Nach Hause“ in der Karte.
 * @returns {{lines: string[], missing: string[], button: boolean} | null} `null`: Es gibt nichts zu sagen
 */
export function homeFacts({ heimweg: way, zustand, steuerbar }) {
  if (!way || zustand === "weg" || !steuerbar) return null;
  if (way.geht) return { lines: [text("evening.leaving")], missing: [], button: false };
  if (!way.stufe && zustand !== "frei") return null;
  const failed = way.warum ? [way.warum] : [];
  if (way.fehlt.length) return { lines: [...failed, text("evening.missing")], missing: way.fehlt, button: false };
  const unclear = way.unklar.length > 0;
  if (way.von_hand) return { lines: [...way.unklar, text(unclear ? "evening.unclear_by_hand" : "evening.ready_by_hand")], missing: [], button: false };
  const ready = [...way.unklar, text(unclear ? "evening.ready_unclear" : "evening.ready")];
  return { lines: [...failed, ...ready], missing: [], button: true };
}
