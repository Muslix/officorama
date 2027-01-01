// Die Karte einer Person: was sie tut, was sie geschafft hat, mit wem sie spricht und was sie braucht.
// Unter dem rollenden Teil steht, womit man sie steuert.

import { vacated } from "../casting.mjs";
import { button, create, keyed, refill, say, sayingButton, write } from "../dom.mjs";
import { named } from "../exhibits.mjs";
import { card, find } from "../facts.mjs";
import { helperLine } from "../helpers.mjs";
import { look } from "../room/colours.mjs";
import { text as words } from "../texts.mjs";
import { answeringForm } from "./answering.mjs";
import { homePart } from "./evening.mjs";
import { freshPart } from "./fresh.mjs";
import { modelPart } from "./model.mjs";
import { nextCardPart } from "./dispatch.mjs";
import { reliefPart } from "./relief.mjs";
import { roleChoices } from "./roles.mjs";
import { steeringPart } from "./steering.mjs";
import { talkPart } from "./talk.mjs";
import { keepReading, unfoldingList } from "./unfolding.mjs";

const LONGEST_ROLE = 40;

/**
 * @param {HTMLElement} panel leeres `aside`
 * @param {object} actions
 * @param {() => void} actions.close
 * @param {(person: string, role: string | null) => Promise<string | null>} actions.giveRole liefert, was schiefging
 * @param {() => void} actions.startOther öffnet das Fenster zum Starten
 * @param {object} actions.model siehe `modelPart`
 * @param {(person: string, text: string) => Promise<{text: string | null, trouble: string | null}>} actions.read holt einen Text ganz
 * @param {object} actions.relief siehe `reliefPart`
 * @param {(person: string) => Promise<object>} actions.giveCard siehe `nextCardPart`
 * @param {object} actions.fresh siehe `freshPart`
 * @param {object} actions.home siehe `homePart`
 * @param {object} actions.steering siehe `steeringPart`
 * @param {object} actions.answering siehe `answeringForm`
 * @param {object} actions.talking `load` und `saw`, siehe `talkPart`
 * @param {(helper: string) => void} actions.pickHelper öffnet die Karte eines Helfers
 */
export function personCard(panel, { close, giveRole, startOther, model, read, relief, fresh, giveCard, home, steering, answering, talking, pickHelper, exhibits }) {
  let shown = null;
  /** Ob das Gespräch groß steht. Es bleibt so, auch bei der nächsten Person. */
  let large = false;
  const name = create("h2");
  name.id = "card-name";
  const role = create("p", "", "role");
  const does = create("p", "", "does");
  const change = sayingButton("role.change", "quiet-button", () => openRoles(roles.hidden));
  change.setAttribute("aria-expanded", "false");
  const shut = sayingButton({ label: "card.close", title: "view.close_hint" }, "shut", close);
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  const { form: roles, field, known, warn } = roleForm(give, startOther);
  const top = create("div", "", "top");
  const line = create("div", "", "role-line");
  line.append(role, change);
  top.append(name, shut, line, does, roles, said);
  const [now, asked, task, shared, context, done, handover, messages, load, spent] = Array.from({ length: 10 }, () => create("section"));
  now.className = "now";
  const body = create("div", "", "body");
  const thinking = modelPart(model);
  const relieving = reliefPart({ ...relief, lost: focus });
  const coming = nextCardPart({ give: giveCard, lost: focus });
  const afresh = freshPart({ ...fresh, lost: focus });
  const homeward = homePart({ ...home, lost: focus });
  const spoken = talkPart({ ...talking, toFront: () => foot.toFront(), resize: () => enlarge(!large) });
  const helpers = helperList(pickHelper);
  const wondering = askedList(exhibits);
  body.append(now, asked, wondering.root, helpers.root, spoken.root, task, coming.root, shared, context, afresh.root, relieving.root, homeward.root, thinking.root, done, handover, messages, load, spent);
  const readWhole = (text) => read(shown, text);
  const finished = textSection(done, "card.finished", "card.nothing_finished", { read: readWhole, lost: focus });
  const talk = textSection(messages, "card.messages", "card.no_messages", { read: readWhole, lost: focus });
  const questions = answeringForm({ ...answering, lost: focus });
  asked.className = "asked";
  asked.append(questions.root);
  const foot = steeringPart({ ...steering, read: readWhole, lost: focus });
  panel.replaceChildren(top, body, foot.root);
  panel.setAttribute("aria-labelledby", name.id);
  // Der rollende Teil bekommt den Fokus: So blättern die Pfeiltasten gleich nach dem Öffnen.
  body.tabIndex = 0;
  body.setAttribute("role", "group");
  body.setAttribute("aria-labelledby", name.id);

  function focus() {
    if (large) spoken.focus();
    else body.focus({ preventScroll: true });
  }

  /** Breit steht nur noch da, was man zum Reden braucht. Der Raum rückt zur Seite. */
  function enlarge(on) {
    large = on;
    spoken.enlarge(on, () => {
      panel.classList.toggle("large", on);
      body.tabIndex = on ? -1 : 0;
      body.scrollTop = 0;
    });
  }

  function openRoles(open) {
    roles.hidden = !open;
    change.setAttribute("aria-expanded", String(open));
    if (!open) return;
    write(said, "");
    (roles.querySelector('[aria-pressed="true"]') ?? known.root.querySelector("button")).focus();
  }

  async function give(wanted) {
    const person = shown;
    const trouble = await giveRole(person, wanted);
    if (person !== shown) return;
    write(said, trouble ?? (wanted ? words("role.given", { role: wanted }) : words("role.automatic_again")));
    said.classList.toggle("trouble", Boolean(trouble));
    if (trouble) return;
    openRoles(false);
    change.focus();
  }

  top.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || roles.hidden) return;
    event.preventDefault();
    openRoles(false);
    change.focus();
  });

  return {
    /** @returns {boolean} ob es die Person noch gibt */
    show(state, id) {
      const facts = id && card(state, id);
      panel.hidden = !facts;
      if (!facts) {
        shown = null;
        foot.leave();
        relieving.leave();
        afresh.leave();
        homeward.leave();
        spoken.leave();
        return false;
      }
      const another = shown !== id;
      if (another) {
        shown = id;
        field.value = "";
        write(said, "");
        openRoles(false);
        finished.clear();
        talk.clear();
      }
      const { person, office } = find(state, id);
      panel.style.setProperty("--role", look(person).desk);
      write(name, facts.name);
      write(role, [facts.role ?? words("role.none"), facts.key && words("card.key", { key: facts.key })].filter(Boolean).join(" · "));
      write(does, facts.purpose.does);
      does.title = facts.purpose.whole;
      does.hidden = !facts.purpose.does;
      known.show(office, facts.role);
      warn(vacated(office, person));
      foot.show(person, state.zeit);
      keepReading(body, () => {
        now.classList.toggle("waits", facts.now.waits);
        refill(now, facts.now, (does) => doing(does, () => foot.toFront(), foot.unmark));
        asked.hidden = !person.rueckfrage;
        questions.show(id, person.rueckfrage ?? null);
        helpers.show(person.helfer ?? [], state.zeit);
        wondering.show(office.id, (office.kanban?.fragen ?? []).filter(({ von, antwort, medien }) => von.id === id && antwort === null && medien?.length));
        spoken.show(state, person);
        refill(task, { task: facts.task, next: facts.next }, assignment);
        coming.show(person, office, state.zeit);
        shared.hidden = facts.shared.with.length === 0;
        refill(shared, facts.shared, sameFiles);
        refill(context, facts.context, filling);
        afresh.show(person, state.zeit);
        homeward.show(person);
        relieving.show(person, office, state.zeit);
        thinking.show(person, office, state.bueros);
        finished.show(facts.done.rows, facts.done.stale);
        handover.hidden = !facts.handover;
        if (facts.handover) refill(handover, facts.handover, handedOver);
        talk.show(facts.messages);
        refill(load, facts.load, demand);
        refill(spent, facts.spending, consumption);
      });
      if (another) body.scrollTop = 0;
      return true;
    },
    focus,
    /** Ob der Nutzer gerade das Ende des Gesprächs vor sich hat. */
    watching: spoken.watching,
    /** Stellt ein großes Gespräch wieder klein. @returns {boolean} ob es groß war */
    reduce() {
      const before = large;
      if (large) enlarge(false);
      return before;
    },
    /** Setzt der Person, deren Karte offen ist, etwas Vorbereitetes in das Feld. */
    prepare: (text, files) => foot.prepare(shown, text, files),
  };
}

/** Ein Klick gibt die Rolle, eine eigene schreibt man hinein. */
function roleForm(give, startOther) {
  const form = create("form", "", "roles");
  form.hidden = true;
  const why = create("p");
  const before = create("div", "", "vacates");
  before.append(why, sayingButton("role.start_other", "quiet-button", startOther));
  const known = roleChoices(give);
  const label = create("label");
  const field = create("input");
  Object.assign(field, { type: "text", maxLength: LONGEST_ROLE, required: true, autocomplete: "off" });
  const send = say(create("button", "", "choice"), { text: "role.give" });
  label.append(say(create("span"), { text: "role.own" }), field);
  const own = create("div", "", "own");
  own.append(label, send);
  form.append(before, known.root, own, sayingButton("role.automatic", "quiet-button", () => give(null)));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (field.value.trim()) give(field.value.trim());
  });
  /** Steht da, bevor er wählt. @param {string} words leer, wenn niemandem etwas fehlen wird */
  function warn(words) {
    write(why, words);
    before.hidden = !words;
  }

  return { form, field, known, warn };
}

/** Ihre offenen Fragen am Board, zu denen es etwas zu sehen oder zu hören gibt. */
function askedList(exhibits) {
  const root = create("section", "", "wondering");
  const list = create("ul");
  root.append(say(create("h3"), { text: "exhibits.her_questions" }), list);
  const peeks = new WeakMap();
  return {
    root,
    show(office, questions) {
      root.hidden = !questions.length;
      keyed(list, questions.map((each) => ({ ...each, id: String(each.nummer) })), () => {
        const row = create("li");
        const peek = exhibits.peek();
        peeks.set(row, peek);
        row.append(create("p"), peek.root);
        return row;
      }, (row, question) => {
        write(row.firstChild, named(question.frage, question.medien));
        peeks.get(row).show(office, question);
      });
    },
  };
}

/** Wer für sie arbeitet und zuletzt gearbeitet hat, auch wer so kurz da war, dass er im Raum gar nicht erschien. */
function helperList(pick) {
  const root = create("section", "", "helpers");
  // Ohne Überschrift: Die Zeile sagt selbst, worum es geht, und das Gespräch darunter braucht den Platz.
  const list = say(create("ul"), { label: "aide.title" });
  root.append(list);
  return {
    root,
    show(helpers, now) {
      root.hidden = helpers.length === 0;
      root.parentNode.style.setProperty("--helpers", helpers.length);
      keyed(list, helpers, ({ id }) => {
        const row = create("li");
        row.append(button("", "quiet-button", () => pick(id)));
        return row;
      }, (row, helper) => {
        write(row.firstChild, helperLine(helper, now));
        row.firstChild.title = helperLine(helper, now);
        row.classList.toggle("ended", helper.stand !== "arbeitet");
      });
    },
  };
}

const heading = (text, stale) => {
  const title = create("h3", text);
  if (stale) title.append(create("span", stale, "stale"));
  return title;
};
const quiet = (text) => create("p", text, "quiet");

/**
 * @param {() => void} look holt ihr Terminal
 * @param {(pressed: HTMLButtonElement) => void} unmark hebt auf, was dort markiert ist
 */
function doing({ condition, since, sentence, slot, still, stale, terminal, unmark: clears }, look, unmark) {
  const state = create("p", "", "condition");
  state.append(create("strong", condition), ` ${since}`);
  const ways = create("div", "", "ways");
  if (terminal) ways.append(button(terminal, "choice", look));
  if (clears) {
    const clear = button(clears, "choice", () => unmark(clear));
    ways.append(clear);
  }
  return [
    ...(stale ? [quiet(stale)] : []),
    state,
    ...(sentence ? [create("p", sentence, "sentence")] : []),
    ...(slot ? [create("p", slot, "slot")] : []),
    ...(still ? [create("p", still, "still")] : []),
    ...(ways.children.length ? [ways] : []),
  ];
}

function assignment({ task, next }) {
  const now = task
    ? [heading(task.number ? words("card.task_numbered", { number: task.number }) : words("card.task")), create("p", task.title), ...task.details.map(quiet)]
    : [heading(words("card.task")), quiet(words("card.no_task"))];
  return next ? [...now, heading(words("kanban.next")), create("p", next)] : now;
}

/** Wer außer ihr dieselben Dateien ändert. */
function sameFiles({ with: others, stale }) {
  const blocks = others.flatMap(({ who, files }) => {
    const list = create("ul", "", "files");
    list.append(...files.map((file) => create("li", file)));
    return [create("p", who), list];
  });
  return [heading(words("card.shared"), stale), ...blocks];
}

/** Ein Balken und daneben die Zahl. */
function measure(share, text) {
  const row = create("p", "", "measure");
  const bar = create("span", "", "meter");
  const level = create("i");
  level.style.width = `${(share * 100).toFixed(1)}%`;
  bar.append(level);
  row.append(bar, create("span", text));
  return row;
}

function filling({ text, share, hints, stale }) {
  return [heading(words("card.context"), stale), share === null ? quiet(text) : measure(share, text), ...hints.map((hint) => create("p", hint))];
}

function consumption({ today, stale }) {
  if (!today) return [heading(words("card.spent_today"), stale), quiet(words("card.not_read"))];
  const { weighted, answers, part, share, reread } = today;
  return [
    heading(words("card.spent_today"), stale),
    measure(share, words("card.spent_part", { tokens: weighted, part })),
    quiet(reread ? words("card.answers_reread", { answers, part: reread }) : answers),
  ];
}

/** Ein Abschnitt mit Texten, je mit ihrer Zeit davor. `nothing` steht da, wenn es keine gibt; beides sind Schlüssel im Katalog. */
function textSection(section, title, nothing, { read, lost }) {
  const [head, list, none] = [create("h3"), create("ul"), say(quiet(""), { text: nothing })];
  section.append(head, list, none);
  const texts = unfoldingList(list, {
    read,
    lost,
    make({ at }, text) {
      const row = create("li");
      row.append(create("span", at, "at"), text);
      return row;
    },
    update: (row, { at }) => write(row.firstChild, at),
  });
  return {
    show(rows, stale = "") {
      refill(head, stale, () => heading(words(title), stale).childNodes);
      texts.show(rows);
      none.hidden = !list.hidden;
    },
    clear: texts.clear,
  };
}

/** Was noch fehlt, steht in voller Farbe da, alles andere ist leise. */
function handedOver({ text, hint, stale }) {
  return [heading(words("handover.title"), stale), hint ? create("p", text) : quiet(text), ...(hint ? [create("p", hint)] : [])];
}

function demand({ amounts, programs, stale }) {
  const table = create("table");
  const row = (tag, name, ...cells) => {
    const line = create("tr");
    const first = create("th", name);
    first.scope = tag === "th" ? "col" : "row";
    line.append(first, ...cells.map((text) => Object.assign(create(tag, text), tag === "th" ? { scope: "col" } : {})));
    return line;
  };
  const head = create("thead");
  const body = create("tbody");
  const [cpu, gpu, ram] = amounts.map(({ text }) => text);
  head.append(row("th", words("load.program"), "CPU", "GPU", "RAM"));
  body.append(...programs.map((each) => row("td", each.name, each.cpu, each.gpu, each.ram)));
  if (programs.length !== 1) {
    const total = row("td", words("load.together"), cpu, gpu, ram);
    total.className = "total";
    body.append(total);
  }
  table.append(head, body);
  return [heading(words("load.title"), stale), table];
}
