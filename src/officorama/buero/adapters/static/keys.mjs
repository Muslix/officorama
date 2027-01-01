// Was eine Taste bedeutet (Spec 2). Reine Logik, der Browser liefert nur das Ereignis.

const VIEWS = { l: "load", a: "tasks", v: "spending", t: "day", f: "forYou", m: "media", e: "settings" };

/**
 * @param {KeyboardEvent} event
 * @param {object} page
 * @param {boolean} page.typing ob gerade in ein Feld geschrieben wird
 * @param {boolean} page.covered ob eine Liste offen ist, die `Esc` selbst schließt
 * @returns {{person: number} | {building: true} | {view: "load" | "tasks" | "spending" | "day" | "forYou" | "media" | "settings"} | {close: true} | null} `person` zählt ab 0, `view` öffnet oder schließt sich
 */
export function wishOf({ key, ctrlKey, altKey, metaKey, defaultPrevented }, { typing, covered }) {
  if (ctrlKey || altKey || metaKey || defaultPrevented) return null;
  if (key === "Escape") return covered ? null : { close: true };
  if (typing) return null;
  if (key === "0") return { building: true };
  if (/^[1-9]$/.test(key)) return { person: Number(key) - 1 };
  const view = VIEWS[key.toLowerCase()];
  return view ? { view } : null;
}
