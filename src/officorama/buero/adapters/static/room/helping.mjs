// Wer als Helfer im Raum ist und wo er sitzt: Aus dem Stand wird je Helfer ein Hocker bei der Person, für die er arbeitet.
// Reine Logik. Wie er dorthin kommt, steht in `crew.mjs`. Einem Tisch des Teams nimmt ein Helfer nie den Platz weg.

import { CORNER, DESKS, HELPER_SEATS, isHelperSeat } from "./floorplan.mjs";

/** Wer kürzer arbeitet, erscheint nur in der Karte: Sonst wäre an der Tür ständig Betrieb (Spec 2), in Sekunden. */
export const SHORT = 10;

const ACTS = { liest: "sichtet", schreibt: "schreibt", fuehrt_aus: "wartet_ab", denkt: "gruebelt" };
const DESK_IDS = DESKS.map(({ id }) => id);
/** Vorn zuerst: Dort gehört selten jemandem ein Tisch, und man sieht den Gast gut. */
const FOR_GUESTS = [...DESK_IDS].reverse();
const PREFIX = "helfer:";

/** So heißt ein Helfer unter den Menschen im Raum. */
export const memberOf = (id) => `${PREFIX}${id}`;
/** Die Kennung eines Helfers aus dem Raum; `null` für alle anderen. */
export const helperOf = (member) => (member?.startsWith(PREFIX) ? member.slice(PREFIX.length) : null);

const stoolsOf = (table) => HELPER_SEATS.filter(({ id }) => id.startsWith(`hocker_${table}_`)).map(({ id }) => id);
/** Der Tisch zu einem Platz: der, vor dem der Hocker steht, oder der, an dem jemand selbst sitzt. */
export const tableOf = (place) => (isHelperSeat(place) ? place.slice("hocker_".length, place.lastIndexOf("_")) : place);

const longEnough = ({ seit }, now) => (Date.parse(now) - Date.parse(seit)) / 1000 >= SHORT;

/** Alle Helfer eines Büros mit der Person, für die sie arbeiten; `null` für einen Gast. */
export const helpersIn = (office) => [
  ...office.personen.flatMap((person) => (person.helfer ?? []).map((helper) => ({ helper, person }))),
  ...(office.gaeste ?? []).map((helper) => ({ helper, person: null })),
];

/** An wessen Tisch die Helfer einer Person sitzen. Ist sie weg und sitzt dort jetzt jemand anderes, gehen sie in die Ecke. */
function tableFor(person, office) {
  if (!DESK_IDS.includes(person.tisch)) return CORNER;
  const other = person.zustand === "weg" && office.personen.some(({ id, tisch, zustand }) => id !== person.id && tisch === person.tisch && zustand !== "weg");
  return other ? CORNER : person.tisch;
}

/**
 * @param {object} office ein Büro aus dem Stand
 * @param {string} now `zeit` aus dem Stand
 * @param {Map<string, {place: string}>} before das vorige Ergebnis: Wer schon sitzt, rückt nicht
 * @param {Map<string, string>} sitting wer gerade wo sitzt: Wer fertig ist, räumt seinen Platz erst noch
 * @returns {{goals: Map<string, object>, more: {table: string, person: string | null, helpers: object[]}[]}} `goals` je Helfer im Raum,
 *   `more` je Tisch, wer dort keinen Hocker mehr hat
 */
export function helping(office, now, before = new Map(), sitting = new Map()) {
  const working = helpersIn(office).filter(({ helper }) => helper.stand === "arbeitet" && longEnough(helper, now));
  const owned = new Set([...(office.rollen ?? []), ...office.personen].map(({ tisch }) => tisch));
  const free = FOR_GUESTS.filter((desk) => !owned.has(desk));
  const staying = new Set(working.map(({ helper }) => memberOf(helper.id)));
  const taken = new Set([...sitting].filter(([id]) => !staying.has(id)).map(([, place]) => place));
  const goals = new Map();
  const more = new Map();
  const seat = ({ helper, person }, place) => {
    taken.add(place);
    goals.set(memberOf(helper.id), { seat: place, place, act: ACTS[helper.taetigkeit] ?? "gruebelt", helper, person: person?.id ?? null });
  };

  // Wer schon sitzt, behält seinen Platz, solange er zu seiner Person passt. Ein Hocker gehört niemandem, ein freier Tisch schon bald.
  const waiting = working.filter((one) => {
    const place = before.get(memberOf(one.helper.id))?.place;
    if (!place || taken.has(place)) return true;
    const fits = one.person ? isHelperSeat(place) && tableOf(place) === tableFor(one.person, office) : isHelperSeat(place) || free.includes(place);
    if (fits) seat(one, place);
    return !fits;
  });
  for (const one of waiting) {
    const table = one.person ? tableFor(one.person, office) : CORNER;
    const places = [...(one.person ? [] : free), ...stoolsOf(table)];
    const place = places.find((each) => !taken.has(each));
    if (place) {
      seat(one, place);
      continue;
    }
    const rest = more.get(table) ?? { table, person: one.person?.id ?? null, helpers: [] };
    rest.helpers.push(one.helper);
    more.set(table, rest);
  }
  return { goals, more: [...more.values()] };
}

/** Wie ein Helfer geht: Ist er fertig, legt er sein Ergebnis auf den Tisch, sonst klappt er nur den Laptop zu. In der Ecke steht kein Tisch. */
export const farewell = (helper, place) => (helper?.stand === "fertig" && tableOf(place) !== CORNER ? "bringt" : "klappt_zu");
