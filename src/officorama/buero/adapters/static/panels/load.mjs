// Die Ansicht „Last“: vier Verläufe der letzten Stunde, darunter die Tabelle zu einem Augenblick. Gerechnet wird in
// `hour.mjs`, hier steht nur, wie es auf die Seite kommt.

import { button, create, keyed, say, sayingButton, write } from "../dom.mjs";
import { outageOf, slots, staleness } from "../facts.mjs";
import { entities, history, layerAt, METRICS, nearest, position, readHour, resorted, stack, summary, table, ticks, when } from "../hour.mjs";
import { text as words } from "../texts.mjs";

const SVG = "http://www.w3.org/2000/svg";
/** Millisekunden im Stand, nach denen es einen neuen Augenblick gibt. */
const RENEWED = 15_000;

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {(person: string) => void} actions.pick
 * @param {() => void} actions.close
 * @param {() => Promise<object>} actions.fetchHour `GET /api/last`
 */
export function loadView(panel, { pick, close, fetchHour }) {
  let past = [];
  let fetched = null;
  let fetching = false;
  let state = null;
  /** Das Büro, dessen Tischfarben gelten, und ob der Nutzer davor steht statt darin. */
  let office = null;
  let outside = false;
  let record = null;
  let all = [];
  let sort = { by: "cpu", down: true };
  /** Zeit, die ein Klick oder der Regler festhält; `null` heißt jetzt. */
  let held = null;
  /** Worauf der Zeiger im Verlauf steht: Stelle in der Stunde, Verlauf und Höhe darin. */
  let pointer = null;
  /** Zeile der Tabelle unter dem Zeiger. */
  let hovered = null;

  const title = say(create("h2"), { text: "load.hour" });
  title.id = "load-title";
  const time = create("p", "", "time");
  time.append(create("strong"), create("span"));
  const slider = create("input");
  Object.assign(slider, { type: "range", min: 0, step: 1 });
  say(slider, { label: "load.time" });
  const now = sayingButton("load.back", "quiet-button", () => hold(null));
  const hint = say(create("p", "", "hint"), { text: "load.hint" });
  const legend = create("p", "", "hint legend");
  const places = create("p", "", "hint slots");
  const stale = create("p", "", "hint");
  const about = create("div", "", "about");
  about.append(title, time, slider, now, hint, legend, places, stale);
  const charts = METRICS.map((metric) => chart(metric));
  const top = create("div", "", "charts");
  top.append(about, ...charts.map(({ node }) => node));

  const grid = create("table");
  const heads = [["name", () => words("load.column")], ...METRICS.map(({ key, label }) => [key, label])].map(([by, label]) => {
    const cell = create("th");
    cell.scope = "col";
    cell.append(button("", "sort", () => {
      sort = resorted(sort, by);
      update();
    }));
    return { by, label, cell };
  });
  const head = create("thead");
  const line = create("tr");
  line.append(...heads.map(({ cell }) => cell));
  head.append(line);
  const body = create("tbody");
  grid.append(head, body);
  const roll = create("div", "", "rows");
  roll.append(grid);
  const nothing = create("p", "", "nothing");
  const shut = sayingButton({ label: "load.close", title: "view.close_hint" }, "shut", close);
  panel.replaceChildren(top, roll, nothing, shut);

  slider.addEventListener("input", () => {
    const index = Number(slider.value);
    hold(index === record.moments.length - 1 ? null : record.moments[index].at);
  });
  body.addEventListener("pointerover", ({ target }) => hover(target.closest("tr")?.dataset.of ?? null));
  body.addEventListener("pointerleave", () => hover(null));

  function hold(at) {
    held = at;
    pointer = null;
    update();
  }

  function hover(id) {
    if (hovered === id) return;
    hovered = id;
    update();
  }

  function chart(metric) {
    const node = create("div", "", "chart");
    const total = create("strong", "", "sum");
    const who = create("p", "", "whose");
    who.append(create("i", "", "swatch"), create("span", "", "name"), create("span", "", "number"));
    const what = create("p", "", "what");
    const facts = create("div", "", "facts");
    facts.append(total, who, what);
    const axis = create("div", "", "axis");
    axis.append(create("span"), create("span"), create("span"));
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 1000 1000");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    const layers = document.createElementNS(SVG, "g");
    const stripes = document.createElementNS(SVG, "path");
    const whole = document.createElementNS(SVG, "path");
    whole.classList.add("whole");
    svg.append(stripesFor(metric.key, svg, stripes), layers, stripes, whole);
    const cross = create("div", "", "cross");
    const tag = create("p", "", "at-pointer");
    tag.append(create("span", "", "name"), create("span", "", "number"));
    const field = create("div", "", "field");
    field.append(svg, cross, tag);
    const below = create("div", "", "ticks");
    const missing = say(create("p", "", "missing"), { text: "load.no_card" });
    const name = create("h3");
    node.append(name, facts, axis, field, below, missing);
    node.dataset.metric = metric.key;

    const spot = ({ clientX, clientY }) => {
      const box = field.getBoundingClientRect();
      const inside = (value) => Math.max(0, Math.min(1, value));
      return { metric, index: nearest(record, inside((clientX - box.left) / box.width)), y: inside((box.bottom - clientY) / box.height) };
    };
    field.addEventListener("pointermove", (event) => {
      pointer = spot(event);
      update();
    });
    field.addEventListener("pointerleave", () => {
      pointer = null;
      update();
    });
    field.addEventListener("click", (event) => {
      const { at } = record.moments[spot(event).index];
      held = held === at ? null : at;
      update();
    });
    return { metric, name, node, total, who, what, axis, layers, stripes, whole, cross, tag, field, below, missing };
  }

  /** Zeichnet die Flächen. Nur nötig, wenn ein neuer Stand oder eine neue Stunde da ist. */
  function draw() {
    const { rechner: machine } = state;
    const marks = ticks(record, state);
    for (const { label, cell } of heads) write(cell.firstChild, label());
    for (const { metric, name, node, axis, layers, stripes, whole, below } of charts) {
      write(name, metric.label());
      const most = metric.most(machine);
      node.classList.toggle("without", !most);
      [most, most / 2, 0].forEach((value, index) => write(axis.children[index], metric.axis(value)));
      const { layers: shown, total } = stack(record, all, metric, machine);
      keyed(layers, shown, () => document.createElementNS(SVG, "path"), (path, { colour, areas }) => {
        path.style.fill = colour;
        path.setAttribute("d", areas.map(outline).join(""));
      });
      stripes.setAttribute("d", shown.flatMap(({ striped, areas }) => (striped ? areas.map(outline) : [])).join(""));
      whole.setAttribute("d", total.map((points) => `M${points.map(([x, y]) => at(x, y)).join("L")}`).join(""));
      keyed(below, marks.map(({ x, text }, index) => ({ id: `${index}`, x, text })), () => create("span"), (mark, { x, text }) => {
        mark.style.left = `${(x * 100).toFixed(2)}%`;
        write(mark, text);
      });
    }
  }

  /** Alles, was am gewählten Augenblick hängt. */
  function update() {
    if (!record?.moments.length) return;
    const { rechner: machine } = state;
    const last = record.moments.length - 1;
    if (held !== null && held < record.moments[0].at) held = null;
    const index = Math.min(last, pointer?.index ?? (held === null ? last : nearest(record, position(record, { at: held }))));
    const moment = record.moments[index];
    const layer = pointer && layerAt(moment, all, pointer.metric, machine, pointer.y);
    const lit = layer ?? hovered;

    const { time: clock, ago } = when(record, index, state);
    write(time.children[0], clock);
    write(time.children[1], ago);
    slider.max = last;
    slider.value = index;
    slider.setAttribute("aria-valuetext", [clock, ago].filter(Boolean).join(", "));
    now.hidden = held === null;
    hint.hidden = held !== null;
    write(stale, staleness(state, "Last"));

    for (const { metric, node, total, who, what, layers, cross, tag } of charts) {
      const facts = summary(moment, all, metric);
      write(total, facts.total);
      who.hidden = !facts.top;
      if (facts.top) {
        paint(who.children[0], facts.top);
        write(who.children[1], facts.top.name);
        write(who.children[2], facts.top.text);
        who.title = words("load.most", { name: facts.top.name, amount: facts.top.text });
      }
      write(what, facts.program);
      what.title = facts.program;
      const x = position(record, moment);
      cross.style.left = `${(x * 100).toFixed(2)}%`;
      cross.hidden = index === last && !pointer;
      cross.classList.toggle("held", held === moment.at);
      node.classList.toggle("choosing", all.some(({ id }) => id === lit));
      for (const path of layers.children) path.classList.toggle("lit", path.dataset.key === lit);
      const named = pointer?.metric === metric && all.find(({ id }) => id === layer);
      tag.hidden = !named;
      if (named) {
        write(tag.children[0], named.name);
        write(tag.children[1], metric.text(moment.rows.get(layer)[metric.key]));
        tag.classList.toggle("under", pointer.y > 0.75);
        tag.style.setProperty("--x", x.toFixed(4));
        tag.style.setProperty("--y", pointer.y.toFixed(3));
      }
    }

    for (const { by, cell } of heads) {
      if (sort.by === by) cell.setAttribute("aria-sort", sort.down ? "descending" : "ascending");
      else cell.removeAttribute("aria-sort");
    }
    keyed(body, table(moment, all, machine, sort), (row) => make(row, pick), (node, row) => {
      describe(node, row);
      node.classList.toggle("lit", row.of === lit);
    });
  }

  async function renew() {
    const at = Date.parse(state.zeit);
    if (fetching || (fetched !== null && Math.abs(at - fetched) < RENEWED)) return;
    fetching = true;
    try {
      past = readHour(await fetchHour());
      fetched = at;
      if (!panel.hidden) refresh();
    } catch {
      // Antwortet der Server nicht, bleibt die Stunde stehen, und oben steht „Getrennt“.
    } finally {
      fetching = false;
    }
  }

  function refresh() {
    record = history(past, state);
    all = entities(record, state, office?.id);
    const empty = !state.rechner || record.moments.length === 0;
    for (const part of [top, roll]) part.hidden = empty;
    nothing.hidden = !empty;
    legend.hidden = !office || !all.some(({ striped }) => striped);
    if (office) write(legend, outside ? words("load.striped_in", { office: office.name }) : words("load.striped"));
    write(places, slots(state).long);
    write(nothing, outageOf(state, "Last") || words("load.nothing"));
    if (empty) return;
    draw();
    update();
  }

  return {
    /** @param {{office: object | null, outside: boolean}} seen aus `Place`; vor dem Gebäude gilt das Büro, in dem der Nutzer zuletzt war */
    show(next, seen) {
      state = next;
      ({ office, outside } = seen);
      refresh();
      renew();
    },
    /** Der Name einer Person in der Tabelle, sonst die ganze Ansicht. */
    focus(id) {
      (body.querySelector(`[data-key="${CSS.escape(id)}"] button`) ?? panel).focus({ preventScroll: true });
    },
  };
}

const at = (x, y) => `${(x * 1000).toFixed(1)} ${(1000 - y * 1000).toFixed(1)}`;

/** Eine Fläche: oben entlang hin, unten zurück. */
function outline(points) {
  const upper = points.map(([x, , high]) => at(x, high));
  const lower = points.toReversed().map(([x, low]) => at(x, low));
  return `M${[...upper, ...lower].join("L")}Z`;
}

function paint(swatch, { colour, striped }) {
  swatch.style.backgroundColor = colour;
  swatch.classList.toggle("striped", striped);
}

/** Das Muster für `path` in `svg`: Streifen in der Farbe der Fläche, gleich breit, wie auch immer der Verlauf gestreckt ist. */
function stripesFor(key, svg, path) {
  const pattern = document.createElementNS(SVG, "pattern");
  const line = document.createElementNS(SVG, "rect");
  const set = (node, values) => Object.entries(values).forEach(([name, value]) => node.setAttribute(name, value));
  set(pattern, { id: `stripes-${key}`, width: 5, height: 5, patternUnits: "userSpaceOnUse" });
  set(line, { width: 5, height: 2 });
  pattern.append(line);
  path.classList.add("stripes");
  path.setAttribute("fill", `url(#stripes-${key})`);
  new ResizeObserver(([{ contentRect: { width, height } }]) => {
    if (width && height) pattern.setAttribute("patternTransform", `scale(${1000 / width} ${1000 / height}) rotate(-45)`);
  }).observe(svg);
  return pattern;
}

function make({ kind, of, person, cells }, pick) {
  const row = create("tr");
  row.dataset.of = of;
  const first = create("th");
  first.scope = "row";
  if (kind === "session") {
    const name = person ? button("", "name", () => pick(person)) : create("span", "", "name");
    const box = create("div", "", "whose");
    box.append(create("i", "", "swatch"), name, create("span", "", "single"));
    first.append(box);
  }
  row.append(first, ...cells.map(({ share }) => {
    const cell = create("td");
    if (share === undefined) return cell;
    const amount = create("div", "", "amount");
    const bar = create("span", "", "meter");
    bar.append(create("i"));
    amount.append(bar, create("span", "", "number"));
    cell.append(amount);
    return cell;
  }));
  return row;
}

function describe(row, { kind, name, about, rest, colour, striped, program, cells }) {
  const [first, ...others] = row.children;
  row.className = rest ? `${kind} other` : kind;
  if (kind === "session") {
    const [swatch, label, single] = first.firstChild.children;
    paint(swatch, { colour, striped });
    write(label, name);
    label.title = about || name;
    write(single, program);
  } else {
    write(first, name);
    first.title = name;
  }
  cells.forEach(({ text, share }, index) => {
    const cell = others[index];
    if (share === undefined) return write(cell, text);
    const [bar, number] = cell.firstChild.children;
    bar.firstChild.style.width = `${(share * 100).toFixed(1)}%`;
    write(number, text);
  });
}
