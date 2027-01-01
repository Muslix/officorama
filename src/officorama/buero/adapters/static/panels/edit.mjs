// Ein Büro umbenennen oder aus der Liste nehmen.

import { closeOffice, renameOffice } from "../actions.mjs";
import { create, say, sayingButton } from "../dom.mjs";

/** So lang darf ein Name sein (Spec 5). */
const LONGEST = 80;

/**
 * @param {HTMLElement} root
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} done es hat geklappt
 */
export function officeEdit(root, server, done) {
  let office = null;
  const form = create("form", "", "own");
  const label = create("label");
  const name = create("input");
  Object.assign(name, { type: "text", maxLength: LONGEST, autocomplete: "off", spellcheck: false });
  label.append(say(create("span"), { text: "edit.name" }), name);
  const save = say(create("button", "", "choice"), { text: "edit.save" });
  form.append(label, save);
  const hint = say(create("p", "", "note"), { text: "edit.empty" });
  const said = create("p", "", "said trouble");
  said.setAttribute("role", "status");
  const path = create("p", "", "path");
  const close = sayingButton("edit.remove", "choice", () => ask(closeOffice(server, office.id)));
  root.replaceChildren(
    say(create("h2"), { text: "bar.edit" }), form, hint, said,
    say(create("h3"), { text: "edit.folder" }), path, close, say(create("p", "", "note"), { text: "edit.promise" }),
  );

  async function ask(answer) {
    save.disabled = close.disabled = true;
    said.textContent = "";
    const { trouble } = await answer;
    save.disabled = close.disabled = false;
    if (trouble) said.textContent = trouble;
    else done();
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    ask(renameOffice(server, office.id, name.value));
  });

  return {
    /** Beim Öffnen: Ab jetzt gehört die Liste diesem Büro, auch wenn der Stand sich ändert. */
    open(next) {
      office = next;
      name.value = next.name;
      path.textContent = next.ordner;
      said.textContent = "";
    },
  };
}
