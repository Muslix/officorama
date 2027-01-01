// „Aufräumen“ in der Mediathek: was unbenutzt, doppelt, zu groß, unvollständig oder ohne Herkunft ist. Das Büro findet es nur, aufräumen lässt es der Nutzer.

import { settleFinding, tidyMedia, unsettleFinding } from "../actions.mjs";
import { button, create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { entryPreview, hasPicture, previewAddress } from "../media.mjs";
import { number, text } from "../texts.mjs";
import { files, kindName, order, reason, remarks, sections, settled } from "../tidying.mjs";

/** So viele Zeilen je Art stehen zuerst da, und so viele kommen mit jedem Klick dazu. */
const MORE = 60;

/**
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => void} actions.back
 * @param {(entry: string) => void} actions.open zeigt einen Eintrag groß
 * @param {(office: string, words: string, files: File[]) => void} actions.ask legt der Leitung eine Nachricht hin
 */
export function tidyingPart({ server, back, open, ask }) {
  let office = null;
  /** Was der Server fand; `null`, bis es da ist. */
  let found = null;
  /** Je Kennung ein Eintrag der Mediathek, für Bild und Art. */
  let entries = new Map();
  let chosen = new Set();
  /** Wie viele Zeilen je Art zu sehen sind. */
  let most = new Map();
  let turn = 0;
  /** In diesem Büro läuft gerade eine Suche. */
  let searching = null;

  const root = create("section", "", "tidying");
  const head = create("div", "", "head");
  const again = sayingButton("tidying.again", "choice", seek);
  head.append(sayingButton("media.back", "quiet-button", back), say(create("h3"), { text: "tidying.title" }), again);
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const list = create("div", "", "kinds");
  const rest = create("details", "", "settled");
  const restTitle = create("summary");
  const restList = create("ul");
  rest.append(restTitle, restList);
  const roll = create("div", "", "findings");
  roll.append(list, rest);
  const foot = create("div", "", "foot");
  const count = create("p", "", "how-chosen");
  const send = say(button("", "main-button", hand), { text: "tidying.send", title: "tidying.send_hint" });
  foot.append(say(create("p", "", "hint"), { text: "tidying.only_looks" }), count, send);
  root.append(head, said, roll, foot);

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  /** Eine Suche dauert Sekunden. Läuft hier schon eine, gilt sie weiter, auch wenn der Nutzer zwischendurch hinausging. */
  function seek() {
    if (searching !== office.id) look();
  }

  /** Nur die letzte Antwort zählt. */
  async function look() {
    const [mine, here] = [++turn, office.id];
    searching = here;
    again.ariaDisabled = "true";
    tell(text("tidying.looking"));
    const { answer, trouble } = await tidyMedia(server, here);
    if (mine !== turn) return;
    searching = again.ariaDisabled = null;
    found = answer ?? found;
    // Was in Ordnung ist, steht nicht mehr da, vielleicht weil ein zweites Fenster es sagte.
    const known = new Set(found?.befunde.filter(({ in_ordnung }) => !in_ordnung).map(({ id }) => id));
    chosen = new Set([...chosen].filter((id) => known.has(id)));
    render();
    tell(trouble ?? remarks(found), Boolean(trouble));
  }

  function hand() {
    const { words, sheet } = order(found, chosen, office);
    ask(office.id, words, sheet ? [new File([sheet.content], sheet.name, { type: "text/markdown" })] : []);
  }

  function choose(ids, wanted) {
    for (const id of ids) {
      if (wanted) chosen.add(id);
      else chosen.delete(id);
    }
    render();
  }

  /** „Ist in Ordnung“ oder wieder nicht. Der Server merkt es sich, hier genügt es, die Zeile umzuhängen. */
  async function settle(finding, wanted) {
    const here = office.id;
    const { trouble } = await (wanted ? settleFinding : unsettleFinding)(server, here, finding.id);
    if (here !== office?.id) return;
    if (trouble) return tell(trouble, true);
    const next = beside(finding.id);
    found.befunde.find(({ id }) => id === finding.id).in_ordnung = wanted;
    chosen.delete(finding.id);
    render();
    tell(text(wanted ? "tidying.settled_one" : "tidying.back_again", { name: finding.name }));
    (rowOf(next)?.querySelector("button.fine") ?? again).focus({ preventScroll: true });
  }

  const rows = () => [...root.querySelectorAll(".finding")];
  const rowOf = (id) => rows().find((row) => row.dataset.key === id);
  /** Wer danach dran ist: So lässt sich eine Liste mit der Tastatur abarbeiten. */
  function beside(id) {
    const all = rows().map((row) => row.dataset.key);
    const at = all.indexOf(id);
    return all[at + 1] ?? all[at - 1];
  }

  function sectionOf({ id }) {
    const section = create("section");
    const top = create("div", "", "kind");
    const title = create("h4");
    title.append(create("span"), create("span", "", "how-many"));
    const all = button("", "quiet-button", () => choose(all.ids, all.wanted));
    top.append(title, all);
    const more = button("", "quiet-button more", () => {
      most.set(id, (most.get(id) ?? MORE) + MORE);
      render();
    });
    section.append(top, create("p", "", "hint"), create("ul"), more);
    return section;
  }

  function showSection(section, { id, title, hint, findings }) {
    const [top, about, lines, more] = section.children;
    const [heading, all] = top.children;
    write(heading.children[0], title);
    write(heading.children[1], number(findings.length));
    all.ids = findings.map((each) => each.id);
    all.wanted = !all.ids.every((each) => chosen.has(each));
    write(all, text(all.wanted ? "tidying.choose_all" : "tidying.choose_none"));
    all.setAttribute("aria-label", text(all.wanted ? "tidying.choose_all_of" : "tidying.choose_none_of", { kind: title }));
    write(about, hint);
    const shown = findings.slice(0, most.get(id) ?? MORE);
    keyed(lines, shown, rowFor, showRow);
    more.hidden = shown.length === findings.length;
    write(more, text("tidying.more", { count: findings.length - shown.length }));
  }

  function rowFor({ id }) {
    const row = create("li", "", "finding");
    const mark = create("label", "", "pick-one");
    const box = Object.assign(create("input"), { type: "checkbox" });
    box.addEventListener("change", () => choose([id], box.checked));
    mark.append(box);
    const thumb = create("span", "", "thumb");
    // Lange Listen laden ihre Bilder erst, wenn sie in die Nähe kommen.
    const image = Object.assign(create("img"), { alt: "", loading: "lazy", draggable: false });
    image.addEventListener("load", () => thumb.classList.add("ready"));
    thumb.append(image);
    const about = create("div", "", "about");
    const name = button("", "name", () => open(row.entry));
    about.append(name, create("p", "", "why"), create("p", "", "hint paths"));
    const fine = say(button("", "choice fine", () => once(fine, () => settle(row.finding, true))), { text: "tidying.fine", title: "tidying.fine_hint" });
    row.append(mark, thumb, about, fine);
    return row;
  }

  /** Ein Sprite zusammengesetzt, sonst die Datei, um die es geht. */
  function pictureOf(entry, { dateien }) {
    const file = entry.dateien.find(({ name }) => dateien.some((path) => path.endsWith(`/${name}`) || path === name));
    return entry.art === "sprite" || !file ? entryPreview(office.id, entry) : previewAddress(office.id, file);
  }

  function showRow(row, finding) {
    const [mark, thumb, about, fine] = row.children;
    const entry = entries.get(finding.eintrag);
    [row.finding, row.entry] = [finding, entry?.id];
    mark.firstChild.checked = chosen.has(finding.id);
    mark.firstChild.setAttribute("aria-label", text("tidying.choose", { name: finding.name }));
    thumb.dataset.kind = entry?.art ?? (finding.fehlt.some((path) => /\.(ogg|opus|mp3|wav|flac|m4a|aiff?|wma)$/i.test(path)) ? "klang" : "bild");
    const address = entry && hasPicture(entry) ? pictureOf(entry, finding) : null;
    const image = thumb.firstChild;
    if (image.getAttribute("src") !== address) {
      thumb.classList.remove("ready");
      if (address) image.src = address;
      else image.removeAttribute("src");
    }
    const [name, why, paths] = about.children;
    write(name, finding.name);
    name.disabled = !entry;
    name.title = entry ? text("tidying.look") : "";
    write(why, reason(finding));
    write(paths, files(finding));
    paths.title = finding.dateien.join("\n");
    fine.setAttribute("aria-label", text("tidying.fine_named", { name: finding.name }));
  }

  function render() {
    keyed(list, found ? sections(found) : [], sectionOf, showSection);
    const fine = found ? settled(found) : [];
    rest.hidden = !fine.length;
    write(restTitle, text("tidying.settled", { count: fine.length }));
    keyed(restList, fine, () => {
      const row = create("li");
      const press = say(button("", "quiet-button", () => once(press, () => settle(row.finding, false))), { text: "tidying.check_again" });
      row.append(create("span"), press);
      return row;
    }, (row, finding) => {
      row.finding = finding;
      write(row.children[0], `${finding.name} · ${kindName(finding)}`);
      row.children[0].title = [...finding.dateien, ...finding.fehlt].join("\n");
      row.children[1].setAttribute("aria-label", text("tidying.check_again_named", { name: finding.name }));
    });
    write(count, text("tidying.chosen", { count: chosen.size }));
    send.disabled = !chosen.size;
  }

  return {
    root,
    /** Der Nutzer will es wissen: Jetzt liest das Büro den Code. */
    begin() {
      render();
      again.focus({ preventScroll: true });
      seek();
    },
    /** @param {object} place das Büro @param {object} facts die Liste der Mediathek */
    show(place, facts) {
      if (place.id !== office?.id) [found, chosen, most] = [null, new Set(), new Map()];
      office = place;
      entries = new Map(facts.gruppen.flatMap(({ eintraege }) => eintraege).map((entry) => [entry.id, entry]));
      render();
    },
    /** Zurück aus der großen Ansicht: Der Fokus steht wieder bei diesem Eintrag. */
    returnTo(entry) {
      const row = rows().find((each) => each.entry === entry);
      (row?.querySelector(".name") ?? again).focus({ preventScroll: true });
      row?.scrollIntoView({ block: "nearest" });
    },
  };
}
