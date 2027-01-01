// Wie eine Sitzung, die der Nutzer selbst im Terminal gestartet hat, ans Board kommt: mit einem Befehl zum Kopieren.

import { button, create, once, write } from "../dom.mjs";
import { text } from "../texts.mjs";

/**
 * @param {object} actions
 * @param {(person: string) => Promise<{answer: {befehl: string} | null, trouble: string | null}>} actions.command
 * @param {(text: string) => Promise<void>} actions.copy
 * @param {(person: string, words: {said?: string, trouble?: string | null}) => void} say was dazu unten in der Karte steht
 */
export function joiningPart({ command, copy }, say) {
  let shown = null;
  const root = create("div", "", "joining");
  const ask = button(text("joining.show"), "quiet-button", () => once(ask, async () => {
    const person = shown;
    const { answer, trouble } = await command(person);
    if (person !== shown) return;
    say(person, { trouble });
    if (!answer) return;
    write(line, answer.befehl);
    fold(false);
    take.focus();
  }));
  const how = create("p", text("joining.how"), "quiet");
  const line = create("code");
  const take = button(text("model.copy"), "quiet-button", async () => {
    try {
      await copy(line.textContent);
      say(shown, { said: text("joining.copied") });
    } catch {
      say(shown, { trouble: text("model.not_copied") });
    }
  });
  take.ariaLabel = text("joining.copy");
  const row = create("p", "", "command");
  row.append(line, take);
  const offer = create("p", text("joining.offer"), "quiet");
  root.append(offer, ask, how, row);
  root.hidden = true;
  fold(true);

  function fold(folded) {
    offer.hidden = ask.hidden = !folded;
    how.hidden = row.hidden = folded;
  }

  return {
    root,
    /** @param {string | null} person `null`: Gerade gibt es hier nichts anzubieten. */
    show(person) {
      root.hidden = person === null;
      if (person === shown) return;
      shown = person;
      fold(true);
    },
  };
}
