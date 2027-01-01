// Die Ansicht „Diagnose“ in Worten (Spec 3.14): was nicht stimmt, wie es den Quellen geht, die letzten Fehler. Reine Logik.

import { UNKNOWN } from "./amounts.mjs";
import { when } from "./backups.mjs";
import { sourceName } from "./facts.mjs";
import { number, text } from "./texts.mjs";

/** Ab so vielen Millisekunden sagt eine Dauer mehr in Sekunden. */
const SECOND = 1000;

/** Der Absturz beim vorigen Mal; `null`, wenn es keinen gab. */
export function crash({ absturz, zeit }) {
  if (!absturz) return null;
  const at = absturz.zeit
    ? text("diagnosis.crashed_at", { when: when(absturz.zeit, zeit) })
    : text("diagnosis.crashed_unseen", { when: when(absturz.begonnen, zeit) });
  return { text: at, details: details(absturz) };
}

/** Ob das Büro Claude Code noch versteht, und was nicht. */
export function fit({ claude: { version, geprueft: tested, neuer: newer, nachgesehen: looked, befunde: findings } }) {
  const known = version ?? UNKNOWN;
  if (findings.length) return { trouble: true, text: text("diagnosis.claude_unfit", { version: known, tested }), findings: findings.map((each) => each.text) };
  const key = newer ? (looked ? "diagnosis.claude_newer" : "diagnosis.claude_elsewhere") : version ? "diagnosis.claude_fine" : "diagnosis.claude_none";
  return { trouble: false, text: text(key, { version: known, tested }), findings: [] };
}

/** Das Programm selbst: Fassung und was es braucht. */
export const own = ({ fassung, verbrauch, zeit }) => [
  { label: text("diagnosis.version"), text: fassung || UNKNOWN },
  { label: "CPU", text: text("number.percent", { value: number(verbrauch.cpu, { maximumFractionDigits: 1 }) }) },
  { label: "RAM", text: `${number(verbrauch.ram_mb)} MB` },
  { label: text("diagnosis.running_since"), text: when(verbrauch.seit, zeit) },
];

/** Je Quelle eine Zeile, die mit Kummer zuerst. */
export function sources({ quellen }) {
  const rows = quellen.map(({ name, ok, hinweis, gelesen, dauer_ms }) => ({
    id: name,
    name: sourceName(name),
    ok,
    state: hinweis ?? text("diagnosis.fine"),
    read: gelesen ? gelesen.slice(11, 19) : UNKNOWN,
    took: took(dauer_ms),
  }));
  return [...rows.filter(({ ok }) => !ok), ...rows.filter(({ ok }) => ok)];
}

function took(milliseconds) {
  if (milliseconds === null) return UNKNOWN;
  if (milliseconds >= SECOND) return `${number(milliseconds / SECOND, { maximumFractionDigits: 1 })} s`;
  return milliseconds < 1 ? "< 1 ms" : `${milliseconds} ms`;
}

/** Die letzten Fehler, der jüngste zuerst. */
export const troubles = ({ fehler, zeit }) =>
  fehler.map((each) => ({
    text: each.text,
    when: each.anzahl > 1 ? text("diagnosis.last_of", { when: when(each.zuletzt, zeit), count: each.anzahl }) : when(each.zuletzt, zeit),
    details: details(each),
  }));

const details = ({ art, stellen }) => [art, ...stellen].filter(Boolean);
