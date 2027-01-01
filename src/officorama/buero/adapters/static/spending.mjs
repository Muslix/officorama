// Verbrauch, Kontext und Limit, aus dem Stand abgeleitet (Spec 3.7). Reine Logik; wie es aussieht, steht in `panels/`.

import { moment, percent, tokens, UNKNOWN, wall, weekday } from "./amounts.mjs";
import { clock } from "./sentences.mjs";
import { list, number, text } from "./texts.mjs";

/** `label` ist ein Schlüssel im Katalog. */
export const SPANS = [
  { id: "heute", label: "spending.today" },
  { id: "seit_rueckblick", label: "spending.since_review" },
  { id: "sieben_tage", label: "spending.seven_days" },
];
/** Für die Auswahl: alle Büros zusammen. */
export const ALL = "alle";
/** Ab hier lohnt es, an einer guten Stelle neu anzufangen. */
const NEARLY_FULL = 0.8;
/** So viel fasst ein Kontext ungefähr, solange noch keine Zusammenfassung gezeigt hat, wo er voll ist. */
const USUAL_CONTEXT = 350_000;
export const SHEAVES = 6;
const BASELINES = 6;
const CARDS = 10;
const PARTS = ["gewichtet", "antworten", "eingabe", "cache_schreiben", "cache_lesen", "ausgabe", "neu_eingelesen"];
const NOTHING = Object.fromEntries(PARTS.map((part) => [part, 0]));

const add = (a, b) => Object.fromEntries(PARTS.map((part) => [part, a[part] + b[part]]));
const total = (people) => people.map(({ verbrauch }) => verbrauch).reduce(add, NOTHING);
const share = (part, whole) => (whole > 0 ? Math.min(1, part / whole) : 0);

/** Was in einer Zeit verbraucht wurde, je Person; `null`, wenn es unbekannt ist oder diese Zeit nicht gibt. */
function people(state, office, span) {
  if (office !== ALL) return state.bueros.find(({ id }) => id === office)?.verbrauch?.[span]?.personen ?? null;
  // Solange ein Büro fehlt, wäre die Summe zu klein.
  if (state.bueros.some(({ verbrauch }) => !verbrauch)) return null;
  const spans = state.bueros.map(({ verbrauch }) => verbrauch[span]).filter(Boolean);
  if (!spans.length || spans.some(({ personen }) => !personen)) return null;
  const merged = new Map();
  for (const one of spans.flatMap(({ personen }) => personen)) {
    const known = merged.get(one.person);
    merged.set(one.person, known ? { ...known, verbrauch: add(known.verbrauch, one.verbrauch) } : one);
  }
  return [...merged.values()];
}

/**
 * Wovon die Rede ist: vom angeklickten Büro, solange es da ist, sonst von dem, in dem der Nutzer ist. Vor dem Gebäude sind es alle.
 * @param {{office: object | null, outside: boolean}} seen aus `Place`
 * @returns {string | null} Kennung eines Büros, `ALL` oder `null` ohne Büro
 */
export function scope({ bueros }, { office, outside }, clicked = null) {
  const several = bueros.length > 1;
  if (clicked === ALL ? several : bueros.some(({ id }) => id === clicked)) return clicked;
  return outside && several ? ALL : (office?.id ?? null);
}

/** Wessen Verbrauch gezeigt wird und seit wann, `name` ist der des Büros. */
function titleOf(state, office, span, name) {
  if (span === "heute") return text("spending.title_today", { office: name });
  if (span === "sieben_tage") return text("spending.title_seven_days", { office: name });
  if (office === ALL) return text("spending.title_each_review", { office: name });
  const since = state.bueros.find(({ id }) => id === office)?.verbrauch?.seit_rueckblick?.seit;
  return since ? text("spending.title_review_at", { office: name, time: moment(since, state.zeit) }) : text("spending.title_review", { office: name });
}

/**
 * Die Ansicht „Verbrauch“.
 * @param {object} state
 * @param {{office: string | null, span: string}} chosen wovon die Tabelle je Person zeigt, `office` aus `scope`
 */
export function spending(state, chosen) {
  const name = new Map([...state.bueros.map(({ id, name: called }) => [id, called]), [ALL, text("office.all")]]);
  const offices = [...state.bueros.map(({ id }) => id), ...(state.bueros.length > 1 ? [ALL] : [])];
  const cell = (office, span) => {
    const found = people(state, office, span);
    return { span, text: found ? tokens(total(found).gewichtet) : UNKNOWN, chosen: office === chosen.office && span === chosen.span, known: Boolean(found) };
  };
  const shown = people(state, chosen.office, chosen.span);
  const whole = total(shown ?? []).gewichtet;
  const models = [...new Set(state.bueros.flatMap(({ verbrauch }) => verbrauch?.unbekannte_modelle ?? []))].sort();
  return {
    offices: offices.map((id) => ({ id, name: name.get(id), cells: SPANS.map((span) => cell(id, span.id)) })),
    title: chosen.office ? titleOf(state, chosen.office, chosen.span, name.get(chosen.office)) : "",
    rows: [...(shown ?? [])]
      .sort((a, b) => (a.person === null) - (b.person === null) || b.verbrauch.gewichtet - a.verbrauch.gewichtet)
      .map(({ person, name: called, rolle, verbrauch }) => ({ id: person ?? "", name: called ?? text("spending.former"), role: rolle, ...row(verbrauch, whole) })),
    empty: nothing(state, chosen, shown),
    models: models.length ? text("spending.models", { models: models.join(", ") }) : "",
  };
}

/** So viele Dateien stehen je Person da. */
const FILES = 3;

/** Was die Sitzungen, die gerade da sind, bis zur ersten Arbeit lasen; wer am meisten las, steht vorn. */
export function beginnings({ bueros }, office) {
  return bueros
    .filter(({ id }) => office === ALL || id === office)
    .flatMap(({ verbrauch }) => verbrauch?.anfang ?? [])
    .sort((a, b) => b.gelesen - a.gelesen)
    .map(({ person, name, rolle, grundlast, gelesen, fertig, dateien }) => ({
      id: person,
      name,
      role: rolle,
      base: tokens(grundlast),
      read: fertig ? tokens(gelesen) : text("beginning.so_far", { tokens: tokens(gelesen) }),
      files: dateien.length ? list(dateien.slice(0, FILES).map((file) => text("beginning.file", { name: file.name, tokens: tokens(file.tokens) }))) : UNKNOWN,
    }));
}

function nothing({ bueros }, { office, span }, shown) {
  if (!office) return text("spending.no_office");
  const missing = bueros.some(({ id, verbrauch }) => (office === ALL || id === office) && verbrauch?.[span]?.personen === null);
  if (missing) return text("spending.incomplete");
  return shown ? text("spending.no_answers") : text("spending.not_read");
}

function row(spent, whole) {
  return {
    share: share(spent.gewichtet, whole),
    part: percent(share(spent.gewichtet, whole) * 100),
    weighted: tokens(spent.gewichtet),
    answers: number(spent.antworten),
    raw: [spent.eingabe, spent.cache_schreiben, spent.cache_lesen, spent.ausgabe].map(tokens),
    reread: percent(share(spent.neu_eingelesen, spent.gewichtet) * 100),
  };
}

/** Womit die neuesten Sitzungen begannen: ihr Kontext bei der ersten Antwort. @param {string | null} office aus `scope` */
export function baselines(state, office) {
  const found = state.bueros.filter(({ id, verbrauch }) => verbrauch && (office === ALL || id === office)).flatMap(({ verbrauch }) => verbrauch.grundlast);
  const newest = found.sort((a, b) => Date.parse(b.beginn) - Date.parse(a.beginn)).slice(0, BASELINES);
  const most = Math.max(0, ...newest.map((each) => each.tokens));
  return newest.map(({ sitzung, person, name, beginn, tokens: size }) => ({
    id: sitzung,
    person,
    name: name ?? text("spending.former"),
    begun: moment(beginn, state.zeit),
    text: tokens(size),
    share: share(size, most),
  }));
}

/** Was die Karten der letzten 7 Tage kosteten: erst, woran noch jemand sitzt, dann die zuletzt abgegebenen. @param {string | null} office aus `scope` */
export function cards(state, office) {
  const found = state.bueros.filter(({ id }) => office === ALL || id === office).flatMap(({ id, verbrauch }) => (verbrauch?.karten ?? []).map((card) => ({ ...card, buero: id })));
  const when = ({ abgegeben }) => (abgegeben ? Date.parse(abgegeben) : Infinity);
  const newest = found.sort((a, b) => (when(a) === when(b) ? 0 : when(b) - when(a))).slice(0, CARDS);
  const most = Math.max(0, ...newest.map(({ verbrauch }) => verbrauch?.gewichtet ?? 0));
  return newest.map(({ buero, nummer, titel, person, name, abgegeben, verbrauch }) => ({
    id: `${buero}-${nummer}`,
    title: text("spending.card_title", { number: nummer, title: titel }),
    person,
    name: name ?? text("spending.former"),
    ended: abgegeben ? moment(abgegeben, state.zeit) : text("spending.card_running"),
    text: verbrauch ? tokens(verbrauch.gewichtet) : UNKNOWN,
    share: share(verbrauch?.gewichtet ?? 0, most),
    answers: verbrauch ? number(verbrauch.antworten) : UNKNOWN,
  }));
}

/** Der Verbrauch einer Person heute, für ihre Karte; `null`, solange er unbekannt ist. */
export function today({ verbrauch_heute: spent }, office) {
  if (!spent) return null;
  const facts = row(spent, office.verbrauch_heute?.gewichtet ?? 0);
  return { weighted: facts.weighted, answers: text("card.answers", { count: spent.antworten }), part: facts.part, share: facts.share, reread: spent.neu_eingelesen ? facts.reread : "" };
}

/** Der Verbrauch heute für die Leiste unten, `office` aus `scope`. */
export function sumToday({ bueros }, office) {
  const spent = bueros.filter(({ id }) => office === ALL || id === office).map(({ verbrauch_heute }) => verbrauch_heute);
  const known = spent.length > 0 && spent.every(Boolean);
  return { label: office === ALL ? text("spending.all_today") : text("spending.team_today"), text: known ? tokens(spent.reduce(add).gewichtet) : UNKNOWN };
}

/** Beide Limits mit einem Satz, ob sie reichen. */
export function limits({ limits: known, zeit, quellen = [] }) {
  // Die Quelle antwortet, hat aber nichts: Auf diesem PC schreibt niemand das Limit auf.
  if (!known && quellen.some(({ name, ok }) => name === "Limit" && ok)) {
    return { windows: windows(null, zeit, () => text("spending.limit_none")), measured: "", about: text("spending.limit_why") };
  }
  return {
    windows: windows(known, zeit, (limit) => (limit ? outlook(limit, zeit) : text("spending.limit_unknown"))),
    measured: known ? `${text("spending.measured", { time: moment(known.stand, zeit) })} ` : "",
    about: text("spending.account"),
  };
}

function windows(known, now, sentence) {
  const one = (id, name, limit) => ({
    id,
    name,
    text: limit ? percent(limit.prozent) : UNKNOWN,
    share: limit ? Math.min(1, limit.prozent / 100) : 0,
    resets: limit ? text("spending.resets", { day: day(limit.neu_um, now), time: clock(limit.neu_um) }) : "",
    outlook: sentence(limit),
  });
  return [one("woche", text("spending.week"), known?.woche), one("fuenf_stunden", text("spending.five_hours"), known?.fuenf_stunden)];
}

/**
 * Codex zählt für sich: Es läuft mit einem anderen Abo.
 * @param {string | null} office aus `scope`
 * @returns `null`, solange es von Codex nichts zu sagen gibt
 */
export function codex({ bueros, codex_limits: known, zeit }, office) {
  if (!known && bueros.every(({ codex_heute: used }) => !used)) return null;
  const used = bueros.filter(({ id }) => office === ALL || id === office).flatMap(({ codex_heute: each }) => each ?? []);
  const sum = (part) => used.reduce((whole, each) => whole + each[part], 0);
  const amounts = { count: sum("auftraege"), tokens: tokens(sum("gesamt")), cached: tokens(sum("cache_lesen")), output: tokens(sum("ausgabe")) };
  return {
    // Nicht jedes Abo hat beide Fenster.
    windows: known ? windows(known, zeit, (limit) => (limit ? "" : text("codex.unknown"))) : [],
    today: used.length ? text("codex.today", amounts) : text("codex.none"),
    measured: known ? text("spending.measured", { time: moment(known.stand, zeit) }) : "",
  };
}

function outlook({ prozent, je_stunde: pace, aufgebraucht_um: until }, now) {
  if (prozent >= 100) return text("spending.used_up");
  if (until) return text("spending.runs_out", { when: around(until, now) });
  return pace === null ? text("spending.no_forecast") : text("spending.enough");
}

const HOUR = 3_600_000;

function day(time, now) {
  const days = Math.floor(wall(time) / (24 * HOUR)) - Math.floor(wall(now) / (24 * HOUR));
  if (days === 0) return text("day.today");
  return days === 1 ? text("spending.tomorrow") : weekday(time);
}

/** „Donnerstag gegen 14 Uhr“: genauer weiß es niemand. */
function around(time, now) {
  const rounded = new Date(Math.max(Math.round(wall(time) / HOUR) * HOUR, wall(now))).toISOString();
  return text("spending.around", { day: day(rounded, now), hour: Number(clock(rounded).slice(0, 2)) });
}

/** Wie voll der Kontext einer Person ist, für ihre Karte. */
export function context({ kontext, zustand }, now) {
  if (!kontext) return { text: text("context.unknown"), share: null, hints: [] };
  const { tokens: used, voll_bei: full, cache_warm_bis: warm } = kontext;
  const filled = full ? used / full : null;
  const hints = full ? [] : [text("context.full_unknown")];
  if (nearlyFull({ kontext })) hints.push(text("context.good_place"));
  if (warm && (zustand === "frei" || zustand === "hold")) {
    hints.push(
      Date.parse(now) < Date.parse(warm)
        ? text("context.cost_after", { time: moment(warm, now) })
        : text("context.cost_now"),
    );
  }
  return {
    text: full ? text("context.filled", { used: tokens(used), full: tokens(full), part: percent(filled * 100) }) : tokens(used),
    share: filled === null ? null : Math.min(1, filled),
    hints,
  };
}

/** Dann lohnt sich eine Übergabe an eine frische Sitzung. */
export const nearlyFull = ({ kontext }) => Boolean(kontext?.voll_bei) && kontext.tokens / kontext.voll_bei > NEARLY_FULL;

/** Wie hoch sich das Papier auf dem Tisch stapelt, von 0 bis `SHEAVES`. */
export function papers({ kontext, zustand, taetigkeit }) {
  // Wer zusammenfasst, sortiert genau diesen Stapel.
  if (!kontext || zustand === "weg" || taetigkeit === "fasst_zusammen") return 0;
  return Math.min(SHEAVES, Math.max(1, Math.round((kontext.tokens / (kontext.voll_bei ?? USUAL_CONTEXT)) * SHEAVES)));
}
