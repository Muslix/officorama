// Eine Wahl des Nutzers, die dieser Browser behält: welches Büro, was gelesen ist. Einstellungen stehen beim Server (ADR 0046).

/**
 * @param {object} setting
 * @param {() => Storage} setting.storage holt den Speicher; blockiert der Browser ihn, wirft schon das
 * @param {string} setting.key
 * @param {string[]} [setting.choices] alle Möglichkeiten, die erste gilt ohne eigene Wahl; ohne Angabe geht alles
 */
export function remembered({ storage, key, choices }) {
  let value = choices?.[0] ?? null;
  try {
    const saved = storage().getItem(key);
    if (!choices || choices.includes(saved)) value = saved;
  } catch {
    // Ohne Speicher gilt die Vorgabe.
  }
  return {
    get value() {
      return value;
    },
    set(next) {
      value = next;
      try {
        storage().setItem(key, next);
      } catch {
        // Ohne Speicher gilt die Wahl, bis die Seite neu geladen wird.
      }
    },
  };
}
