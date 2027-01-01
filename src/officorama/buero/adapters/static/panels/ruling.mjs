// Eine vorgeschlagene Regel entscheiden (Spec 6): ein Klick genügt, ändern geht auch. Dieselbe Form unter „Für dich“, in den Zahlen und im Team.

import { create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { LONGEST_RULE } from "../guidelines.mjs";
import { amended, choices } from "../ruling.mjs";

const LONGEST_CHANGE = 200;

/**
 * @param {(office: string, number: number, wanted: object) => Promise<{trouble: string | null}>} decide
 * @param {boolean} more.own eine Arbeitsregel, keine Änderung aus einem Meeting
 */
export function rulingForm(decide, { own = false } = {}) {
  const root = create("div", "", "ruling");
  root.setAttribute("role", "group");
  say(root, { label: own ? "rulebook.proposal" : "ruling.title" });
  /** Was gerade zu entscheiden ist, und wofür die Felder gefüllt sind. */
  let [current, filled] = [null, {}];

  const yes = sayingButton("ruling.yes", "choice", () => send(yes, { art: "bestaetigen" }));
  const change = sayingButton("ruling.change", "choice", () => {
    form.hidden = !form.hidden;
    change.setAttribute("aria-expanded", `${!form.hidden}`);
    if (!form.hidden) words.focus();
  });
  change.setAttribute("aria-expanded", "false");
  const no = sayingButton("ruling.no", "choice", () => send(no, { art: "ablehnen" }));
  const end = sayingButton("ruling.end", "choice", () => send(end, { art: "beenden" }));
  const tools = create("div", "", "options");
  tools.append(yes, change, no, end);

  const words = say(Object.assign(create("textarea"), { rows: 2, required: true, maxLength: own ? LONGEST_RULE : LONGEST_CHANGE }), { label: own ? "rulebook.words" : "ruling.words" });
  const roles = create("fieldset");
  const boxes = create("div", "", "boxes");
  roles.append(say(create("legend"), { text: "ruling.whom" }), boxes);
  const go = say(create("button", "", "choice"), { text: "ruling.send" });
  const form = create("form", "", "amending");
  form.hidden = true;
  form.append(words, roles, go);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    send(go, amended(words.value, picked()));
  });
  const said = create("p", "", "said trouble");
  said.setAttribute("aria-live", "polite");
  root.append(tools, form, said);

  const send = (node, wanted) => once(node, async () => {
    const { office, number } = current;
    const { trouble } = await decide(office, number, wanted);
    write(said, trouble ?? "");
  });

  function shut() {
    form.hidden = true;
    change.setAttribute("aria-expanded", "false");
  }

  const picked = () => [...boxes.querySelectorAll("input:checked")].map(({ value }) => value);

  return {
    root,
    /** Was der Nutzer gerade anders haben will und noch nicht abgeschickt hat; `null`, wenn nichts. */
    draft: () => (form.hidden || words.value === current.change ? null : { words: words.value, roles: picked() }),
    /** @param {{office: string, number: number, change: string, roles: string[], crew: string[], open: boolean, valid: boolean} | null} next */
    show(next) {
      root.hidden = !next || (!next.open && !next.valid);
      if (root.hidden) return;
      current = next;
      yes.hidden = change.hidden = no.hidden = !next.open;
      end.hidden = !next.valid;
      if (!next.open) shut();
      // Was der Nutzer gerade schreibt, überschreibt kein neuer Stand.
      const [which, key] = [JSON.stringify([next.office, next.number]), JSON.stringify([next.change, next.roles])];
      if (which === filled.which && (key === filled.key || !form.hidden)) return;
      filled = { which, key };
      shut();
      write(said, "");
      words.value = next.change;
      boxes.replaceChildren();
      keyed(boxes, choices(next.crew, next.roles), ({ id, on }) => {
        const label = create("label");
        label.append(Object.assign(create("input"), { type: "checkbox", value: id, checked: on }), create("span", id));
        return label;
      }, () => {});
    },
  };
}
