// Zahlen und Zeiten als Text. Gerechnet wird nur mit Zeiten des Servers, nie mit der Uhr des Browsers (Spec 5).

import { clock } from "./sentences.mjs";
import { date, language, number, text } from "./texts.mjs";

/** Zwischen Zahl und Einheit bricht keine Zeile um. */
export const FIXED = "\u00a0";
export const UNKNOWN = "–";

const ONE_PLACE = { minimumFractionDigits: 1, maximumFractionDigits: 1 };
/** So viele Minuten hat ein Tag. */
const DAY = 24 * 60;
const DATES = { de: { day: "2-digit", month: "2-digit" }, en: { day: "numeric", month: "short" } };

export const percent = (value) => text("number.percent", { value: Math.round(value) });
export const gigabytes = (megabytes) => text("number.gigabytes", { value: number(megabytes / 1024, ONE_PLACE) });
/** Eine runde Größe, etwa die des ganzen Arbeitsspeichers. */
export const whole = (megabytes) => text("number.gigabytes", { value: Math.round(megabytes / 1024) });

/** Tokens, gerundet wie man sie ausspricht. */
export function tokens(count) {
  if (count < 1000) return number(Math.round(count));
  if (count < 999_500) return text("number.thousand", { value: Math.round(count / 1000) });
  if (count < 999_950_000) return text("number.million", { value: number(count / 1_000_000, ONE_PLACE) });
  return text("number.billion", { value: number(count / 1_000_000_000, ONE_PLACE) });
}

/** Stunden und Minuten, „2 h 40 min“; `all` sind Minuten, höchstens die eines Tages. */
function hoursAndMinutes(all) {
  const [hours, minutes] = [Math.floor(all / 60), all % 60];
  if (!hours) return text("time.minutes", { minutes });
  return minutes ? text("time.hours_minutes", { hours, minutes }) : text("time.hours", { hours });
}

/** Eine Dauer, wie sie für sich steht. */
export function duration(seconds) {
  const all = Math.floor(seconds / 60);
  if (all < 1) return text("time.under_a_minute");
  return all < DAY ? hoursAndMinutes(all) : text("time.whole_days", { count: Math.floor(all / DAY) });
}

/** Die Zeit dazwischen, wie sie auch nach „seit“ und „vor“ steht; leer, wenn es noch keine Minute ist. */
export function between(time, now) {
  const all = Math.floor((Date.parse(now) - Date.parse(time)) / 60_000);
  if (all < 1) return "";
  return all < DAY ? hoursAndMinutes(all) : text("time.days", { count: Math.floor(all / DAY) });
}

/** Wie lange etwas schon so ist. */
export function since(time, now) {
  const duration = between(time, now);
  return duration ? text("time.since", { duration }) : text("time.since_now");
}

/** Wie lange etwas her ist. */
export function ago(time, now) {
  const duration = between(time, now);
  return duration ? text("time.ago", { duration }) : text("time.just_now");
}

/** Als wäre die Uhrzeit im Text des Servers UTC: So rechnet kein Browser in seine eigene Zeitzone um. */
export const wall = (time) => Date.parse(`${time.slice(0, 19)}Z`);

/** „28.12.“ */
export const shortDate = (time) => date(wall(time), DATES[language()]);

/** Uhrzeit, an einem anderen Tag mit Datum. */
export function moment(time, now) {
  if (time.slice(0, 10) === now.slice(0, 10)) return clock(time);
  return text("time.moment", { date: shortDate(time), time: clock(time) });
}

/** Wie `moment`, nur dass der Tag davor „gestern“ heißt. */
export function lately(time, now) {
  const before = new Date(wall(now) - DAY * 60_000).toISOString();
  return time.slice(0, 10) === before.slice(0, 10) ? text("time.yesterday", { time: clock(time) }) : moment(time, now);
}

export const weekday = (time) => date(wall(time), { weekday: "long" });

/** Von wann eine Angabe ist. */
export const asOf = (time, now) => text("time.as_of", { time: moment(time, now) });
