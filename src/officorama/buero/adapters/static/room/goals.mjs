// Was jeder im Büro tun soll: aus dem Stand wird je Person ein Ort und eine Tätigkeit. Reine Logik.
// Wie sie dorthin kommt, steht in `crew.mjs`, wie es aussieht, in `motions.mjs`.

import { LEANING_PLACE, PLACES, seating } from "./floorplan.mjs";
import { cleaners, isMopPlace, nextSpot } from "./mopping.mjs";

/** So viele Minuten sitzt jemand ohne Arbeit still, dann geht es in die Kaffeeecke (Spec 2). */
const COFFEE_AFTER = 5;
const COFFEE = PLACES.filter(({ id }) => id.startsWith("kaffee_")).map(({ id }) => id);
const STANDS = new Set(PLACES.filter(({ pose }) => pose === "stand").map(({ id }) => id));

const WORK = new Set(["liest", "schreibt", "testet", "rendert", "denkt", "fasst_zusammen"]);
const CONDITIONS = { wartet_auf_dich: "meldet", hold: "haelt", frei: "ruht", unbekannt: "ruht" };

/** Was man am eigenen Platz sieht. Arbeitet jemand ohne bekannte Tätigkeit, denkt er nach. */
export function actOf({ zustand, taetigkeit }) {
  return CONDITIONS[zustand] ?? (WORK.has(taetigkeit) ? taetigkeit : "denkt");
}

/** Womit jemand beim Putzen weitermachen kann. Zusammengefasst wird am Tisch, und auf den Renderer wartet man davor. */
const MOPS = new Set(["liest", "schreibt", "testet", "denkt"]);

const minutesFree = ({ zustand, seit }, now) => (zustand === "frei" ? (Date.parse(now) - Date.parse(seit)) / 60_000 : 0);

/**
 * @param {object} office ein Büro aus dem Stand
 * @param {string} now `zeit` aus dem Stand; die eigene Uhr gilt nicht (Spec 5)
 * @param {Map<string, {seat: string, place: string, act: string}>} before das vorige Ergebnis, damit jeder seinen Platz behält
 * @returns {Map<string, {seat: string, place: string, act: string, mops?: true}>} `mops`, wer putzt; nur wer da ist und einen Platz hat
 */
export function goals(office, now, before = new Map()) {
  const present = office.personen.filter(({ zustand }) => zustand !== "weg");
  const seats = seating(present, new Map([...before].map(([id, { seat }]) => [id, seat])));
  const testing = new Map(office.godot.map(({ platz, person }) => [person, `test_${platz}`]));
  /** Verteilt knappe Plätze: Wer schon dort ist, bleibt, sonst der Reihe nach. */
  const share = (spots, wanting) => {
    const given = new Map(wanting.filter(({ id }) => spots.includes(before.get(id)?.place)).map(({ id }) => [id, before.get(id).place]));
    const free = spots.filter((spot) => ![...given.values()].includes(spot));
    for (const { id } of wanting) if (!given.has(id) && free.length) given.set(id, free.shift());
    return given;
  };
  const watching = share(["render"], present.filter((person) => actOf(person) === "rendert"));
  const resting = share(COFFEE, present.filter((person) => minutesFree(person, now) >= COFFEE_AFTER));
  const cleaning = new Set(cleaners({ ...office, personen: present }).map(({ id }) => id));
  const leaning = share([LEANING_PLACE.id], present.filter((person) => cleaning.has(person.id) && person.zustand === "frei" && !resting.has(person.id)));
  const mopping = [...cleaning].map((id) => before.get(id)?.place).filter(isMopPlace);
  /** Wo sie wischt: Wer schon dabei ist, bleibt an seiner Stelle; weiter zieht sie in `crew.mjs`. */
  const spot = (id) => {
    const place = before.get(id)?.place;
    if (isMopPlace(place)) return place;
    const next = nextSpot(null, mopping);
    if (next) mopping.push(next);
    return next;
  };
  /** Wer putzt, tut fast alles mit dem Mopp in der Hand. */
  const withMop = (id, act) => {
    if (leaning.has(id)) return { place: LEANING_PLACE.id, act: "lehnt" };
    const place = MOPS.has(act) || act === "haelt" ? spot(id) : null;
    return place && { place, act: act === "haelt" ? "haelt_inne" : "wischt" };
  };

  const found = new Map();
  for (const person of present) {
    const seat = seats.get(person.id);
    if (!seat) continue;
    const act = actOf(person);
    const station = testing.get(person.id);
    // Wer wartet, bleibt, wo er ist; wer nichts tut oder angehalten ist, braucht keinen Testrechner.
    if (STANDS.has(station) && (WORK.has(act) || act === "meldet")) {
      found.set(person.id, { seat, place: station, act: act === "meldet" ? act : "testet" });
    } else if (watching.has(person.id)) found.set(person.id, { seat, place: "render", act });
    else if (resting.has(person.id)) found.set(person.id, { seat, place: resting.get(person.id), act: "kaffee" });
    else found.set(person.id, { seat, place: seat, act, ...(cleaning.has(person.id) && withMop(person.id, act)) });
    if (cleaning.has(person.id)) found.get(person.id).mops = true;
  }
  return found;
}
