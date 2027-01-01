// Die Ansicht „Team starten“ groß über dem Raum: links die festen Teams, rechts wer kommt, wie weit es ist oder die Felder
// zum Zusammenstellen. Worte und Regeln kommen aus `squads.mjs`.

import { addRole, beginSquad, cancelSquad, copySquad, dismissSquad, preferSquad, removeSquad, retrySquad, saveSquad, showRole, squadOutlook } from "../actions.mjs";
import { gigabytes } from "../amounts.mjs";
import { button, create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { choiceName, chosenFor, versions } from "../models.mjs";
import { roleColour } from "../room/colours.mjs";
import { arrivals, candidates, chosenSquad, cost, isComing, LONGEST_NAME, LONGEST_TASK, others, progress, proposal, selectable, someAreHere, withMember } from "../squads.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";
import { modelFields } from "./model.mjs";
import { newRoleForm } from "./new-role.mjs";

const option = (value, words) => Object.assign(create("option", words), { value });

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} close
 */
export function squadsView(panel, server, close) {
  const { body, show } = frame(panel, () => text("squads.title"), close);
  /** Das Büro, für das alles hier gilt, und der ganze Stand. */
  let [office, state] = [null, null];
  /** Welches Team rechts steht. */
  let chosen = null;
  /** Wen der Nutzer heute abgewählt hat. */
  let off = new Set();
  let outlook = null;
  /** Für welches Büro schon gefragt ist, was seine Rollen brauchen. */
  let asked = null;
  /** Das Formular, solange der Nutzer ein Team zusammenstellt. */
  let draft = null;

  const list = say(create("ul", "", "files"), { label: "squads.all" });
  const add = say(button("", "quiet-button", () => compose(null)), { text: "squads.new" });
  const left = create("div", "", "left");
  left.append(list, add);

  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const starting = startSheet();
  const coming = comingSheet();
  const composing = create("div", "", "sheet-part");
  const joining = newRoleForm({ server, tell, added: joined, cancelled: () => make(false) });
  const about = create("p", "", "hint");
  joining.root.querySelector("h3").after(about);
  const right = create("div", "", "right");
  right.append(starting.root, coming.root, composing, joining.root, said);
  body.append(left, right);

  function tell(words, good = false) {
    write(said, words);
    said.classList.toggle("trouble", Boolean(words) && !good);
  }

  /** Schickt etwas ab. Was der Server ablehnt, sagt er in einem ganzen Satz. @returns ob es gilt */
  async function submit(request, done = "") {
    const where = office.id;
    const { trouble } = await request(where);
    if (where !== office?.id) return false;
    tell(trouble ?? done, !trouble);
    return !trouble;
  }

  const squad = () => chosenSquad(office, chosen);

  /** Am Ende der Auswahl. Solange die Rolle entsteht, steht nur ihr Formular da. */
  function more() {
    return sayingButton("crew.new_role_more", "quiet-button more", () => make(true));
  }

  function make(wanted) {
    if (!wanted) {
      render();
      return right.querySelector(".more:not([hidden] *)")?.focus({ preventScroll: true });
    }
    tell("");
    joining.start(office, state.bueros);
    write(about, draft ? "" : text("squads.new_role_note", { name: squad().name }));
    render();
  }

  /** Die neue Rolle ist gleich angehakt: in den Feldern oder, steht rechts ein fertiges Team, in ihm. */
  async function joined(role) {
    tell(text("crew.added", { name: role }), true);
    render();
    if (draft) return draft.take(role);
    const which = squad();
    if (await submit((to) => saveSquad(server, to, withMember(which, role), which.name), text("squads.role_joined", { role, name: which.name }))) starting.focus(role);
  }

  function pick(name) {
    [chosen, off, draft] = [name, new Set(), null];
    joining.stop();
    tell("");
    render();
  }

  /** @param {object | null} which `null`: ein neues */
  function compose(which) {
    joining.stop();
    tell("");
    draft = squadForm(which, which ?? { name: "", mitglieder: [] });
    composing.replaceChildren(draft.root);
    render();
    draft.focus();
  }

  async function look() {
    const where = office?.id;
    if (!where) return;
    const { answer } = await squadOutlook(server, where);
    if (where !== office?.id) return;
    outlook = answer;
    render();
  }

  /** Wer kommt, mit Haken, was es braucht und der eine Knopf. */
  function startSheet() {
    const root = create("div", "", "sheet-part");
    const title = create("h3");
    const rows = say(create("ul", "", "team-roles"), { label: "squads.members" });
    const costs = create("ul", "", "costs");
    const go = button("", "main-button", () => once(go, begin));
    const change = say(button("", "quiet-button", () => compose(squad())), { text: "squads.change" });
    const prefer = say(button("", "quiet-button", () => once(prefer, () => submit((where) => preferSquad(server, where, squad().name)))), { text: "squads.prefer", title: "squads.prefer_hint" });
    const remove = button("", "quiet-button", () => (sure === squad().name ? once(remove, forget) : ask()));
    remove.addEventListener("blur", () => ask(null));
    /** Dieses Team soll wirklich weg? Es fragt der Knopf selbst; wer woanders hinklickt, meint nein. */
    let sure = null;
    const handles = create("div", "", "handles");
    handles.append(change, prefer, remove);
    const copying = create("form", "", "copying");
    const where = say(create("select"), { label: "squads.copy_to" });
    copying.append(say(create("label"), { text: "squads.copy_to" }), where, say(create("button", "", "choice"), { text: "squads.copy" }));
    copying.firstChild.htmlFor = where.id = "squad-copy";
    copying.addEventListener("submit", (event) => {
      event.preventDefault();
      const [to, name] = [where.value, where.selectedOptions[0]?.textContent];
      if (to) submit((from) => copySquad(server, from, squad().name, to), text("squads.copied", { office: name }));
    });
    const scroll = create("div", "", "choosing");
    scroll.append(rows);
    root.append(title, scroll, more(), costs, go, handles, copying);

    async function begin() {
      const those = candidates(state, office, squad(), off, outlook).filter(({ ticked }) => ticked).map(({ id }) => id);
      const name = squad().name;
      // Abgewählt war nur für diesen einen Start.
      if (those.length && (await submit((to) => beginSquad(server, to, name, those)))) off = new Set();
    }

    function ask(name = squad().name) {
      sure = name;
      render();
    }

    async function forget() {
      if (await submit((to) => removeSquad(server, to, squad().name))) panel.focus({ preventScroll: true });
    }

    function make({ id }) {
      const row = create("li");
      const label = create("label");
      const tick = Object.assign(create("input"), { type: "checkbox" });
      tick.addEventListener("change", () => {
        if (tick.checked) off.delete(id);
        else off.add(id);
        render();
      });
      const words = create("span");
      words.append(create("strong"), create("span", "", "about"), create("span", "", "task"));
      label.append(tick, words, create("span", "", "ram"));
      const fetchRole = button("", "quiet-button", () => once(fetchRole, () => bring(row.dataset.duty, id)));
      row.append(label, fetchRole);
      return row;
    }

    const bring = (duty, role) => submit((to) => (duty ? addRole(server, to, { name: role, aufgabe: duty }) : showRole(server, to, role)), text("squads.role_added", { role }));

    return {
      root,
      show(which) {
        write(title, which.name);
        const members = candidates(state, office, which, off, outlook);
        keyed(rows, members, make, (row, member) => {
          const [label, press] = row.children;
          const [tick, words, ram] = label.children;
          tick.checked = member.ticked || member.state === "here";
          tick.disabled = member.state !== "free";
          write(words.children[0], member.id);
          write(words.children[1], member.about);
          write(words.children[2], member.task && member.state === "free" ? text("squads.first_task", { task: member.task }) : "");
          words.children[2].title = member.task;
          write(ram, member.ram === null ? "" : text("squads.about_ram", { ram: gigabytes(member.ram) }));
          row.dataset.duty = member.duty;
          press.hidden = !(member.state === "hidden" || member.duty);
          write(press, text(member.state === "hidden" ? "crew.show" : "squads.add_role"));
          press.ariaLabel = text(member.state === "hidden" ? "crew.show_role" : "squads.add_role_named", { role: member.id });
          row.style.setProperty("--role", roleColour(member.id, office));
        });
        const { lines, short } = cost(state, members, outlook);
        keyed(costs, lines.map((words, index) => ({ id: `${index}`, words })), () => create("li"), (line, { words }) => write(line, words));
        costs.classList.toggle("short", short);
        const count = members.filter(({ ticked }) => ticked).length;
        go.disabled = count === 0;
        write(go, count ? text("squads.go", { count }) : text(members.every(({ state: where }) => where === "here") ? "squads.nobody_left" : "squads.nobody"));
        write(remove, text(sure === which.name ? "squads.remove_really" : "squads.remove"));
        prefer.hidden = office.teams[0]?.name === which.name;
        const places = others(state, office);
        copying.hidden = !places.length;
        keyed(where, places, ({ id }) => option(id), (each, { name }) => write(each, name));
      },
      /** @param {string} [role] wer dabei zu sehen sein soll */
      focus(role) {
        [...rows.children].find(({ dataset }) => dataset.key === role)?.scrollIntoView({ block: "nearest" });
        (go.disabled ? panel : go).focus({ preventScroll: true });
      },
    };
  }

  /** Einer nach dem anderen, und bei wem es nicht ging. */
  function comingSheet() {
    const root = create("div", "", "sheet-part");
    const title = create("h3");
    title.setAttribute("aria-live", "polite");
    const rows = say(create("ul", "", "team-roles"), { label: "squads.members" });
    const stop = button("", "choice", () => once(stop, () => submit((to) => (isComing(office) ? cancelSquad(server, to) : dismissSquad(server, to)))));
    const note = say(create("p", "", "hint"), { text: "squads.coming_hint" });
    const scroll = create("div", "", "choosing");
    scroll.append(rows);
    root.append(title, scroll, note, stop);

    function make({ id }) {
      const row = create("li");
      const words = create("div", "", "arrival");
      words.append(create("strong"), create("span", "", "about"));
      const again = say(button("", "quiet-button", () => once(again, () => submit((to) => retrySquad(server, to, id)))), { text: "squads.again" });
      row.append(words, again);
      return row;
    }

    return {
      root,
      show() {
        write(title, progress(office));
        keyed(rows, arrivals(office), make, (row, { id, stand, about, failed }) => {
          const [words, again] = row.children;
          row.className = stand;
          write(words.children[0], id);
          write(words.children[1], about);
          again.hidden = !failed;
          again.ariaLabel = text("squads.again_role", { role: id });
          row.style.setProperty("--role", roleColour(id, office));
        });
        const runs = isComing(office);
        note.hidden = !runs;
        write(stop, text(runs ? "squads.cancel" : "squads.done"));
      },
    };
  }

  /**
   * Felder für ein Team. Was darin steht, gehört dem Nutzer: Ein neuer Stand ändert daran nichts.
   * @param {object | null} which das bisherige Team; `null` bei einem neuen
   */
  function squadForm(which, given, title = text(which ? "squads.change_title" : "squads.new_title")) {
    const root = create("form", "", "composing");
    const name = Object.assign(create("input"), { type: "text", maxLength: LONGEST_NAME, required: true, value: given.name, autocomplete: "off", spellcheck: false });
    const called = create("label", "", "called");
    called.append(create("span", text("squads.name")), name);
    const rows = create("ul", "", "team-roles");
    rows.setAttribute("aria-label", text("squads.members"));
    const members = selectable(office, given).map((role) => memberFields(role, given.mitglieder.find(({ rolle }) => rolle === role)));
    rows.append(...members.map((each) => each.root));
    const keep = create("button", text(office.teams.length ? "squads.save" : "squads.remember"), "main-button");
    const press = create("div", "", "press");
    press.append(keep);
    if (office.teams.length) press.append(button(text("crew.cancel"), "quiet-button", () => pick(chosen)));
    const scroll = create("div", "", "choosing");
    scroll.append(rows);
    root.append(create("h3", title), called, scroll, more(), press);
    root.addEventListener("submit", (event) => {
      event.preventDefault();
      once(keep, async () => {
        const wanted = { name: name.value, mitglieder: members.map((each) => each.value()).filter(Boolean) };
        if (await submit((to) => saveSquad(server, to, wanted, which?.name ?? null), text("squads.saved"))) {
          // Der Stand mit dem neuen Team kommt gleich. Bis dahin bleiben die Felder stehen.
          chosen = name.value.trim().replace(/\s+/g, " ");
          if (draft?.root === root) draft.saved = true;
          render();
        }
      });
    });
    return {
      root,
      which,
      saved: false,
      focus: () => name.focus({ preventScroll: true }),
      /** Nimmt eine Rolle dazu, die es eben noch nicht gab. */
      take(role) {
        const member = memberFields(role, withMember(given, role).mitglieder.at(-1));
        members.push(member);
        rows.append(member.root);
        member.root.scrollIntoView({ block: "nearest" });
        member.root.querySelector("input").focus({ preventScroll: true });
      },
    };
  }

  function memberFields(role, member) {
    const root = create("li");
    root.style.setProperty("--role", roleColour(role, office));
    const tick = Object.assign(create("input"), { type: "checkbox", checked: Boolean(member) });
    const label = create("label");
    label.append(tick, create("strong", role));
    const talk = create("select");
    talk.ariaLabel = text("squads.begins_label", { role });
    talk.append(option("", text("squads.fresh")), option("1", text("squads.resumes")));
    talk.value = member?.fortsetzen ? "1" : "";
    const preset = chosenFor(office.modelle, role);
    const model = create("select");
    model.ariaLabel = text("squads.model_label", { role });
    model.append(option("", text("squads.model_of_role", { choice: choiceName(preset) })), option("1", text("squads.model_own")));
    model.value = member?.mit ? "1" : "";
    const fields = modelFields(() => {});
    fields.set(member?.mit ?? preset);
    fields.name(versions(state.bueros, office.id));
    const task = Object.assign(create("textarea"), { rows: 1, maxLength: LONGEST_TASK, value: member?.auftrag ?? "", placeholder: text("squads.task_hint") });
    task.ariaLabel = text("squads.task_label", { role });
    const how = create("div", "", "how");
    how.append(talk, model, fields.root, task);
    const follow = () => {
      how.hidden = !tick.checked;
      fields.root.hidden = !model.value;
    };
    tick.addEventListener("change", follow);
    model.addEventListener("change", follow);
    follow();
    root.append(label, how);
    return {
      root,
      value: () => (tick.checked ? { rolle: role, mit: model.value ? fields.value() : null, fortsetzen: Boolean(talk.value), auftrag: task.value } : null),
    };
  }

  /** Das erste Team schlägt das Büro vor. */
  function suggest(all = false) {
    const some = someAreHere(office);
    draft = squadForm(null, proposal(office, all), text(some ? "squads.remember_title" : "squads.compose"));
    draft.suggested = true;
    if (some) {
      const other = button(text(all ? "squads.only_here" : "squads.take_all"), "quiet-button", () => {
        suggest(!all);
        draft.focus();
      });
      const why = create("p", text("squads.remember_hint"), "hint");
      why.append(" ", other);
      draft.root.firstChild.after(why);
    }
    composing.replaceChildren(draft.root);
  }

  function row({ id }) {
    const item = create("li");
    const press = button("", "file", () => pick(id));
    press.append(create("strong"), create("span"));
    item.append(press);
    return item;
  }

  function render() {
    if (!office) return;
    if (draft?.saved && office.teams.some(({ name }) => name === chosen)) draft = null;
    // Ein Vorschlag gilt nur, solange es noch kein Team gibt. Kopiert der Nutzer eines hierher, kommt es einen Moment später an.
    if (draft?.suggested && office.teams.length) draft = null;
    if (!office.teams.length && !draft) suggest();
    const shown = squad();
    const runs = Boolean(office.teamstart) && !draft;
    keyed(list, office.teams.map((each, index) => ({ id: each.name, count: each.mitglieder.length, first: index === 0 })), row, (item, { id, count, first }) => {
      const [press] = item.children;
      write(press.children[0], id);
      write(press.children[1], [text("squads.count", { count }), first && office.teams.length > 1 && text("squads.standard")].filter(Boolean).join(" · "));
      press.ariaCurrent = !draft && !runs && id === shown?.name ? "true" : null;
    });
    left.hidden = !office.teams.length;
    body.classList.toggle("alone", left.hidden);
    if (runs) joining.stop();
    joining.show(office, state.bueros);
    const making = !joining.root.hidden;
    composing.hidden = !draft || making;
    coming.root.hidden = !runs;
    starting.root.hidden = Boolean(draft) || runs || !shown || making;
    if (runs) coming.show();
    else if (!draft && shown) starting.show(shown);
  }

  return {
    open() {
      [chosen, off, draft, outlook, asked] = [null, new Set(), null, null, null];
      joining.stop();
      tell("");
    },
    show(next, { office: place }) {
      const moved = place?.id !== office?.id;
      if (moved) {
        [chosen, off, draft, outlook] = [null, new Set(), null, null];
        joining.stop();
        tell("");
      }
      [office, state] = [place, next];
      show(next, place, place ? "" : text("view.no_office"));
      render();
      if (place && asked !== place.id) {
        asked = place.id;
        look();
      }
    },
    focus: () => (starting.root.hidden ? panel : starting).focus({ preventScroll: true }),
  };
}
