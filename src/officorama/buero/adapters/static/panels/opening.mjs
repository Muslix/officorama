// „Büro eröffnen“: mit dem Ordnerdialog von Windows, aus den zuletzt benutzten Ordnern oder über einen Pfad.
// Dasselbe steht in der Liste an der Leiste und auf der leeren Seite.

import { chooseFolder, folders, openOffice } from "../actions.mjs";
import { moment } from "../amounts.mjs";
import { button, create, say as sayFixed, sayingButton } from "../dom.mjs";
import { text as phrase } from "../texts.mjs";

/**
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {(office: string) => void} opened das Büro ist eröffnet, oder es gab es schon
 */
export function openingForm(server, opened) {
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const choose = sayingButton("opening.choose", "main-button", fromDialog);
  const recent = create("section");
  const rows = create("ul", "", "folders");
  recent.append(sayFixed(create("h3"), { text: "opening.recent" }), rows);
  const form = create("form", "", "own");
  const label = create("label");
  const hint = sayFixed(create("span"), { text: "opening.path" });
  const path = create("input");
  Object.assign(path, { type: "text", required: true, autocomplete: "off", spellcheck: false });
  sayFixed(path, { example: "opening.example" });
  label.append(hint, path);
  const go = sayFixed(create("button", "", "choice"), { text: "opening.open" });
  form.append(label, go);
  const root = create("div", "", "opening");
  root.append(choose, said, recent, form);
  choose.hidden = recent.hidden = true;

  function say(text, trouble = false) {
    said.textContent = text;
    said.classList.toggle("trouble", trouble);
  }

  function busy(on) {
    for (const press of root.querySelectorAll("button")) press.disabled = on;
  }

  async function open(folder) {
    busy(true);
    say("");
    const { answer, trouble } = await openOffice(server, folder);
    busy(false);
    if (trouble) return say(trouble, true);
    path.value = "";
    opened(answer.id);
  }

  async function fromDialog() {
    choose.disabled = true;
    say(phrase("backups.dialog_open"));
    const { answer, trouble } = await chooseFolder(server);
    choose.disabled = false;
    if (trouble) return say(trouble, true);
    say("");
    if (answer.ordner) await open(answer.ordner);
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    open(path.value);
  });

  function suggestion({ ordner, name, zeit }, now) {
    const row = create("li");
    const press = button("", "folder", () => open(ordner));
    press.title = ordner;
    press.append(create("strong", name), create("span", moment(zeit, now), "when"), create("span", ordner, "where"));
    row.append(press);
    return row;
  }

  return {
    root,
    /** Fragt neu, welche Ordner es gibt. @param {string} now `zeit` aus dem Stand @returns {Promise<number>} wie viele es vorschlägt */
    async refresh(now) {
      const { dialog, zuletzt } = await folders(server);
      choose.hidden = !dialog;
      sayFixed(hint, { text: dialog ? "opening.or_path" : "opening.path" });
      recent.hidden = !zuletzt.length;
      rows.replaceChildren(...zuletzt.map((place) => suggestion(place, now)));
      return zuletzt.length;
    },
  };
}
