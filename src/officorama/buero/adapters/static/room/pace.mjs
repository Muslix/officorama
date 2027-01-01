// Wie viel Zeit ein Bild weitergeht. Der Browser ruft nur auf, solange die Seite zu sehen ist; danach fehlt Zeit.

/** Fehlt so viel, war die Seite verdeckt oder der Rechner im Ruhezustand: Niemand holt seinen Weg nach. */
export const MISSED = 1;
/** Länger ist ein Schritt nie. Stockt der Rechner kurz, geht es langsamer weiter statt in Sprüngen. */
export const STEP = 0.05;

/**
 * @param {number | null} last Zeit des vorigen Bildes in Millisekunden, `null` vor dem ersten
 * @param {number} time Zeit dieses Bildes in Millisekunden
 * @param {boolean} moving der Schalter „Bewegung“
 * @returns {{passed: number, jump: boolean, step: number}} Sekunden seit dem vorigen Bild; ob alle gleich ans Ziel
 *   gehören; sonst, um wie viele Sekunden es weitergeht
 */
export function pace(last, time, moving) {
  const passed = last === null ? 0 : Math.max(0, (time - last) / 1000);
  const jump = !moving || passed > MISSED;
  return { passed, jump, step: jump ? 0 : Math.min(passed, STEP) };
}
