// „Während du weg warst“: ein Streifen über dem Raum, bis der Nutzer „Verstanden“ drückt. Was darin steht, rechnet
// `absence.mjs` aus.

import { absenceView, awaySince } from "../absence.mjs";
import { button, create, keyed, say, write } from "../dom.mjs";
import { names } from "../sentences.mjs";
import { text } from "../texts.mjs";

/** Millisekunden im Stand, nach denen neu gefragt wird: Gleich nach dem Start hat das Büro noch nicht alles gelesen. */
const RENEWED = 15_000;

/**
 * @param {HTMLElement} strip leeres Element über dem Raum
 * @param {object} actions
 * @param {(person: string) => void} actions.pick
 * @param {(office: string) => void} actions.visit
 * @param {() => void} actions.openDay
 * @param {() => void} actions.read „Verstanden“
 * @param {(since: string) => Promise<object>} actions.fetchAbsence `GET /api/abwesenheit`
 * @returns {(state: object, since: string | null) => void}
 */
export function absenceStrip(strip, { pick, visit, openDay, read, fetchAbsence }) {
  let state = null;
  let since = null;
  let answer = null;
  let asked = { since: null, at: 0 };
  let failed = false;

  const title = say(create("h2"), { text: "absence.title" });
  title.id = "absence-title";
  const time = create("p", "", "span");
  const spent = create("p", "", "spent");
  const about = create("div", "", "about-absence");
  about.append(title, time, spent);
  const columns = create("div", "", "columns-of-absence");
  const nothing = create("p", "", "nothing");
  nothing.setAttribute("aria-live", "polite");
  const press = create("div", "", "press");
  press.append(say(button("", "read", read), { text: "foryou.understood" }), say(button("", "quiet-button", openDay), { text: "day.title" }));
  strip.replaceChildren(about, columns, nothing, press);

  async function renew() {
    const at = Date.parse(state.zeit);
    if (asked.since === since && Math.abs(at - asked.at) < RENEWED) return;
    asked = { since, at };
    const wanted = since;
    try {
      const next = await fetchAbsence(wanted);
      if (wanted !== since) return;
      answer = next;
      failed = false;
    } catch {
      if (wanted !== since) return;
      failed = true;
    }
    refresh();
  }

  /** Erst mit der Antwort zu sehen: Sonst rückte der Raum zweimal. */
  function refresh() {
    strip.hidden = since === null || (!answer && !failed);
    if (strip.hidden) return;
    write(time, awaySince(since, state.zeit));
    const view = answer && absenceView(answer, state, names(state));
    write(spent, view?.spent ?? "");
    write(nothing, view ? view.nothing : failed ? text("absence.unreadable") : "");
    nothing.hidden = !nothing.textContent;
    keyed(columns, view?.columns ?? [], columnOf, (column, { title: heading, rows }) => {
      write(column.children[0], heading);
      column.children[1].setAttribute("aria-label", heading);
      keyed(column.children[1], rows, () => rowOf(({ person, office }) => (person ? pick(person) : visit(office))), describe);
    });
  }

  return (next, from) => {
    state = next;
    if (from !== since) [answer, failed] = [null, false];
    since = from;
    refresh();
    if (since !== null) renew();
  };
}

function columnOf({ id }) {
  const column = create("section", "", id);
  const list = create("ul");
  // Eine lange Spalte rollt für sich; mit der Tastatur geht das nur, wenn sie den Fokus bekommen kann.
  list.tabIndex = 0;
  column.append(create("h3"), list);
  return column;
}

function rowOf(go) {
  const row = create("li");
  const press = button("", "news", () => go(row.facts));
  press.append(create("strong"), create("span"));
  row.append(press);
  return row;
}

function describe(row, facts) {
  row.facts = facts;
  const [press] = row.children;
  write(press.children[0], facts.text);
  write(press.children[1], facts.from);
  press.title = [facts.text, facts.from].filter(Boolean).join("\n");
  press.disabled = !facts.person && !facts.office;
}
