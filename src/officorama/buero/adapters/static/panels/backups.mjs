// „Sicherung“ groß über dem Raum: links die Tage, in der Mitte, was sich beim Zurückgehen ändert, rechts Ordner und Kopie zum Lesen.

import { backups, chooseBackupFolder, chooseFolder, copyAddress, copyIntoProject, folders, previewBackup, restoreBackup } from "../actions.mjs";
import { preview, rows, standing, when } from "../backups.mjs";
import { button, create, keyed, once, say, write } from "../dom.mjs";
import { language, text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => void} close
 */
export function backupsView(panel, server, close) {
  const { body, show } = frame(panel, () => text("backups.title"), close);
  /** Das Büro, für das alles hier gilt, und die Uhrzeit des Servers. */
  let [office, now] = [null, ""];
  /** Wie es steht und was sich ändern würde, beides vom Server; `null`, bis es da ist. */
  let [facts, chosen] = [null, null];
  /** Welche Sicherung der Nutzer ansieht. */
  let name = null;
  /** Wofür das alles gelesen wurde: Ändert sich das Board oder die Sprache, gilt es nicht mehr. */
  let read = null;
  let turn = 0;
  /** Warum nichts dasteht, solange noch gar nichts gelesen ist. */
  let unread = "";
  /** Unter dem Schalter steht, warum die Kopie nicht aktuell ist. */
  let stuck = false;
  /** Was der Nutzer am Schalter gewählt hat, solange es noch gespeichert wird. */
  let wished = null;
  /** Zählt Beginn und Ende jedes Umschaltens: Eine Antwort von davor kennt den Schalter noch anders. */
  let switched = 0;

  const how = say(create("p", "", "standing"), {});
  const days = say(create("ul", "", "days"), { label: "backups.list" });
  const left = create("section", "", "left");
  left.append(how, days);

  const then = create("h3");
  const about = create("p", "", "hint");
  const changes = create("ul", "", "changes");
  changes.tabIndex = 0;
  const notes = create("p", "", "hint");
  const said = status();
  const go = say(button("", "main-button", () => once(go, restore)), { text: "backups.restore" });
  const promise = create("p", "", "hint");
  const middle = create("section", "", "middle");
  middle.append(then, about, changes, notes, said, go, promise);

  const place = create("p", "", "target");
  const drive = create("p", "", "hint");
  const other = say(button("", "choice", () => once(other, fromDialog)), { text: "backups.other_folder" });
  const own = say(button("", "choice", () => once(own, () => move(null))), { text: "backups.own_folder" });
  const row = create("div", "", "row");
  row.append(other, own);
  const form = create("form", "", "own");
  const path = say(Object.assign(create("input"), { type: "text", required: true, autocomplete: "off", spellcheck: false }), { example: "backups.example" });
  const label = create("label");
  label.append(say(create("span"), { text: "backups.paste_path" }), path);
  form.append(label, say(create("button", "", "choice"), { text: "backups.use_path" }));
  const moved = status();
  const where = create("section");
  where.append(say(create("h3"), { text: "backups.folder" }), place, drive, row, form, moved);

  const links = create("div", "", "row");
  const [markdown, json] = [["md", "backups.markdown"], ["json", "backups.json"]].map(([kind, key]) => {
    const link = say(create("a", "", "choice"), { text: key });
    link.dataset.kind = kind;
    link.download = "";
    return link;
  });
  links.append(markdown, json);
  const box = Object.assign(create("input"), { type: "checkbox" });
  const wanted = create("label", "", "wanted");
  wanted.append(box, say(create("span"), { text: "backups.into_project" }));
  const copied = status();
  const copy = create("section");
  copy.append(say(create("h3"), { text: "backups.copy" }), say(create("p", "", "hint"), { text: "backups.copy_hint" }), links, wanted, say(create("p", "", "hint"), { text: "backups.into_project_hint" }), copied);
  const right = create("div", "", "right");
  right.append(where, copy);
  body.append(left, middle, right);

  function dayRow({ id }) {
    const line = create("li");
    const press = button("", "day", () => look(id));
    press.append(create("strong"), create("span"));
    line.append(press);
    return line;
  }

  function changeRow() {
    const line = create("li");
    line.append(create("strong"), create("span"));
    return line;
  }

  function render() {
    middle.hidden = right.hidden = !facts;
    how.hidden = !facts && !unread;
    if (!facts) {
      write(how, unread);
      how.classList.remove("trouble");
      return days.replaceChildren();
    }
    write(how, standing(facts, now));
    how.classList.toggle("trouble", Boolean(facts.hinweis));
    keyed(days, rows(facts, now), dayRow, (line, { id, when: day, note }) => {
      const [press] = line.children;
      write(press.children[0], day);
      write(press.children[1], note);
      if (id === name) press.setAttribute("aria-current", "true");
      else press.removeAttribute("aria-current");
    });
    write(place, facts.ordner);
    write(drive, facts.selbes_laufwerk ? text("backups.same_drive") : "");
    own.hidden = !facts.gewaehlt;
    for (const link of [markdown, json]) link.href = copyAddress(office.id, link.dataset.kind);
    box.checked = wished ?? facts.kopie;
    if (facts.kopie_hinweis) tell(copied, text("backups.copy_stuck", { problem: facts.kopie_hinweis }), true);
    else if (stuck) tell(copied, "");
    stuck = Boolean(facts.kopie_hinweis);
    renderPreview();
  }

  function renderPreview() {
    const found = facts.sicherungen.find((each) => each.name === name);
    middle.hidden = !found;
    if (!found) return;
    write(then, text("backups.then", { when: when(found.zeit, now) }));
    const { lost, same, rows: lines, notes: more } = chosen ? preview(chosen) : { lost: false, same: true, rows: [], notes: [] };
    write(about, !chosen ? "" : lost ? text("backups.lost") : same ? text("backups.same") : text("backups.changes"));
    keyed(changes, lines, changeRow, (line, { title, what }) => {
      write(line.children[0], title);
      write(line.children[1], what);
    });
    changes.hidden = !lines.length;
    changes.setAttribute("aria-label", text("backups.changes"));
    write(notes, more.join(" "));
    go.hidden = same;
    write(promise, same ? "" : lost ? text("backups.promise_lost") : text("backups.promise"));
  }

  /** Alles neu, auch die Vorschau. Nur die letzte Antwort zählt. */
  async function refresh() {
    const [mine, before] = [++turn, switched];
    const { answer, trouble } = await backups(server, office.id);
    if (mine !== turn) return;
    if (answer && facts && before !== switched) Object.assign(answer, { kopie: facts.kopie, kopie_hinweis: facts.kopie_hinweis });
    [facts, chosen] = [answer ?? facts, null];
    if (facts && !facts.sicherungen.some((each) => each.name === name)) name = facts.sicherungen[0]?.name ?? null;
    unread = facts ? "" : trouble;
    if (trouble && facts) tell(said, trouble, true);
    render();
    if (name) await fetchPreview(mine);
  }

  async function look(id) {
    name = id;
    chosen = null;
    tell(said, "");
    render();
    await fetchPreview(++turn);
  }

  async function fetchPreview(mine) {
    const { answer, trouble } = await previewBackup(server, office.id, name);
    if (mine !== turn) return;
    chosen = answer;
    if (trouble) tell(said, trouble, true);
    render();
  }

  async function restore() {
    if (!chosen) return;
    const [here, back] = [office, chosen];
    const { trouble } = await restoreBackup(server, here.id, back.name, back.aenderung);
    if (here !== office && here.id !== office?.id) return;
    await refresh();
    tell(said, trouble ?? text("backups.restored", { when: when(back.zeit, now) }), Boolean(trouble));
    // Der Knopf ist jetzt meist weg: Es gibt nichts mehr zurückzuholen.
    if (go.hidden) panel.focus({ preventScroll: true });
  }

  async function move(folder) {
    const { trouble } = await chooseBackupFolder(server, folder);
    if (trouble) return tell(moved, trouble, true);
    path.value = "";
    await refresh();
    tell(moved, facts?.hinweis ? "" : text("backups.moved_there"));
  }

  async function fromDialog() {
    tell(moved, text("backups.dialog_open"));
    const { answer, trouble } = await chooseFolder(server);
    tell(moved, trouble ?? "", Boolean(trouble));
    if (answer?.ordner) await move(answer.ordner);
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    move(path.value);
  });

  box.addEventListener("change", async () => {
    const [here, wish] = [office, box.checked];
    wished = wish;
    switched += 1;
    const { trouble } = await copyIntoProject(server, here.id, wish);
    switched += 1;
    if (here.id !== office?.id || !facts) return;
    wished = null;
    if (!trouble) Object.assign(facts, { kopie: wish, kopie_hinweis: null });
    box.checked = facts.kopie;
    stuck = false;
    tell(copied, trouble ?? (wish ? text("backups.copy_made") : text("backups.copy_left")), Boolean(trouble));
  });

  return {
    /** Beim Öffnen: Inzwischen kann ein neuer Tag begonnen haben. */
    async open() {
      read = null;
      for (const line of [said, moved, copied]) tell(line, "");
      other.hidden = !(await folders(server)).dialog;
    },
    show(state, { office: next }) {
      now = state.zeit;
      if (next?.id !== office?.id) {
        [facts, chosen, name, read, unread, wished] = [null, null, null, null, "", null];
        for (const line of [said, moved, copied]) tell(line, "");
      }
      office = next;
      show(state, office, office ? "" : text("view.no_office"));
      const facet = office && JSON.stringify([office.id, office.board?.aenderung, language()]);
      if (!facet || facet === read) return;
      read = facet;
      render();
      refresh();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

function status() {
  const line = create("p", "", "said");
  line.setAttribute("role", "status");
  return line;
}

function tell(line, words, trouble = false) {
  write(line, words);
  line.classList.toggle("trouble", trouble);
}
