// Modell und Aufwand wählen: im Fenster zum Starten und in der Karte dasselbe (Spec 8).

import { button, create, once, refill, say, write } from "../dom.mjs";
import { choiceName, chosenFor, EFFORTS, forEveryone, modelFacts, MODELS, sameChoice, versions } from "../models.mjs";
import { text } from "../texts.mjs";

/** Der Eintrag, hinter dem man eine genaue Kennung hineinschreibt. */
const EXACT = "";
/** Der Eintrag für eine Rolle ohne eigene Wahl. */
const INHERITED = "alle";
const LONGEST = 60;

/** Jedes Feld braucht eine eigene Kennung, und die Felder gibt es zweimal auf der Seite. */
let count = 0;

/** @param {string} key Schlüssel der Beschriftung */
function labelled(key, field) {
  const row = create("div");
  const label = say(create("label"), { text: key });
  count += 1;
  label.htmlFor = field.id = `modell-${count}`;
  row.append(label, field);
  return row;
}

const option = (value) => Object.assign(create("option"), { value });

/**
 * Zwei Listen, in denen zu jedem Eintrag steht, wofür er gut ist.
 * @param {() => void} changed
 * @param {object} [how]
 * @param {boolean} [how.inherits] oben steht „Wie für alle“; dann ist die Wahl `null`
 * @param {boolean} [how.brief] ohne den Satz, wofür es gut ist: in einer Zeile unter vielen
 */
export function modelFields(changed, { inherits = false, brief = false } = {}) {
  const root = create("div", "", "model-fields");
  const [model, effort, exact] = [create("select"), create("select"), create("input")];
  if (inherits) model.append(option(INHERITED));
  model.append(...Object.keys(MODELS).map(option), say(option(EXACT), { text: "model.exact" }));
  effort.append(...Object.keys(EFFORTS).map(option));
  Object.assign(exact, { type: "text", maxLength: LONGEST, placeholder: "claude-sonnet-5-6", autocomplete: "off", spellcheck: false });
  const own = labelled("model.id", exact);
  const level = labelled("model.effort", effort);
  root.append(labelled("model.model", model), own, level);
  model.addEventListener("change", () => {
    unfold();
    if (!own.hidden) exact.focus();
  });
  root.addEventListener("input", changed);
  root.addEventListener("change", changed);

  function unfold() {
    own.hidden = model.value !== EXACT;
    level.hidden = model.value === INHERITED;
  }

  return {
    root,
    focus: () => model.focus({ preventScroll: true }),
    value: () => (model.value === INHERITED ? null : { modell: model.value === EXACT ? exact.value.trim() : model.value, aufwand: effort.value }),
    /**
     * @param {{modell: string, aufwand: string} | null} choice `null`: wie für alle
     * @param {string} [level] welcher Aufwand dasteht, sobald der Nutzer dann doch ein Modell nimmt
     */
    set(choice, level = "") {
      const { modell, aufwand } = choice ?? { modell: INHERITED, aufwand: level };
      const known = !choice || Object.hasOwn(MODELS, modell);
      model.value = known ? modell : EXACT;
      exact.value = known ? "" : modell;
      effort.value = aufwand;
      unfold();
    },
    /**
     * Schreibt jeden Eintrag in der Sprache, die jetzt gilt.
     * @param {Record<string, string>} known welche Version je Name zuletzt lief
     * @param {object} [everyone] was für alle gewählt ist
     */
    name(known, everyone) {
      for (const each of model.options) {
        const about = MODELS[each.value];
        const called = about && [about.name, known[each.value]].filter(Boolean).join(" ");
        if (about) write(each, brief ? called : `${called}: ${text(about.why)}`);
        else if (each.value === INHERITED) write(each, text("crew.everyone_model", { choice: choiceName(everyone) }));
      }
      for (const each of effort.options) write(each, brief ? each.value : `${each.value}: ${text(EFFORTS[each.value])}`);
    },
    /** Sagt Vorleseprogrammen, um wen es geht, wo dieselben Felder mehrmals untereinander stehen. */
    belong(role) {
      model.ariaLabel = text("crew.model_of", { role });
      exact.ariaLabel = text("crew.model_id_of", { role });
      effort.ariaLabel = text("crew.effort_of", { role });
    },
  };
}

/**
 * Felder und „Für alle in diesem Büro“, samt dem, was gerade für wen gewählt ist.
 * @param {(office: string, role: string | null, choice: object) => Promise<{trouble: string | null}>} choose
 * @param {(words: string, trouble?: boolean) => void} tell
 * @param {() => void} changed
 */
export function modelChoice(choose, tell, changed = () => {}) {
  let [office, role] = [null, null];
  /** Eine Wahl ist unterwegs. Lehnt der Server sie ab, soll sie zum Verbessern noch dastehen. */
  let keeping = false;
  const fields = modelFields(() => {
    tell("");
    update();
  });
  const everyone = say(button("", "quiet-button", () => once(everyone, () => keep(null))), { text: "model.everyone" });

  /** @param {string | null} whom `null`: für alle im Büro */
  async function keep(whom) {
    const [to, choice] = [office.id, fields.value()];
    keeping = true;
    const { trouble } = await choose(to, whom, choice);
    keeping = false;
    if (to !== office.id) return false;
    tell(trouble ?? (whom ? text("model.kept_role", { role: whom }) : text("model.kept_everyone")), Boolean(trouble));
    return !trouble;
  }

  function update() {
    const settled = !office || forEveryone(office.modelle, fields.value());
    // Der Knopf verschwindet, der Fokus bleibt bei den Feldern.
    if (settled && document.activeElement === everyone) fields.focus();
    everyone.hidden = settled;
    changed();
  }

  return {
    fields: fields.root,
    everyone,
    keep: () => keep(role),
    value: fields.value,
    /** Schreibt eine Wahl in die Felder, etwa die einer Vorlage. */
    set(choice) {
      fields.set(choice);
      update();
    },
    /** Ob in den Feldern etwas anderes steht, als für die Rolle gewählt ist. */
    differs: () => !sameChoice(fields.value(), chosenFor(office.modelle, role)),
    /** Zeigt die Wahl für eine Rolle. */
    open(shown, offices, wanted) {
      [office, role] = [shown, wanted];
      fields.set(chosenFor(office.modelle, role));
      fields.name(versions(offices, office.id));
      update();
    },
    /** Der neue Stand. Was der Nutzer schon verstellt hat, bleibt. */
    follow(offices) {
      const now = offices.find(({ id }) => id === office?.id);
      if (!now) return;
      const untouched = !keeping && sameChoice(fields.value(), chosenFor(office.modelle, role));
      office = now;
      if (untouched && !sameChoice(fields.value(), chosenFor(office.modelle, role))) fields.set(chosenFor(office.modelle, role));
      fields.name(versions(offices, office.id));
      update();
    },
  };
}

/**
 * Der Abschnitt in der Karte.
 * @param {object} actions
 * @param {Function} actions.choose siehe `modelChoice`
 * @param {(text: string) => Promise<void>} actions.copy
 */
export function modelPart({ choose, copy }) {
  let person = null;
  const root = create("section");
  const about = create("div");
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  const change = say(button("", "quiet-button", () => open(form.hidden)), { text: "model.change", label: "model.change_label" });
  change.setAttribute("aria-expanded", "false");
  const form = create("form", "", "model-form");
  const choice = modelChoice(choose, tell);
  const keep = say(create("button", "", "choice"), { text: "model.keep" });
  const row = create("div", "", "row");
  row.append(keep, choice.everyone);
  const none = say(create("p", "", "quiet"), { text: "model.no_role" });
  form.append(choice.fields, none, row);
  root.append(about, change, form, said);
  open(false);

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  function open(wanted) {
    form.hidden = !wanted;
    change.setAttribute("aria-expanded", String(wanted));
    if (!wanted) return;
    tell("");
    choice.open(person.office, person.offices, person.role);
    form.querySelector("select").focus({ preventScroll: true });
    form.scrollIntoView({ block: "nearest" });
  }

  function close() {
    open(false);
    change.focus();
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const { id } = person;
    // Ohne Rolle hieße Merken „für alle“. Das soll niemand mit der Eingabetaste tun.
    if (person.role) once(keep, async () => (await choice.keep()) && id === person.id && close());
  });
  form.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    close();
  });

  /** @param {string} command */
  function forTerminal(command) {
    const line = create("p", "", "command");
    const press = button(text("model.copy"), "quiet-button", async () => {
      try {
        await copy(command);
        tell(text("model.copied", { command }));
      } catch {
        tell(text("model.not_copied"), true);
      }
    });
    press.ariaLabel = text("model.copy_command", { command });
    line.append(create("code", command), press);
    return line;
  }

  function describe({ running, away, chosen, commands }) {
    const unknown = away ? text("model.away_unknown") : text("model.unknown");
    return [
      create("h3", text("model.title")),
      running ? create("p", away ? text("model.recently", { model: running }) : running) : create("p", unknown, "quiet"),
      ...(chosen ? [create("p", chosen)] : []),
      ...(commands.length
        ? [
            create("p", text("model.terminal"), "quiet"),
            ...commands.map(forTerminal),
          ]
        : []),
    ];
  }

  return {
    root,
    show(shown, office, offices) {
      const other = shown.id !== person?.id || shown.rolle !== person.role;
      person = { id: shown.id, role: shown.rolle, office, offices };
      if (other) {
        tell("");
        open(false);
      }
      refill(about, modelFacts(shown, office), describe);
      keep.hidden = !person.role;
      none.hidden = Boolean(person.role);
      if (!form.hidden) choice.follow(offices);
    },
  };
}
