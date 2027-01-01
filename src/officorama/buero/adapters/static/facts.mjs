// Was Karte und Leisten zeigen, aus dem Stand abgeleitet. Reine Logik; wie es aussieht, steht in `panels/`.

import { ago, asOf, gigabytes, moment, percent, since, UNKNOWN } from "./amounts.mjs";
import { isLead, purpose, sameRole } from "./roles.mjs";
import { condition, loadName, meaning, names, wordsOf } from "./sentences.mjs";
import { context, today } from "./spending.mjs";
import { lookThere, standstill } from "./steering.mjs";
import { again } from "./team.mjs";
import { text } from "./texts.mjs";

const KEYS = 9;
const STANDSTILL = { markiert: "card.marked", ohne_zug: "card.stuck" };
const DOING = {
  liest: "person.reads", schreibt: "person.writes", testet: "person.tests", rendert: "person.renders", denkt: "person.thinks", fasst_zusammen: "person.compacts",
};

/** Mit welcher Taste man die wievielte Person wählt; ab der zehnten gibt es keine. */
export const keyFor = (index) => (index < KEYS ? String(index + 1) : null);

/** @returns {{person: object, office: object, index: number} | null} */
export function find(state, id) {
  for (const office of state.bueros) {
    const index = office.personen.findIndex((person) => person.id === id);
    if (index >= 0) return { person: office.personen[index], office, index };
  }
  return null;
}

/** Wer auf den Nutzer wartet, in allen Büros. Wer am längsten wartet, steht vorn. */
export function waiting(state, current) {
  // Dieselbe Person kann daneben eine Warnung haben.
  const kinds = new Map(state.fuer_dich.filter(({ art }) => art === "frage" || art === "freigabe").map(({ person, art }) => [person, art]));
  return state.bueros
    .flatMap((office) => office.personen.map((person) => ({ office, person })))
    .filter(({ person }) => person.zustand === "wartet_auf_dich")
    .sort((a, b) => Date.parse(a.person.seit) - Date.parse(b.person.seit))
    .map(({ office, person }) => ({
      id: person.id,
      name: office.id === current ? person.name : text("person.elsewhere", { name: person.name, office: office.name }),
      wish: wish(kinds.get(person.id), person.satz),
      since: since(person.seit, state.zeit),
    }));
}

/** Was jemand vom Nutzer will, `kind` ist `frage` oder `freigabe`. */
export function wish(kind, words) {
  if (kind !== "freigabe") return words || text("waiting.answer");
  return words ? text("waiting.approval", { words }) : text("waiting.approval_terminal");
}

/** Nach einer Zahl von Aufgaben zählt der Knopf mit, sonst sagt er nur, wann. */
const RHYTHMS = { feierabend: "meeting.at_evening", woche: "meeting.weekly", knopf: "meeting.by_hand" };

/** Wann das nächste Meeting ist; `null` für ein Büro ohne Team. */
export function meeting(office) {
  if (!office?.team) return null;
  const rhythm = RHYTHMS[office.team.meeting.rhythmus];
  if (rhythm) return text(rhythm);
  const left = office.team.rueckblick_ab - office.team.fertig_seit_rueckblick;
  return left <= 0 ? text("meeting.due") : text("meeting.next", { count: left });
}

/** Ob der PC aus kann, und was sonst noch fehlt. Das Büro steht nur dabei, wenn es mehrere gibt. */
export function closing({ feierabend, bueros }) {
  const office = new Map(bueros.length > 1 ? bueros.map(({ id, name }) => [id, name]) : []);
  const { bereit: ready, offen } = feierabend;
  return {
    ready,
    text: ready ? text("bar.pc_ready") : text("bar.pc_busy", { count: offen.length }),
    reasons: offen.map(({ buero, grund }) => ({ office: office.get(buero) ?? "", text: grund })),
  };
}

/** So heißen die Quellen in der Schnittstelle. */
const SOURCES = {
  Büros: "source.offices", Personen: "source.people", Last: "source.load", Team: "source.team", Verbrauch: "source.spending",
  Board: "source.board", Limit: "source.limits", Warnungen: "source.warnings", Git: "source.checkouts", Verlauf: "source.history",
  "Claude Code": "source.claude", Sicherung: "source.safety", Helfer: "source.helpers",
};

const CLAUDE_CODE = "Claude Code";
const PEOPLE = "Personen"; // kein Text: So heißt die Quelle in der Schnittstelle.
const SPENDING = "Verbrauch"; // kein Text: So heißt die Quelle in der Schnittstelle.

/** Quellen, die gerade ausfallen, je mit einem Satz. */
export const outages = ({ quellen, zeit }) => quellen.filter(({ ok }) => !ok).map((source) => outage(source, zeit));

/** Warum eine Quelle ausfällt; leer, wenn sie lesbar ist. */
export function outageOf({ quellen, zeit }, wanted) {
  const source = quellen.find(({ name }) => name === wanted);
  return source && !source.ok ? outage(source, zeit) : "";
}

/** Wie eine Quelle in der Sprache der Oberfläche heißt. */
export const sourceName = (name) => (Object.hasOwn(SOURCES, name) ? text(SOURCES[name]) : name);

function outage({ name, hinweis: hint, zuletzt }, now) {
  const source = sourceName(name);
  // Hier fehlt nichts Altes: Der Hinweis sagt selbst, was unbekannt ist.
  if (name === CLAUDE_CODE) return text("bar.outage", { source, hint });
  return zuletzt ? text("bar.outage_since", { source, hint, as_of: asOf(zuletzt, now) }) : text("bar.outage", { source, hint });
}

/** „Stand 14:03 Uhr“, wenn die Quelle ausfällt und deshalb eine alte Angabe dasteht, sonst leer. */
export function staleness({ quellen, zeit }, name) {
  const source = quellen.find((each) => each.name === name);
  return source && !source.ok && source.zuletzt ? asOf(source.zuletzt, zeit) : "";
}

/** Ob eine Quelle ausfällt, bevor sie je etwas gesagt hat. Dann ist auch nicht bekannt, ob es dort nichts gibt. */
export function neverRead({ quellen }, name) {
  const source = quellen.find((each) => each.name === name);
  return Boolean(source && !source.ok && !source.zuletzt);
}

/** Eine Last als Zahlen und als Anteil am ganzen Rechner, 0 bis 1. Ohne Messung ist sie unbekannt, nicht 0. */
function amounts(load, machine) {
  const share = (value, whole) => (load && whole ? Math.min(1, Math.max(0, value / whole)) : 0);
  return [
    { label: "CPU", text: load ? percent(load.cpu) : UNKNOWN, share: share(load?.cpu, 100) },
    { label: "GPU", text: load ? percent(load.gpu) : UNKNOWN, share: share(load?.gpu, 100) },
    { label: "RAM", text: load ? gigabytes(load.ram_mb) : UNKNOWN, share: share(load?.ram_mb, machine?.ram_gesamt_mb) },
  ];
}

/**
 * Die Leiste unten: der Rechner, die Personen dieses Büros in der Reihenfolge ihrer Tasten, je eine Spalte für die
 * anderen Büros und für alles Übrige. Zusammen ergeben sie den Rechner.
 */
export function loads(state, current) {
  const column = (kind, id, name, load, more = {}) => ({ id: `${kind}:${id}`, kind, target: id, name, amounts: amounts(load, state.rechner), ...more });
  const here = state.bueros.find(({ id }) => id === current);
  return [
    column("machine", "", text("load.machine"), state.rechner, { key: "L", slots: slots(state) }),
    ...(here?.personen ?? []).map((person, index) =>
      column("person", person.id, person.name, person.last, { key: keyFor(index), away: person.zustand === "weg" && !person.last, person, queued: queued(person.wartet_auf_platz) }),
    ),
    ...state.bueros.filter((office) => office !== here).map((office) => column("office", office.id, office.name, office.last)),
    // Zwei beendete Sitzungen können gleich heißen.
    ...state.andere_last.map((row, index) => column("other", `${index}`, loadName(row), row, { about: meaning(row) })),
  ];
}

/** Worauf jemand wartet: „wartet auf Blender, Platz 2“; leer, wenn auf nichts. */
export const queued = (slot) =>
  slot ? text(slot.anzahl > 1 ? "slots.waits_for_several" : "slots.waits", { program: slot.programm, rank: slot.rang, count: slot.anzahl }) : "";

/** Wer auf einen Platz für ein schweres Programm wartet, je Zeile einer, und was davon in die Leiste passt. */
export function slots({ plaetze: lines, bueros: offices }) {
  const people = new Map(offices.flatMap(({ personen }) => personen.map(({ id, name }) => [id, name])));
  const rows = lines.flatMap(({ warten }) => warten.map((slot) => text("slots.who_waits", { name: people.get(slot.person) ?? text("slots.script"), what: queued(slot) })));
  const waiting = lines.filter(({ warten }) => warten.length);
  const programs = waiting.map(({ programm }) => programm).join(", ");
  return {
    short: rows.length ? text("slots.waiting", { count: rows.length, programs }) : "",
    long: [...lines.map(({ programm, belegt, plaetze }) => text("slots.taken", { program: programm, taken: belegt, count: plaetze })), ...rows].join("\n"),
  };
}

/** Alles für die Karte einer Person; `null`, wenn es sie nicht mehr gibt. */
export function card(state, id) {
  const found = find(state, id);
  if (!found) return null;
  const { person, office, index } = found;
  const known = names(state);
  const waits = person.zustand === "wartet_auf_dich";
  const still = standstill(person);
  const working = person.zustand === "arbeitet";
  return {
    id,
    name: person.name,
    role: person.rolle,
    purpose: purpose(office, person.rolle),
    key: keyFor(index),
    now: {
      waits,
      condition: working && Object.hasOwn(DOING, person.taetigkeit) ? text(DOING[person.taetigkeit]) : condition(person),
      since: since(person.seit, state.zeit),
      // Die Frage steht schon bei ihren Antworten.
      sentence: person.rueckfrage ? "" : person.satz,
      slot: queued(person.wartet_auf_platz),
      still: still ? text(STANDSTILL[still]) : "",
      unmark: still === "markiert" ? text("terminal.unmark") : "",
      terminal: lookThere(person),
      stale: staleness(state, PEOPLE),
    },
    task: task(person, office),
    next: upNext(person, office.kanban),
    shared: {
      with: person.ueberschneidungen.map(({ mit, dateien, weitere }) => ({
        who: text("card.shared_who", { who: mit }),
        files: weitere ? [...dateien, text("card.shared_more", { count: weitere })] : dateien,
      })),
      stale: staleness(state, "Git"),
    },
    context: { ...context(person, state.zeit), stale: staleness(state, PEOPLE) },
    done: {
      rows: [
        ...person.fertig.map(({ nr, titel }, index) => line(`task-${index}`, text("card.task"), nr ? `${nr} · ${titel}` : titel, false)),
        ...(person.commits_heute ?? []).map(({ id, titel, gekuerzt, zeit }) => ({ ...line(id, moment(zeit, state.zeit), titel, gekuerzt), label: "Commit" })),
      ],
      stale: staleness(state, "Git") || staleness(state, "Board"),
    },
    handover: handover(person, state),
    messages: person.nachrichten.map(({ id: message, zeit, von, an, gekuerzt, ...said }) => ({
      ...line(message, moment(zeit, state.zeit), wordsOf(said), gekuerzt),
      who: von === id ? receiver(known.get(an)) : von === "du" ? text("card.from_you") : sender(known.get(von)),
    })),
    load: {
      amounts: amounts(person.last, state.rechner),
      programs: (person.last?.programme ?? []).map(({ name, anzahl, cpu, gpu, ram_mb }) => ({
        name: anzahl > 1 ? `${loadName({ name })} (${anzahl})` : loadName({ name }), cpu: percent(cpu), gpu: percent(gpu), ram: gigabytes(ram_mb),
      })),
      stale: staleness(state, "Last"),
    },
    spending: { today: today(person, office), stale: staleness(state, SPENDING) },
  };
}

const receiver = (name) => (name === undefined ? text("card.to_gone") : text("card.message_to", { name }));
const sender = (name) => (name === undefined ? text("card.from_gone") : text("card.message_from", { name }));

/** Eine Zeile mit einem Text. Fehlt etwas davon, lässt sie sich aufklappen (`panels/unfolding.mjs`). */
const line = (id, at, words, cut) => ({ id, at, text: words, cut, folds: cut });

const HANDOVER_UNKNOWN = {
  keine_rolle: "handover.no_role", ohne_git: "handover.no_git", nicht_gelesen: "card.not_read",
};

/** Wie alt die Übergabe ist; `null` in einem Büro ohne Team. Mit `hint` hält sie auch die Ampel auf. */
function handover({ uebergabe }, state) {
  if (!uebergabe) return null;
  const { stand, zeit, commits_seitdem: count } = uebergabe;
  const written = (when) => (count ? text("handover.written_since", { ago: when, count }) : text("handover.written", { ago: when })).replace(/^./, (first) => first.toUpperCase());
  const none = () => (count ? text("handover.none_since", { count }) : text("handover.none"));
  return {
    text: Object.hasOwn(HANDOVER_UNKNOWN, stand) ? text(HANDOVER_UNKNOWN[stand]) : zeit ? written(ago(zeit, state.zeit)) : none(),
    hint: count ? text("handover.missing") : "",
    stale: staleness(state, "Git") || staleness(state, "Team"),
  };
}

function task({ aufgabe }, { kanban }) {
  if (!aufgabe) return null;
  const card = kanban?.karten.find(({ nummer }) => String(nummer) === aufgabe.nr);
  return { number: aufgabe.nr, title: aufgabe.titel, details: card ? detailsOf(card) : [] };
}

/** Wie `Meant.means` im Server: Die Leitung ist in beiden Sprachen dieselbe, jede andere Rolle nur unter ihrem Namen. */
const meansRole = (name, role) => (isLead(name) ? isLead(role) : Boolean(role) && sameRole(name, role));

/** Die oberste Karte unter „Als Nächstes“, die für diese Person oder ihre Rolle ist. */
function upNext({ id, rolle }, kanban) {
  const mine = ({ spalte, fuer }) => spalte === "als_naechstes" && fuer && (fuer.person ? fuer.person === id : meansRole(fuer.name, rolle));
  const card = kanban?.karten.find(mine);
  return card ? `${card.nummer} · ${card.titel}` : "";
}

const detailsOf = (card) => {
  const { fertig_wenn: done, braucht: needs } = card;
  return [done && text("card.done_when", { words: done }), needs.length && text("card.needs", { words: needs.join(", ") }), again(card)].filter(Boolean);
};
