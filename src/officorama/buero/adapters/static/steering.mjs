// Was Karte und Leiste zum Steuern zeigen (Spec 8), aus dem Stand abgeleitet, dazu die Entwürfe. Reine Logik.

import { moment } from "./amounts.mjs";
import { list, text as phrase } from "./texts.mjs";

/** So lang darf eine Nachricht sein, gezählt wie der Server: Ein Emoji sind zwei Zeichen. */
export const LONGEST = 8000;
/** So viele Bytes darf ein Anhang haben: 25 MB. So viele gehen an eine Nachricht. Beides wie beim Server. */
export const LARGEST = 25 * 1024 * 1024;
export const MOST = 5;
/** Mehr Namen zählt kein Satz auf. */
const NAMED = 4;

const HOLDS = {
  haelt_an: "steer.stopping",
  angehalten: "steer.stopped",
};
/** Warum es nicht geht, in einer Zeile, und was hilft. */
const STRANGER = () => ({ why: phrase("steer.stranger"), way: phrase("steer.stranger_way") });
const GONE = () => ({ why: phrase("steer.gone"), way: phrase("steer.gone_way") });
/** Das Büro hat sie gestartet, aber Claude Code läuft dort noch nicht oder nicht mehr. */
const UNREADY = () => ({ why: phrase("terminal.not_ready"), way: phrase("terminal.not_ready_way") });
/** Die Hooks einer neueren Version von Claude Code melden sich nicht. */
const MUTE = () => ({ why: phrase("steer.mute"), way: phrase("steer.mute_way") });
const REACHABLE = { why: "", way: "" };
/** Was in eine Zeile passt. Längere eigene Nachrichten klappt man auf. */
const ONE_LINE = 40;

const people = (names) => (names.length > NAMED ? phrase("steer.people", { count: names.length }) : list(names));

/**
 * Was die Karte einer Person zum Schreiben und Anhalten zeigt. `joins`: Ans Board kommt sie nur mit einem Befehl im Terminal.
 * @param {(letter: string) => boolean} [isOpen] ob der Nutzer diese eigene Nachricht gerade ganz liest
 */
export function steering(person, now, isOpen = () => false) {
  const away = person.zustand === "weg";
  return {
    able: person.steuerbar,
    away,
    joins: !person.steuerbar && !away && !person.terminal && !person.stumm,
    ...(person.steuerbar ? REACHABLE : away ? GONE() : person.stumm ? MUTE() : person.terminal ? UNREADY() : STRANGER()),
    front: front(person),
    hides: person.terminal === "sichtbar",
    held: Boolean(person.hold),
    hold: Object.hasOwn(HOLDS, person.hold) ? phrase(HOLDS[person.hold]) : "",
    letters: letters(person.post, now, isOpen),
  };
}

/** Der Knopf zu ihrem Fenster, je ohne und mit einem Text zum Mitnehmen; `null`, wenn es keines gibt. */
function front({ zustand, terminal }) {
  if (zustand === "weg" || terminal === "fehlt") return null;
  if (terminal === "versteckt") return { plain: phrase("terminal.show"), copies: phrase("terminal.show_copied") };
  return { plain: phrase("terminal.front"), copies: phrase("foryou.copy") };
}

/**
 * Warum sie still steht, ohne dass sie auf jemanden wartet; sonst `null`.
 * @returns {"markiert" | "ohne_zug" | null} `ohne_zug`: Sie hat etwas abgeholt und danach nichts getan
 */
export function standstill({ zustand, markiert, post = [] }) {
  if (zustand === "weg") return null;
  if (markiert) return "markiert";
  return post.some(({ ohne_zug }) => ohne_zug) ? "ohne_zug" : null;
}

/** Der Knopf dort, wo steht, dass sie im Terminal auf den Nutzer wartet oder still steht; leer, wenn ihn das Terminal nicht braucht. */
export const lookThere = (person) => (standstill(person) ? (front(person)?.plain ?? "") : waitsThere(person));

const waitsThere = (person) =>
  person.zustand === "wartet_auf_dich" && !person.rueckfrage && person.terminal && person.terminal !== "fehlt" ? front(person).plain : "";

/** Wie viele Terminals im Hintergrund zu sehen sind und wie viele nicht. */
export function curtain({ bueros }) {
  const count = (kind) => bueros.flatMap(({ personen }) => personen).filter(({ terminal }) => terminal === kind).length;
  return { hidden: count("versteckt"), visible: count("sichtbar") };
}

/** Alles, was noch wartet, in der Reihenfolge des Schreibens; davor, was zuletzt ankam, offen ist oder ohne Wirkung blieb. Im Stand steht das Neueste vorn. */
function letters(post, now, isOpen) {
  const last = post.find(({ zugestellt }) => zugestellt);
  const delivered = post.filter((letter) => letter.zugestellt && (letter === last || letter.ohne_zug || isOpen(letter.id)));
  const waiting = post.filter(({ zugestellt }) => !zugestellt);
  return [...waiting, ...delivered].reverse().map(({ id, text, gekuerzt, anhaenge, zugestellt, ohne_zug: idle, hinweis }) => ({
    id,
    text: text || phrase("enclosure.no_words"),
    cut: gekuerzt,
    folds: gekuerzt || text.length > ONE_LINE || text.includes("\n"),
    label: hinweis ? phrase("steer.hint") : phrase("steer.your_message"),
    waits: !zugestellt,
    note: [zugestellt ? arrived(zugestellt, now, idle) : hinweis ? phrase("steer.hint_waits") : phrase("steer.waits"), anhaenge && phrase("enclosure.count", { count: anhaenge })].filter(Boolean).join(", "),
  }));
}

function arrived(time, now, idle) {
  const today = time.slice(0, 10) === now.slice(0, 10);
  if (idle) return phrase(today ? "steer.idle" : "steer.idle_since", { time: moment(time, now) });
  return phrase(today ? "steer.delivered" : "steer.delivered_on", { time: moment(time, now) });
}

/**
 * Wer sich zusammen steuern lässt.
 * @param {string} [office] nur dieses Büro, sonst alle
 */
export function crowd({ bueros }, office) {
  const there = bueros.filter(({ id }) => office === undefined || id === office).flatMap(({ personen }) => personen).filter(({ zustand }) => zustand !== "weg");
  const names = (matches) => there.filter(matches).map(({ name }) => name);
  return { able: names(({ steuerbar }) => steuerbar), others: names(({ steuerbar }) => !steuerbar), held: names(({ hold }) => hold) };
}

/** Wen eine Nachricht an das ganze Büro erreicht. */
export function reach({ able, others }) {
  if (!able.length && !others.length) return phrase("steer.nobody");
  if (!able.length) return phrase("steer.none_reachable");
  if (!others.length) return able.length === 1 ? phrase("steer.reaches", { name: able[0] }) : phrase("steer.reaches_all", { count: able.length });
  return phrase("steer.reaches_some", { count: able.length, all: able.length + others.length, others: people(others) });
}

/** Wen der Server nicht erreicht hat; leer, wenn alles geklappt hat. */
export function missed({ bueros }, ids) {
  if (!ids.length) return "";
  const known = new Map(bueros.flatMap(({ personen }) => personen).map(({ id, name }) => [id, name]));
  return phrase("steer.missed", { names: people(ids.map((id) => known.get(id) ?? phrase("steer.closed_office"))) });
}

/** Wer erreicht wurde, aber in keinem offenen Büro sitzt. */
export const strangers = ({ bueros }, ids) => ids.filter((id) => !bueros.some(({ personen }) => personen.some((person) => person.id === id)));

/** Was beim Beenden dazu zu fragen ist. */
export const stillHeld = (held) => phrase("steer.still_held", { names: people(held), count: held.length });

/** Einen Ordner hält der Browser für eine Datei, lesen kann er ihn nicht. */
const isFolder = (item) => item.webkitGetAsEntry?.()?.isDirectory === true;

/**
 * Die Dateien aus der Zwischenablage oder unter dem Zeiger.
 * @param {DataTransfer} transfer
 */
export function filesIn(transfer) {
  const items = [...transfer.items].filter(({ kind }) => kind === "file");
  return { files: items.filter((item) => !isFolder(item)).map((item) => item.getAsFile()).filter(Boolean), folders: items.some(isFolder) };
}

/** Ob gerade Dateien gezogen werden; was für welche, sagt der Browser erst beim Loslassen. */
export const carriesFiles = (transfer) => transfer?.types.includes("Files") ?? false;

/** Kopiert Excel Zellen, liegt neben dem Text auch ein Bild davon bereit. Gemeint ist dann der Text. */
export const isPicture = (transfer) => carriesFiles(transfer) && !transfer.types.includes("text/plain");

const megabytes = (size, say = phrase) => say("number.megabytes", { value: Math.ceil(size / 1024 ** 2) });
/** @param {typeof phrase} [say] spricht sonst wie die Oberfläche */
export function fileSize(size, say = phrase) {
  const kilobytes = Math.ceil(size / 1024);
  return kilobytes < 1024 ? say("number.kilobytes", { value: kilobytes }) : megabytes(size, say);
}

/** @typedef {{id: string, file: File, stored?: string}} Enclosure `stored`: seine Kennung beim Server, sobald er dort liegt */

/** Was der Nutzer gerade schreibt und anhängt, je Empfänger. Ein Entwurf bleibt, bis er abgeschickt ist, auch wenn dazwischen eine andere Karte offen war. */
export class Drafts {
  #texts = new Map();
  /** @type {Map<string, Enclosure[]>} */
  #enclosures = new Map();
  #count = 0;
  #sending = new Set();
  /** Was nach dem Abschicken zu sagen ist, bis der Nutzer weiterschreibt. */
  #said = new Map();

  text = (to) => this.#texts.get(to) ?? "";

  write(to, text) {
    this.#texts.set(to, text);
    this.#said.delete(to);
  }

  enclosures = (to) => this.#enclosures.get(to) ?? [];

  /** Hängt Dateien an. Was nicht geht, steht danach unter dem Feld. */
  enclose(to, { files, folders = false }) {
    const [kept, refused] = [[...this.enclosures(to)], []];
    if (folders) refused.push(phrase("enclosure.folder"));
    for (const file of files) {
      if (!file.size) refused.push(phrase("enclosure.empty", { name: file.name }));
      else if (file.size > LARGEST) refused.push(phrase("enclosure.too_large", { name: file.name, size: megabytes(file.size), most: megabytes(LARGEST) }));
      else if (kept.length === MOST) {
        refused.push(phrase("enclosure.too_many", { most: MOST }));
        break;
      } else kept.push({ id: `${(this.#count += 1)}`, file });
    }
    this.#enclosures.set(to, kept);
    this.say(to, { trouble: refused.join(" ") || null });
  }

  /** Hängt etwas Vorbereitetes an. Was schon so heißt, war eine frühere Fassung davon. */
  replaceEnclosures(to, files) {
    if (!files.length || this.sending(to)) return;
    const names = new Set(files.map(({ name }) => name));
    this.#enclosures.set(to, this.enclosures(to).filter(({ file }) => !names.has(file.name)));
    this.enclose(to, { files });
  }

  /** Nimmt einen Anhang wieder weg. Ist er schon unterwegs, ist es zu spät. */
  drop(to, id) {
    if (this.sending(to)) return;
    this.#enclosures.set(to, this.enclosures(to).filter((each) => each.id !== id));
    this.#said.delete(to);
  }

  /** Ob dort nichts steht, was der Nutzer verlöre. */
  isEmpty = (to) => !this.text(to) && !this.enclosures(to).length;

  sending = (to) => this.#sending.has(to);

  /** Ob sich der Entwurf gerade abschicken lässt. Mit einem Anhang braucht er keinen Text. */
  ready = (to) => !this.sending(to) && (this.text(to).trim() !== "" || this.enclosures(to).length > 0) && this.#excess(to) <= 0;

  /**
   * Nimmt den Entwurf zum Abschicken; `null`, wenn er leer, zu lang oder schon unterwegs ist. So geht nichts doppelt hinaus.
   * @returns {{text: string, enclosures: Enclosure[]} | null}
   */
  take(to) {
    if (!this.ready(to)) return null;
    this.#sending.add(to);
    this.#said.delete(to);
    return { text: this.text(to).trim(), enclosures: this.enclosures(to) };
  }

  /** Er ist angekommen, oder `trouble` sagt, warum nicht. Was der Nutzer inzwischen weitergeschrieben oder angehängt hat, bleibt. */
  sent(to, { text, enclosures }, { trouble = null, said = "" } = {}) {
    this.#sending.delete(to);
    if (!trouble && this.text(to).trim() === text) this.#texts.delete(to);
    if (!trouble) this.#enclosures.set(to, this.enclosures(to).filter((each) => !enclosures.includes(each)));
    this.say(to, { trouble, said });
  }

  say(to, { trouble = null, said = "" }) {
    this.#said.set(to, { text: trouble ?? said, trouble: Boolean(trouble) });
  }

  /** Was unter dem Feld steht. */
  note(to) {
    const excess = this.#excess(to);
    if (excess > 0) return { text: phrase("steer.too_long", { count: excess, most: LONGEST }), trouble: true };
    return this.#said.get(to) ?? { text: "", trouble: false };
  }

  #excess = (to) => this.text(to).trim().length - LONGEST;
}
