// Die Karte eines Helfers: woran er arbeitet, womit, was er braucht und was dabei herauskam. Steuern lässt er sich nicht,
// und das steht dort auch.

import { button, create, refill, say, sayingButton, write } from "../dom.mjs";
import { findHelper, helperCard, helperDetails } from "../helpers.mjs";
import { helperLook } from "../room/colours.mjs";
import { text as words } from "../texts.mjs";
import { keepReading } from "./unfolding.mjs";

/**
 * @param {HTMLElement} panel leeres `aside`
 * @param {object} actions
 * @param {() => void} actions.close
 * @param {(person: string) => void} actions.pick öffnet die Karte der Person, für die er arbeitet
 * @param {(id: string) => Promise<object>} actions.load holt Auftrag, Modell und Ergebnis ganz
 */
export function helperPanel(panel, { close, pick, load }) {
  let shown = null;
  /** Was der Server zu welchem Stand des Helfers sagte. Endet er, kommt das Ergebnis dazu. */
  let asked = "";
  let more = null;
  let trouble = false;
  let person = null;
  const name = create("h2");
  name.id = "helper-name";
  const kind = create("p", "", "role");
  const line = create("div", "", "role-line");
  line.append(kind);
  const sender = button("", "quiet-button", () => pick(person));
  const guest = say(create("p", "", "quiet"), { text: "aide.guest" });
  const top = create("div", "", "top");
  top.append(name, sayingButton({ label: "card.close", title: "view.close_hint" }, "shut", close), line, sender, guest);
  const [now, task, result, model, spent, demand, why] = Array.from({ length: 7 }, () => create("section"));
  now.className = "now";
  const body = create("div", "", "body");
  body.append(now, task, result, model, spent, demand, why);
  Object.assign(body, { tabIndex: 0, role: "group" });
  body.setAttribute("aria-labelledby", name.id);
  panel.setAttribute("aria-labelledby", name.id);
  panel.replaceChildren(top, body);

  async function ask(id, ended, wanted, changed) {
    asked = wanted;
    const answer = await load(id).catch(() => null);
    if (asked !== wanted) return;
    if (answer) more = { ...answer, ended };
    trouble = !answer;
    changed();
  }

  function show(state, id) {
    const facts = id && helperCard(state, id);
    panel.hidden = !facts;
    if (!facts) {
      [shown, asked, more, trouble] = [null, "", null, false];
      return false;
    }
    const another = shown !== id;
    if (another) [shown, more, trouble] = [id, null, false];
    const wanted = `${id} ${facts.works}`;
    if (asked !== wanted) ask(id, !facts.works, wanted, () => shown === id && show(state, id));
    const found = findHelper(state, id);
    panel.style.setProperty("--role", helperLook(found.helper, found.person).desk);
    person = facts.person?.id ?? null;
    write(name, facts.name);
    write(kind, facts.kind);
    sender.hidden = !facts.person;
    guest.hidden = Boolean(facts.person);
    if (facts.person) write(sender, words("aide.works_for", { name: facts.person.name }));
    const details = helperDetails(more, facts);
    keepReading(body, () => {
      refill(now, facts.now, ({ condition, since, sentence, stale }) => {
        const state = create("p", "", "condition");
        state.append(create("strong", condition), ` ${since}`);
        return [...(stale ? [quiet(stale)] : []), state, ...(sentence ? [create("p", sentence, "sentence")] : [])];
      });
      refill(task, [details.task, trouble], ([whole, failed]) => [title("aide.task"), create("p", whole, "whole"), ...(failed ? [quiet(words("aide.unreadable"))] : [])]);
      refill(result, [details.result, details.none], ([whole, none]) => [title("aide.result"), whole ? create("p", whole, "whole") : quiet(none)]);
      refill(model, details.model, (running) => [title("aide.model"), running ? create("p", running) : quiet(words("aide.unknown"))]);
      refill(spent, facts.tokens, (count) => [title("aide.tokens"), count ? create("p", count) : quiet(words("aide.unknown"))]);
      refill(demand, facts.load, ({ amounts, note }) => [title("load.title"), ...(amounts ? [create("p", amounts)] : []), ...(note ? [quiet(note)] : [])]);
      refill(why, facts.why, (reason) => [title("aide.steering"), quiet(reason)]);
    });
    if (another) body.scrollTop = 0;
    return true;
  }

  return {
    show,
    focus: () => body.focus({ preventScroll: true }),
  };
}

const title = (key) => say(create("h3"), { text: key });
const quiet = (text) => create("p", text, "quiet");
