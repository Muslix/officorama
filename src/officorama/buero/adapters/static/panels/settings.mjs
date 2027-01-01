// „Einstellungen“ groß über dem Raum: links Suche und Bereiche, rechts je Einstellung eine Zeile. Was es gibt, sagt der Server (ADR 0046).

import { chooseFolder, chooseSetting, chooseSettingFor, folders, lookSettings, readInSettings, settingsAddress } from "../actions.mjs";
import { button, create, keyed, once, say, write } from "../dom.mjs";
import { changedIn, fieldOf, shownAreas, valueOf } from "../settings.mjs";
import { language, text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/** Größer ist keine Datei mit Einstellungen. */
const LARGEST = 2 ** 20;

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {object} actions
 * @param {() => void} actions.close
 * @param {(view: string, office: string | null, adds?: boolean) => void} actions.reach öffnet eine andere Ansicht; `adds`: gleich mit dem Formular für etwas Neues
 * @param {() => string} actions.noticeHint was für Mitteilungen von Windows noch fehlt; das weiß nur der Browser
 * @param {{root: HTMLElement, name: (version: string) => void}} actions.about Version und Weg zurück (`versionPart`)
 */
export function settingsView(panel, server, { close, reach, noticeHint, about: versions }) {
  const { body, show } = frame(panel, () => text("settings.title"), close);
  /** Was der Server sagt; `null`, bis es da ist. */
  let facts = null;
  /** Kennung des Bereichs, der zu sehen ist. */
  let chosen = "allgemein";
  let office = null;
  let read = "";
  let turn = 0;
  /** Die Abfrage, die gerade zählt. */
  let latest = null;
  let dialog = false;
  /** So oft wurde gespeichert. Gemeldet wird nur das Letzte. */
  let saves = 0;
  let message = { words: () => "", bad: false };
  /** Warum der neueste Stand ausblieb, sonst `null`. */
  let missing = null;

  const search = say(Object.assign(create("input"), { type: "search", autocomplete: "off", spellcheck: false }), { label: "settings.search", example: "settings.search" });
  const nav = say(create("ul", "", "areas"), { label: "settings.areas" });
  const left = create("section", "", "left");
  left.append(search, nav);
  const locked = create("p", "", "locked trouble");
  const list = create("div", "", "groups");
  list.tabIndex = 0;
  list.setAttribute("role", "group");
  const none = say(create("p", "", "hint"), { text: "settings.nothing_found" });
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const right = create("section", "", "right");
  right.append(locked, list, none, said);
  body.append(left, right);

  const about = aboutPart();
  const carry = carryPart();

  search.addEventListener("input", render);
  search.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !search.value) return;
    // Erst die Suche leeren, dann die Ansicht schließen.
    event.preventDefault();
    search.value = "";
    render();
  });

  /** @param {() => string} words als Funktion: Wechselt die Sprache, wechselt die Meldung mit */
  function tell(words, bad = false) {
    message = { words, bad };
    writeMessage();
  }

  /** Fehlt der neue Stand, steht das dahinter, bis er da ist. */
  function writeMessage() {
    write(said, [...new Set([message.words(), missing])].filter(Boolean).join(" "));
    said.classList.toggle("trouble", message.bad || Boolean(missing));
  }

  const hush = () => tell(() => "");

  /** Anderswo ist, was noch gemeldet würde, fehl am Platz. */
  function leaveRow() {
    saves += 1;
    hush();
  }

  function areas() {
    return [
      { id: "allgemein", title: text("settings.general"), settings: facts.allgemein, office: null },
      ...facts.bueros.map(({ id, name, einstellungen }) => ({ id: `buero-${id}`, title: name, settings: einstellungen, office: id })),
      { id: "daten", title: text("settings.data"), settings: facts.daten, office: null, extra: carry },
      { id: "ueber", title: text("settings.about"), settings: facts.ueber, office: null, extra: about.root },
    ];
  }

  function areaRow({ id }) {
    const line = create("li");
    const press = button("", "area", () => {
      chosen = id;
      search.value = "";
      list.scrollTop = 0;
      leaveRow();
      render();
    });
    press.append(create("strong"), create("span"));
    line.append(press);
    return line;
  }

  function render() {
    // Die Suche bleibt immer stehen: Ausgeblendet verlöre sie den Fokus, und das Getippte ginge an die Tastenkürzel.
    nav.hidden = !facts;
    list.hidden = !facts;
    none.hidden = true;
    if (!facts) return;
    const all = areas();
    if (!all.some(({ id }) => id === chosen)) chosen = "allgemein";
    const searching = Boolean(search.value.trim());
    write(locked, facts.gesperrt ? text("settings.locked", { why: facts.gesperrt }) : "");
    keyed(nav, all, areaRow, ({ children: [press] }, area) => {
      write(press.children[0], area.title);
      const count = changedIn(area);
      write(press.children[1], count ? text("settings.changed_count", { count }) : "");
      if (!searching && area.id === chosen) press.setAttribute("aria-current", "true");
      else press.removeAttribute("aria-current");
    });
    const shown = shownAreas(all, chosen, search.value);
    list.setAttribute("aria-label", searching ? text("settings.found") : shown[0].title);
    keyed(list, shown, group, (section, area) => {
      write(section.children[0], area.title);
      keyed(section.children[1], area.settings.map((each) => ({ ...each, id: each.schluessel, office: area.office })), settingRow, (row, setting) => rows.get(row).show(setting));
      section.children[1].hidden = !area.settings.length;
      const extra = searching ? null : (area.extra ?? null);
      if (extra && extra.parentElement !== section) section.append(extra);
    });
    none.hidden = shown.length > 0;
    about.show(facts);
    carry.hidden = Boolean(facts.gesperrt);
  }

  function group() {
    const section = create("section");
    section.append(create("h3"), create("ul"));
    return section;
  }

  /** Je Zeile, was sie auf den neuesten Stand bringt. */
  const rows = new WeakMap();

  function settingRow(first) {
    const line = create("li", "", "setting");
    const id = `einstellung-${first.office ?? "alle"}-${first.schluessel}`;
    const name = create("label", "", "name");
    const changed = say(create("span", "", "changed"), { text: "settings.changed" });
    const explains = create("p", "", "hint");
    explains.id = `${id}-does`;
    const note = create("p", "", "hint note");
    const wrong = create("p", "", "wrong");
    wrong.id = `${id}-wrong`;
    wrong.setAttribute("role", "alert");
    const words = create("div", "", "sense");
    const head = create("p", "", "head");
    head.append(name, changed);
    words.append(head, explains, note, wrong);
    const reset = say(button("", "quiet-button reset", () => once(reset, () => keep(null))), { text: "settings.reset" });
    const place = create("div", "", "control");
    const control = CONTROLS[first.art]({ id, keep, settle, browse: () => browse(), open: (adds) => reach(setting.ansicht, setting.office, adds) });
    place.append(control.root, reset);
    line.append(words, place);
    name.htmlFor = control.field.id = id;
    control.field.setAttribute("aria-describedby", `${explains.id} ${wrong.id}`);
    let setting = first;

    /** Was dasteht, gilt: Eine Absage von vorhin ist erledigt. */
    function settle() {
      write(wrong, "");
      control.field.removeAttribute("aria-invalid");
    }

    async function keep(value) {
      const { office: whose, schluessel: key } = setting;
      // Was von der vorigen Änderung dasteht, gilt für diese noch nicht.
      hush();
      const { trouble } = await (whose ? chooseSettingFor(server, whose, key, value) : chooseSetting(server, key, value));
      settle();
      if (trouble) {
        write(wrong, trouble);
        control.field.setAttribute("aria-invalid", "true");
        return control.refused?.(setting);
      }
      control.settled?.();
      const mine = ++saves;
      // Erst zeigt die Zeile, was gilt, dann steht es da. Sonst ginge Tab an „Zurücksetzen“ vorbei. Gespeichert ist es auch, wenn der neue Stand ausbleibt.
      await refresh();
      if (mine === saves) tell(() => text(value === null ? "settings.was_reset" : "settings.saved", { name: setting.name }));
      // Mit der Abweichung verschwindet der Knopf. Den Fokus nimmt ihm der Browser erst etwas später.
      if (reset.hidden && [reset, document.body].includes(document.activeElement)) control.field.focus({ preventScroll: true });
    }

    async function browse() {
      const { answer, trouble } = await chooseFolder(server);
      if (trouble) write(wrong, trouble);
      else if (answer.ordner) await keep(answer.ordner);
    }

    rows.set(line, {
      show(next) {
        setting = next;
        write(name, next.name);
        write(explains, next.erklaerung);
        write(note, next.hinweis ?? (next.schluessel === "mitteilungen" ? noticeHint() : ""));
        line.classList.toggle("differs", next.abweichend);
        changed.hidden = !next.abweichend;
        reset.hidden = !next.abweichend || Boolean(facts.gesperrt);
        reset.setAttribute("aria-label", text("settings.reset_label", { name: next.name }));
        control.show(next, { locked: Boolean(facts.gesperrt), dialog });
      },
    });
    return line;
  }

  /** Mitnehmen und einlesen, unter „Daten“. */
  function carryPart() {
    const root = create("div", "", "carry");
    const save = say(Object.assign(create("a", "", "choice"), { href: settingsAddress, download: "" }), { text: "settings.export" });
    const file = Object.assign(create("input"), { type: "file", accept: ".json,application/json", hidden: true });
    const load = say(button("", "choice", () => file.click()), { text: "settings.import" });
    const left = create("ul", "", "left-out");
    const row = create("div", "", "row");
    row.append(save, load, file);
    root.append(say(create("h4"), { text: "settings.carry" }), say(create("p", "", "hint"), { text: "settings.carry_does" }), row, left);

    file.addEventListener("change", async () => {
      const [picked] = file.files;
      file.value = "";
      if (!picked) return;
      left.replaceChildren();
      hush();
      const content = picked.size > LARGEST ? null : await picked.text().then(JSON.parse).catch(() => null);
      if (content === null || typeof content !== "object" || Array.isArray(content)) return tell(() => text("settings.not_ours"), true);
      await once(load, async () => {
        const { answer, trouble } = await readInSettings(server, content);
        await refresh();
        if (trouble) return tell(() => trouble, true);
        const { ausgelassen: missed } = answer;
        tell(() => (missed.length ? text("settings.read_in_partly", { count: missed.length }) : text("settings.read_in")));
        left.replaceChildren(...missed.map(({ was, warum }) => create("li", `${was}: ${warum}`)));
      });
    });
    return root;
  }

  function aboutPart() {
    const root = create("div", "", "program");
    const files = create("dl");
    const file = create("dd");
    const where = create("div");
    where.append(say(create("dt"), { text: "settings.file" }), file, say(create("dd", "", "hint"), { text: "settings.file_hint" }));
    files.append(where);
    root.append(versions.root, files);
    return {
      root,
      show(known) {
        versions.name(known.version);
        files.hidden = !known.datei;
        write(file, known.datei ?? "");
      },
    };
  }

  /** Nur die letzte Antwort zählt. Wer auf eine überholte wartet, wartet auf sie: Erst dann stimmt, was zu sehen ist. */
  function refresh() {
    latest = fetchFacts(++turn);
    return latest;
  }

  async function fetchFacts(mine) {
    const { answer, trouble } = await lookSettings(server);
    if (mine !== turn) return latest;
    if (answer) facts = answer;
    missing = trouble;
    render();
    writeMessage();
  }

  return {
    /** Beim Öffnen steht das Büro da, das man gerade sah, sonst „Allgemein“. */
    async open() {
      search.value = "";
      leaveRow();
      chosen = "allgemein";
      read = "";
      ({ dialog } = await folders(server));
      render();
    },
    show(state, { office: next }) {
      office = next;
      show(state, null, "");
      // Auch was anderswo geändert wurde, im Raum oder in einem zweiten Fenster, steht gleich da.
      const offices = state.bueros.map(({ id, name, wandfarbe, modelle }) => [id, name, wandfarbe, modelle]);
      const facet = JSON.stringify([language(), state.einstellungen?.aenderung, noticeHint(), offices]);
      if (facet === read) return;
      read = facet;
      refresh();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

/** Ein Feld, in das der Nutzer schreibt. Es speichert, sobald er es verlässt; halb Geschriebenes überschreibt niemand. */
function written(node, { keep, settle }) {
  /** Was zuletzt von selbst hier stand. */
  let shown = null;
  /** Was gespeichert ist. Steht noch etwas Abgelehntes im Feld, kann das inzwischen etwas anderes sein. */
  let valid = null;
  let setting = null;
  const save = () => {
    if (node.value === valid) {
      shown = valid;
      return settle();
    }
    keep(valueOf(setting, node.value));
  };
  node.addEventListener("change", save);
  return {
    root: node,
    field: node,
    settled: () => {
      shown = valid = node.value;
    },
    show(next, { locked }) {
      setting = next;
      node.readOnly = locked;
      const value = (valid = fieldOf(next));
      const touched = shown !== null && node.value !== shown;
      if (value === shown || (touched && (document.activeElement === node || node.ariaInvalid === "true"))) return;
      node.value = shown = value;
    },
  };
}

const typed = (type, more = {}) => Object.assign(create("input"), { type, autocomplete: "off", spellcheck: false, ...more });

/** Je Art ein Bedienteil. `field` trägt die Beschriftung, `refused` stellt es nach einer Absage zurück. */
const CONTROLS = {
  schalter({ keep }) {
    const field = typed("checkbox", { className: "toggle" });
    field.setAttribute("role", "switch");
    field.addEventListener("change", () => keep(field.checked));
    const show = ({ wert }, { locked } = {}) => {
      field.checked = wert;
      if (locked !== undefined) field.disabled = locked;
    };
    return { root: field, field, show, refused: show };
  },
  auswahl({ keep }) {
    const field = create("select");
    field.addEventListener("change", () => keep(field.value));
    const show = ({ wert, auswahl }, { locked } = {}) => {
      keyed(field, auswahl.map(({ wert: id, name }) => ({ id, name })), ({ id }) => Object.assign(create("option"), { value: id }), (option, { name }) => write(option, name));
      field.value = wert;
      if (locked !== undefined) field.disabled = locked;
    };
    return { root: field, field, show, refused: show };
  },
  zahl(actions) {
    const root = create("span", "", "number");
    const unit = create("span");
    const base = written(typed("number", { step: 1 }), actions);
    root.append(base.field, unit);
    return {
      ...base,
      root,
      show(setting, how) {
        Object.assign(base.field, { min: setting.grenzen.von, max: setting.grenzen.bis });
        write(unit, setting.grenzen.einheit);
        base.show(setting, how);
      },
    };
  },
  text(actions) {
    const base = written(typed("text"), actions);
    return {
      ...base,
      show(setting, how) {
        base.field.maxLength = setting.laengstens;
        base.show(setting, how);
      },
    };
  },
  liste: (actions) => written(Object.assign(create("textarea"), { rows: 4, spellcheck: false }), actions),
  ordner(actions) {
    const root = create("span", "", "place");
    const base = written(say(typed("text"), { example: "backups.example" }), actions);
    const other = say(button("", "choice", () => once(other, actions.browse)), { text: "backups.other_folder" });
    root.append(base.field, other);
    return {
      ...base,
      root,
      show(setting, how) {
        other.hidden = !how.dialog || how.locked;
        base.show(setting, how);
      },
    };
  },
  ansicht({ open }) {
    const root = create("span", "", "ways");
    const field = say(button("", "choice", () => open(false)), { text: "settings.open_view" });
    const adds = button("", "choice", () => open(true));
    root.append(field, adds);
    return {
      root,
      field,
      show({ name, neu }) {
        field.setAttribute("aria-label", text("settings.open_label", { name }));
        adds.hidden = !neu;
        write(adds, neu ?? "");
      },
    };
  },
};
