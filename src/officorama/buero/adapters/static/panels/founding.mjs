// „Team einrichten“ groß über dem Raum: links die Rollen, rechts die Regeln zum Anfangen. Erst der Knopf
// bringt beides ans Board.

import { chooseOutfit, foundTeam, previewTeam, proposeTeam } from "../actions.mjs";
import { button, create, keyed, say, write } from "../dom.mjs";
import * as team from "../founding.mjs";
import { usual } from "../roles.mjs";
import { LONGEST_RULE } from "../guidelines.mjs";
import { deskColour } from "../room/colours.mjs";
import { language, list, text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} close
 */
export function foundingView(panel, server, close) {
  const { body, show } = frame(panel, () => text("founding.title"), close);
  /** Das Büro, für das alles hier gilt. */
  let office = null;
  /** Der Vorschlag des Servers; `null`, bis er da ist. */
  let proposal = null;
  let choice = team.NOTHING_YET;
  /** Die Regeln, die der Server zu diesen Rollen vorschlägt. */
  let offered = [];
  /** Je Rolle der Platz, den sie bekäme; aus der letzten Vorschau. */
  let places = new Map();
  /** Was danach dasteht, als neue Zeilen in der Sprache von jetzt; `null`, solange noch gewählt wird. */
  let done = null;
  let [stale, turn, opening] = [true, 0, 0];
  /** In dieser Sprache steht gerade alles da. */
  let spoken = null;
  /** Ob die Vorschau zur Auswahl passt, und ob das Team gerade entsteht. */
  let [ready, busy] = [false, false];

  const kinds = create("select");
  kinds.addEventListener("change", () => look(team.picked(choice, proposal, kinds.value)));
  const kind = create("label", "", "kind");
  kind.append(say(create("span"), { text: "founding.kind" }), kinds);
  const why = create("p", "", "hint");
  const roles = create("ul", "", "team-roles");
  const size = say(create("p", "", "hint"), { text: "founding.size" });
  const two = button("", "quiet-button", () => look(team.inTwo(choice, !choice.two)));
  const own = create("form", "", "own");
  const name = ownField("founding.own_role", team.LONGEST_ROLE);
  const task = ownField("founding.own_task", team.LONGEST_TASK);
  name.field.required = true;
  own.append(name.label, task.label, say(create("button", "", "choice"), { text: "founding.add" }));
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const found = say(button("", "main-button", establish), { text: "founding.establish" });
  const choosing = create("fieldset", "", "choosing");
  choosing.append(say(create("legend"), { text: "founding.who" }), kind, why, roles, size, two, own);
  const foot = create("div", "", "decide");
  foot.append(said, found, say(create("p", "", "hint"), { text: "founding.promise" }));
  const left = create("div", "", "left");
  left.append(choosing, foot);

  const rules = say(create("ul", "", "team-roles"), { label: "founding.rules" });
  const right = create("fieldset", "", "right");
  right.append(say(create("legend"), { text: "founding.rules" }), say(create("p", "", "hint"), { text: "founding.rules_hint" }), rules);
  const result = create("div", "", "result");
  result.tabIndex = -1;
  body.append(left, right, result);

  function tell(trouble) {
    write(said, trouble);
    said.classList.toggle("trouble", Boolean(trouble));
  }

  function render() {
    // Gesperrt, aber mit Fokus: Mit `disabled` verlöre die Tastatur ihren Platz.
    found.ariaDisabled = ready && !busy ? null : "true";
    choosing.disabled = right.disabled = busy;
    left.hidden = right.hidden = Boolean(done);
    result.hidden = !done;
    renderKind();
    keyed(roles, choice.rows.map((row) => ({ id: row.name, ...row })), roleRow, (node, row) => {
      const words = node.querySelector("textarea");
      node.querySelector("input").checked = team.isChosen(choice, row);
      write(node.querySelector("strong"), row.name);
      if (words.value !== team.taskOf(choice, row)) words.value = team.taskOf(choice, row);
      words.placeholder = usual(choice, row.name);
      words.ariaLabel = text("founding.task_of", { role: row.name });
      renderOutfit(node.querySelector("select"), row);
      node.style.setProperty("--role", deskColour(places.get(row.name)));
    });
    right.classList.toggle("vague", !offered.length);
    keyed(rules, team.rules(choice, offered), ruleRow, (node, { on, words, whom }) => {
      const [box, field, about] = node.children;
      box.checked = on;
      box.ariaLabel = text("founding.rule_on", { rule: words });
      if (field.value !== words) field.value = words;
      write(about, whom);
    });
  }

  function renderOutfit(outfit, row) {
    outfit.hidden = !team.canChooseOutfit(row);
    outfit.ariaLabel = text("outfit.of", { role: row.name });
    keyed(outfit, team.outfits(), ({ id }) => Object.assign(create("option"), { value: id }), (node, { name }) => write(node, name));
    outfit.value = row.outfit ?? "";
  }

  function renderKind() {
    const known = proposal?.arten ?? [];
    kind.hidden = why.hidden = two.hidden = !known.length;
    if (!known.length) return;
    const options = known.map(({ art }) => ({ id: art }));
    keyed(kinds, options, ({ id }) => Object.assign(create("option"), { value: id }), (node, { id }) => write(node, team.kindName(id)));
    kinds.value = choice.kind.art;
    write(why, team.reason(proposal, choice));
    write(two, choice.two ? text("founding.whole_team") : text("founding.in_two", { names: list(choice.kind.zu_zweit) }));
  }

  function roleRow(role) {
    const row = create("li");
    const line = create("label");
    const box = create("input");
    box.type = "checkbox";
    box.addEventListener("change", () => look(team.ticked(choice, role.name, box.checked)));
    line.append(box, create("strong"));
    const words = create("textarea");
    Object.assign(words, { rows: 1, maxLength: team.LONGEST_TASK, spellcheck: false });
    words.addEventListener("input", () => look(team.described(choice, role.name, words.value)));
    words.addEventListener("keydown", (event) => {
      if (event.key === "Enter") event.preventDefault(); // Es bleibt ein Satz.
    });
    const outfit = create("select", "", "outfit");
    outfit.addEventListener("change", () => {
      choice = team.furnished(choice, role.name, outfit.value); // An den Regeln ändert es nichts.
      render();
    });
    row.append(line, words, outfit);
    return row;
  }

  /** Was dazu dasteht, hängt nicht an den Regeln: Es braucht keine neue Vorschau. */
  function ruleRow({ id }) {
    const row = create("li", "", "starter");
    const change = (what) => {
      choice = team.ruled(choice, id, what);
      render();
    };
    const box = Object.assign(create("input"), { type: "checkbox" });
    box.addEventListener("change", () => change({ on: box.checked }));
    const words = say(create("textarea"), { label: "rulebook.words" });
    Object.assign(words, { rows: 1, maxLength: LONGEST_RULE, spellcheck: false });
    words.addEventListener("input", () => change({ words: words.value, on: true })); // Wer etwas ändert, will es auch haben.
    row.append(box, words, create("p", "", "hint"));
    return row;
  }

  /** Zeigt sofort, was gewählt ist, und fragt dann, welche Regeln und Tische dazu passen. Nur die letzte Antwort zählt. */
  async function look(next) {
    const mine = ++turn;
    choice = next;
    ready = false;
    render();
    const crew = team.crew(choice);
    const { answer, trouble } = await previewTeam(server, office.id, crew);
    if (mine !== turn) return;
    if (answer) offered = answer.regeln;
    if (answer) places = new Map(crew.map(({ name }, index) => [name, answer.plaetze[index]]));
    tell(trouble ?? "");
    ready = !trouble;
    render();
  }

  async function begin() {
    const mine = ++opening;
    const found = await proposeTeam(server, office.id);
    if (mine !== opening) return;
    proposal = found;
    await look(team.renewed(choice, proposal));
  }

  /** Eine Rolle, die es nicht geben kann, kommt gar nicht erst in die Liste; der Satz des Servers sagt, warum. */
  async function add(role, does) {
    const where = office;
    turn += 1; // Bis zur Antwort gilt keine Vorschau, sonst entstünde das Team ohne diese Rolle.
    ready = false;
    render();
    const { trouble } = await previewTeam(server, where.id, team.crew(team.withRole(choice, role, does)));
    if (where !== office) return;
    if (!trouble) name.field.value = task.field.value = "";
    await look(trouble ? choice : team.withRole(choice, role, does)); // Inzwischen kann ein Häkchen anders stehen.
    if (trouble && where === office) tell(trouble);
  }

  async function establish() {
    if (busy || !ready) return;
    const [where, sent] = [office, choice];
    busy = true;
    render();
    const { trouble } = await furnishAndFound(where, sent);
    busy = false;
    render();
    if (where !== office) return;
    if (trouble) {
      await look(choice);
      return tell(trouble);
    }
    done = () => outcome(sent, close);
    result.replaceChildren(...done());
    render();
    result.focus({ preventScroll: true });
  }

  /** Die Tische zuerst: Bricht es ab, gibt es das Team noch nicht, und der Knopf geht noch einmal. */
  async function furnishAndFound(where, sent) {
    for (const { name, outfit } of team.chosenOutfits(sent)) {
      const { trouble } = await chooseOutfit(server, where.id, name, outfit);
      if (trouble) return { trouble };
    }
    return foundTeam(server, where.id, team.crew(sent), team.wantedRules(sent, offered));
  }

  own.addEventListener("submit", (event) => {
    event.preventDefault();
    if (name.field.value.trim()) add(name.field.value, task.field.value);
  });

  return {
    /** Beim Öffnen: Inzwischen kann in dem Ordner anderes liegen. */
    open() {
      stale = true;
      done = null;
    },
    show(state, { office: next }) {
      if (next?.id !== office?.id || (next && next.sprache !== choice.sprache)) {
        [office, proposal, choice, offered, places, done, stale] = [next, null, { ...team.NOTHING_YET, sprache: next?.sprache ?? "de" }, [], new Map(), null, true];
        name.field.value = task.field.value = "";
        tell("");
      }
      const obstacle = done || busy ? "" : team.obstacle(next);
      show(state, next, obstacle);
      if (spoken !== language()) {
        spoken = language();
        if (done) result.replaceChildren(...done());
        render();
        // Sätze, die niemand geändert hat, stehen jetzt in der anderen Sprache da, also auch in der Vorschau.
        if (!obstacle && !stale && !done) look(choice);
      }
      if (obstacle || !stale) return;
      stale = false;
      render();
      begin();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

/** Ein Feld für eine eigene Rolle samt Beschriftung. */
function ownField(key, longest) {
  const field = Object.assign(create("input"), { type: "text", maxLength: longest, autocomplete: "off", spellcheck: false });
  const label = create("label");
  label.append(say(create("span"), { text: key }), field);
  return { field, label };
}

function outcome(choice, close) {
  const { greeting, unknown } = team.nextSteps(choice);
  const made = create("section");
  made.append(create("h3", text("founding.done")), create("p", text("founding.at_board")), create("p", text("founding.board")));
  const next = create("section");
  next.append(
    create("h3", text("founding.start")),
    create("p", text("founding.tell")),
    create("p", greeting, "greeting"),
  );
  if (unknown) next.append(create("p", unknown));
  next.append(button(text("founding.to_office"), "main-button", close));
  return [made, next];
}
