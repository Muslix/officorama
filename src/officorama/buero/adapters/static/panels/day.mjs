// Die Ansicht „Tagesverlauf“: je Person ein Band über den Tag mit Marken, dazu Blättern und Suche. Gerechnet wird in
// `day.mjs`, hier steht nur, wie es auf die Seite kommt.

import { BANDS, bundled, bundleLabel, dayOf, dayTitle, dayView, finding, neighbours, SIGNS, stretchAt, textRows } from "../day.mjs";
import { button, create, keyed, say, translate, write } from "../dom.mjs";
import { look } from "../room/colours.mjs";
import { clock, CONDITIONS, names } from "../sentences.mjs";
import { language, text as said } from "../texts.mjs";
import { unfoldingList } from "./unfolding.mjs";

const SVG = "http://www.w3.org/2000/svg";
/** Oberkante und Höhe eines Bandes, das nicht die ganze Zeile füllt. */
const HEIGHTS = { frei: [4, 4], unbekannt: [1, 10] };
/** Millisekunden im Stand, nach denen heute etwas Neues dasteht. */
const RENEWED = 15_000;
/** So breit ist, was man mit dem Zeiger trifft. Näher beieinander werden Marken eine. */
const REACH = 26;
/** So viele Sätze zeigt der Zeiger, alle zeigt ein Klick. */
const LINES = 6;
/** Pause beim Tippen, bevor gesucht wird. */
const TYPED = 250;

const SHAPES = {
  commit: "M6 0.5 11.5 6 6 11.5 0.5 6Z",
  zusammenfassung: "M0.5 1.5h11v2.2h-11ZM2.2 5h7.6v2.2H2.2ZM3.9 8.5h4.2v2.2H3.9Z",
  hold: "M2 1h3v10H2ZM7 1h3v10H7Z",
  meeting: "M6 0.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11ZM6 3.2a2.8 2.8 0 1 1 0 5.6a2.8 2.8 0 1 1 0-5.6Z",
  nachricht: "M5 1h2v10H5Z",
};

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {(person: string) => void} actions.pick
 * @param {(office: string) => void} actions.visit zeigt ein anderes Büro, die Ansicht bleibt offen
 * @param {() => void} actions.close
 * @param {(day: string) => Promise<object>} actions.fetchDay `GET /api/verlauf`
 * @param {(words: string) => Promise<object>} actions.search `GET /api/verlauf/suche`
 * @param {(message: string) => Promise<{text: string | null, trouble: string | null}>} actions.read holt eine Nachricht ganz
 */
export function dayPanel(panel, { pick, visit, close, fetchDay, search, read }) {
  let state = null;
  let offices = [];
  /** Ein vergangener Tag; `null` heißt heute, auch nach Mitternacht. */
  let chosen = null;
  let record = null;
  /** Welcher Tag wann zuletzt geholt wurde und ob das ging. */
  let asked = { day: null, at: 0, failed: false };
  let asking = false;
  let width = 0;
  let drawn = "";
  let view = null;
  /** Der Treffer, zu dem die Suche führt, bis sein Tag da ist. */
  let wanted = null;
  let found = null;
  let typing = null;

  const title = say(create("h2"), { text: "day.title" });
  title.id = "day-title";
  const back = say(button("", "leaf back", () => turn("before")), { label: "day.back" });
  const on = say(button("", "leaf on", () => turn("after")), { label: "day.on" });
  const date = create("p", "", "date");
  date.setAttribute("aria-live", "polite");
  date.append(create("strong"), create("span"));
  const now = say(button("", "quiet-button", () => open(null)), { text: "day.to_today" });
  const field = say(create("input"), { label: "day.search_label" });
  Object.assign(field, { type: "search", maxLength: 200, autocomplete: "off" });
  const head = create("div", "", "top");
  head.append(title, back, date, on, now, field);

  const legend = create("ul", "", "legend");
  legend.append(
    ...BANDS.map((state) => entry(create("i", "", `sample ${state}`), CONDITIONS[state])),
    entry(create("i", "", "sample gap"), "day.unrecorded"),
    ...Object.entries(SIGNS).map(([kind, key]) => entry(glyph(kind), key)),
  );
  const axis = create("div", "", "scale");
  const hours = create("div", "", "hours");
  axis.append(hours);
  const plots = create("div", "", "plots");
  const roll = create("div", "", "roll");
  roll.tabIndex = 0;
  roll.setAttribute("role", "group");
  say(roll, { label: "day.bands" });
  roll.append(axis, plots);
  const hits = create("ul", "", "hits");
  hits.tabIndex = 0;
  say(hits, { label: "day.hits" });
  const results = unfoldingList(hits, { read, make: (_, text) => hitOf(text, jump), update: describeHit, keep: false, lost: () => field.focus() });
  const nothing = create("p", "", "nothing");
  nothing.setAttribute("aria-live", "polite");
  const note = say(create("p", "", "note"), { text: "day.note" });
  const tip = pointerNote(panel, read);
  const shut = say(button("", "shut", close), { label: "day.close", title: "day.close_hint" });

  new ResizeObserver(([{ contentRect }]) => {
    if (!contentRect.width || contentRect.width === width) return;
    width = contentRect.width;
    refresh();
  }).observe(hours);
  roll.addEventListener("scroll", () => tip.hide());
  field.addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(seek, TYPED);
  });
  field.addEventListener("keydown", (event) => {
    if (event.key === "Enter") seek();
    if (event.key !== "Escape" || !field.value) return;
    // Erst die Suche leeren, dann die Ansicht schließen.
    event.preventDefault();
    clear();
  });

  const today = () => dayOf(state.zeit);
  const shown = () => chosen ?? today();

  function turn(side) {
    const day = neighbours(shown(), today(), record?.erster_tag ?? null)[side];
    if (day) open(day);
  }

  /** @param {object} [hit] ein Treffer, zu dem es dort geht */
  function open(day, hit = null) {
    wanted = hit;
    chosen = day === today() ? null : day;
    tip.hide();
    clear();
    renew();
  }

  function clear() {
    clearTimeout(typing);
    field.value = "";
    found = null;
    results.clear();
    refresh();
  }

  async function seek() {
    clearTimeout(typing);
    const words = field.value.trim();
    if (!words) return clear();
    let next;
    try {
      next = { words, ...(await search(words)) };
    } catch {
      next = { words, treffer: [], failed: true };
    }
    // Inzwischen steht etwas anderes im Feld: Dessen Antwort kommt noch.
    if (field.value.trim() !== words) return;
    found = next;
    tip.hide();
    refresh();
  }

  async function renew() {
    const [day, at] = [shown(), Date.parse(state.zeit)];
    const lasting = day !== today() && !asked.failed;
    if (asking || (asked.day === day && (lasting || Math.abs(at - asked.at) < RENEWED))) return;
    asking = true;
    try {
      record = await fetchDay(day);
      asked = { day, at, failed: false };
    } catch {
      asked = { day, at, failed: true };
    }
    asking = false;
    if (panel.hidden) return;
    refresh();
    if (shown() !== day) renew();
  }

  function refresh() {
    if (!state) return;
    const day = shown();
    const { name, near } = dayTitle(day, today());
    write(date.children[0], name);
    write(date.children[1], near);
    const { before, after } = neighbours(day, today(), record?.erster_tag ?? null);
    back.disabled = !before;
    on.disabled = !after;
    for (const part of [back, date, on]) part.hidden = Boolean(found);
    now.hidden = chosen === null || Boolean(found);
    const here = record?.tag === day;
    const key = [day, here, asked.at, asked.failed, clock(state.zeit), width, found?.words, found?.treffer.length, language(), ...offices].join("|");
    if (key === drawn) return;
    drawn = key;
    field.placeholder = said("day.search");
    const known = new Map([...Object.entries({ ...record?.namen, ...found?.namen }), ...names(state)]);
    view = here ? dayView(record, state, offices, known) : null;
    roll.hidden = Boolean(found) || !view;
    legend.hidden = roll.hidden;
    hits.hidden = !found?.treffer.length;
    note.hidden = !found;
    const text = found ? searched(found) : view ? "" : missing(here, asked.failed && asked.day === day, day === today());
    write(nothing, text);
    nothing.hidden = !text;
    if (found) {
      results.show(textRows(found.treffer.map((each) => finding(each, state, known))));
    } else if (view) draw();
  }

  function jump(hit) {
    if (!offices.includes(hit.office)) visit(hit.office);
    open(hit.day, hit);
  }

  function draw() {
    keyed(hours, view.hours.map(({ x, text }, index) => ({ id: `${index}`, x, text })), () => create("span"), (mark, { x, text }) => {
      mark.style.setProperty("--x", x.toFixed(5));
      write(mark, text);
    });
    const apart = width ? REACH / width : 0;
    keyed(plots, view.offices, () => plotOf(), (plot, office) => fillPlot(plot, office, apart));
    if (wanted && record.tag === wanted.day) lead();
  }

  /** Zu dem Treffer, den der Nutzer angeklickt hat. */
  function lead() {
    const { time, text } = wanted;
    const mark = [...plots.querySelectorAll(".sign")].find((each) => each.marks.some((one) => one.time === time && one.text === text));
    if (!mark) return;
    wanted = null;
    mark.focus();
    tip.pin(mark, mark.marks);
  }

  function plotOf() {
    const plot = create("section", "", "plot");
    const under = create("div", "", "under");
    const lines = create("ul", "", "lines");
    plot.append(create("h3"), under, lines);
    return plot;
  }

  function fillPlot(plot, { id, name, people, team, meetings }, apart) {
    const [heading, under, lines] = plot.children;
    write(heading, name);
    heading.hidden = offices.length < 2;
    const marks = [
      ...view.gaps.map(({ x, width: wide }) => ({ kind: "gap", x, wide })),
      ...view.hours.map(({ x }) => ({ kind: "hour", x })),
      ...meetings.map((x) => ({ kind: "meets", x })),
      ...(view.now === null ? [] : [{ kind: "now", x: view.now }]),
    ].map((each, index) => ({ id: `${index}`, ...each }));
    keyed(under, marks, () => create("i"), (node, { kind, x, wide }) => {
      node.className = kind;
      node.style.left = percent(x);
      node.style.width = wide === undefined ? "" : percent(wide);
    });
    const rows = [
      ...(team.length ? [{ id: `${id} team`, name: said("day.team"), person: null, signs: team, messages: [], bands: [], times: [], worked: "", spoken: "" }] : []),
      ...people,
    ];
    keyed(lines, rows, () => lineOf(), (line, row) => fillLine(line, row, apart));
  }

  function lineOf() {
    const line = create("li", "", "line");
    const who = create("div", "", "whom");
    who.append(button("", "name", () => pick(line.dataset.key)), create("span", "", "name"), create("small"));
    const signs = create("div", "", "signs");
    const band = create("div", "", "band");
    band.setAttribute("role", "img");
    const chart = drawing("0 0 1000 12", "none");
    chart.append(...BANDS.map((state) => shape("", state)));
    band.append(chart);
    const messages = create("div", "", "messages");
    const strokes = drawing("0 0 1000 10", "none");
    strokes.append(shape("", "strokes"));
    const zones = create("div", "", "zones");
    messages.append(strokes, zones);
    const track = create("div", "", "track");
    track.append(signs, band, messages);
    line.append(who, track);

    band.addEventListener("pointermove", ({ clientX }) => {
      const box = band.getBoundingClientRect();
      const second = view.second((clientX - box.left) / box.width);
      const text = stretchAt(line, second);
      if (text) tip.show(band, [{ text }], clientX);
      else tip.hide(true);
    });
    band.addEventListener("pointerleave", () => tip.hide(true));
    track.addEventListener("keydown", (event) => walk(track, event));
    return line;
  }

  function fillLine(line, { name, person, worked, spoken, bands, times, signs, messages }, apart) {
    const [who, track] = line.children;
    const [press, plain, sum] = who.children;
    line.classList.toggle("team", bands.length === 0);
    line.style.setProperty("--role", person ? look(person).desk : "transparent");
    line.times = times;
    press.hidden = !person;
    plain.hidden = Boolean(person);
    write(press, name);
    write(plain, name);
    press.title = person ? said("card.open_of", { name }) : "";
    plain.title = name;
    write(sum, worked);
    const [above, band, below] = track.children;
    band.hidden = bands.length === 0;
    band.setAttribute("aria-label", `${name}: ${spoken}`);
    bands.forEach(({ state, pieces }, index) => {
      const [top, height] = HEIGHTS[state] ?? [0, 12];
      const path = pieces.map(({ x, width: wide }) => `M${round(x)} ${top}h${round(wide)}v${height}h${-round(wide)}Z`).join("");
      band.firstChild.children[index].setAttribute("d", path);
    });
    keyed(above, bundled(signs, apart), () => markOf(), describeMark);
    below.hidden = bands.length === 0;
    below.firstChild.firstChild.setAttribute("d", messages.map(({ x }) => `M${round(x)} 0v10`).join(""));
    keyed(below.lastChild, bundled(messages, apart), () => markOf(), describeMark);
    // Mit Tab kommt man in jede Zeile einmal, darin geht es mit den Pfeiltasten weiter.
    const all = [...track.querySelectorAll(".sign")];
    if (!all.some(({ tabIndex }) => tabIndex === 0) && all.length) all[0].tabIndex = 0;
  }

  function markOf() {
    // `detail` zählt Klicks: Mit der Tastatur gedrückt ist es 0, dann geht es im Festgehaltenen weiter.
    const node = button("", "sign", ({ detail }) => tip.pin(node, node.marks, detail === 0));
    node.tabIndex = -1;
    node.append(glyph("commit"), create("span"));
    node.addEventListener("pointerenter", () => tip.show(node, node.marks));
    node.addEventListener("pointerleave", () => tip.hide(true));
    node.addEventListener("focus", () => {
      for (const each of node.closest(".track").querySelectorAll(".sign")) each.tabIndex = each === node ? 0 : -1;
      if (node.matches(":focus-visible")) tip.show(node, node.marks);
    });
    node.addEventListener("blur", ({ relatedTarget }) => {
      if (!tip.node.contains(relatedTarget)) tip.hide();
    });
    return node;
  }

  return {
    /** @param {{office: object | null, outside: boolean}} seen aus `Place` */
    show(next, { office, outside }) {
      state = next;
      // Erst beim ersten Öffnen: Vorher stünde die Legende unsichtbar auf der Seite.
      if (!head.isConnected) {
        panel.replaceChildren(head, legend, nothing, roll, hits, note, tip.node, shut);
        translate(panel); // Die Sprache kann seit dem Laden gewechselt haben.
      }
      offices = outside ? state.bueros.map(({ id }) => id) : office ? [office.id] : [];
      refresh();
      renew();
    },
    /** Der Name einer Person in ihrer Zeile, sonst die ganze Ansicht. */
    focus(id) {
      (plots.querySelector(`[data-key="${CSS.escape(id)}"] .name`) ?? panel).focus({ preventScroll: true });
    },
  };
}

const percent = (x) => `${(x * 100).toFixed(3)}%`;
const round = (x) => Number((x * 1000).toFixed(2));

function missing(here, failed, today) {
  if (failed) return said("day.unreadable");
  if (!here) return "";
  return today ? said("day.nothing_yet") : said("day.nothing");
}

function searched({ treffer, mehr, failed }) {
  if (failed) return said("day.unreadable");
  if (!treffer.length) return said("day.not_found");
  return mehr ? said("day.newest", { count: treffer.length }) : said("day.found", { count: treffer.length });
}

/** @param {string} key Schlüssel im Katalog */
function entry(sign, key) {
  const item = create("li");
  item.append(sign, say(create("span"), { text: key }));
  return item;
}

function drawing(box, ratio) {
  const node = document.createElementNS(SVG, "svg");
  node.setAttribute("viewBox", box);
  if (ratio) node.setAttribute("preserveAspectRatio", ratio);
  node.setAttribute("aria-hidden", "true");
  return node;
}

function shape(path, name = "") {
  const node = document.createElementNS(SVG, "path");
  node.setAttribute("d", path);
  if (name) node.setAttribute("class", name);
  return node;
}

function glyph(kind) {
  const node = drawing("0 0 12 12");
  node.classList.add("glyph");
  const path = shape(SHAPES[kind]);
  path.setAttribute("fill-rule", "evenodd");
  node.append(path);
  return node;
}

function describeMark(node, { x, marks }) {
  node.marks = marks;
  node.style.setProperty("--x", x.toFixed(5));
  node.ariaLabel = bundleLabel(marks);
  node.firstChild.firstChild.setAttribute("d", SHAPES[marks[0].kind]);
  write(node.lastChild, marks.length > 1 ? `${marks.length}` : "");
}

/** Pfeiltasten gehen in einer Zeile von Marke zu Marke, der Zeit nach. */
function walk(track, event) {
  const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (!step || !event.target.matches(".sign")) return;
  event.preventDefault();
  const all = [...track.querySelectorAll(".sign")].sort((a, b) => a.marks[0].x - b.marks[0].x);
  all[all.indexOf(event.target) + step]?.focus();
}

/** Vorn die Zeit, sie führt zu dem Tag. `text` klappt auf, wenn etwas fehlt. */
function hitOf(text, jump) {
  const row = create("li", "", "hit");
  row.append(say(button("", "when", () => jump(row.hit)), { title: "day.there" }), create("span", "", "where"), text);
  return row;
}

function describeHit(row, { mark: hit }) {
  row.hit = hit;
  const [when, where] = row.children;
  write(when, hit.when);
  write(where, hit.where);
  where.hidden = !hit.where;
}

/** Was unter dem Zeiger liegt, als Sätze. Ein Klick hält es fest, zeigt alles und lässt Nachrichten aufklappen. */
function pointerNote(panel, read) {
  const node = create("div", "", "tip");
  node.hidden = true;
  let pinned = false;
  let held = null;
  const list = create("ul");
  const texts = unfoldingList(list, {
    read,
    make({ mark }, text) {
      const row = create("li");
      row.append(create("span", clock(mark.time), "at"), text);
      return row;
    },
    turned: () => held && place(held),
  });

  function put(anchor, marks, pointer) {
    held?.classList.remove("held");
    held = pinned ? anchor : null;
    held?.classList.add("held");
    if (pinned) fix(marks);
    else sketch(marks);
    node.classList.toggle("pinned", pinned);
    node.tabIndex = pinned ? 0 : -1;
    node.hidden = false;
    place(anchor, pointer);
  }

  function fix(marks) {
    texts.clear();
    list.replaceChildren();
    texts.show(textRows(marks));
    node.replaceChildren(list);
    node.scrollTop = 0;
  }

  function sketch(marks) {
    const lines = marks.slice(0, LINES);
    node.replaceChildren(...lines.map(({ time, text }) => {
      const line = create("p");
      if (time) line.append(create("strong", clock(time)), " ");
      line.append(text);
      return line;
    }));
    if (lines.length < marks.length) node.append(create("p", said("day.more", { count: marks.length - lines.length }), "rest"));
  }

  /** Über der Marke, sonst darunter, immer ganz in der Ansicht. Gibt es die Marke nicht mehr, bleibt es, wo es ist. */
  function place(anchor, pointer) {
    if (!anchor.isConnected) return;
    const [area, box] = [panel.getBoundingClientRect(), anchor.getBoundingClientRect()];
    const centre = (pointer ?? box.left + Math.min(box.width, REACH) / 2) - area.left;
    const left = Math.min(Math.max(8, centre - node.offsetWidth / 2), area.width - node.offsetWidth - 8);
    const above = box.top - area.top - node.offsetHeight - 8;
    node.style.left = `${left}px`;
    node.style.top = `${above >= 4 ? above : Math.max(4, Math.min(box.bottom - area.top + 8, area.height - node.offsetHeight - 4))}px`;
  }

  node.addEventListener("focusout", ({ relatedTarget }) => {
    // Wechselt der Nutzer nur das Fenster, behält das Element den Fokus: Dann liest er danach weiter.
    if (!node.contains(relatedTarget) && !node.contains(document.activeElement)) hide();
  });
  node.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    // Erst zurück zur Marke, dann die Ansicht schließen.
    event.preventDefault();
    const back = held?.isConnected ? held : panel;
    hide();
    back.focus();
  });
  panel.addEventListener("pointerdown", ({ target }) => {
    if (pinned && !node.contains(target)) hide();
  });

  /** @param {boolean} [onlyLoose] lässt stehen, was festgehalten ist */
  function hide(onlyLoose = false) {
    if (onlyLoose && pinned) return;
    pinned = false;
    held?.classList.remove("held");
    held = null;
    texts.clear();
    node.hidden = true;
  }

  return {
    node,
    show(anchor, marks, pointer) {
      if (!pinned) put(anchor, marks, pointer);
    },
    /** @param {boolean} [enter] geht mit dem Fokus zur ersten Nachricht, die sich aufklappen lässt */
    pin(anchor, marks, enter = false) {
      pinned = true;
      put(anchor, marks);
      if (enter) list.querySelector(".unfold")?.focus();
    },
    hide,
  };
}
