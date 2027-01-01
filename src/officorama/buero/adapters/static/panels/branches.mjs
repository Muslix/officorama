// „Branches“ groß über dem Raum: links, was offen ist und was weg kann, rechts der Verlauf mit seinen Linien, darunter der gewählte Commit.
// Alles kommt erst, wenn der Nutzer die Ansicht öffnet: Im Stand steht nur eine Zahl.

import { ago } from "../amounts.mjs";
import { branchesOf, catchUpOf, changeOf, commitOf, connectDesk, mergeOf, pictureOf, queueOf, signInDesk } from "../actions.mjs";
import { canCatchUp, cardOf, catchingUp, catchQueue, changed, cleanOrder, facts, further, groups, lanes, lines, mainline, makerOf, mergeOrder, merging, nameOf, overdue, written } from "../branches.mjs";
import { tabName } from "../desks.mjs";
import { button, create, keyed, once, refill, say, sayingButton, write } from "../dom.mjs";
import { roleColour } from "../room/colours.mjs";
import { language, text } from "../texts.mjs";
import { frame } from "./boards.mjs";
import { deskPanel } from "./desk.mjs";
import { mergePart } from "./merging.mjs";
import { queuePart } from "./queue.mjs";

const ROW = 46;
const LANE = 13;
const SVG = "http://www.w3.org/2000/svg";

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {{fetch: typeof fetch}} actions.server
 * @param {() => void} actions.close
 * @param {(office: string, words: string) => void} actions.ask legt der Leitung eine Nachricht hin
 * @param {() => void} actions.openBoard zeigt die Karten am Board
 * @param {import("../desks.mjs").Desks} actions.desks Pull Requests je Büro
 */
export function branchesView(panel, { server, close, ask, openBoard, desks }) {
  const { body, show } = frame(panel, () => text("branches.title"), close);
  let [office, now] = [null, ""];
  /** Was der Server zuletzt sagte; `null`, bis es da ist. */
  let view = null;
  let count = further(0);
  /** Der gewählte Commit: seine Kennung und, sobald er da ist, sein Inhalt. */
  let [chosen, content] = [null, null];
  /** Je Datei des gewählten Commits, was sich ändert. */
  let changes = new Map();
  /** Wofür das alles gelesen wurde: Bewegt sich in Git etwas, gilt es nicht mehr. */
  let read = null;
  /** Wonach zuletzt gezeichnet wurde. Der Stand kommt zweimal je Sekunde, der Verlauf kann Tausende Zeilen haben. */
  let painted = null;
  /** Nur die letzte Antwort zählt. */
  let [turn, look] = [0, 0];

  const main = create("p", "", "mainline");
  const sections = create("div", "", "groups");
  sections.tabIndex = 0;
  say(sections, { label: "branches.list" });
  sections.setAttribute("role", "group");
  const left = create("section", "", "left");
  const queue = queuePart(queueOf(server), openBoard);
  left.append(main, queue.root, sections);

  const trouble = create("p", "", "said trouble");
  trouble.setAttribute("role", "status");
  const log = say(create("ol", "", "log"), { label: "branches.log" });
  const older = say(button("", "quiet-button", () => once(older, () => {
    count = further(count, view) ?? count;
    return refresh();
  })), { text: "branches.older" });
  const history = create("div", "", "history");
  history.append(log, older);
  const detail = create("section", "", "detail");
  detail.tabIndex = -1;
  const right = create("section", "", "right");
  /** Rechts steht der Verlauf oder, was auf GitHub oder Forgejo offen ist. */
  let side = "log";
  const turnTo = (next) => {
    side = next;
    showSide();
  };
  const toLog = say(button("", "choice", () => turnTo("log")), { text: "branches.log" });
  const toDesk = button("", "choice", () => turnTo("desk"));
  const tabs = say(create("div", "", "sides"), { label: "desk.tabs" });
  tabs.setAttribute("role", "group");
  tabs.append(toLog, toDesk);
  const desk = deskPanel({
    connect: (id, address) => connectDesk(server, id, address),
    signIn: (id, token) => signInDesk(server, id, token),
    refresh: (id) => desks.refresh(id),
  });
  right.append(tabs, history, detail, desk.root);
  body.append(trouble, left, right);

  const orders = { wartet: mergeOrder, fertig: cleanOrder };
  const buttons = { wartet: "branches.merge", fertig: "branches.clean" };
  const catchUp = catchUpOf(server);

  /** Danach steht im Stand, wer an der Reihe ist. */
  const askFor = (press, branches) => once(press, async () => {
    const { trouble: why } = await catchUp.ask(office.id, branches);
    write(trouble, why ?? "");
  });

  /** Die Reihe derer, die aufholen, mit dem Knopf, der sie beendet. */
  function queueLine() {
    const line = create("div", "", "catch-queue");
    const words = create("p");
    words.setAttribute("role", "status");
    const stop = sayingButton("branches.catch_stop", "quiet-button", () => once(stop, async () => {
      const { trouble: why } = await catchUp.stop(office.id);
      write(trouble, why ?? "");
    }));
    line.append(words, stop);
    return line;
  }

  function groupOf({ id }) {
    const section = create("section", "", `group ${id}`);
    const head = create("div", "", "head");
    head.append(create("h3"), create("span", "", "count"));
    const press = button("", "choice", () => ask(office.id, orders[id](view, office)));
    if (buttons[id]) head.append(say(press, { text: buttons[id], title: "branches.order_hint" }));
    const all = say(button("", "choice all", () => askFor(all, [])), { title: "branches.catch_up_all_hint" });
    if (id === "wartet") head.append(all);
    section.append(head, create("p", "", "hint"), create("ul"));
    if (id === "wartet") section.children[1].after(queueLine());
    return section;
  }

  function branchRow() {
    const line = create("li");
    const head = create("div", "", "head");
    head.append(create("strong"), create("span", "", "maker"), cardButton());
    const last = button("", "last", () => choose(last.dataset.commit));
    // Den Teil gibt es erst, wenn der Nutzer hier drückt. Dann hat er auch den Knopf.
    let part = null;
    const press = sayingButton("merge.begin", "choice", () => {
      if (!part) {
        part = mergePart(mergeOf(server), refresh);
        line.append(part.root);
      }
      const { number } = press.dataset;
      part.show(office.id, Number(number), number);
      return part.begin();
    });
    const raise = say(sayingButton("branches.catch_up", "choice", () => askFor(raise, [raise.dataset.branch])), { title: "branches.catch_up_hint" });
    line.append(head, last, create("p", "", "open-ends"), create("p", "", "merging"), create("p", "", "catching"), press, raise);
    return line;
  }

  const cardButton = () => button("", "card-link", openBoard);

  function tellCard(press, commit) {
    const card = cardOf(commit, office);
    press.hidden = !card;
    write(press, card ? text("branches.card", { number: String(card.nummer) }) : "");
    press.title = card?.titel ?? "";
  }

  function tellWho(node, maker) {
    write(node, makerOf(maker));
    const person = office.personen.find(({ id }) => id === maker.person);
    node.style.setProperty("--role", roleColour(person?.rolle ?? maker.wer ?? "", office));
  }

  function commitRow() {
    const line = create("li");
    const press = button("", "commit", () => choose(line.dataset.key));
    press.append(create("strong"), create("span", "", "tips"), create("span", "", "by"));
    line.append(document.createElementNS(SVG, "svg"), press, cardButton());
    return line;
  }

  function showSide() {
    const known = desks.of(office.id);
    write(toDesk, tabName(known.answer));
    toLog.setAttribute("aria-pressed", String(side === "log"));
    toDesk.setAttribute("aria-pressed", String(side === "desk"));
    history.hidden = side !== "log";
    detail.hidden = side !== "log" || !chosen;
    desk.root.hidden = side !== "desk";
    if (side !== "desk") return;
    desks.peek(office);
    desk.show(desks.of(office.id), office, now);
  }

  function render() {
    body.classList.toggle("empty", !view);
    left.hidden = right.hidden = !view;
    if (!view) return;
    write(main, mainline(view));
    keyed(sections, groups(view), groupOf, (section, { id, title, hint, empty, branches }) => {
      const [head, about] = section.children;
      const rows = section.lastElementChild;
      if (id === "wartet") renderQueue(section);
      write(head.children[0], title);
      write(head.children[1], String(branches.length));
      if (orders[id]) head.children[2].hidden = !orders[id](view, office);
      write(about, branches.length ? hint : empty);
      keyed(rows, branches, branchRow, (line, branch) => {
        const [top, last, open, result, catching, press, raise] = line.children;
        write(top.children[0], nameOf(branch));
        tellWho(top.children[1], branch);
        tellCard(top.children[2], branch);
        last.dataset.commit = branch.letzter.id;
        write(last, text("branches.last", { title: branch.letzter.titel, when: ago(branch.letzter.zeit, now) }));
        last.setAttribute("aria-pressed", String(branch.letzter.id === chosen));
        write(open, facts(branch, view).join(" · "));
        const trial = merging(branch, view);
        result.hidden = !trial;
        result.className = `merging ${trial?.kind ?? ""}`;
        write(result, trial?.words ?? "");
        result.title = trial?.files ?? "";
        const card = id === "wartet" && branch.name !== null && cardOf(branch, office);
        press.hidden = !card;
        press.dataset.number = card ? String(card.nummer) : "";
        write(catching, catchingUp(branch, office) ?? "");
        raise.hidden = !canCatchUp(branch, office);
        raise.dataset.branch = branch.name ?? "";
      });
    });
    const drawn = lanes(view.commits, view.haupt?.letzter.id ?? null);
    const wide = Math.max(1, ...drawn.flatMap(({ lane, above, below }) => [lane, ...above.flat(), ...below.flat()].map((each) => each + 1)));
    let row = 0;
    keyed(log, view.commits, commitRow, (line, commit) => {
      const [picture, press, card] = line.children;
      draw(picture, drawn[row++], wide);
      write(press.children[0], commit.titel);
      press.title = commit.titel;
      refill(press.children[1], commit.spitzen, (tips) => tips.map((tip) => create("span", tip, "tip")));
      write(press.children[2], written(commit, now));
      press.setAttribute("aria-pressed", String(commit.id === chosen));
      tellCard(card, commit);
    });
    older.hidden = further(count, view) === null;
    renderDetail();
  }

  function renderQueue(section) {
    const all = section.querySelector(".all");
    const [count, queue] = [overdue(view, office), section.querySelector(".catch-queue")];
    all.hidden = !count;
    write(all, text("branches.catch_up_all", { count }));
    const words = catchQueue(office);
    queue.hidden = !words;
    write(queue.firstElementChild, words);
  }

  function renderDetail() {
    detail.hidden = side !== "log" || !chosen;
    if (!content) return refill(detail, chosen && [chosen], () => [create("p", text("branches.loading"), "hint")]);
    // Ohne die Uhrzeit: Sonst verlöre jede Minute den Fokus, wer in einer Änderung liest.
    refill(detail, [content], () => {
      const head = create("div", "", "head");
      const [title, ...rest] = content.text.split("\n");
      const shut = button("", "shut", () => choose(null));
      shut.setAttribute("aria-label", text("branches.close_commit"));
      head.append(create("h3", title), shut);
      const words = create("p", rest.join("\n").trim(), "rest");
      const files = create("ul", "", "files");
      files.append(...content.dateien.map(fileRow));
      const nothing = create("p", content.dateien.length ? "" : text("branches.no_files"), "hint");
      return [head, create("p", "", "hint made"), words, files, nothing];
    });
    write(detail.querySelector(".made"), text("branches.commit_line", { by: written(content, now), id: content.id.slice(0, 8) }));
  }

  function fileRow(file) {
    const line = create("li");
    const press = button("", "file", () => unfold(line, press, file));
    press.append(create("span", file.pfad), create("span", lines(file), "lines"));
    press.disabled = file.dazu === null && !file.bild;
    line.append(press);
    if (changes.has(file.pfad)) unfoldNow(line, press, file.pfad);
    else press.setAttribute("aria-expanded", "false");
    return line;
  }

  function unfoldNow(line, press, path) {
    const { answer, trouble: why, picture } = changes.get(path);
    press.setAttribute("aria-expanded", "true");
    if (picture) return line.append(shown(picture, path));
    if (!answer) return line.append(create("p", why, "said trouble"));
    // Jede Zeile ist ein Textknoten: Was in Dateien steht, ist nie HTML.
    const diff = create("pre");
    diff.tabIndex = 0;
    diff.setAttribute("aria-label", text("branches.change_of", { file: path }));
    diff.append(...changed(answer.text).map(({ kind, words }) => create("span", `${words}\n`, kind)));
    line.append(diff);
    if (answer.gekuerzt) line.append(create("p", text("branches.cut"), "hint"));
  }

  function shown(address, path) {
    const picture = create("img", "", "shown-file");
    picture.alt = path;
    picture.addEventListener("error", () => picture.replaceWith(create("p", text("branches.no_picture"), "hint")));
    picture.src = address;
    return picture;
  }

  async function unfold(line, press, { pfad: path, bild }) {
    if (changes.delete(path)) {
      press.setAttribute("aria-expanded", "false");
      for (const each of [...line.children].slice(1)) each.remove();
      return;
    }
    if (bild) {
      changes.set(path, { picture: pictureOf(office.id, chosen, path) });
      return unfoldNow(line, press, path);
    }
    const mine = look;
    await once(press, async () => {
      const answer = await changeOf(server, office.id, chosen, path);
      if (mine !== look) return;
      changes.set(path, answer);
      unfoldNow(line, press, path);
    });
  }

  async function choose(id) {
    const before = chosen;
    [chosen, content, changes] = [id === chosen ? null : id, null, new Map()];
    const mine = ++look;
    write(trouble, "");
    render();
    if (!chosen) return focusOn(before);
    const { answer, trouble: why } = await commitOf(server, office.id, chosen);
    if (mine !== look) return;
    if (!answer) {
      chosen = null;
      write(trouble, why);
    }
    content = answer;
    render();
    if (!chosen) return;
    detail.scrollTop = 0;
    rowOf(chosen)?.scrollIntoView({ block: "nearest" });
  }

  const rowOf = (id) => [...log.children].find((line) => line.dataset.key === id);

  /** Schließt der Nutzer einen Commit, steht der Fokus wieder in dessen Zeile. */
  function focusOn(id) {
    (rowOf(id)?.children[1] ?? panel).focus({ preventScroll: true });
  }

  /** Klappt es nicht, bleibt das Alte stehen, und darüber steht, warum. */
  async function refresh() {
    const mine = ++turn;
    const { answer, trouble: why } = await branchesOf(server, office.id, count);
    if (mine !== turn) return;
    view = answer ?? view;
    write(trouble, why ?? "");
    render();
  }

  function forget() {
    [view, count, read, painted, chosen, content, changes] = [null, further(0), null, null, null, null, new Map()];
    turn += 1;
    look += 1;
    write(trouble, "");
  }

  return {
    /** Beim Öffnen frisch: Solange die Ansicht zu ist, fragt sie nichts. */
    open() {
      read = null;
    },
    /** Beim nächsten Öffnen stehen rechts die Pull Requests. */
    aim() {
      side = "desk";
    },
    leave() {
      side = "log";
    },
    show(state, { office: next }) {
      now = state.zeit;
      if (next?.id !== office?.id) forget();
      office = next;
      const why = !office ? text("view.no_office") : office.git ? "" : text("branches.no_git");
      show(state, office, why, { source: "Git" });
      if (why) return;
      queue.show(office, now);
      showSide();
      const facet = JSON.stringify([office.id, office.git.aenderung, language()]);
      const facts = JSON.stringify([facet, now.slice(0, 16), office.kanban?.aenderung, office.git.aufholen, office.personen.map(({ id, rolle }) => [id, rolle])]);
      if (facts !== painted) render();
      painted = facts;
      if (facet === read) return;
      read = facet;
      refresh();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

/** Eine Zeile des Verlaufs. Die Linien treffen sich an den Kanten mit denen der Zeilen darüber und darunter. */
function draw(picture, { lane, above, below }, wide) {
  const facts = JSON.stringify([lane, above, below, wide]);
  if (picture.dataset.facts === facts) return;
  picture.dataset.facts = facts;
  const x = (at) => LANE * (at + 0.5);
  const middle = ROW / 2;
  picture.setAttribute("aria-hidden", "true");
  picture.setAttribute("width", String(LANE * wide));
  picture.setAttribute("height", String(ROW));
  const path = ([from, to], [top, bottom]) => {
    const half = (top + bottom) / 2;
    return shape("path", { d: `M${x(from)} ${top}C${x(from)} ${half} ${x(to)} ${half} ${x(to)} ${bottom}`, class: `lane-${Math.max(from, to) % 6}` });
  };
  picture.replaceChildren(
    ...above.map((pair) => path(pair, [0, middle])),
    ...below.map((pair) => path(pair, [middle, ROW])),
    shape("circle", { cx: x(lane), cy: middle, r: 4, class: `lane-${lane % 6}` }),
  );
}

function shape(name, attributes) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  return node;
}
