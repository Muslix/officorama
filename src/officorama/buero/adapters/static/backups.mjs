// Die Ansicht „Sicherung“ in Worten (Spec 3.10): welche es gibt, wie es steht und was sich beim Zurückholen ändert. Reine Logik.

import { wall } from "./amounts.mjs";
import { clock } from "./sentences.mjs";
import { date, list, text } from "./texts.mjs";

const DAY = 24 * 60 * 60 * 1000;
const LONG = { weekday: "long", day: "numeric", month: "long" };
const NOTES = { aufbau: "backups.before_update", wiederherstellen: "backups.before_restore", umstellen: "backups.before_move" };
const COLUMNS = {
  ideen: "backups.column_ideas",
  als_naechstes: "backups.column_next",
  in_arbeit: "backups.column_running",
  pruefen: "backups.column_checking",
  fertig: "backups.column_done",
};
/** Die Spalte fehlt hier: Von wo nach wo, sagt ein eigener Satz. */
const ASPECTS = {
  texte: "backups.aspect_texts",
  entscheidung: "backups.aspect_verdict",
  prioritaet: "backups.aspect_priority",
  fuer: "backups.aspect_meant_for",
  arbeit: "backups.aspect_work",
  antwort: "backups.aspect_answer",
  gueltigkeit: "backups.aspect_validity",
};

const midnight = (time) => wall(`${time.slice(0, 10)}T00:00:00`);

/** „heute, 09:10“, „Freitag, 25. Dezember, 09:10“ */
export function when(time, now) {
  const days = Math.round((midnight(now) - midnight(time)) / DAY);
  if (days === 0) return text("backups.today", { time: clock(time) });
  if (days === 1) return text("backups.yesterday", { time: clock(time) });
  return text("backups.on_day", { day: date(wall(time), LONG), time: clock(time) });
}

/** Je Sicherung eine Zeile, die neueste zuerst. */
export function rows({ sicherungen }, now) {
  return sicherungen.map(({ name, zeit, anlass, beiseite }) => ({
    id: name,
    when: when(zeit, now),
    note: [NOTES[anlass], beiseite && "backups.aside"].filter(Boolean).map((key) => text(key)).join(", "),
  }));
}

/** Wie es steht, in einem oder zwei Sätzen. */
export function standing({ zuletzt, hinweis }, now) {
  const last = zuletzt && text("backups.last", { when: when(zuletzt, now) });
  if (hinweis) return [text("backups.failing", { problem: hinweis }), last].filter(Boolean).join(" ");
  return last ? `${last} ${text("backups.every_day")}` : text("backups.nothing_yet");
}

/** @returns {{lost: boolean, same: boolean, rows: {id: string, title: string, what: string}[], notes: string[]}} `same`: Es gibt nichts zurückzuholen */
export function preview({ aendert, bleibt, verlauf, datei_gilt: toFile, danach_leer: blank, bueros }) {
  if (bueros) return { lost: true, same: false, rows: bueros.map(whole), notes: [] };
  const seen = aendert.filter(({ was }) => was !== "anderer_platz");
  const moved = aendert.length - seen.length;
  const notes = [];
  if (toFile) notes.push(blank ? text("backups.to_file") : text("backups.to_file_beside"));
  if (moved) notes.push(seen.length ? text("backups.moved_too", { count: moved }) : text("backups.moved", { count: moved }));
  if (verlauf) notes.push(text("backups.history", { count: verlauf }));
  if (bleibt.length) notes.push(text("backups.stays", { count: bleibt.length, numbers: list(bleibt.map(String)) }));
  return { lost: false, same: !aendert.length && !verlauf && !toFile, rows: seen.map(change), notes };
}

function whole({ id, name, karten, fragen, wissen, uebergaben }) {
  const others = [fragen && text("backups.questions", { count: fragen }), wissen && text("backups.insights", { count: wissen }), uebergaben && text("backups.handovers", { count: uebergaben })].filter(Boolean);
  // Hängen nur Übergaben daran, gilt dort noch AUFGABEN.md.
  const parts = karten || !others.length ? [text("backups.cards", { count: karten }), ...others] : others;
  return { id, title: name ?? text("backups.closed_office"), what: list(parts) };
}

function change({ nummer, titel, was, worin, von, nach }) {
  return { id: `${nummer}`, title: `${nummer} · ${titel}`, what: what(was, worin, von, nach) };
}

function what(fate, aspects, from, to) {
  if (fate === "wird_ausgeblendet") return text("backups.hides");
  if (fate === "kommt_zurueck") return text("backups.returns");
  const others = aspects.filter((each) => each !== "spalte").map((each) => text(ASPECTS[each]));
  return [
    from && text("backups.column", { from: text(COLUMNS[from]), to: text(COLUMNS[to]) }),
    others.length > 0 && text("backups.differs", { what: list(others) }),
  ].filter(Boolean).join(" ");
}
