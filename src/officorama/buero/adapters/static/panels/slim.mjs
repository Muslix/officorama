// „Schlanke Sitzungen“ groß über dem Raum: links Schalter und für wen, rechts mit Häkchen, was an bleibt.

import { chooseSlim, lookSlim } from "../actions.mjs";
import { button, create, keyed, once, say, write } from "../dom.mjs";
import { roleColour } from "../room/colours.mjs";
import { asked, audience, begin, counted, differs, isSaved, proposed, shelves, toggled } from "../slim.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} close
 */
export function slimView(panel, server, close) {
  const { body, show } = frame(panel, () => text("slim.title"), close);
  let office = null;
  /** Was der Server sagt, und was der Nutzer daraus macht; `null`, bis es da ist. */
  let [facts, draft] = [null, null];
  /** Für wen die Häkchen rechts gelten; `null`: für alle. */
  let role = null;
  let unread = "";
  let turn = 0;

  const box = Object.assign(create("input"), { type: "checkbox" });
  box.setAttribute("role", "switch");
  const wanted = create("label", "", "lean");
  wanted.append(box, say(create("span"), { text: "slim.title" }));
  const effect = create("p", "", "hint");
  const whom = say(create("ul", "", "whom"), { label: "slim.whom" });
  const left = create("section", "", "left");
  left.append(wanted, effect, whom);

  const heading = create("h3");
  const about = create("p", "", "hint");
  const list = create("div", "", "shelves");
  list.tabIndex = 0;
  list.setAttribute("role", "group");
  const numbers = create("p", "", "hint");
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const save = say(button("", "main-button", () => once(save, keep)), { text: "slim.save" });
  const take = say(button("", "choice", () => change(proposed(facts, draft))), { text: "slim.take" });
  const press = create("div", "", "press");
  press.append(save, take, said);
  const right = create("section", "", "right");
  right.append(heading, about, list, numbers, press);
  const trouble = create("p", "", "hint trouble");
  body.append(left, right, trouble);

  box.addEventListener("change", () => change({ ...draft, on: box.checked }));

  function change(next) {
    draft = next;
    tell("");
    render();
  }

  function tell(words, bad = false) {
    write(said, words);
    said.classList.toggle("trouble", bad);
  }

  function whomRow({ id }) {
    const line = create("li");
    const choose = button("", "member", () => {
      role = id || null;
      list.scrollTop = 0;
      render();
    });
    choose.append(create("strong"), create("span"));
    line.append(choose);
    return line;
  }

  function shelf() {
    const section = create("section");
    section.append(create("h4"), create("ul"));
    return section;
  }

  function extraRow({ id }) {
    const line = create("li");
    const label = create("label");
    const tick = Object.assign(create("input"), { type: "checkbox" });
    tick.addEventListener("change", () => change(toggled(draft, role, id)));
    const words = create("span", "", "called");
    words.append(create("strong"), create("span", "", "purpose"));
    label.append(tick, words, create("span", "", "times"));
    line.append(label);
    return line;
  }

  function render() {
    left.hidden = right.hidden = !facts;
    write(trouble, facts ? "" : unread);
    if (!facts) return;
    if (!office.rollen.some(({ name }) => name === role)) role = null;
    box.checked = draft.on;
    write(effect, text(draft.on ? "slim.is_on" : "slim.is_off"));
    keyed(whom, audience(office, draft), whomRow, ({ children: [choose] }, row) => {
      write(choose.children[0], row.name);
      write(choose.children[1], row.note);
      choose.style.setProperty("--role", row.id ? roleColour(row.id, office) : "transparent");
      if (row.id === (role ?? "")) choose.setAttribute("aria-current", "true");
      else choose.removeAttribute("aria-current");
    });
    const title = role === null ? text("slim.kept_by_all") : text("slim.kept_by", { role });
    write(heading, title);
    list.setAttribute("aria-label", title);
    write(about, text(role === null ? "slim.kept_by_all_hint" : "slim.kept_by_hint"));
    keyed(list, shelves(facts, draft, role), shelf, (section, { title: kind, rows }) => {
      write(section.children[0], kind);
      keyed(section.children[1], rows, extraRow, ({ children: [label] }, row) => {
        const [tick, words, used] = label.children;
        tick.checked = row.on;
        tick.disabled = row.fixed;
        label.title = row.fixed ? text("slim.fixed") : row.whole;
        write(words.children[0], row.name);
        write(words.children[1], row.about);
        write(used, row.used);
      });
    });
    write(numbers, counted(facts));
    save.disabled = isSaved(facts, draft);
    take.hidden = !differs(facts, draft);
  }

  async function refresh() {
    const mine = ++turn;
    const { answer, trouble: why } = await lookSlim(server, office.id);
    if (mine !== turn) return;
    [facts, unread] = [answer, why ?? ""];
    draft = facts && begin(facts);
    render();
  }

  async function keep() {
    const [where, sent] = [office.id, asked(draft)];
    const { trouble: why } = await chooseSlim(server, where, sent);
    if (where !== office?.id) return;
    if (!why) facts = { ...facts, ...sent, gewaehlt: true };
    tell(why ?? text("slim.saved"), Boolean(why));
    render();
  }

  return {
    /** Beim Öffnen: Inzwischen kann ein Plugin dazugekommen sein. Was nicht gespeichert war, ist weg. */
    open() {
      role = null;
      tell("");
      if (office) refresh();
    },
    show(state, { office: next }) {
      const other = next?.id !== office?.id;
      office = next;
      show(state, office, office ? "" : text("view.no_office"));
      if (other) {
        [facts, draft, role, unread] = [null, null, null, ""];
        tell("");
        if (office) refresh();
      }
      if (office) render();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}
