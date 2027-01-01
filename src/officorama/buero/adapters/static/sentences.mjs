// Aus Zuständen und Ereignissen der Schnittstelle werden Worte.

import { text } from "./texts.mjs";

/** Je Zustand sein Schlüssel im Katalog. */
export const CONDITIONS = {
  arbeitet: "person.works",
  wartet_auf_dich: "person.waits",
  hold: "person.on_hold",
  frei: "person.free",
  weg: "person.away",
  unbekannt: "person.unknown",
};

export function condition({ zustand }) {
  return Object.hasOwn(CONDITIONS, zustand) ? text(CONDITIONS[zustand]) : zustand;
}

/** Was ein Posten der Last ist, dessen Name es nicht sagt; sonst leer. Auch eine Sitzung könnte „WSL“ heißen. */
export function meaning({ name, sitzung }) {
  return name === "WSL" && !sitzung ? text("load.linux") : "";
}

/** Was die Messung selbst so nennt. Alles andere ist der Name eines Programms oder einer Sitzung. */
const LOADS = {
  Hilfsprogramme: "load.helpers", // kein Text: So nennt es die Messung.
  Übriges: "load.others",
  "Weitere Programme": "load.more_programs", // kein Text: So nennt es die Messung.
  "Ohne Namen": "load.nameless", // kein Text: So nennt es die Messung.
};

const ENDED = " (beendet)"; // kein Text: So nennt die Messung, was eine beendete Sitzung laufen lässt.

/** Der Name eines Postens der Last oder eines Programms darin. */
export function loadName({ name, sitzung }) {
  const id = sitzung?.slice(0, 8);
  if (id && name === `Unbekannte Session ${id}`) return text("load.unknown_session", { id }); // kein Text: So nennt sie die Messung.
  if (id && name.endsWith(ENDED)) return text("load.ended", { name: name.slice(0, -ENDED.length) });
  return !sitzung && Object.hasOwn(LOADS, name) ? text(LOADS[name]) : name;
}

/** Name zu jeder Kennung im Stand, dazu der Nutzer selbst. */
export function names(state) {
  const people = state.bueros.flatMap((office) => office.personen);
  return new Map([["du", text("person.you")], ...people.map((person) => [person.id, person.name])]);
}

/** Was in einer Nachricht steht. Schrieb der Nutzer kein Wort, sagt es, was daran hängt. */
export const wordsOf = ({ text: words, anhaenge }) => (words || !anhaenge ? words : text("enclosure.only", { count: anhaenge }));

/** Ein Ereignis als Satz; `null` für Arten, die diese Seite noch nicht kennt. */
export function sentence(event, known) {
  const name = (id) => known.get(id) ?? text("person.somebody");
  switch (event.art) {
    case "nachricht":
      return text("event.message", { sender: name(event.von), recipient: name(event.an), words: wordsOf(event) });
    case "kommt":
      return text("event.comes", { name: name(event.person) });
    case "geht":
      return text("event.goes", { name: name(event.person) });
    case "fertig":
      return text("event.done", { name: name(event.person), title: event.titel });
    case "meeting_beginnt":
      return text("event.meeting");
    default:
      return null;
  }
}

/** Titel des Fensters. Er endet immer mit dem Namen: Daran findet ein zweiter Doppelklick das offene Fenster (ADR 0014). */
export function windowTitle(waiting, { questions, warnings }) {
  const parts = [
    waiting && text("window.waiting", { count: waiting }),
    questions && text("window.questions", { count: questions }),
    warnings && text("window.warnings", { count: warnings }),
  ];
  return [parts.filter(Boolean).join(", "), "Officorama"].filter(Boolean).join(" · ");
}

/** Uhrzeit aus dem Text des Servers, ohne sie in die Zeitzone des Browsers umzurechnen. */
export function clock(time) {
  return time.slice(11, 16);
}
