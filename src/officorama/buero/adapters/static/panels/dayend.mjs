// „Tagesabschluss“ groß über dem Raum, eine Seite: oben die Ampel, darunter, was geschafft ist und wo jeder weitermacht.
// Worte und Reihenfolge kommen aus `dayend.mjs`.

import { carryOn, dayEnd } from "../actions.mjs";
import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import { carryOnNote, dayName, edition, page, returning } from "../dayend.mjs";
import { look } from "../room/colours.mjs";
import { language, text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/** Solange der Abend läuft, liest die Seite so oft nach, in Millisekunden: Verbrauch und Fertiges ändern sich auch so. */
const AGAIN = 5000;

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {{close: () => void, now?: () => number}} actions
 */
export function dayEndView(panel, server, { close, now = () => performance.now() }) {
  const { head, body, show } = frame(panel, () => text("dayend.title"), close);
  let [office, state] = [null, null];
  /** Alles vom Server; `null`, bis es da ist. */
  let facts = null;
  /** Welchen Tag der Nutzer liest; `null`: den neuesten. */
  let day = null;
  /** Wofür zuletzt gelesen wurde, und wann. */
  let [read, readAt, turn] = [null, 0, 0];
  let unread = "";

  const days = say(create("select"), { label: "dayend.day" });
  days.addEventListener("change", () => {
    day = days.selectedIndex === 0 ? null : days.value;
    fetchIt();
  });
  head.append(days);

  const light = create("div", "", "light");
  const standing = create("p", "", "hint");
  const [done, doneList, doneEmpty] = part("dayend.done", "done");
  const [steps, stepList, stepsEmpty] = part("dayend.steps", "steps team-roles");
  const [questions, questionList, questionsEmpty] = part("dayend.questions", "questions");
  const meeting = section("dayend.meeting");
  const [words, why] = [create("p"), create("p", "", "hint")];
  meeting.append(words, why);
  const spending = section("dayend.spending");
  const spent = create("p");
  spending.append(spent);
  const sheet = create("div", "", "sheet");
  sheet.tabIndex = 0; // Sie ist zu lang für einen kleinen Bildschirm, und ohne Maus rollt nur, was den Fokus hat.
  const aside = create("div", "", "aside");
  aside.append(done, questions, meeting, spending);
  const pages = create("div", "", "pages");
  pages.append(steps, aside);
  sheet.append(light, standing, pages);
  const go = say(button("", "main-button", () => once(go, begin)), { text: "dayend.carry_on" });
  const who = create("p", "", "hint");
  const said = create("p", "", "said trouble");
  said.setAttribute("role", "status");
  const foot = create("div", "", "again");
  foot.append(go, who);
  body.append(sheet, foot, said);

  function section(title) {
    const root = create("section");
    root.append(say(create("h3"), { text: title }));
    return root;
  }

  function part(title, className) {
    const root = section(title);
    const [rows, empty] = [create("ul", "", className), create("p", "", "hint")];
    root.append(rows, empty);
    return [root, rows, empty];
  }

  async function begin() {
    const where = office.id;
    const { trouble } = await carryOn(server, where);
    if (where !== office?.id) return;
    write(said, trouble ?? "");
    if (!trouble) close();
  }

  async function fetchIt() {
    const [mine, where] = [++turn, office.id];
    readAt = now();
    const { answer, trouble } = await dayEnd(server, where, day);
    if (mine !== turn || where !== office?.id) return;
    // Was schon dasteht, bleibt: Es ist immer noch richtig, nur nicht das Neueste.
    if (answer) facts = answer;
    unread = answer ? "" : trouble;
    render();
  }

  function stepRow() {
    const row = create("li");
    row.append(create("strong"), create("span", "", "task"), create("p"), create("p", "", "with"), create("p", "", "lacks"));
    return row;
  }

  function render() {
    const end = facts?.abschluss;
    show(state, office, office ? (end ? "" : unread || (facts ? text("dayend.none") : text("dayend.loading"))) : text("view.no_office"));
    sheet.hidden = !end;
    days.hidden = !end || facts.tage.length < 2;
    const roles = day === null ? returning(office) : [];
    foot.hidden = !roles.length;
    write(who, roles.length ? carryOnNote(office) : "");
    if (!end) return;
    refill(days, { days: facts.tage, language: language() }, () =>
      facts.tage.toReversed().map((each) => Object.assign(create("option", dayName(each)), { value: each })),
    );
    days.value = end.tag;
    const all = page(end, state, office);
    light.classList.toggle("ready", all.light.ready);
    refill(light, all.light, ({ words: answer, lines }) => [create("strong", answer), ...lines.map((each) => create("p", each))]);
    write(standing, all.standing);
    keyed(doneList, all.done, () => {
      const row = create("li");
      row.append(create("time"), create("span"), create("span", "", "by"));
      return row;
    }, (row, { time, words: what, who: by }) => [time, what, by].forEach((each, index) => write(row.children[index], each)));
    write(doneEmpty, all.doneEmpty);
    keyed(stepList, all.steps, stepRow, (row, { id, name, task, words: next, known, model, lacks }) => {
      [name, task, next, model, lacks].forEach((each, index) => write(row.children[index], each));
      row.classList.toggle("unknown", !known);
      const person = office.personen.find((each) => each.id === id);
      row.style.setProperty("--role", person ? look(person).desk : "var(--line-strong)");
    });
    write(stepsEmpty, all.stepsEmpty);
    keyed(questionList, all.questions.map((each, index) => ({ id: `${index}`, words: each })), () => create("li"), (row, { words: each }) => write(row, each));
    write(questionsEmpty, all.questionsEmpty);
    write(words, all.meeting.words);
    write(why, all.meeting.why);
    write(spent, all.spent);
  }

  function forget() {
    [facts, day, read, unread] = [null, null, null, ""];
    write(said, "");
  }

  return {
    open: forget,
    /** Warum „Weitermachen“ aus dem Raum heraus nicht ging. */
    tell: (trouble) => write(said, trouble),
    show(next, { office: place }) {
      if (place?.id !== office?.id) forget();
      [office, state] = [place, next];
      render();
      if (!office) return;
      const wanted = `${language()} ${edition(office)}`;
      const running = office.feierabend && !office.feierabend.vorbei;
      if (wanted === read && !(running && now() - readAt > AGAIN)) return;
      read = wanted;
      fetchIt();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}
