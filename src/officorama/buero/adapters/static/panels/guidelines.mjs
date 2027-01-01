// „Arbeitsregeln“ in der Ansicht „Team“ (Spec 6): was gilt, in der Reihenfolge des Nutzers, was die Leitung vorschlägt und was einmal galt.

import { addGuideline, changeGuideline, decideGuideline, decideReform, guidelineStory, guidelinesOf, orderGuidelines } from "../actions.mjs";
import { button, create, keyed, once, refill, say, sayingButton, write } from "../dom.mjs";
import { notice } from "../bringing.mjs";
import { crewOf, former, LONGEST_RULE, moved, proposals, rules, story, tooMany } from "../guidelines.mjs";
import { choices } from "../ruling.mjs";
import { text } from "../texts.mjs";
import { drawn } from "./prose.mjs";
import { rulingForm } from "./ruling.mjs";

const DROP = { art: "beenden" };

/** Der Text einer Regel, gezeichnet aus seinem Markdown (ADR 0031). Wie er gespeichert ist, zeigen nur die Felder zum Ändern. */
const wording = () => create("div", "", "rule-text prose");
const word = (node, words) => refill(node, words, (each) => drawn(each));

/**
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} bring öffnet, was davon noch in den Dateien des Teams steht
 */
export function guidelinesPart(server, bring) {
  const root = create("section", "", "guidelines");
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
  /** Ob der Nutzer hierher will, sobald etwas dasteht. */
  let aimed = false;

  const heading = create("h3");
  heading.tabIndex = -1;
  heading.id = "guidelines-title";
  say(heading, { text: "rulebook.title" });
  root.setAttribute("aria-labelledby", heading.id);
  const add = sayingButton("rulebook.new", "choice", () => {
    writing.hidden = !writing.hidden;
    add.setAttribute("aria-expanded", `${!writing.hidden}`);
    if (!writing.hidden) begin(writing, "", []);
  });
  add.setAttribute("aria-expanded", "false");
  const top = create("div", "", "over");
  top.append(heading, add);
  const old = create("div", "", "old-files");
  const look = button("", "choice", bring);
  old.append(create("p"), look);
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const writing = ruleForm("rulebook.create", async (words, roles) => {
    if (await step((place) => addGuideline(server, place, words, roles), text("rulebook.added"))) stop();
  }, stop);
  const waiting = say(create("ul", "", "proposed"), { label: "rulebook.waiting" });
  const list = say(create("ol", "", "valid"), { label: "rulebook.title" });
  const none = say(create("p", "", "hint"), { text: "rulebook.none" });
  const much = create("p", "", "hint");
  const past = create("details", "", "former");
  const gone = create("ul");
  past.append(say(create("summary"), { text: "rulebook.former" }), gone);
  root.append(top, say(create("p", "", "hint"), { text: "rulebook.hint" }), old, said, writing, waiting, list, none, much, past);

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
      once(go, () => done(words.value, [...whom.querySelectorAll("input:checked")].map(({ value }) => value)));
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

  const current = (id) => rules(facts).find((each) => each.id === id);

  function ruleRow({ id, meeting }) {
    const row = create("li");
    const body = create("div", "", "rule");
    body.append(wording(), create("p", "", "held"));
    const handles = create("div", "", "handles");
    const shift = (by) => step((place) => orderGuidelines(server, place, moved(facts.regeln.map((each) => each.id), id, by)));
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
      if (await step((place) => end(server, place, number, DROP), text("rulebook.dropped_now"))) add.focus({ preventScroll: true });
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
    return row;
  }

  function fillRule(row, { id, words, spoken, about, first, last }) {
    const [body, handles, form] = row.children;
    const [up, down, change, drop] = handles.children;
    word(body.children[0], words);
    write(body.children[1], about);
    up.disabled = first;
    down.disabled = last;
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

  function proposalRow() {
    const row = create("li");
    const form = rulingForm(async (_, number, wanted) => {
      await step((place) => decideGuideline(server, place, number, wanted), text("ruling.decided"));
      return { trouble: null }; // Was schiefging, steht schon oben.
    }, { own: true });
    row.append(wording(), create("p", "", "held"), form.root);
    forms.set(row, form);
    return row;
  }
  const forms = new WeakMap();

  function showOld() {
    const waiting = notice(office);
    old.hidden = !waiting;
    write(old.firstChild, waiting?.words ?? "");
    write(look, waiting?.press ?? "");
  }

  function render() {
    showOld();
    root.classList.toggle("waiting", !facts);
    if (!facts) return;
    const listed = rules(facts);
    if (!listed.some(({ id }) => id === editing?.id)) editing = null;
    const wanted = proposals(facts, office);
    waiting.hidden = !wanted.length;
    keyed(waiting, wanted, proposalRow, (row, { words, about, ruling }) => {
      word(row.children[0], words);
      write(row.children[1], about);
      forms.get(row).show(ruling);
    });
    list.hidden = !listed.length;
    none.hidden = !list.hidden;
    keyed(list, listed, ruleRow, fillRule);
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
  }

  /** Nur die letzte Antwort zählt. */
  async function refresh() {
    const mine = ++turn;
    const { answer, trouble } = await guidelinesOf(server, office.id);
    if (mine !== turn) return;
    facts = answer ?? facts;
    if (trouble) tell(trouble, true);
    render();
    if (aimed) reach();
    aimed = false;
  }

  /** @returns ob es geklappt hat */
  async function step(work, done = "") {
    const here = office;
    const { answer, trouble } = await work(here.id);
    if (here.id !== office?.id) return false;
    // Eine Lesung von vorher wüsste davon noch nichts.
    turn += 1;
    facts = answer ?? facts;
    tell(trouble ?? done, Boolean(trouble));
    render();
    if (trouble) refresh(); // Vielleicht sieht es inzwischen anders aus.
    return !trouble;
  }

  function reach() {
    root.scrollIntoView({ block: "start" });
    heading.focus({ preventScroll: true });
  }

  return {
    root,
    /** Dorthin, wo sie stehen; ist noch nichts gelesen, sobald es da ist. @param {string} [words] was dabei zu sagen ist */
    reach(words) {
      if (words) tell(words);
      if (facts) reach();
      else aimed = true;
    },
    show(next, at) {
      now = at;
      if (next.id !== office?.id) {
        [facts, read, editing] = [null, null, null];
        turn += 1;
        tell("");
        writing.hidden = true;
        add.setAttribute("aria-expanded", "false");
      }
      office = next;
      const facet = JSON.stringify([office.id, office.board?.aenderung, crewOf(office)]);
      if (facet === read) return render();
      read = facet;
      render();
      refresh();
    },
  };
}
