// Die Tafel „Arbeitsregeln“ groß über dem Raum (Spec 6): oben, was die Leitung vorschlägt, dann was gilt, geordnet danach, für wen, und was einmal galt.

import { addGuideline, changeGuideline, decideGuideline, decideReform, guidelineStory, guidelinesOf, orderGuidelines } from "../actions.mjs";
import { button, create, keyed, once, refill, say, sayingButton, write } from "../dom.mjs";
import { notice } from "../bringing.mjs";
import { crewOf, former, groups, LONGEST_RULE, moved, proposals, rules, story, tooMany } from "../guidelines.mjs";
import { choices } from "../ruling.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";
import { drawn } from "./prose.mjs";
import { rulingForm } from "./ruling.mjs";

const DROP = { art: "beenden" };

/** Der Text einer Regel, gezeichnet aus seinem Markdown (ADR 0031). Wie er gespeichert ist, zeigen nur die Felder zum Ändern. */
const wording = () => create("div", "", "rule-text prose");
const word = (node, words) => refill(node, words, (each) => drawn(each));

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => void} actions.bring öffnet, was davon noch in den Dateien des Teams steht
 * @param {() => void} actions.close
 */
export function guidelinesView(panel, { server, bring, close }) {
  const { head, body, show } = frame(panel, () => text("rulebook.title"), close);
  /** Das Büro, für das alles hier gilt, und die Uhrzeit des Servers. */
  let [office, now] = [null, ""];
  /** Alles vom Server; `null`, bis es da ist. */
  let facts = null;
  /** Wofür es gelesen wurde: Ändert sich das Board oder das Team, gilt es nicht mehr. */
  let read = null;
  let turn = 0;
  /**
   * Die Regel, die gerade ihre Felder zeigt, wie sie beim Öffnen war. Gespeichert wird auf dieser Fassung:
   * Ändert sie sich inzwischen anderswo, lehnt der Server ab, statt dass die andere Änderung verschwindet.
   */
  let editing = null;
  /** Je Kennung ihre Zeile. Wechselt eine Regel die Gruppe, zieht ihre Zeile mit um, samt dem, was der Nutzer gerade hineinschreibt. */
  let ruleRows = new Map();
  /** Je vorgeschlagener Regel ihr Formular. */
  let forms = new Map();

  const add = sayingButton("rulebook.new", "choice", () => {
    writing.hidden = !writing.hidden;
    add.setAttribute("aria-expanded", `${!writing.hidden}`);
    if (!writing.hidden) begin(writing, "", []);
  });
  add.setAttribute("aria-expanded", "false");
  const old = create("div", "", "old-files");
  const look = button("", "choice", bring);
  old.append(create("p"), look);
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const writing = ruleForm("rulebook.create", async (words, roles) => {
    if (await step((place) => addGuideline(server, place, words, roles), text("rulebook.added"))) stop();
  }, stop);
  const waiting = say(create("ul", "", "proposed"), { label: "rulebook.waiting" });
  const asked = create("section", "", "group asked");
  asked.append(headed(), waiting);
  const list = create("div", "", "groups");
  const none = say(create("p", "", "hint"), { text: "rulebook.none" });
  const much = create("p", "", "hint");
  const past = create("details", "", "former");
  const gone = create("ul");
  past.append(say(create("summary"), { text: "rulebook.former" }), gone);
  const roll = create("div", "", "roll");
  roll.append(writing, asked, old, much, none, list, past, say(create("p", "", "hint"), { text: "rulebook.hint" }));
  head.append(add);
  body.append(said, roll);

  /** Eine Überschrift, die stehen bleibt, solange ihre Regeln vorbeirollen. */
  function headed() {
    const top = create("div", "", "whose");
    top.append(create("h3"), create("span", "", "how-many"));
    return top;
  }

  function stop() {
    writing.hidden = true;
    add.setAttribute("aria-expanded", "false");
    add.focus({ preventScroll: true });
  }

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  /** Der Text und für wen, zum Anlegen und zum Ändern. */
  function ruleForm(send, done, cancel) {
    const form = create("form", "", "writing");
    form.hidden = true;
    const words = say(Object.assign(create("textarea"), { rows: 3, required: true, maxLength: LONGEST_RULE }), { label: "rulebook.words", example: "rulebook.example" });
    const whom = create("fieldset");
    whom.append(say(create("legend"), { text: "ruling.whom" }), create("div", "", "boxes"));
    const go = say(create("button", "", "choice"), { text: send });
    const press = create("div", "", "press");
    press.append(go, sayingButton("crew.cancel", "quiet-button", cancel));
    form.append(words, whom, press);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const now = written(form);
      once(go, () => done(now.words, now.roles));
    });
    return form;
  }

  /** Füllt die Felder. Danach gehört ihr Inhalt dem Nutzer. */
  function begin(form, words, roles) {
    const field = form.querySelector("textarea");
    field.value = words;
    const boxes = choices(crewOf(office), roles).map(({ id, on }) => {
      const label = create("label");
      label.append(Object.assign(create("input"), { type: "checkbox", value: id, checked: on }), create("span", id));
      return label;
    });
    form.querySelector(".boxes").replaceChildren(...boxes);
    form.querySelector("fieldset").hidden = !boxes.length;
    field.focus({ preventScroll: true });
    form.scrollIntoView({ block: "nearest" });
  }

  /**
   * Was der Nutzer gerade schrieb, gehört zu nichts mehr, was es gibt: Die Regel ist abgeschafft oder über den Vorschlag ist anderswo entschieden.
   * Sein Text geht trotzdem nicht verloren.
   */
  function rescue({ words, roles }) {
    const field = writing.querySelector("textarea");
    if (writing.hidden || !field.value.trim()) {
      writing.hidden = false;
      add.setAttribute("aria-expanded", "true");
      begin(writing, words, roles);
    } else field.value += `\n\n${words}`;
    tell(text("rulebook.rescued"));
  }

  const written = (form) => ({ words: form.querySelector("textarea").value, roles: [...form.querySelectorAll("input:checked")].map(({ value }) => value) });

  const current = (id) => rules(facts).find((each) => each.id === id);

  function ruleRow({ id, meeting }) {
    const row = create("li");
    const body = create("div", "", "rule");
    body.append(wording(), create("p", "", "held"));
    const handles = create("div", "", "handles");
    const shift = async (by) => {
      const group = groups(facts, crewOf(office)).find(({ rows }) => rows.some((each) => each.id === id));
      if (!group) return;
      await step((place) => orderGuidelines(server, place, moved(facts.regeln.map((each) => each.id), group.rows.map((each) => each.id), id, by)));
      row.scrollIntoView({ block: "nearest" });
    };
    const up = say(button("↑", "quiet-button", () => once(up, () => shift(-1))), { title: "rulebook.up" });
    const down = say(button("↓", "quiet-button", () => once(down, () => shift(1))), { title: "rulebook.down" });
    const change = sayingButton("crew.change", "quiet-button", () => {
      editing = current(id);
      render();
      begin(form, editing.words, editing.roles);
    });
    change.hidden = meeting;
    const drop = sayingButton("rulebook.drop", "quiet-button", () => once(drop, async () => {
      const { number } = current(id);
      const end = meeting ? decideReform : decideGuideline;
      if (await step((place) => end(server, place, number, DROP), text("rulebook.dropped_now"), id)) add.focus({ preventScroll: true });
    }));
    handles.append(up, down, change, drop);
    const leave = () => {
      editing = null;
      render();
      change.focus({ preventScroll: true });
    };
    const form = ruleForm("crew.save", async (words, roles) => {
      const { number, version } = editing;
      if (await step((place) => changeGuideline(server, place, number, words, roles, version), text("rulebook.saved"))) leave();
    }, leave);
    row.append(body, handles, form);
    if (!meeting) row.append(storyOf(() => current(id).number));
    ruleRows.set(id, row);
    return row;
  }

  function fillRule(row, { id, words, spoken, about, first, last }) {
    const [body, handles, form] = row.children;
    const [up, down, change, drop] = handles.children;
    word(body.children[0], words);
    write(body.children[1], about);
    // Ein gesperrter Knopf verlöre den Fokus. Am Ende der Gruppe geht er zum nächsten, der noch etwas tut.
    const held = [up, down].includes(document.activeElement);
    up.disabled = first;
    down.disabled = last;
    if (held && document.activeElement.disabled) [first ? down : up, change, drop].find((each) => !each.disabled && !each.hidden).focus({ preventScroll: true });
    up.ariaLabel = text("rulebook.up_of", { rule: spoken });
    down.ariaLabel = text("rulebook.down_of", { rule: spoken });
    change.ariaLabel = text("rulebook.change_of", { rule: spoken });
    drop.ariaLabel = text("rulebook.drop_of", { rule: spoken });
    form.hidden = editing?.id !== id;
  }

  /** Der Verlauf kommt erst, wenn ihn jemand aufklappt. */
  function storyOf(number) {
    const past = create("details", "", "story");
    const lines = create("ul");
    past.append(say(create("summary"), { text: "rulebook.story" }), lines);
    past.addEventListener("toggle", async () => {
      if (!past.open) return;
      const { answer, trouble } = await guidelineStory(server, office.id, number());
      const steps = answer ? story(answer.verlauf, now) : [{ id: "0", line: trouble, before: "", reason: "" }];
      lines.replaceChildren(...steps.map(({ line, before, reason }) => {
        const item = create("li", line);
        for (const more of [before, reason]) if (more) item.append(create("p", more, "held"));
        return item;
      }));
    });
    return past;
  }

  function proposalRow({ id }) {
    const row = create("li");
    const form = rulingForm(async (_, number, wanted) => {
      if (await step((place) => decideGuideline(server, place, number, wanted), text("ruling.decided"), id)) panel.focus({ preventScroll: true });
      return { trouble: null }; // Was schiefging, steht schon oben.
    }, { own: true });
    row.append(wording(), create("p", "", "held"), form.root);
    forms.set(id, form);
    return row;
  }

  function group() {
    const section = create("section", "", "group");
    const top = headed();
    section.append(top, create("ol", "", "valid"));
    return section;
  }

  function fillGroup({ children: [top, list] }, { title, rows }) {
    write(top.children[0], title);
    write(top.children[1], `${rows.length}`);
    list.ariaLabel = title;
    keyed(list, rows, (each) => ruleRows.get(each.id) ?? ruleRow(each), fillRule);
  }

  /** Was gerade geschrieben wird und wozu es die Regel oder den Vorschlag nicht mehr gibt. @param {string} [settled] darüber hat der Nutzer hier eben entschieden */
  function orphans(listed, wanted, settled) {
    const found = [];
    if (editing && !listed.some(({ id }) => id === editing.id)) {
      const draft = written(ruleRows.get(editing.id).querySelector("form"));
      if (editing.id !== settled && draft.words !== editing.words) found.push(draft);
      editing = null;
    }
    for (const [id, form] of forms) {
      if (wanted.some((each) => each.id === id)) continue;
      const draft = form.draft();
      if (id !== settled && draft) found.push(draft);
      forms.delete(id);
    }
    return found;
  }

  function showOld() {
    const waiting = notice(office);
    old.hidden = !waiting;
    write(old.firstChild, waiting?.words ?? "");
    write(look, waiting?.press ?? "");
  }

  /** @param {string} [settled] siehe `orphans` */
  function render(settled) {
    showOld();
    roll.classList.toggle("waiting", !facts);
    if (!facts) return;
    const [listed, wanted] = [rules(facts), proposals(facts, office)];
    const left = orphans(listed, wanted, settled);
    asked.hidden = !wanted.length;
    // Ohne Vorschlag steht es auch verborgen nicht da: Dann wartet hier niemand.
    write(asked.querySelector("h3"), wanted.length ? text("rulebook.waiting") : "");
    write(asked.querySelector(".how-many"), `${wanted.length}`);
    keyed(waiting, wanted, proposalRow, (row, { id, words, about, ruling }) => {
      word(row.children[0], words);
      write(row.children[1], about);
      forms.get(id).show(ruling);
    });
    const focused = document.activeElement;
    keyed(list, groups(facts, crewOf(office)), group, fillGroup);
    for (const id of ruleRows.keys()) if (!listed.some((each) => each.id === id)) ruleRows.delete(id);
    // Zieht eine Regel in eine andere Gruppe um, behält sie so auch den Fokus.
    if (focused !== document.activeElement && !focused.disabled && list.contains(focused)) focused.focus({ preventScroll: true });
    list.hidden = !listed.length;
    none.hidden = !list.hidden;
    write(much, tooMany(facts));
    much.hidden = !much.textContent;
    const ended = former(facts);
    past.hidden = !ended.length;
    keyed(gone, ended, ({ number }) => {
      const row = create("li");
      row.append(wording(), create("p", "", "held"), create("p", "", "held"), storyOf(() => number));
      return row;
    }, (row, { words, about, reason }) => {
      word(row.children[0], words);
      write(row.children[1], about);
      write(row.children[2], reason);
    });
    left.forEach(rescue);
  }

  /** Nur die letzte Antwort zählt. */
  async function refresh() {
    const mine = ++turn;
    const { answer, trouble } = await guidelinesOf(server, office.id);
    if (mine !== turn) return;
    facts = answer ?? facts;
    if (trouble) tell(trouble, true);
    render();
  }

  /** @param {string} [id] worüber es entscheidet @returns ob es geklappt hat */
  async function step(work, done = "", id = undefined) {
    const here = office;
    const { answer, trouble } = await work(here.id);
    if (here.id !== office?.id) return false;
    // Eine Lesung von vorher wüsste davon noch nichts.
    turn += 1;
    facts = answer ?? facts;
    tell(trouble ?? done, Boolean(trouble));
    render(trouble ? undefined : id);
    if (trouble) refresh(); // Vielleicht sieht es inzwischen anders aus.
    return !trouble;
  }

  return {
    /** Oben stehen die Vorschläge. Wer mitten im Schreiben war, kommt dorthin zurück. */
    open() {
      const open = [...panel.querySelectorAll("form")].find((form) => !form.closest("[hidden]"));
      if (open) open.scrollIntoView({ block: "nearest" });
      else roll.scrollTop = 0;
    },
    tell,
    show(state, { office: next }) {
      now = state.zeit;
      if (next?.id !== office?.id) {
        [facts, read, editing] = [null, null, null];
        [ruleRows, forms] = [new Map(), new Map()];
        for (const part of [waiting, list, gone]) part.replaceChildren();
        turn += 1;
        tell("");
        writing.hidden = true;
        add.setAttribute("aria-expanded", "false");
      }
      office = next;
      add.hidden = !office;
      show(state, office, office ? "" : text("view.no_office"), { source: "Board" });
      if (!office) return;
      const facet = JSON.stringify([office.id, office.board?.aenderung, crewOf(office)]);
      if (facet === read) return render();
      read = facet;
      render();
      refresh();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}
