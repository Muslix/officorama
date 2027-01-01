// „Arbeitsregeln aufs Board holen“ groß über dem Raum (Spec 3.13): links jeder Absatz aus den Dateien des Teams mit seinem Haken, rechts, was
// dort bliebe, und der Knopf. Worte und Regeln kommen aus `bringing.mjs`.

import { bringRules, previewRules } from "../actions.mjs";
import * as bringing from "../bringing.mjs";
import { create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { crewOf, LONGEST_RULE } from "../guidelines.mjs";
import { choices as boxesFor } from "../ruling.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => void} actions.close
 * @param {(words: string) => void} actions.done die Regeln gelten; `words` sagt, wie viele neu sind
 */
export function bringingView(panel, { server, close, done }) {
  const { body, show } = frame(panel, () => text("bringing.title"), close);
  /** Das Büro, für das alles hier gilt. */
  let office = null;
  let state = null;
  /** Was der Server zuletzt in den Dateien fand, und was der Nutzer davon will. */
  let [preview, choices] = [null, {}];
  /** Welcher Absatz gerade seine Felder zeigt. */
  let opened = null;
  /** Wofür die Vorschau gelesen wurde. */
  let read = null;
  let turn = 0;
  /** Warum die Vorschau nicht dasteht, solange es noch keine gibt. */
  let unread = "";

  const total = create("p", "", "total");
  const groups = create("div", "", "items groups");
  groups.tabIndex = -1;
  const there = create("section", "", "sheet-side");
  there.append(total, say(create("p", "", "hint"), { text: "bringing.hint" }), groups);

  const rest = say(create("ul", "", "passages"), { label: "bringing.stays" });
  const restHint = say(create("p", "", "hint"), { text: "bringing.stays_hint" });
  const restEmpty = say(create("p", "", "hint"), { text: "bringing.nothing_stays" });
  const beside = create("p", "", "hint beside");
  const staying = create("div", "", "staying");
  staying.tabIndex = 0;
  staying.append(say(create("h3"), { text: "bringing.stays" }), restHint, restEmpty, rest, beside);
  const said = create("p", "", "said trouble");
  said.setAttribute("role", "status");
  const go = create("button", "", "main-button");
  go.type = "button";
  go.addEventListener("click", () => once(go, accept));
  const decide = create("div", "", "decide");
  decide.append(said, go, say(create("p", "", "hint"), { text: "bringing.promise" }));
  const side = create("section", "", "aside");
  side.append(staying, decide);
  body.append(there, side);

  function group() {
    const section = create("section", "", "group");
    section.append(create("h3"), create("p", "", "hint"), create("ul"));
    return section;
  }

  function choose(id, change) {
    choices = bringing.chosen(choices, id, change);
    write(said, "");
    render();
  }

  function row({ id }) {
    const root = create("li", "", "offered");
    const tick = Object.assign(create("input"), { type: "checkbox", id: `bring-${id}` });
    tick.addEventListener("change", () => choose(id, { on: tick.checked }));
    const words = Object.assign(create("label", "", "wording"), { htmlFor: tick.id });
    const about = create("p", "", "hint");
    const change = sayingButton("crew.change", "quiet-button", () => {
      opened = opened === id ? null : id;
      render();
      if (!opened) return;
      root.querySelector("textarea").focus({ preventScroll: true });
      root.scrollIntoView({ block: "nearest" });
    });
    root.append(tick, words, change, about, create("div", "", "own"));
    return root;
  }

  /** Die Felder entstehen erst, wenn der Nutzer sie will: Eine Datei kann hundert Absätze haben. */
  function fields(place, { id, words, roles }) {
    const field = say(Object.assign(create("textarea"), { rows: 4, maxLength: LONGEST_RULE, value: words }), { label: "rulebook.words" });
    // Wer etwas ändert, will es auch haben.
    field.addEventListener("input", () => choose(id, { words: field.value, on: true }));
    const whom = create("fieldset");
    const boxes = create("div", "", "boxes");
    whom.append(say(create("legend"), { text: "ruling.whom" }), boxes);
    boxes.append(...boxesFor(crewOf(office), roles).map(({ id: role, on }) => {
      const label = create("label");
      label.append(Object.assign(create("input"), { type: "checkbox", value: role, checked: on }), create("span", role));
      return label;
    }));
    boxes.addEventListener("change", () => choose(id, { roles: [...boxes.querySelectorAll("input:checked")].map(({ value }) => value) }));
    whom.hidden = !boxes.children.length;
    place.append(field, whom);
  }

  function fill(root, each) {
    const [tick, words, change, about, own] = root.children;
    tick.checked = each.on;
    tick.disabled = each.there;
    write(words, each.words);
    write(about, [each.there ? "" : each.whom, each.why].filter(Boolean).join(". "));
    root.classList.toggle("off", !each.on);
    const open = opened === each.id;
    change.hidden = each.there;
    change.setAttribute("aria-expanded", `${open}`);
    change.ariaLabel = text("rulebook.change_of", { rule: each.words });
    own.hidden = !open;
    if (open && !own.firstChild) fields(own, each);
    if (!open) own.replaceChildren();
  }

  function render() {
    there.hidden = side.hidden = !preview;
    if (!preview) return;
    write(total, bringing.counted(preview, choices));
    keyed(groups, bringing.groups(preview, choices), group, (section, { title, file, rows }) => {
      const [head, where, items] = section.children;
      write(head, title || file);
      write(where, title ? file : "");
      items.setAttribute("aria-label", title || file);
      keyed(items, rows, row, fill);
    });
    const left = bringing.staying(preview, choices);
    keyed(rest, left, () => {
      const item = create("li");
      item.append(create("p", "", "wording"), create("p", "", "hint"));
      return item;
    }, ({ children: [words, reason] }, each) => {
      write(words, each.words);
      write(reason, each.why);
    });
    const more = bringing.beside(preview);
    write(beside, more);
    beside.hidden = !more;
    restEmpty.hidden = left.length > 0 || Boolean(more);
    restHint.hidden = !left.length;
    const obstacle = bringing.obstacle(preview, choices);
    if (obstacle) write(said, obstacle);
    go.disabled = Boolean(obstacle);
    write(go, bringing.pressWords(preview, choices));
  }

  /** Nur die letzte Antwort zählt. */
  async function look() {
    const mine = ++turn;
    const { answer, trouble } = await previewRules(server, office.id);
    if (mine !== turn) return;
    if (answer) {
      const changed = preview && preview.pruefsumme !== answer.pruefsumme;
      [preview, choices] = [answer, preview ? bringing.kept(choices, answer) : bringing.begun(answer)];
      write(said, changed ? text("bringing.changed") : "");
    } else if (preview) write(said, trouble);
    unread = preview ? "" : trouble;
    show(state, office, unread);
    render();
  }

  async function accept() {
    const [here, seen] = [office.id, preview];
    const { answer, trouble } = await bringRules(server, here, seen.pruefsumme, bringing.wanted(seen, choices));
    if (here !== office?.id) return;
    if (!trouble) {
      [preview, opened] = [null, null]; // Beim nächsten Mal beginnt jeder Absatz wieder mit seinem Text aus der Datei.
      return done(bringing.done(answer.neu));
    }
    await look();
    write(said, trouble);
  }

  return {
    /** Beim Öffnen: Inzwischen kann in der Datei etwas anderes stehen. */
    open() {
      read = null;
    },
    show(now, { office: next }) {
      state = now;
      if (next?.id !== office?.id) {
        turn += 1;
        [preview, choices, opened, read, unread] = [null, {}, null, null, ""];
        write(said, "");
      }
      office = next;
      const nothing = bringing.nothing(office);
      if (nothing) {
        turn += 1;
        preview = null;
      }
      show(state, office, nothing || unread);
      const facet = nothing ? null : JSON.stringify([office.id, office.board?.aenderung, office.regeldateien, crewOf(office)]);
      if (facet && facet !== read) look();
      read = facet;
      render();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}
