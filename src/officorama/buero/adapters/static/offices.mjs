// Was Reiter, Gebäude und leere Seite von den Büros zeigen, aus dem Stand abgeleitet. Reine Logik.

import { ROOM } from "./room/floorplan.mjs";
import { shape } from "./room/projection.mjs";
import { text } from "./texts.mjs";

const SHAPE = shape(ROOM);

/** Was man einem Büro von außen ansieht. */
export function summary({ id, name, ordner, wandfarbe, gefunden, personen }) {
  const those = (condition) => personen.filter(({ zustand }) => zustand === condition);
  const working = those("arbeitet").length;
  const present = personen.length - those("weg").length;
  return { id, name, folder: ordner, wall: wandfarbe, found: gefunden, working, waits: those("wartet_auf_dich").map((person) => person.name), text: busy(gefunden, present, working, those("unbekannt").length) };
}

function busy(found, present, working, unknown) {
  if (!found) return text("office.no_folder");
  if (!present) return text("office.nobody");
  if (!working && unknown) return text("office.unsure", { count: present });
  if (!working) return text("office.idle", { count: present });
  return text("office.busy", { count: working, present });
}

/** Die Marke am Reiter; leer, wenn dort niemand wartet. */
export function mark({ waits }) {
  return waits.length ? text("office.waiting", { count: waits.length }) : "";
}

/** Der Satz im Gebäude; leer, wenn dort niemand wartet. */
export function call({ waits }) {
  if (!waits.length) return "";
  return waits.length === 1 ? text("person.waits_for_you", { name: waits[0] }) : text("office.wait_for_you", { count: waits.length });
}

/**
 * Teilt das Gebäude so auf, dass die Räume so groß wie möglich sind. Werden sie kleiner als `least`, rollt es lieber.
 * @returns {{columns: number, width: number, height: number}} Spalten und Größe einer Kachel samt Beschriftung
 */
export function grid(count, width, height, { gap, caption, least }) {
  const fitting = (columns) => {
    const rows = Math.ceil(count / columns);
    const wide = (width - gap * (columns - 1)) / columns;
    const high = (height - gap * (rows - 1)) / rows - caption;
    return Math.min(wide, high * SHAPE);
  };
  const choices = Array.from({ length: Math.max(1, count) }, (_, index) => index + 1);
  let columns = choices.reduce((best, next) => (fitting(next) > fitting(best) ? next : best));
  let size = fitting(columns);
  if (size < least) {
    columns = Math.max(1, Math.min(count, Math.floor((width + gap) / (least + gap))));
    size = Math.min(width, Math.max(least, (width - gap * (columns - 1)) / columns));
  }
  return { columns, width: Math.floor(size), height: Math.floor(size / SHAPE) + caption };
}

/** Warum kein Büro zu sehen ist: Es gibt noch keines, oder die Liste ist gerade nicht lesbar. */
export function emptiness({ bueros, quellen }) {
  if (bueros.length) return null;
  const list = quellen.find(({ name }) => name === "Büros"); // kein Text: So heißt die Quelle in der Schnittstelle.
  return list && !list.ok ? { trouble: list.hinweis } : { trouble: null };
}
