// „Diagnose“ groß über dem Raum: links, was nicht stimmt und wie es den Quellen geht, rechts der Bericht zum Weitergeben.

import { diagnosis, diagnosisReport } from "../actions.mjs";
import { crash, fit, own, sources, troubles } from "../diagnosis.mjs";
import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import { language, text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/** So oft holt die offene Ansicht neue Zahlen, in Millisekunden. */
const EVERY = 5000;

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {object} actions
 * @param {() => void} actions.close
 * @param {(words: string) => Promise<void>} actions.copy in die Zwischenablage
 */
export function diagnosisView(panel, server, { close, copy }) {
  const { body, show } = frame(panel, () => text("diagnosis.title"), close);
  /** Was der Server zuletzt sagte; `null`, bis es da ist. */
  let facts = null;
  let asked = -Infinity;
  let turn = 0;
  /** In welcher Sprache alles hier geschrieben ist. */
  let spoken = null;

  const unread = create("p", "", "said trouble");
  unread.setAttribute("role", "status");
  const fallen = section("diagnosis.crash", "crash");
  const fallenText = create("p");
  const fallenDetails = create("div");
  fallen.append(fallenText, fallenDetails);
  const claude = section("diagnosis.claude", "claude");
  const claudeText = create("p");
  const findings = create("ul", "", "findings");
  claude.append(claudeText, findings);
  const errors = section("diagnosis.troubles");
  const none = say(create("p", "", "hint"), { text: "diagnosis.troubles_none" });
  const rows = create("ul", "", "errors");
  errors.append(none, rows);
  const feeds = section("diagnosis.sources");
  const table = create("table");
  const head = create("tr");
  for (const key of ["diagnosis.column_name", "diagnosis.column_state", "diagnosis.column_read", "diagnosis.column_took"]) {
    const cell = say(create("th"), { text: key });
    cell.scope = "col";
    head.append(cell);
  }
  const lines = create("tbody");
  const top = create("thead");
  top.append(head);
  table.append(top, lines);
  feeds.append(table);
  const program = section("diagnosis.program");
  const numbers = create("dl");
  program.append(numbers);
  const left = create("div", "", "left");
  left.tabIndex = 0;
  say(left, { label: "diagnosis.title" });
  left.append(unread, fallen, claude, errors, feeds, program);

  const paper = create("pre");
  paper.tabIndex = 0;
  say(paper, { label: "diagnosis.report" });
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const press = say(button("", "main-button", () => once(press, take)), { text: "diagnosis.copy" });
  const right = section("diagnosis.report", "right");
  right.append(say(create("p", "", "hint"), { text: "diagnosis.nothing_sent" }), paper, press, said);
  body.append(left, right);

  /** Kopiert wird, was dasteht, kein neuer Bericht. */
  async function take() {
    const copied = await copy(paper.textContent).then(() => true, () => false);
    write(said, text(copied ? "diagnosis.copied" : "diagnosis.copy_failed"));
    said.classList.toggle("trouble", !copied);
  }

  function render() {
    for (const part of [claude, errors, feeds, program]) part.hidden = !facts;
    const last = facts && crash(facts);
    fallen.hidden = !last;
    if (!facts) return;
    write(fallenText, last?.text ?? "");
    refill(fallenDetails, last?.details ?? [], (all) => (all.length ? [detailsOf(all)] : []));
    const { trouble, text: words, findings: found } = fit(facts);
    write(claudeText, words);
    claude.classList.toggle("trouble", trouble);
    refill(findings, found, (all) => all.map((each) => create("li", each)));
    findings.hidden = !found.length;
    const failed = troubles(facts);
    none.hidden = failed.length > 0;
    rows.hidden = !failed.length;
    // Nur neu bauen, wenn etwas dazukam: Sonst klappte alles wieder zu.
    refill(rows, failed, (all) => all.map(errorRow));
    keyed(lines, sources(facts), sourceRow, (row, { name, ok, state, read, took }) => {
      row.classList.toggle("trouble", !ok);
      [name, state, read, took].forEach((value, index) => write(row.children[index], value));
    });
    refill(numbers, own(facts), (all) => all.flatMap((each) => [create("dt", each.label), create("dd", each.text)]));
  }

  async function refresh() {
    const mine = ++turn;
    asked = performance.now();
    const { answer, trouble } = await diagnosis(server);
    if (mine !== turn) return;
    facts = answer ?? facts;
    write(unread, trouble ? text("diagnosis.unread", { trouble }) : "");
    render();
  }

  /** Nur beim Öffnen und beim Wechsel der Sprache: Sonst änderte er sich, während der Nutzer ihn liest. */
  async function fetchReport() {
    press.disabled = true;
    const wanted = language();
    const { answer, trouble } = await diagnosisReport(server);
    if (wanted !== language()) return;
    write(paper, answer?.text ?? text("diagnosis.unread", { trouble }));
    press.disabled = !answer;
  }

  return {
    open() {
      write(said, "");
      spoken = null;
    },
    show(state) {
      show(state, null, "", { source: "" });
      if (spoken !== language()) {
        spoken = language();
        render();
        fetchReport();
        refresh();
      } else if (performance.now() - asked >= EVERY) refresh();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

function section(title, className = "") {
  const part = create("section", "", className);
  part.append(say(create("h3"), { text: title }));
  return part;
}

function detailsOf(all) {
  const more = create("details");
  more.append(create("summary", text("diagnosis.details")), create("code", all.join("\n")));
  return more;
}

function errorRow({ text: words, when, details }) {
  const row = create("li");
  row.append(create("strong", words), create("span", when));
  if (details.length) row.append(detailsOf(details));
  return row;
}

function sourceRow() {
  const row = create("tr");
  const name = create("th");
  name.scope = "row";
  row.append(name, create("td"), create("td"), create("td"));
  return row;
}
