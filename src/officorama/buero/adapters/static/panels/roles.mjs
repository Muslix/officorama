// Die Rollen zur Auswahl, im Fenster zum Starten und in der Karte: jede ein Knopf mit einem Satz, was sie macht.

import { button, create, keyed, write } from "../dom.mjs";
import { choices } from "../roles.mjs";
import { deskColour } from "../room/colours.mjs";

let made = 0;

/** @param {(role: string) => void} pick */
export function roleChoices(pick) {
  const root = create("div", "", "known");

  function make({ name }) {
    const press = button("", "choice", () => pick(name));
    const [called, does] = [create("strong"), create("span")];
    // Der Knopf heißt wie die Rolle. Der Satz gehört nicht zum Namen, vorgelesen wird er als Beschreibung.
    made += 1;
    does.id = `role-${made}-does`;
    does.setAttribute("aria-hidden", "true");
    press.setAttribute("aria-describedby", does.id);
    press.append(called, does);
    return press;
  }

  return {
    root,
    /** @param {object} office aus dem Stand @param {string | null} chosen */
    show(office, chosen) {
      keyed(root, choices(office), make, (press, { name, does, whole, desk }) => {
        const [called, sentence] = press.children;
        write(called, name);
        write(sentence, does);
        press.title = whole;
        press.style.setProperty("--role", deskColour(desk));
        press.setAttribute("aria-pressed", String(name === chosen));
      });
    },
  };
}
