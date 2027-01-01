// „Zahlen“ groß über dem Raum: links die Änderungen am Ablauf, rechts eine davon mit Vorher, Nachher und jedem Fall, oder alle fertigen Karten.

import { addCase, addHint, decideReform, leaveOut, numbersOf, proposeReform, takeOverReforms } from "../actions.mjs";
import { button, create, keyed, once, say, write } from "../dom.mjs";
import { isBlank } from "../moving.mjs";
import { detail, entries, fixed, measureName, MEASURES, readCases, readNumber, table, wish } from "../numbers.mjs";
import { language, text } from "../texts.mjs";
import { frame } from "./boards.mjs";
import { rulingForm } from "./ruling.mjs";

const CARDS = "karten";
const NEW = "neu";

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} close
 */
export function numbersView(panel, server, close) {
  const { body, show } = frame(panel, () => text("numbers.title"), close);
  /** Das Büro, für das alles hier gilt, und die Uhrzeit des Servers. */
  let [office, now] = [null, ""];
  /** Alles vom Server; `null`, bis es da ist. */
  let facts = null;
  /** Was rechts steht: `CARDS`, `NEW` oder die Nummer einer Änderung. */
  let chosen = CARDS;
  /** Wofür das alles gelesen wurde: Ändert sich das Board oder die Sprache, gilt es nicht mehr. */
  let read = null;
  let turn = 0;
  /** Welche Änderung der Nutzer sehen will, sobald sie da ist. */
  let aimed = null;

  const all = say(button("", "row", () => choose(CARDS)), { text: "numbers.all_cards" });
  const list = say(create("ul", "", "reforms"), { label: "numbers.list" });
  const none = say(create("p", "", "hint"), { text: "numbers.no_reforms" });
  const add = say(button("", "choice", () => choose(NEW)), { text: "numbers.new" });
  const over = say(button("", "choice", () => once(over, takeOver)), { title: "numbers.take_over_hint" });
  const left = create("section", "", "left");
  left.append(all, say(create("h3"), { text: "numbers.reforms" }), list, none, add, over);

  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const cards = cardsPart();
  const one = reformPart({
    leaveOut: (id, why) => step((place) => leaveOut(server, place, chosen, id, why)),
    addCase: (words, value) => step((place) => addCase(server, place, chosen, words, value), text("numbers.case_added")),
    addHint: (words) => step((place) => addHint(server, place, chosen, words), text("numbers.hint_added")),
    /** Was schiefging, steht schon oben. */
    async decide(_, number, wanted) {
      await step((place) => decideReform(server, place, number, wanted), text("ruling.decided"));
      return { trouble: null };
    },
    tell,
  });
  const form = proposal({
    now: () => now,
    tell,
    async send(wanted) {
      const done = await step((place) => proposeReform(server, place, wanted), text("numbers.proposed"));
      if (done) choose(`${facts.aenderungen[0].nummer}`, { keep: true });
      return done;
    },
  });
  const right = create("section", "", "right");
  right.append(said, cards.root, one.root, form.root);
  body.append(left, right);

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  function choose(id, { keep = false } = {}) {
    chosen = id;
    if (!keep) tell("");
    one.close();
    render();
    right.scrollTop = 0;
    if (id === NEW) form.focus();
  }

  function render() {
    body.classList.toggle("waiting", !facts);
    if (!facts) return;
    if (aimed && facts.aenderungen.some(({ nummer }) => `${nummer}` === aimed)) [chosen, aimed] = [aimed, null];
    const reform = facts.aenderungen.find(({ nummer }) => `${nummer}` === chosen);
    if (!reform && chosen !== NEW) chosen = CARDS;
    mark(all, chosen === CARDS);
    keyed(list, entries(facts.aenderungen), ({ id }) => {
      const line = create("li");
      const press = button("", "row", () => choose(id));
      press.append(create("strong"), create("span", "", "verdict"));
      line.append(press);
      return line;
    }, (line, { id, title, verdict, note }) => {
      const [press] = line.children;
      write(press.children[0], title);
      write(press.children[1], note);
      press.children[1].dataset.verdict = verdict;
      mark(press, id === chosen);
    });
    list.hidden = !facts.aenderungen.length;
    none.hidden = !list.hidden;
    mark(add, chosen === NEW);
    over.hidden = !facts.in_datei;
    write(over, text("numbers.take_over", { count: facts.in_datei }));
    cards.root.hidden = chosen !== CARDS;
    one.root.hidden = !reform;
    form.root.hidden = chosen !== NEW;
    if (chosen === CARDS) cards.show(facts.karten);
    if (reform) one.show(reform, office);
    form.show();
  }

  /** Alles neu. Nur die letzte Antwort zählt. */
  async function refresh() {
    const mine = ++turn;
    const { answer, trouble } = await numbersOf(server, office.id);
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
    return !trouble;
  }

  async function takeOver() {
    const done = await step((place) => takeOverReforms(server, place), text("numbers.taken_over"));
    // Der Knopf ist jetzt weg.
    if (done && over.hidden) panel.focus({ preventScroll: true });
  }

  return {
    /** Beim Öffnen: Was das Büro inzwischen gemessen hat, ändert das Board nicht. */
    open() {
      read = null;
      tell("");
    },
    show(state, { office: next }) {
      now = state.zeit;
      if (next?.id !== office?.id) {
        [facts, chosen, read] = [null, CARDS, null];
        turn += 1;
        tell("");
        one.close();
        form.clear();
      }
      office = next;
      show(state, office, !office ? text("view.no_office") : !office.board ? text("kanban.unread") : isBlank(office) ? text("numbers.no_board") : "", { source: "Board" });
      const facet = office?.board && JSON.stringify([office.id, office.board.aenderung, language()]);
      if (!facet || facet === read) return;
      read = facet;
      render();
      refresh();
    },
    focus: () => panel.focus({ preventScroll: true }),
    /** Vor dem Öffnen: diese Änderung zeigen. @param {number} number */
    aim(number) {
      aimed = `${number}`;
    },
  };
}

function mark(node, current) {
  if (current) node.setAttribute("aria-current", "true");
  else node.removeAttribute("aria-current");
}

/** Alle fertigen Karten mit allem, was an ihnen gemessen ist. */
function cardsPart() {
  const root = create("div", "", "cards-part");
  const nothing = say(create("p", "", "hint"), { text: "numbers.no_cards" });
  const averages = say(create("dl", "", "averages"), { label: "numbers.averages" });
  const sheet = create("table");
  const head = create("tr");
  const rows = create("tbody");
  const top = create("thead");
  top.append(head);
  sheet.append(top, rows);
  const scroll = say(create("div", "", "scroll"), { label: "numbers.each_card" });
  scroll.role = "region";
  scroll.tabIndex = 0;
  scroll.append(sheet);
  const each = say(create("h3"), { text: "numbers.each_card" });
  root.append(say(create("h3"), { text: "numbers.averages" }), say(create("p", "", "hint"), { text: "numbers.cards_hint" }), nothing, averages, each, scroll);
  return {
    root,
    show(cards) {
      const { averages: means, rows: lines } = table(cards);
      nothing.hidden = Boolean(cards.length);
      averages.hidden = each.hidden = scroll.hidden = !cards.length;
      keyed(averages, means, () => {
        const tile = create("div");
        tile.append(create("dt"), create("dd"), create("dd", "", "cases"));
        return tile;
      }, (tile, { name, value, count }) => [name, value, count].forEach((words, place) => write(tile.children[place], words)));
      keyed(head, [{ id: "karte", name: text("numbers.card") }, { id: "tag", name: text("numbers.done") }, ...means], () => {
        const cell = create("th");
        cell.scope = "col";
        return cell;
      }, (cell, { name }) => write(cell, name));
      keyed(rows, lines, () => {
        const line = create("tr");
        const title = create("th");
        title.scope = "row";
        line.append(title, create("td"), ...MEASURES.map(() => create("td")));
        return line;
      }, (line, { title, day, values }) => {
        write(line.children[0], title);
        write(line.children[1], day);
        values.forEach(({ text: words, known }, place) => {
          const cell = line.children[place + 2];
          write(cell, fixed(words));
          cell.classList.toggle("unknown", !known);
          cell.title = known ? "" : text("numbers.unmeasurable");
        });
      });
    },
  };
}

/** Eine Änderung: Vorher und Nachher nebeneinander, das Urteil, was man dazu wissen muss, und jeder Fall. */
function reformPart({ leaveOut: leave, addCase: count, addHint: note, decide, tell }) {
  const root = create("div", "", "reform-part");
  const title = create("h3");
  const how = create("p", "", "hint");
  const rule = say(create("ul", "", "rule"), { label: "ruling.title" });
  const ruling = rulingForm(decide);
  const halves = create("div", "", "halves");
  const [before, after] = [half("numbers.before"), half("numbers.after")];
  const verdict = create("p", "", "verdict big");
  halves.append(before.root, after.root, verdict);
  const file = create("dl", "", "file");
  const remarks = say(create("ul", "", "remarks"), { label: "numbers.remarks" });
  const notes = say(create("ul", "", "notes"), { label: "numbers.notes" });
  const hint = lineForm("numbers.hint", "numbers.hint_example", "numbers.add_hint", async (words) => note(words));
  const groups = create("div", "", "groups");
  const value = say(Object.assign(create("input", "", "value"), { type: "text", inputMode: "decimal", required: true, autocomplete: "off" }), { label: "numbers.value", example: "numbers.value" });
  const fresh = lineForm("numbers.case", "numbers.case_example", "numbers.add_case", async (words) => {
    const found = readNumber(value.value);
    if (found === null) {
      tell(text("numbers.no_number", { value: value.value }), true);
      return false;
    }
    const done = await count(words, found);
    if (done) value.value = "";
    return done;
  }, value);
  const casesTitle = say(create("h3"), { text: "numbers.cases_title" });
  root.append(title, how, rule, ruling.root, halves, file, remarks, casesTitle, groups, fresh.root, say(create("h3"), { text: "numbers.notes" }), notes, hint.root);
  /** Bei welchem Fall gerade der Grund gefragt ist. */
  let asked = null;
  let shown = null;
  /** Das Büro, zu dem sie gehört. */
  let place = null;

  function caseLine({ id }) {
    const line = create("li");
    const press = button("", "quiet-button", () => {
      if (line.classList.contains("out")) return once(press, () => leave(id, ""));
      asked = asked === id ? null : id;
      draw();
      if (asked) why.focus();
    });
    const why = say(Object.assign(create("input"), { type: "text", required: true, autocomplete: "off" }), { label: "numbers.why", example: "numbers.why" });
    const form = create("form", "", "why");
    const send = say(create("button", "", "choice"), { text: "numbers.leave_out" });
    form.append(why, send);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      once(send, async () => {
        if (!(await leave(id, why.value))) return;
        why.value = "";
        press.focus({ preventScroll: true });
      });
    });
    line.append(create("span", "", "what"), create("span", "", "day"), create("span", "", "amount"), press, create("p", "", "reason"), form);
    return line;
  }

  function draw() {
    const found = detail(shown);
    write(title, found.title);
    write(how, found.how);
    keyed(rule, (found.rule?.lines ?? []).map((words) => ({ id: words, words })), () => create("li"), (line, { words }) => write(line, words));
    rule.hidden = !found.rule;
    ruling.show(found.rule && { ...found.rule, office: place.id, crew: place.rollen.map(({ name }) => name) });
    halves.hidden = !found.before;
    if (found.before) [before.show(found.before), after.show(found.after)];
    write(verdict, found.verdict.name);
    verdict.dataset.verdict = found.verdict.id;
    file.hidden = !found.file.length;
    keyed(file, found.file, () => {
      const row = create("div");
      row.append(create("dt"), create("dd"));
      return row;
    }, (row, { name, words }) => [write(row.children[0], name), write(row.children[1], words)]);
    keyed(remarks, found.remarks.map((words) => ({ id: words, words })), () => create("li"), (line, { words }) => write(line, words));
    remarks.hidden = !found.remarks.length;
    keyed(notes, found.notes, () => create("li"), (line, { text: words, day }) => write(line, `${words} (${day})`));
    notes.hidden = !found.notes.length;
    casesTitle.hidden = groups.hidden = !found.groups.length;
    keyed(groups, found.groups, () => {
      const group = create("section");
      group.append(create("h4"), create("ul"));
      return group;
    }, (group, { title: name, cases }) => {
      write(group.children[0], name);
      group.children[1].setAttribute("aria-label", name);
      keyed(group.children[1], cases, caseLine, (line, each) => {
        const [what, day, amount, press, reason, form] = line.children;
        write(what, each.title);
        write(day, each.day);
        write(amount, each.value);
        line.classList.toggle("out", Boolean(each.out));
        write(press, each.out ? text("numbers.count_again") : text("numbers.does_not_count"));
        press.setAttribute("aria-label", `${press.textContent}: ${each.title}`);
        press.hidden = !each.optional;
        press.setAttribute("aria-expanded", `${asked === each.id && !each.out}`);
        write(reason, each.out);
        form.hidden = asked !== each.id || Boolean(each.out);
      });
    });
    fresh.root.hidden = !found.counts;
  }

  return {
    root,
    show(reform, office) {
      place = office;
      // Eine Zeile gehört zu einer Änderung: Ihr Fall 1 ist nicht der einer anderen.
      if (shown?.nummer !== reform.nummer) {
        groups.replaceChildren();
        for (const part of [hint, fresh]) part.clear();
        value.value = "";
      }
      shown = reform;
      draw();
    },
    close: () => {
      asked = null;
    },
  };
}

function half(key) {
  const root = create("div", "", "half");
  const [value, count, all] = [create("strong"), create("span"), create("span", "", "all")];
  root.append(say(create("h4"), { text: key }), value, count, all);
  return {
    root,
    show(facts) {
      write(value, facts.value);
      write(count, facts.count);
      write(all, facts.all);
    },
  };
}

/** Ein Feld mit Knopf. `send` sagt, ob es geklappt hat: Sonst bleibt stehen, was der Nutzer schrieb. */
function lineForm(label, example, press, send, ...more) {
  const root = create("form", "", "line");
  const field = say(Object.assign(create("input"), { type: "text", required: true, autocomplete: "off" }), { label, example });
  const go = say(create("button", "", "choice"), { text: press });
  root.append(field, ...more, go);
  root.addEventListener("submit", (event) => {
    event.preventDefault();
    once(go, async () => {
      if (await send(field.value)) field.value = "";
    });
  });
  return { root, clear: () => { field.value = ""; } };
}

/** Eine neue Änderung. Ohne etwas Messbares und ohne Wert davor nimmt der Server sie nicht. */
function proposal({ now, tell, send }) {
  const root = create("form", "", "proposal");
  const change = labelled("numbers.what", Object.assign(create("input"), { type: "text", required: true, maxLength: 400, autocomplete: "off" }), "numbers.what_example");
  const measure = labelled("numbers.measured_by", create("select"));
  const own = labelled("numbers.own", Object.assign(create("input"), { type: "text", autocomplete: "off" }), "numbers.own_example");
  const per = labelled("numbers.per", Object.assign(create("input"), { type: "text", autocomplete: "off" }), "numbers.per_example");
  const before = labelled("numbers.cases_before", Object.assign(create("textarea"), { rows: 4 }), "numbers.cases_before_example");
  const better = labelled("numbers.better", create("select"));
  const enough = labelled("numbers.enough", Object.assign(create("input"), { type: "number", min: 2, max: 100, defaultValue: 5, required: true }));
  const day = labelled("numbers.since", Object.assign(create("input"), { type: "date" }));
  const hint = labelled("numbers.hint", Object.assign(create("input"), { type: "text", autocomplete: "off" }), "numbers.hint_example");
  const counted = create("div", "", "counted");
  counted.append(say(create("p", "", "hint"), { text: "numbers.own_hint" }), own.root, per.root, before.root);
  const small = create("div", "", "small");
  small.append(better.root, enough.root, day.root);
  const go = say(create("button", "", "main-button"), { text: "numbers.propose" });
  root.append(say(create("h3"), { text: "numbers.new" }), say(create("p", "", "hint"), { text: "numbers.new_hint" }), change.root, measure.root, counted, small, hint.root, go);

  /** Die Auswahl spricht die Sprache der Oberfläche. */
  function options(select, wanted) {
    keyed(select, wanted, ({ id }) => Object.assign(create("option"), { value: id }), (option, { name }) => write(option, name));
  }

  function draw() {
    options(measure.field, [...MEASURES.map((id) => ({ id, name: measureName(id) })), { id: "", name: text("numbers.something_else") }]);
    options(better.field, [{ id: "weniger", name: text("numbers.better_less") }, { id: "mehr", name: text("numbers.better_more") }]);
    const mine = !measure.field.value;
    counted.hidden = !mine;
    for (const { field } of [own, per, before]) field.required = mine;
    day.field.max = now().slice(0, 10);
  }

  measure.field.addEventListener("change", draw);
  root.addEventListener("submit", (event) => {
    event.preventDefault();
    const mine = !measure.field.value;
    const { cases, wrong } = readCases(mine ? before.field.value : "");
    if (wrong) return tell(text("numbers.bad_case", { line: wrong }), true);
    const wanted = {
      change: change.field.value,
      measure: measure.field.value,
      own: own.field.value,
      per: per.field.value,
      enough: Number(enough.field.value),
      better: better.field.value,
      before: cases,
      day: day.field.value,
      hint: hint.field.value,
    };
    return once(go, async () => {
      if (await send(wish(wanted, now()))) root.reset();
    });
  });
  return { root, show: draw, clear: () => root.reset(), focus: () => change.field.focus({ preventScroll: true }) };
}

function labelled(key, field, example) {
  const root = create("label");
  if (example) say(field, { example });
  root.append(say(create("span"), { text: key }), field);
  return { root, field };
}
