// Die Ansicht „Verbrauch“: was das Team gebraucht hat, wer wie viel davon, und ob das Limit reicht.

import { button, create, keyed, refill, say, write } from "../dom.mjs";
import { look } from "../room/colours.mjs";
import { baselines, beginnings, cards, codex, limits, scope, SPANS, spending } from "../spending.mjs";
import { text } from "../texts.mjs";

const COLUMNS = [
  "spending.person", "spending.part", "spending.weighted", "spending.answers", "spending.input", "spending.cache_write", "spending.cache_read", "spending.output", "spending.reread",
];

/** @param {HTMLElement} panel leeres Popover */
export function spendingView(panel) {
  /** Ohne `office` gilt, was gerade zu sehen ist. */
  let chosen = { office: null, span: SPANS[0].id };
  let latest = null;

  const heading = say(create("h2"), { text: "spending.title" });
  heading.id = "spending-title";
  panel.setAttribute("aria-labelledby", heading.id);
  const windows = create("ul", "", "limits");
  const about = create("p", "", "quiet");
  const offices = table("spending.by_office", ["spending.office", ...SPANS.map(({ label }) => label)]);
  const title = create("h3");
  title.id = "spending-people";
  title.setAttribute("aria-live", "polite");
  const people = table("", COLUMNS);
  people.table.setAttribute("aria-labelledby", title.id);
  people.table.className = "people";
  const empty = create("p", "", "quiet");
  const beginning = create("section", "", "beginning");
  const first = say(create("h3"), { text: "spending.baseline" });
  first.id = "spending-baseline";
  const begun = table("", ["spending.session", "spending.begun", "spending.first_context"]);
  begun.table.setAttribute("aria-labelledby", first.id);
  beginning.append(first, say(create("p", "", "quiet"), { text: "spending.baseline_hint" }), begun.table);
  const perCard = create("section", "", "cards");
  const each = say(create("h3"), { text: "spending.cards" });
  each.id = "spending-cards";
  const worked = table("", ["spending.card", "spending.person", "spending.card_ended", "spending.weighted", "spending.answers"]);
  worked.table.setAttribute("aria-labelledby", each.id);
  perCard.append(each, worked.table, say(create("p", "", "quiet"), { text: "spending.cards_hint" }));
  const notes = create("div", "", "notes");
  const early = create("section", "", "early");
  const until = say(create("h3"), { text: "beginning.title" });
  until.id = "spending-early";
  const read = table("", ["", "", "", ""]);
  const [reader, base, amount, files] = read.table.querySelectorAll("th");
  for (const [head, key] of [[reader, "beginning.person"], [base, "beginning.base"], [amount, "beginning.read"], [files, "beginning.files"]]) say(head, { text: key });
  read.table.setAttribute("aria-labelledby", until.id);
  early.append(until, read.table, say(create("p", "", "quiet"), { text: "beginning.about" }));
  const other = create("section", "", "codex");
  const windowsOfCodex = create("ul", "", "limits");
  const jobs = create("p");
  const separate = create("p", "", "quiet");
  other.append(say(create("h3"), { text: "codex.title" }), windowsOfCodex, jobs, separate);
  panel.replaceChildren(heading, windows, about, offices.table, title, people.table, empty, notes, perCard, other, beginning, early);
  // Wer sie öffnet, sieht immer erst, wovor er steht, heute.
  panel.addEventListener("toggle", () => {
    chosen = { office: null, span: SPANS[0].id };
    show();
  });

  function show() {
    if (!latest || !panel.matches(":popover-open")) return;
    const { state, seen } = latest;
    const facts = spending(state, { ...chosen, office: scope(state, seen, chosen.office) });
    const limit = limits(state);
    keyed(windows, limit.windows, makeWindow, updateWindow);
    write(about, `${limit.measured}${limit.about}`);
    offices.table.hidden = facts.offices.length === 0;
    keyed(offices.body, facts.offices, makeOffice, updateOffice);
    title.hidden = !facts.title;
    write(title, facts.title);
    people.table.hidden = facts.rows.length === 0;
    empty.hidden = facts.rows.length > 0;
    write(empty, facts.empty);
    const everybody = new Map(state.bueros.flatMap(({ personen }) => personen).map((person) => [person.id, person]));
    keyed(people.body, facts.rows, makePerson, (line, row) => updatePerson(line, row, everybody.get(row.id)));
    const done = cards(state, scope(state, seen, chosen.office));
    perCard.hidden = done.length === 0;
    keyed(worked.body, done, makeCard, (line, row) => updateCard(line, row, everybody.get(row.person)));
    const jobbed = codex(state, scope(state, seen, chosen.office));
    other.hidden = !jobbed;
    if (jobbed) {
      keyed(windowsOfCodex, jobbed.windows, makeWindow, updateWindow);
      write(jobs, jobbed.today);
      write(separate, `${jobbed.measured} ${text("codex.about")}`.trim());
    }
    const starts = beginnings(state, scope(state, seen, chosen.office));
    early.hidden = starts.length === 0;
    keyed(read.body, starts, makeStart, (line, row) => updateStart(line, row, everybody.get(row.id)));
    const loads = baselines(state, scope(state, seen, chosen.office));
    beginning.hidden = loads.length === 0;
    keyed(begun.body, loads, makeBaseline, (line, row) => updateBaseline(line, row, everybody.get(row.person)));
    notes.hidden = facts.offices.length === 0;
    refill(notes, facts.models, explained);
  }

  function makeOffice({ id, cells }) {
    const line = create("tr");
    const name = create("th");
    name.scope = "row";
    line.append(name, ...cells.map(({ span }) => {
      const cell = create("td");
      cell.append(button("", "cell", () => {
        chosen = { office: id, span };
        show();
      }));
      return cell;
    }));
    return line;
  }

  /** @param {{office: object | null, outside: boolean}} seen aus `Place` */
  return (state, seen) => {
    latest = { state, seen };
    show();
  };
}

/** Alle Namen sind Schlüssel im Katalog. */
function table(label, columns) {
  const [whole, head, body, line] = ["table", "thead", "tbody", "tr"].map((tag) => create(tag));
  if (label) say(whole, { label });
  line.append(...columns.map((key) => Object.assign(say(create("th"), { text: key }), { scope: "col" })));
  head.append(line);
  whole.append(head, body);
  return { table: whole, body };
}

const meter = () => {
  const bar = create("span", "", "meter");
  bar.append(create("i"));
  return bar;
};
const fill = (bar, share) => {
  bar.firstChild.style.width = `${(share * 100).toFixed(1)}%`;
};

function makeWindow() {
  const row = create("li");
  row.append(create("strong"), meter(), create("span", "", "number"), create("span", "", "outlook"), create("span", "", "resets"));
  return row;
}

function updateWindow({ children: [name, bar, number, sentence, resets] }, facts) {
  write(name, facts.name);
  fill(bar, facts.share);
  write(number, facts.text);
  write(sentence, facts.outlook);
  write(resets, facts.resets);
}

function updateOffice(line, { name, cells }) {
  const [head, ...rest] = line.children;
  write(head, name);
  cells.forEach(({ text: amount, chosen, known }, index) => {
    const press = rest[index].firstChild;
    write(press, amount);
    press.disabled = !known;
    press.setAttribute("aria-pressed", String(chosen));
    press.setAttribute("aria-label", `${name}, ${text(SPANS[index].label)}: ${amount}`);
  });
}

function makePerson() {
  const line = create("tr");
  const name = create("th");
  name.scope = "row";
  const share = create("td", "", "share");
  share.append(meter(), create("span", "", "number"));
  line.append(name, share, ...COLUMNS.slice(2).map(() => create("td")));
  return line;
}

function updatePerson(line, row, person) {
  const [name, share, ...cells] = line.children;
  write(name, row.name);
  name.title = row.role ?? "";
  // Wer nicht mehr da ist, hat keinen Tisch und damit keine Farbe.
  name.style.setProperty("--role", person ? look(person).desk : "transparent");
  fill(share.firstChild, row.share);
  write(share.lastChild, row.part);
  [row.weighted, row.answers, ...row.raw, row.reread].forEach((text, index) => write(cells[index], text));
}

function makeCard() {
  const line = create("tr");
  const name = create("th");
  name.scope = "row";
  const amount = create("td", "", "share");
  amount.append(meter(), create("span", "", "number"));
  line.append(name, create("td"), create("td"), amount, create("td"));
  return line;
}

function updateCard({ children: [title, name, ended, amount, answers] }, row, person) {
  write(title, row.title);
  title.style.setProperty("--role", person ? look(person).desk : "transparent");
  write(name, row.name);
  write(ended, row.ended);
  fill(amount.firstChild, row.share);
  write(amount.lastChild, row.text);
  write(answers, row.answers);
}

function makeStart() {
  const line = create("tr");
  const name = create("th");
  name.scope = "row";
  line.append(name, create("td"), create("td"), create("td", "", "files"));
  return line;
}

function updateStart(line, row, person) {
  const [name, ...cells] = line.children;
  write(name, row.name);
  name.title = row.role ?? "";
  name.style.setProperty("--role", person ? look(person).desk : "transparent");
  [row.base, row.read, row.files].forEach((words, index) => write(cells[index], words));
}

function makeBaseline() {
  const line = create("tr");
  const name = create("th");
  name.scope = "row";
  const size = create("td", "", "share");
  size.append(meter(), create("span", "", "number"));
  line.append(name, create("td"), size);
  return line;
}

function updateBaseline({ children: [name, begun, size] }, row, person) {
  write(name, row.name);
  name.style.setProperty("--role", person ? look(person).desk : "transparent");
  write(begun, row.begun);
  fill(size.firstChild, row.share);
  write(size.lastChild, row.text);
}

function explained(models) {
  return [
    text("spending.note_weighted"),
    text("spending.note_reread"),
    models,
  ].filter(Boolean).map((words) => create("p", words, "quiet"));
}
