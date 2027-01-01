// Der allererste Start: Sprache, ob Claude Code bereit ist, die Vorführung und was das Büro liest (Spec 12).

import { openDemonstration } from "../actions.mjs";
import { button, create, once, refill, say, sayingButton, write } from "../dom.mjs";
import { promises, steps } from "../first-start.mjs";
import { language, text } from "../texts.mjs";

const LANGUAGES = [["de", "Deutsch"], ["en", "English"]];

/**
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {object} actions
 * @param {(language: string) => void} actions.speak
 * @param {() => Promise<boolean>} actions.again sieht noch einmal nach, was da ist, und sagt, ob jemand geantwortet hat
 * @param {(text: string) => Promise<void>} actions.copy
 * @param {(address: string) => void} actions.leave geht zur Vorführung
 */
export function firstStart(server, { speak, again, copy, leave }) {
  const reads = create("section", "", "promises");
  const sentences = create("ol");
  reads.append(say(create("h2"), { text: "first.reads" }), sentences);

  const root = create("div", "", "first-steps");
  const spoken = languageRow();
  const ready = create("div", "", "readiness");
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const look = sayingButton("first.look_again", "choice", () => once(look, async () => {
    tell("");
    if (await again()) tell(text("first.looked"));
    else tell(text("error.no_answer"), true);
  }));
  root.append(spoken.row, ready, look, demonstration(), said);

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  function languageRow() {
    const row = create("div", "", "step");
    const choice = create("form", "", "switch");
    const field = create("fieldset");
    field.append(say(create("legend"), { text: "bar.language" }));
    const inputs = LANGUAGES.map(([value, name]) => {
      const label = create("label");
      label.lang = value;
      const input = Object.assign(create("input"), { type: "radio", name: "erste-sprache", value });
      label.append(input, create("span", name));
      field.append(label);
      return input;
    });
    choice.append(field);
    choice.addEventListener("change", ({ target }) => speak(target.value));
    const title = say(create("h3"), { text: "bar.language" });
    row.append(title, choice);
    return { row, settle: () => inputs.forEach((input) => (input.checked = input.value === language())) };
  }

  function demonstration() {
    const row = create("div", "", "step");
    const open = sayingButton("first.demo_open", "choice", () => once(open, async () => {
      tell(text("first.demo_starts"));
      const { answer, trouble } = await openDemonstration(server);
      if (trouble) return tell(trouble, true);
      tell("");
      leave(answer.adresse);
    }));
    row.append(say(create("h3"), { text: "first.demo" }), say(create("p"), { text: "first.demo_what" }), open);
    return row;
  }

  function stepRow({ id, name, state, words, how, command }) {
    const row = create("div", "", "step");
    Object.assign(row.dataset, { step: id, state });
    const standing = create("p", words, "standing");
    row.append(create("h3", name), standing);
    if (how) row.append(create("p", how, "how"));
    if (command) {
      const line = create("p", "", "command");
      const take = button(text("model.copy"), "quiet-button", async () => {
        try {
          await copy(command);
          tell(text("first.copied"));
        } catch {
          tell(text("model.not_copied"), true);
        }
      });
      take.ariaLabel = text("model.copy_command", { command });
      line.append(create("code", command), take);
      row.append(line);
    }
    return row;
  }

  return {
    reads,
    root,
    /** @param {object} found was `/api/erster-start` sagt */
    show(found) {
      const rows = steps(found);
      spoken.settle();
      refill(ready, rows, () => rows.map(stepRow));
      refill(sentences, promises(found), (all) => all.map((words) => create("li", words)));
      look.hidden = rows.every(({ state }) => state === "there");
      root.querySelector(".step:has(.choice)").hidden = !found.vorfuehrung;
    },
  };
}
