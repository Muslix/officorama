// „Wiederkehrende Karten“ groß über dem Raum (Spec 3.9): was nach welchem Zeitplan ans Board kommt.

import { addRecurring, changeRecurring, pauseRecurring, recurringOf, removeRecurring } from "../actions.mjs";
import { create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { urgencyOf } from "../kanban.mjs";
import { daysFor, EVERY, rows, START, wanted } from "../recurring.mjs";
import { isExaminer } from "../roles.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";

const PRIORITIES = ["dringend", "hoch", "normal", "niedrig"];
const EVERY_NAMES = { tag: "recurring.every_day", woche: "recurring.every_week", monat: "recurring.every_month" };

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} close
 */
export function recurringView(panel, server, close) {
  const { body, show } = frame(panel, () => text("recurring.title"), close);
  let office = null;
  /** Alles vom Server; `null`, bis es da ist. */
  let facts = null;
  /** Wofür es gelesen wurde: Ändert sich das Board, gilt es nicht mehr. */
  let read = null;
  let turn = 0;
  /** Die Karte, die gerade ihre Felder zeigt, wie sie beim Öffnen war. Gespeichert wird auf dieser Fassung. */
  let editing = null;

  const add = sayingButton("recurring.new", "choice", () => {
    writing.hidden = !writing.hidden;
    add.setAttribute("aria-expanded", `${!writing.hidden}`);
    if (!writing.hidden) begin(writing, START);
  });
  add.setAttribute("aria-expanded", "false");
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const writing = cardForm("recurring.create", async (values) => {
    if (await step((place) => addRecurring(server, place, values), text("recurring.added"))) stop();
  }, stop);
  const list = say(create("ul", "", "repeating"), { label: "recurring.title" });
  const none = say(create("p", "", "hint"), { text: "recurring.none" });
  const top = create("div", "", "over");
  top.append(say(create("p", "", "hint"), { text: "recurring.hint" }), add);
  const all = create("div", "", "roll");
  all.append(top, said, writing, list, none);
  body.append(all);

  function stop() {
    writing.hidden = true;
    add.setAttribute("aria-expanded", "false");
    add.focus({ preventScroll: true });
  }

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  function field(name, label, node) {
    node.name = name;
    const root = create("label", "", `${name}-field`);
    root.append(say(create("span"), { text: label }), node);
    return root;
  }

  function cardForm(send, done, cancel) {
    const form = create("form", "", "filling-in");
    form.hidden = true;
    const title = Object.assign(create("input"), { type: "text", required: true, maxLength: 140, autocomplete: "off" });
    const every = create("select");
    const day = create("select");
    const go = say(create("button", "", "choice"), { text: send });
    const press = create("div", "", "press");
    press.append(go, sayingButton("crew.cancel", "quiet-button", cancel));
    form.append(
      field("titel", "recurring.field_title", say(title, { example: "recurring.example" })),
      field("jeden", "recurring.field_every", every),
      field("tag", "recurring.field_day", day),
      field("um", "recurring.field_time", Object.assign(create("input"), { type: "time", required: true })),
      field("rolle", "recurring.field_role", create("select")),
      field("prioritaet", "kanban.priority", create("select")),
      field("beschreibung", "kanban.field_description", Object.assign(create("textarea"), { rows: 3, maxLength: 20_000 })),
      field("fertig_wenn", "kanban.field_done_when", Object.assign(create("textarea"), { rows: 2, maxLength: 8_000 })),
      press,
    );
    every.addEventListener("change", () => offerDays(form, "1"));
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      once(go, () => done(wanted(Object.fromEntries(new FormData(form)))));
    });
    return form;
  }

  function options(select, choices, chosen) {
    select.replaceChildren(...choices.map(({ id, name }) => Object.assign(create("option", name), { value: id })));
    select.value = chosen;
  }

  function offerDays(form, chosen) {
    const { jeden, tag } = form.elements;
    const days = daysFor(jeden.value);
    options(tag, days, chosen);
    tag.disabled = !days.length;
    tag.parentElement.hidden = !days.length;
  }

  /** Füllt die Felder. Danach gehört ihr Inhalt dem Nutzer. */
  function begin(form, card) {
    const fields = form.elements;
    for (const name of ["titel", "beschreibung", "fertig_wenn", "um"]) fields[name].value = card[name];
    options(fields.jeden, EVERY.map((id) => ({ id, name: text(EVERY_NAMES[id]) })), card.jeden);
    offerDays(form, `${card.tag ?? 1}`);
    const roles = [...new Set([...office.rollen.map(({ name }) => name).filter((name) => !isExaminer(name)), ...(card.rolle ? [card.rolle] : [])])];
    options(fields.rolle, [{ id: "", name: text("kanban.lead_decides") }, ...roles.map((name) => ({ id: name, name }))], card.rolle ?? "");
    options(fields.prioritaet, PRIORITIES.map((id) => ({ id, name: urgencyOf(id) })), card.prioritaet);
    fields.titel.focus({ preventScroll: true });
    form.scrollIntoView({ block: "nearest" });
  }

  const current = (id) => rows(facts).find((each) => each.id === id);

  function makeRow({ id }) {
    const row = create("li");
    const words = create("div", "", "about-it");
    words.append(create("p", "", "card-title"), create("p", "", "held"), create("p", "", "held"));
    const change = sayingButton("crew.change", "quiet-button", () => {
      editing = current(id);
      render();
      begin(form, editing.facts);
    });
    const pause = sayingButton("recurring.pause", "quiet-button", () => once(pause, () => step((place) => pauseRecurring(server, place, Number(id), current(id).facts, !current(id).paused))));
    const drop = sayingButton("recurring.remove", "quiet-button", () => once(drop, async () => {
      if (await step((place) => removeRecurring(server, place, Number(id), current(id).facts), text("recurring.removed"))) add.focus({ preventScroll: true });
    }));
    const handles = create("div", "", "handles");
    handles.append(change, pause, drop);
    const leave = () => {
      editing = null;
      render();
      change.focus({ preventScroll: true });
    };
    const form = cardForm("crew.save", async (values) => {
      const { number, facts: { seit, fassung } } = editing;
      if (await step((place) => changeRecurring(server, place, number, { ...values, seit, fassung }), text("recurring.saved"))) leave();
    }, leave);
    row.append(words, handles, form);
    return row;
  }

  function fillRow(row, { id, title, about, state, paused }) {
    const [words, handles, form] = row.children;
    [title, about, state].forEach((line, at) => write(words.children[at], line));
    const [change, pause, drop] = handles.children;
    say(pause, { text: paused ? "recurring.resume" : "recurring.pause" });
    change.ariaLabel = text("recurring.change_of", { title });
    pause.ariaLabel = text(paused ? "recurring.resume_of" : "recurring.pause_of", { title });
    drop.ariaLabel = text("recurring.remove_of", { title });
    row.classList.toggle("paused", paused);
    form.hidden = editing?.id !== id;
  }

  function render() {
    all.classList.toggle("waiting", !facts);
    if (!facts) return;
    const listed = rows(facts);
    if (!listed.some(({ id }) => id === editing?.id)) editing = null;
    list.hidden = !listed.length;
    none.hidden = !list.hidden;
    keyed(list, listed, makeRow, fillRow);
  }

  /** Nur die letzte Antwort zählt. */
  async function refresh() {
    const mine = ++turn;
    const { answer, trouble } = await recurringOf(server, office.id);
    if (mine !== turn) return;
    facts = answer ?? facts;
    if (trouble) tell(trouble, true);
    render();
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

  return {
    show(state, { office: next }) {
      show(state, next, next ? "" : text("view.no_office"), { source: "Board" });
      if (!next) return;
      if (next.id !== office?.id) {
        [facts, read, editing] = [null, null, null];
        turn += 1;
        tell("");
        writing.hidden = true;
        add.setAttribute("aria-expanded", "false");
      }
      office = next;
      const facet = JSON.stringify([office.id, office.board?.aenderung]);
      render();
      if (facet === read) return;
      read = facet;
      refresh();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}
