// Was im Raum zu lesen ist, ohne zu einer Person zu gehören: der Name des Büros, die Überschriften der Tafeln, wer an den
// Testrechnern ist, ob jemand ansteht und ob Fragen offen sind. HTML über dem Canvas, im Winkel der Wand (ADR 0008).

import { button, create, say, write } from "../dom.mjs";
import { COLUMNS } from "../kanban.mjs";
import { openQuestions, testPlaces, testQueue } from "../team.mjs";
import { number, text as said } from "../texts.mjs";
import { look } from "./colours.mjs";
import { BOARD, IDEAS_JAR, ROOM, RULES, SCREEN, SIGN, TASK_WALL, TEST_PLATES } from "./floorplan.mjs";
import { columnArea } from "./pinned.mjs";
import { project } from "./projection.mjs";
import { hang, letter, lettering, shrink } from "./wall.mjs";

/** Erst ab dieser Größe des Raums sind die Überschriften der Spalten zu lesen. */
const COLUMNS_FROM = 48;
const COLUMN_TITLES = {
  fragen: "kanban.questions_wall", ideen: "kanban.ideas", als_naechstes: "kanban.next_short", in_arbeit: "kanban.running_wall", pruefen: "kanban.checking", fertig: "kanban.done",
};
/** Um so viel darf eine Überschrift breiter sein als die Zettel darunter, bevor sie an die nächste stößt. */
const BESIDE = 0.06;

/** Auf dem Bildschirm für Git ist rechts das Bild, links die Zahl. */
const COUNT_AREA = { ...SCREEN, from: SCREEN.from + 0.52, to: SCREEN.to - 0.1, bottom: SCREEN.bottom + 0.06, top: SCREEN.top - 0.06 };

/** @param {(board: "tasks" | "board" | "rules" | "git" | "ideas") => void} open öffnet die große Ansicht einer Tafel oder die Ideen */
export function wallSigns(open) {
  const name = lettering("h2", "", "sign");
  const heading = (text, kind, title, which) => {
    const press = say(lettering("button", "", kind), title ? { title } : {});
    say(press.firstChild, { text });
    press.addEventListener("click", () => open(which));
    return Object.assign(press, { type: "button" });
  };
  const tasks = heading("tasks.sign", "heading", "tasks.sign_hint", "tasks");
  const board = heading("board.sign", "heading on-felt", "board.sign_hint", "board");
  // Der Platz ist schmal: Im Raum heißt die Tafel kurz „Regeln“.
  const rules = heading("rulebook.sign", "heading", null, "rules");
  const git = say(button("", "on-wall screen", () => open("git")), { title: "branches.sign_hint" });
  git.append(create("strong"), create("span"));
  const columns = COLUMNS.map((column) => {
    const title = lettering("span", "", `column ${column}`);
    title.setAttribute("aria-hidden", "true");
    return { column, title };
  });
  const plates = TEST_PLATES.map(() => lettering("p", "", "plate"));
  const questions = button("", "above-wall questions", () => open("tasks"));
  const queue = create("p", "", "above-wall");
  const ideas = button("", "jar-count", () => open("ideas"));
  let office = null;

  return {
    nodes: [name, ...columns.map(({ title }) => title), tasks, board, rules, git, ...plates, questions, queue, ideas],

    show(state) {
      office = state;
      letter(name, state.name);
      name.title = state.name;
      tasks.hidden = !state.team && !state.board;
      board.hidden = rules.hidden = tasks.hidden;
      const waiting = state.board?.regeln_offen ?? 0;
      rules.title = [said("rulebook.sign_hint"), waiting && said("rulebook.sign_waiting", { count: waiting })].filter(Boolean).join("\n");
      git.hidden = !state.git;
      const open = state.git?.offen ?? 0;
      write(git.children[0], number(open));
      write(git.children[1], said("branches.sign", { count: open }));
      for (const { column, title } of columns) letter(title, said(COLUMN_TITLES[column]));
      write(questions, openQuestions(state));
      questions.hidden = !questions.textContent;
      write(queue, testQueue(state));
      queue.hidden = !queue.textContent;
      const fresh = state.board?.neue_ideen ?? 0;
      write(ideas, number(fresh));
      ideas.hidden = !fresh;
      ideas.title = said("ideas.jar", { count: fresh });
      ideas.setAttribute("aria-label", ideas.title);
      const places = testPlaces(state);
      plates.forEach((plate, index) => {
        const place = places[index];
        plate.hidden = !place;
        if (!place) return;
        write(plate.firstChild, place.text);
        plate.title = said("testing.place", { number: place.number, who: place.text });
        plate.classList.toggle("used", !place.free);
        plate.style.setProperty("--role", place.person ? look(place.person).desk : "transparent");
      });
    },

    /** Zeigt die Maus auf eine Tafel, sieht man an ihrer Überschrift, dass man sie anklicken kann. */
    point(which) {
      tasks.classList.toggle("pointed", which === "tasks");
      board.classList.toggle("pointed", which === "board");
      rules.classList.toggle("pointed", which === "rules");
      git.classList.toggle("pointed", which === "git");
      ideas.classList.toggle("pointed", which === "ideas");
    },

    /** Nur bei neuem Text oder neuer Größe nötig: Der Browser muss dafür die Seite neu ordnen. */
    measure(view) {
      hang(name, view, SIGN);
      hang(tasks, view, { ...TASK_WALL, bottom: TASK_WALL.top - 0.36, top: TASK_WALL.top - 0.05 });
      hang(board, view, { ...BOARD, bottom: BOARD.top - 0.38, top: BOARD.top - 0.05 });
      hang(rules, view, { ...RULES, bottom: RULES.top - 0.38, top: RULES.top - 0.05 });
      hang(git, view, COUNT_AREA);
      for (const { column, title } of columns) {
        title.hidden = !(office?.team || office?.board) || view.scale < COLUMNS_FROM;
        const area = columnArea(column);
        if (!title.hidden) hang(title, view, { from: area.from, to: area.to + BESIDE, bottom: TASK_WALL.top - 0.59, top: TASK_WALL.top - 0.37 });
      }
      plates.forEach((plate, index) => hang(plate, view, TEST_PLATES[index]));
      for (const text of [name, tasks, board, rules]) shrink(text);
      stand(questions, view, TASK_WALL.from + 0.15);
      stand(queue, view, 1.7);
      const [x, y] = project(view, ...IDEAS_JAR.at, IDEAS_JAR.top + 0.12);
      ideas.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px) translate(-50%, -100%)`;
    },
  };
}

/** Stellt ein Element mit seiner linken unteren Ecke auf die Oberkante der rechten Wand, wo es nichts verdeckt. */
function stand(element, view, s) {
  const [x, y] = project(view, s, 0, ROOM.height + 0.12);
  element.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px) translateY(-100%)`;
}
