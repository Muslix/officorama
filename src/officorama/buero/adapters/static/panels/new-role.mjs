// Das Formular „Neue Rolle“ (Spec 10): in der Ansicht „Team“, im Fenster zum Starten und unter „Team starten“ dasselbe.

import { addRole } from "../actions.mjs";
import { deletes, roomForTask, wanted } from "../casting.mjs";
import { button, create, keyed, once, say, write } from "../dom.mjs";
import { LONGEST_ROLE, LONGEST_TASK, outfits, suggestedOutfit, usualOutfit } from "../founding.mjs";
import { versions } from "../models.mjs";
import { text } from "../texts.mjs";
import { modelFields } from "./model.mjs";

/** Was auf einem Tisch stehen kann, in der Sprache von jetzt. */
export function offerOutfits(select) {
  keyed(select, outfits(), ({ id }) => Object.assign(create("option"), { value: id }), (node, { name }) => write(node, name));
}

/** Ein Feld samt Beschriftung. */
export function field(tag, key, longest) {
  const input = create(tag);
  if (longest) Object.assign(input, { maxLength: longest, autocomplete: "off", spellcheck: false });
  const label = create("label");
  label.append(say(create("span"), { text: key }), input);
  return { input, label };
}

/**
 * Das Formular bleibt stehen, bis der Stand die neue Rolle kennt: Erst dann lässt sie sich wählen und starten.
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {(words: string, good?: boolean) => void} actions.tell
 * @param {(role: string) => void} actions.added sie ist da, und das Formular ist zu
 * @param {() => void} actions.cancelled der Nutzer hat es sich anders überlegt
 */
export function newRoleForm({ server, tell, added, cancelled }) {
  const root = create("form", "", "new-role");
  root.hidden = true;
  let office = null;
  /** Was der Nutzer für eine eigene Rolle gewählt hat, auch während im Feld gerade eine bekannte steht; `null`: noch nichts, dann gilt der Vorschlag. */
  let picked = null;
  const outfitOf = (role) => picked ?? suggestedOutfit(role) ?? "";
  /** So heißt, was angelegt ist und im Stand noch fehlt. */
  let coming = null;

  const name = field("input", "crew.name", LONGEST_ROLE);
  const task = field("input", "crew.task", LONGEST_TASK);
  const desk = field("select", "crew.outfit");
  name.label.classList.add("called");
  task.label.classList.add("does");
  name.input.required = true;
  name.input.addEventListener("input", renderDesk);
  task.input.addEventListener("input", renderAsking);
  desk.input.addEventListener("change", () => (picked = desk.input.value));
  const model = modelFields(() => {}, { inherits: true });
  const asking = create("label", "", "asking");
  const ask = Object.assign(create("input"), { type: "checkbox" });
  ask.addEventListener("change", renderAsking);
  asking.append(ask, say(create("span"), { text: "crew.ask_first" }), say(create("span", "", "hint"), { text: "crew.ask_first_hint" }));
  const keep = say(create("button", "", "choice"), { text: "crew.create" });
  const press = create("div", "", "press");
  press.append(keep, say(button("", "quiet-button", cancel), { text: "crew.cancel" }));
  root.append(say(create("h3"), { text: "crew.new_role" }), name.label, task.label, asking, model.root, desk.label, press);

  root.addEventListener("submit", (event) => {
    event.preventDefault();
    if (name.input.value.trim() && !coming) once(keep, submit);
  });
  root.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    cancel();
  });

  function cancel() {
    stop();
    tell("");
    cancelled();
  }

  function stop() {
    root.hidden = true;
    coming = null;
  }

  async function submit() {
    const where = office.id;
    const role = wanted(office, name.input.value, task.input.value, !asking.hidden && ask.checked);
    const outfit = usualOutfit(role.name.trim()) === null ? outfitOf(role.name.trim()) : "";
    const { answer, trouble } = await addRole(server, where, { ...role, mit: model.value(), ausstattung: outfit || null });
    if (where !== office.id || root.hidden) return;
    if (trouble) return tell(trouble);
    coming = answer.rolle;
    arrive();
  }

  function arrive() {
    if (!coming || !office.rollen.some((each) => each.name === coming)) return;
    const role = coming;
    stop();
    added(role);
  }

  /** Bei einer Rolle, die das Büro kennt, steht da, was sie mitbringt. */
  function renderDesk() {
    const role = name.input.value.trim();
    const usual = usualOutfit(role);
    offerOutfits(desk.input);
    desk.input.disabled = usual !== null;
    desk.input.title = usual === null ? "" : text("crew.outfit_usual");
    desk.input.value = usual ?? outfitOf(role);
  }

  function renderAsking() {
    asking.hidden = !deletes(task.input.value);
    task.input.maxLength = roomForTask(office, !asking.hidden && ask.checked);
  }

  function render(next, offices) {
    office = next;
    model.name(versions(offices, office.id), office.modelle.alle);
    renderDesk();
    renderAsking();
  }

  return {
    root,
    stop,
    /** Öffnet es leer, der Cursor steht im Namen. */
    start(next, offices) {
      name.input.value = task.input.value = "";
      picked = null;
      ask.checked = true;
      coming = null;
      model.set(null, next.modelle.alle.aufwand);
      render(next, offices);
      root.hidden = false;
      name.input.focus({ preventScroll: true });
    },
    /** Der neue Stand desselben Büros. Was der Nutzer schreibt, bleibt. */
    show(next, offices) {
      if (root.hidden) return;
      render(next, offices);
      arrive();
    },
  };
}
