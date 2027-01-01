// Die Knöpfe „An … geben“ an einer verwaisten Karte, in der Spalte und in der offenen Karte (Spec 8).

import { button, once, refill } from "../dom.mjs";
import { text } from "../texts.mjs";

/**
 * @param {HTMLElement} root
 * @param {{id: string, name: string}[]} heirs wem der Nutzer sie geben kann; leer: kein Knopf
 * @param {unknown[]} about um welche Karte es geht
 * @param {(heir: {id: string, name: string}) => Promise<void>} give
 */
export function heirButtons(root, heirs, about, give) {
  root.hidden = !heirs.length;
  refill(root, [heirs, about], () => heirs.map((heir) => {
    const press = button(text("kanban.pass_on", { who: heir.name }), "choice", () => once(press, () => give(heir)));
    return press;
  }));
}
