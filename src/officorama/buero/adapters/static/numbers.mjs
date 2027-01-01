// Die Ansicht „Zahlen“ in Worten (Spec 7): was an fertigen Karten gemessen ist, und ob eine Änderung am Ablauf geholfen hat. Reine Logik.

import { duration, FIXED, shortDate, tokens } from "./amounts.mjs";
import { ruleOf, waiting } from "./ruling.mjs";
import { number, text } from "./texts.mjs";

/** In dieser Reihenfolge stehen sie überall. Die Kennungen kommen vom Server. */
const NAMES = {
  dauer: "numbers.duration",
  als_naechstes: "numbers.waiting",
  in_arbeit: "numbers.running",
  pruefen: "numbers.checking",
  auf_dich: "numbers.user",
  wieder_offen: "numbers.reopened",
  nachrichten: "numbers.messages",
  verbrauch: "numbers.spent",
  gelesen: "numbers.read",
};
export const MEASURES = Object.keys(NAMES);
const TIMES = new Set(["dauer", "als_naechstes", "in_arbeit", "pruefen", "auf_dich"]);
const TOKENS = new Set(["verbrauch", "gelesen"]);
const VERDICTS = { geholfen: "numbers.helped", nicht_geholfen: "numbers.not_helped", nicht_messbar: "numbers.unmeasurable" };
const SIDES = [["vorher", "numbers.before"], ["nachher", "numbers.after"], ["mittendrin", "numbers.between"]];
const ONE_PLACE = { maximumFractionDigits: 1 };
/** Eine Zeile „Probe bei Regen: 3“; im Namen darf auch ein Doppelpunkt stehen. */
const CASE = /^(.+):\s*(\d+(?:[.,]\d+)?)$/;

export const measureName = (measure) => text(NAMES[measure]);
export const verdictName = (verdict) => text(VERDICTS[verdict]);

/** Was fehlt, ist nicht messbar und nie 0. @param {string | null} measure `null`: jemand hat selbst gezählt */
export function amount(measure, value) {
  if (value === null) return text("numbers.unmeasurable");
  if (TIMES.has(measure)) return value ? duration(value) : text("time.minutes", { minutes: 0 });
  return TOKENS.has(measure) ? tokens(value) : number(value, ONE_PLACE);
}

/** Der Durchschnitt derer, bei denen es gemessen ist. */
function average(cards, measure) {
  const values = cards.map(({ werte }) => werte[measure]).filter((value) => value !== null);
  return { count: values.length, mean: values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null };
}

/** Alle fertigen Karten als Tabelle, darüber der Durchschnitt. */
export function table(cards) {
  return {
    averages: MEASURES.map((measure) => {
      const { count, mean } = average(cards, measure);
      return { id: measure, name: measureName(measure), value: amount(measure, mean), count: text("numbers.cards", { count }) };
    }),
    rows: cards.map(({ nummer, titel, fertig, werte }) => ({
      id: `${nummer}`,
      title: `${nummer} · ${titel}`,
      day: shortDate(fertig),
      values: MEASURES.map((measure) => ({ text: werte[measure] === null ? "–" : amount(measure, werte[measure]), known: werte[measure] !== null })),
    })),
  };
}

/** Links in der Ansicht: je Änderung eine Zeile, die neueste zuerst. */
export const entries = (reforms) => reforms.map(({ nummer, was, urteil, ...reform }) => ({ id: `${nummer}`, title: was, verdict: urteil, note: waiting(reform) ?? verdictName(urteil) }));

/** Eine Änderung mit allem, was man für das Urteil wissen muss. */
export function detail(reform) {
  const { mass, gezaehlt, je, seit, von, besser, datei, hinweise, notizen, faelle } = reform;
  const per = je || text("numbers.per_card");
  const who = von.id === "du" ? text("numbers.by_you") : text("numbers.by", { name: von.name });
  const half = ({ faelle: count, schnitt, alle }) => ({
    value: amount(mass, schnitt),
    count: text("numbers.cases", { count }),
    // Beide Zahlen bleiben sichtbar, wenn jemand einen Fall herausnahm.
    all: alle.faelle === count ? "" : text("numbers.with_all", { value: amount(mass, alle.schnitt), count: alle.faelle }),
  });
  return {
    title: reform.was,
    /** Kommt sie aus einem Meeting: für wen sie gilt und wer sie kennt. */
    rule: ruleOf(reform),
    verdict: { id: reform.urteil, name: verdictName(reform.urteil) },
    how: datei ? text("numbers.from_file") : [
      text("numbers.how", { measure: gezaehlt || measureName(mass), per, day: shortDate(seit) }),
      who,
      besser === "weniger" ? text("numbers.less") : text("numbers.more"),
    ].join(" "),
    before: datei ? null : half(reform.vorher),
    after: datei ? null : half(reform.nachher),
    file: datei ? inFile(datei) : [],
    remarks: hinweise,
    notes: notizen.map(({ text: words, zeit }, place) => ({ id: `${place}`, text: words, day: shortDate(zeit) })),
    groups: SIDES.map(([side, key]) => ({
      id: side,
      title: text(key),
      cases: faelle.filter(({ seite }) => seite === side).map((each) => caseRow(each, mass, side)),
    })).filter(({ cases }) => cases.length),
    /** Selbst Gezähltes trägt jemand ein, alles andere zählt das Board. */
    counts: !mass && !datei,
  };
}

function caseRow({ id, text: words, wert, zeit, karte, zaehlt_nicht: out }, measure, side) {
  return {
    id: `${id}`,
    title: karte === null ? words : `${karte} · ${words}`,
    value: amount(measure, wert),
    day: shortDate(zeit),
    out: out ? text("numbers.left_out", { why: out.grund }) : "",
    /** Mittendrin zählt ohnehin keiner. */
    optional: side !== "mittendrin",
  };
}

function inFile({ rueckblick, gemessen_an, vorher, nachher, urteil }) {
  return [
    [text("numbers.file_review"), rueckblick === null ? "" : `${rueckblick}`],
    [text("numbers.file_measure"), gemessen_an],
    [text("numbers.before"), vorher],
    [text("numbers.after"), nachher],
    [text("numbers.file_verdict"), urteil],
  ].map(([name, words]) => ({ id: name, name, words: words || text("numbers.file_empty") }));
}

/**
 * Die Fälle davor, je Zeile einer mit seinem Wert.
 * @returns {{cases: {text: string, wert: number}[], wrong: string | null}} `wrong`: die erste Zeile, die sich nicht lesen lässt
 */
export function readCases(words) {
  const cases = [];
  for (const line of words.split("\n").map((each) => each.trim()).filter(Boolean)) {
    const found = CASE.exec(line);
    if (!found) return { cases: [], wrong: line };
    cases.push({ text: found[1].trim(), wert: readNumber(found[2]) });
  }
  return { cases, wrong: null };
}

/** „2,5“ wie „2.5“; `null`, wenn es keine Zahl ist. */
export function readNumber(words) {
  const value = Number(words.trim().replace(",", "."));
  return words.trim() && Number.isFinite(value) ? value : null;
}

/** Was das Formular an den Server schickt. @param {string} now Uhrzeit des Servers: Von ihr kommt die Zeitzone */
export function wish({ change, measure, own, per, enough, better, before, day, hint }, now) {
  const counted = measure ? {} : { gezaehlt: own, je: per, vorher: before };
  const zone = /(?:Z|[+-]\d\d:\d\d)$/.exec(now)[0];
  return {
    was: change,
    mass: measure || null,
    ...counted,
    genug: enough,
    besser: better,
    seit: day ? `${day}T00:00:00${zone}` : null,
    hinweis: hint,
  };
}

/** Zwischen Name und Zahl bricht nichts um. */
export const fixed = (words) => words.replaceAll(" ", FIXED);
