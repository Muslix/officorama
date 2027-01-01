// „Mediathek“ groß über dem Raum: links die Gruppen, rechts die Kacheln. Ein Klick zeigt ein Bild für sich (`viewer.mjs`), Klänge stehen als Liste mit Abspieler da (`listening.mjs`).

import { addMediaFolder, chooseFolder, folders, hideGroup, library, mediaSprite, removeGroup, renameGroup, sawMedia, showGroup } from "../actions.mjs";
import { button, create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { beside, entryPreview, first, hasPicture, KINDS, neighbour, note, overview, SORTS, waysOut } from "../media.mjs";
import { movements } from "../sprites.mjs";
import { leaderOf } from "../starting.mjs";
import { language, number, text } from "../texts.mjs";
import { newOnes, newsName, stampsOf } from "../verdicts.mjs";
import { frame } from "./boards.mjs";
import { listeningPart } from "./listening.mjs";
import { outbox } from "./outbox.mjs";
import { tilePlayer } from "./sprite-tile.mjs";
import { switchOf } from "./switch.mjs";
import { tidyingPart } from "./tidying.mjs";
import { viewer } from "./viewer.mjs";

/** So oft fragt eine offene Mediathek nach, ob sich etwas geändert hat, in Millisekunden. */
const ASKS_EVERY = 5000;
/** So viele Kacheln kommen auf einmal dazu, sobald das Ende in Sicht ist. */
const MORE = 150;
const NEAR_THE_END = 900;

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => void} actions.close
 * @param {(words: string) => Promise<void>} actions.copy
 * @param {(person: string, words: string) => Promise<{trouble?: string, said?: string}>} actions.bring siehe `outbox`
 * @param {ReturnType<import("../choice.mjs").remembered>} actions.ground worauf ein Bild liegt
 * @param {(percent: number) => void} actions.loud der Nutzer will Klänge so laut
 * @param {() => boolean} actions.moving der Schalter „Bewegung“
 * @param {(office: string) => void} actions.touched hier steht vielleicht etwas anderes, als das Regal weiß
 * @param {(office: string, words: string, files: File[]) => void} actions.ask legt der Leitung eine Nachricht hin
 * @param {(office: string, place: object) => void} actions.toBoard siehe `aboutPart`
 */
export function mediaView(panel, { server, close, copy, bring, ground, loud, moving, touched, ask, toBoard }) {
  const { head, body, show } = frame(panel, () => text("media.title"), close);
  let office = null;
  let now = "";
  /** Was der Server kennt; `null`, bis es da ist. */
  let facts = null;
  let unread = "";
  let wish = { group: null, words: "", kind: "alles", sort: "name", news: null };
  let most = MORE;
  /** Welche Kachel `Tab` erreicht, und welcher Eintrag groß zu sehen ist. */
  let [reached, opened] = [null, null];
  /** Ein Klick auf die Fensterbank will diesen Eintrag sehen, sobald die Liste da ist. */
  let wanted = null;
  /** Ob statt der Übersicht „Aufräumen“ zu sehen ist. */
  let tidying = false;
  /** Dieser Klang wird vom Aufräumen aus angehört: Zu sehen ist die Übersicht, und danach geht es dorthin zurück. */
  let heard = null;
  /** Was er diesmal schon gesehen hat, mit seinem Stempel. Bis der Server es weiß, fragt niemand noch einmal. */
  const known = new Map();
  /** Ein Klick unter „Für dich“ will sehen, was neu ist, sobald die Liste da ist. */
  let showNews = false;
  /** Die Karte oder Frage, von der er kam; dorthin führt `Esc`. @type {{words: () => string, go: () => void} | null} */
  let origin = null;
  const homeward = button("", "quiet-button homeward", () => origin?.go());
  head.append(homeward);
  let turn = 0;
  let timer = 0;
  let written = "";
  /** Was sich bewegt, je Adresse des Vorschaubilds: Ändert sich das Sprite, ändert sich auch die. */
  const sprites = new Map();
  const tiles = tilePlayer(server.fetch);

  const groups = say(create("ul", "", "groups"), { label: "media.groups" });
  const order = arranging();
  const left = create("section", "", "left");
  const toTidy = say(button("", "choice", () => tidyUp(true)), { text: "tidying.title", title: "tidying.begin_hint" });
  left.append(groups, toTidy, order.root);

  const search = say(Object.assign(create("input"), { type: "search", autocomplete: "off", spellcheck: false }), { example: "media.search", label: "media.search" });
  const kinds = switchOf("media-kind", "media.kind", KINDS.map((kind) => [kind, KIND_NAMES[kind]]), (kind) => narrow({ kind }));
  kinds.set(wish.kind);
  const sort = say(create("select"), { label: "media.sort" });
  for (const each of SORTS) sort.append(say(Object.assign(create("option"), { value: each }), { text: SORT_NAMES[each] }));
  const found = create("p", "", "hint found");
  found.setAttribute("role", "status");
  const fresh = button("", "choice", () => narrow({ news: wish.news ? null : new Set(newOnes(facts).map(({ id }) => id)) }));
  const allSeen = sayingButton("news.all_seen", "quiet-button", () => once(allSeen, () => saw(newOnes(facts))));
  const tools = create("div", "", "tools");
  tools.append(search, kinds.root, sort, fresh, allSeen, found);
  const lacks = create("p", "", "hint lacks");
  lacks.setAttribute("role", "status");
  const none = create("div", "", "nothing-here");
  none.append(create("p"), create("ul"));
  const roll = create("div", "", "roll");
  const right = create("section", "", "right");
  const sounds = listeningPart({ server, copy, loud, moving, judged, toBoard, changed: () => followSound() });
  right.append(tools, lacks, none, roll, sounds.root);
  const all = create("div", "", "all");
  all.append(left, right, sounds.side);
  const single = viewer({ server, copy, ground, back, step: (by) => open(beside(toLookAt(inOrder()), opened, by)?.id ?? null), open: reveal, moving, judged, toBoard });
  const tidy = tidyingPart({ server, back: () => tidyUp(false), open: reveal, ask });
  const letters = outbox({ server, copy, bring, changed: judged });
  body.append(letters.root, all, tidy.root, single.root);

  /** Geladen wird nur, was zu sehen ist. Rollt der Nutzer weiter, bevor ein Bild da ist, braucht er es nicht mehr. */
  const sight = new IntersectionObserver((seen) => {
    for (const { target, isIntersecting } of seen) {
      target.near = isIntersecting;
      fetchPicture(target);
    }
  }, { root: roll, rootMargin: "200px 0px" });

  function fetchPicture(thumb) {
    const image = thumb.firstChild;
    if (thumb.near && thumb.address && image.getAttribute("src") !== thumb.address) {
      thumb.classList.remove("ready", "broken");
      image.src = thumb.address;
      learn(thumb);
    } else if (!thumb.near && image.hasAttribute("src") && !image.complete) image.removeAttribute("src");
  }

  /** Ob sich ein Sprite bewegt, weiß erst der, der seine JSON liest. Gefragt wird nur für Kacheln, die zu sehen sind. */
  async function learn(thumb) {
    const { address, entry } = thumb;
    if (!entry.beschreibung) return;
    if (!sprites.has(address)) sprites.set(address, mediaSprite(server, office.id, entry.id).then(({ answer }) => answer));
    const sprite = await sprites.get(address);
    // Ohne Antwort fragt die Kachel noch einmal, wenn die Maus wieder darauf steht.
    if (!sprite) sprites.delete(address);
    if (!sprite || thumb.address !== address) return;
    thumb.sprite = sprite;
    thumb.classList.toggle("moves", movements(sprite).length > 0);
  }

  /** Ein Urteil ist gemerkt oder hinausgegangen: Was jetzt gilt, sagt der Server. */
  function judged() {
    return refresh(facts?.stand);
  }

  /** Der Nutzer hat diese Einträge vor sich gehabt. Klappt es nicht, bleibt die Marke, und beim nächsten Mal geht es wieder. */
  async function saw(entries) {
    const news = entries.filter(({ id, neu, stempel }) => neu && known.get(id) !== stempel);
    if (!news.length) return;
    for (const { id, stempel } of news) known.set(id, stempel);
    const { trouble } = await sawMedia(server, office.id, stampsOf(news));
    if (trouble) for (const { id } of news) known.delete(id);
    else await judged();
  }

  const seen = () => overview(facts, wish);
  const inOrder = () => seen().sections.flatMap(({ entries }) => entries);
  const listening = () => wish.kind === "klang" && !(tidying && !heard);

  function narrow(change) {
    wish = { ...wish, ...change };
    most = MORE;
    roll.scrollTop = 0;
    render();
  }

  /** Hebt einen Filter auf, der alles verdeckt. Sein Knopf verschwindet damit, also bekommt das Erste, was jetzt zu sehen ist, den Fokus. */
  function widenBy(lift) {
    narrow(lift);
    search.value = wish.words;
    kinds.set(wish.kind);
    (roll.querySelector('button[tabindex="0"]') ?? panel).focus({ preventScroll: true });
  }

  function wayOut() {
    const line = create("li");
    line.append(create("span"), button("", "choice", () => widenBy(line.lift)));
    return line;
  }

  /** Warum nichts zu sehen ist, und wie es weitergeht. */
  function explain(empty, anything) {
    none.hidden = !empty;
    const ways = empty ? waysOut(facts, wish) : [];
    const noNews = empty && wish.news && !overview(facts, { ...wish, group: null, words: "", kind: "alles" }).count;
    write(none.children[0], empty ? text(!anything ? "media.empty" : noNews ? "news.none" : "media.no_match") : "");
    none.children[1].hidden = !ways.length;
    keyed(none.children[1], ways, wayOut, (line, { id, lift, contents }) => {
      line.lift = lift;
      write(line.children[0], text(wish.group ? "media.in_group" : "media.in_all_groups", { contents }));
      write(line.children[1], text(WAY_NAMES[id]));
    });
  }

  search.addEventListener("input", () => narrow({ words: search.value }));
  sort.addEventListener("change", () => narrow({ sort: sort.value }));
  roll.addEventListener("scroll", grow, { passive: true });

  function grow() {
    if (roll.scrollHeight - roll.scrollTop - roll.clientHeight > NEAR_THE_END || most >= inOrder().length) return;
    most += MORE;
    render();
  }

  function groupRow({ id }) {
    const line = create("li");
    const press = button("", "group", () => {
      order.settle();
      narrow({ group: id || null });
    });
    press.append(create("strong"), create("span"));
    line.append(press);
    return line;
  }

  function sectionOf() {
    const section = create("section");
    const head = create("h3");
    head.append(create("span"), create("span", "", "how-many"));
    section.append(head, create("ul", "", "things"));
    return section;
  }

  function thingOf({ id }) {
    const line = create("li");
    const press = button("", "thing", () => open(id));
    press.addEventListener("focus", () => reach(id));
    const thumb = create("span", "", "thumb");
    const image = Object.assign(create("img"), { alt: "", draggable: false });
    image.addEventListener("load", () => thumb.classList.add("ready"));
    image.addEventListener("error", () => thumb.classList.add("broken"));
    thumb.append(image, create("span", "", "moving-mark"), create("span", "", "news-mark"));
    press.addEventListener("pointerenter", () => {
      if (!thumb.sprite) learn(thumb);
      else if (moving()) tiles.enter(thumb, office.id, thumb.entry, thumb.sprite);
    });
    press.addEventListener("pointerleave", tiles.leave);
    press.append(thumb, create("strong"), create("span", "", "note"));
    line.append(press);
    sight.observe(thumb);
    return line;
  }

  function showThing(line, entry) {
    const [press] = line.children;
    const [thumb, name, about] = press.children;
    press.dataset.entry = entry.id;
    press.tabIndex = entry.id === reached ? 0 : -1;
    press.title = [entry.ordner, entry.name].filter(Boolean).join("/");
    write(name, entry.name);
    write(about, note(entry));
    about.classList.toggle("judged", Boolean(entry.urteil));
    write(thumb.children[2], newsName(entry));
    thumb.dataset.kind = entry.art;
    const address = hasPicture(entry) ? entryPreview(office.id, entry) : null;
    thumb.entry = entry;
    // Auch bei derselben Adresse: Vielleicht bewegt sich nur eine hintere Variante. Bei einem Sprite sagt es erst seine JSON (`learn`).
    if (!entry.beschreibung || thumb.address !== address) thumb.classList.toggle("moves", entry.art === "film" && address !== null);
    if (thumb.address === address) return;
    thumb.address = address;
    thumb.sprite = null;
    thumb.children[1].title = text("sprite.moves");
    fetchPicture(thumb);
  }

  /** Ein anderer Klang ist dran, oder er beginnt oder endet: Das sieht man seiner Zeile an. */
  function followSound() {
    reached = sounds.current ?? reached;
    if (sounds.current) saw(inOrder().filter(({ id }) => id === sounds.current));
    for (const line of roll.querySelectorAll(".sound")) sounds.showRow(line, line.entry, line.entry.id === reached);
  }

  /** Bringt die Zeile des gewählten Klangs ins Bild. Beim ersten Mal gibt es sie vielleicht noch nicht. */
  function toSound() {
    const at = inOrder().findIndex(({ id }) => id === sounds.current);
    if (at >= most) {
      most = at + MORE;
      render();
    }
    const name = roll.querySelector('.sound-name[aria-current="true"]');
    name?.focus({ preventScroll: true });
    name?.scrollIntoView({ block: "nearest" });
  }

  function reach(id) {
    if (id === reached) return;
    for (const press of roll.querySelectorAll(".thing")) press.tabIndex = press.dataset.entry === id ? 0 : -1;
    reached = id;
  }

  const tile = (id) => [...roll.querySelectorAll(".thing")].find((press) => press.dataset.entry === id);

  roll.addEventListener("keydown", (event) => {
    if (!/^(Arrow(Left|Right|Up|Down)|Home|End)$/.test(event.key) || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return;
    const things = [...roll.querySelectorAll(".thing")];
    const at = things.indexOf(event.target.closest(".thing"));
    if (at < 0) return;
    event.preventDefault();
    const next = things[neighbour(things.map((each) => each.getBoundingClientRect()), at, event.key)];
    next.focus({ preventScroll: true });
    next.scrollIntoView({ block: "nearest" });
  });

  panel.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey) return;
    if (listening() && facts && sounds.press(event)) {
      event.preventDefault();
      return event.key === " " ? undefined : toSound();
    }
    if (!opened) {
      if (!(tidying || origin) || event.key !== "Escape") return;
      event.preventDefault();
      if (origin) return origin.go();
      return heard ? toFindings() : tidyUp(false);
    }
    if (!single.press(event)) {
      if (event.key !== "Escape") return;
      if (origin) origin.go();
      else back();
    }
    event.preventDefault();
  });

  function open(id) {
    const entry = id && inOrder().find((each) => each.id === id);
    if (!entry) return;
    if (entry.art === "klang") {
      // Klänge hört man in ihrer Liste. Der Klick darauf war der Wunsch, ihn zu hören.
      if (tidying) heard = { id, wish };
      kinds.set("klang");
      narrow({ kind: "klang" });
      sounds.start(entry);
      return toSound();
    }
    const fresh = opened === null;
    opened = reached = id;
    tiles.leave();
    render();
    if (fresh) single.focus();
  }

  function tidyUp(wanted) {
    // Wer von dort nur zum Anhören kam, will zurück und nicht noch einmal suchen lassen.
    if (heard) return toFindings();
    tidying = wanted;
    tiles.leave();
    render();
    if (wanted) return tidy.begin();
    toTidy.focus({ preventScroll: true });
  }

  /** Vom Klang zurück zum Aufräumen. Die Übersicht dahinter zeigt wieder, was sie vorher zeigte. */
  function toFindings() {
    const { id } = heard;
    [wish, heard] = [heard.wish, null];
    search.value = wish.words;
    kinds.set(wish.kind);
    render();
    tidy.returnTo(id);
  }

  /** Auch, wenn die Übersicht ihn gerade nicht zeigt. */
  function reveal(id) {
    if (!inOrder().some((each) => each.id === id)) widen();
    open(id);
  }

  function widen(kind = "alles") {
    wish = { ...wish, group: null, words: "", kind, news: null };
    search.value = "";
    kinds.set(wish.kind);
  }

  /** Zurück zur Übersicht, zu dem, was zuletzt groß zu sehen war. */
  function back() {
    const last = opened;
    [opened, origin] = [null, null];
    if (tidying) {
      render();
      return tidy.returnTo(last);
    }
    const at = inOrder().findIndex(({ id }) => id === last);
    if (at >= most) most = at + MORE;
    render();
    const press = tile(last);
    if (!press) return panel.focus({ preventScroll: true });
    press.focus({ preventScroll: true });
    press.scrollIntoView({ block: "nearest" });
  }

  function render() {
    homeward.hidden = !origin;
    if (origin) write(homeward, origin.words());
    all.hidden = tidy.root.hidden = single.root.hidden = letters.root.hidden = true;
    if (!facts) return sounds.leave();
    const known = facts.gruppen.some(({ id }) => id === wish.group);
    if (!known) wish.group = null;
    const { groups: shelves, count, sections } = seen();
    const entries = sections.flatMap((section) => section.entries);
    const pictures = toLookAt(entries);
    const at = pictures.findIndex(({ id }) => id === opened);
    if (opened && at < 0) opened = null;
    // Wer beim Anhören eine andere Art wählt, ist mit dem Aufräumen fertig.
    if (heard && !listening()) [tidying, heard] = [false, null];
    const finding = tidying && !heard;
    all.hidden = opened !== null || finding;
    tidy.root.hidden = opened !== null || !finding;
    if (tidying) tidy.show(office, facts);
    single.root.hidden = opened === null;
    if (opened) {
      single.show(office, pictures[at], { number: at + 1, count: pictures.length, now, groups: facts.gruppen });
      saw([pictures[at]]);
    } else single.leave();
    // Beim Aufräumen gilt dessen Knopf.
    if (opened || !finding) letters.show(office, facts);
    const news = newOnes(facts).length;
    write(fresh, text("news.filter", { count: news }));
    fresh.setAttribute("aria-pressed", String(wish.news !== null));
    fresh.disabled = !news && !wish.news;
    allSeen.hidden = !wish.news || !news;
    keyed(groups, [{ id: "", name: text("media.all"), count }, ...shelves], groupRow, (line, { id, name, count: many }) => {
      const [press] = line.children;
      write(press.children[0], name);
      write(press.children[1], number(many));
      press.classList.toggle("empty", !many);
      if (id === (wish.group ?? "")) press.setAttribute("aria-current", "true");
      else press.removeAttribute("aria-current");
    });
    order.show();
    const rows = wish.kind === "klang";
    if (listening()) sounds.show(office, entries, { now, groups: facts.gruppen });
    else sounds.leave();
    // Findet die Suche nichts, spielt der gewählte weiter, und der gemerkte bleibt gemerkt.
    const player = listening() && (entries.length > 0 || sounds.current !== null);
    all.classList.toggle("listening", player);
    sounds.root.hidden = !player;
    if (!entries.some(({ id }) => id === reached)) reached = entries[0]?.id ?? null;
    keyed(roll, first(sections, most), sectionOf, (section, { id, name, entries: some }) => {
      const [head, list] = section.children;
      write(head.children[0], name);
      write(head.children[1], number(sections.find((each) => each.id === id).entries.length));
      list.className = rows ? "sounds" : "things";
      if (rows) keyed(list, some, sounds.rowOf, (line, entry) => sounds.showRow(line, entry, entry.id === reached));
      else keyed(list, some, thingOf, showThing);
    });
    const anything = facts.gruppen.some(({ eintraege }) => eintraege.length);
    tools.hidden = toTidy.hidden = !anything;
    write(found, text("media.found", { count: entries.length }));
    explain(!entries.length, anything);
    const gone = facts.fehlt.map(({ name }) => text("media.missing", { name }));
    write(lacks, [unread && text("media.stale", { why: unread }), facts.vollstaendig ? "" : text("media.incomplete"), ...gone].filter(Boolean).join(" "));
    // Passt noch mehr ins Bild, kommt es gleich dazu.
    if (!all.hidden && entries.length > most) requestAnimationFrame(grow);
  }

  /** Was der Nutzer an der Mediathek ordnet: Am Projekt ändert sich nichts. */
  function arranging() {
    const root = create("details", "", "order");
    const name = say(Object.assign(create("input"), { type: "text", maxLength: 80, autocomplete: "off", spellcheck: false }), { label: "media.group_name" });
    const naming = create("form", "", "own");
    naming.append(name, say(create("button", "", "choice"), { text: "media.rename" }));
    const hide = sayingButton("media.hide", "choice", () => once(hide, () => tell(hideGroup(server, office.id, wish.group))));
    const remove = sayingButton("media.remove", "choice", () => once(remove, () => tell(removeGroup(server, office.id, wish.group))));
    const chosen = create("div", "", "chosen");
    chosen.append(naming, hide, remove);
    const pickOne = say(create("p", "", "hint"), { text: "media.pick_group" });
    const hiddenTitle = say(create("h3"), { text: "media.hidden" });
    const hidden = create("ul", "", "hidden-groups");
    const dialog = sayingButton("media.add_folder", "choice", () => once(dialog, fromDialog));
    const path = say(Object.assign(create("input"), { type: "text", required: true, autocomplete: "off", spellcheck: false }), { example: "media.folder_example", label: "media.folder_path" });
    const adding = create("form", "", "own");
    adding.append(path, say(create("button", "", "choice"), { text: "media.add" }));
    const said = create("p", "", "said");
    said.setAttribute("role", "status");
    root.append(say(create("summary"), { text: "media.arrange" }), say(create("p", "", "hint"), { text: "media.arrange_hint" }), pickOne, chosen, hiddenTitle, hidden, say(create("h3"), { text: "media.more_folders" }), dialog, adding, said);
    /** Für welche Gruppe der Name im Feld steht. */
    let named = null;

    /** @returns ob es geklappt hat */
    async function tell(work) {
      const here = office.id;
      const { trouble } = await work;
      if (here !== office?.id) return false;
      write(said, trouble ?? "");
      said.classList.toggle("trouble", Boolean(trouble));
      if (trouble) return false;
      named = null;
      touched(here);
      // Der Server liest seine Einstellungen erst nach dem Speichern neu.
      await soon(400);
      await refresh();
      if (!panel.contains(document.activeElement)) panel.focus({ preventScroll: true });
      return true;
    }

    async function fromDialog() {
      const { answer, trouble } = await chooseFolder(server);
      if (trouble) await tell({ trouble });
      else if (answer?.ordner) await tell(addMediaFolder(server, office.id, answer.ordner));
    }

    root.addEventListener("toggle", async () => {
      if (root.open) dialog.hidden = !(await folders(server)).dialog;
    });
    naming.addEventListener("submit", (event) => {
      event.preventDefault();
      tell(renameGroup(server, office.id, wish.group, name.value));
    });
    adding.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (await tell(addMediaFolder(server, office.id, path.value))) path.value = "";
    });

    return {
      root,
      settle() {
        write(said, "");
        said.classList.remove("trouble");
      },
      show() {
        const group = facts.gruppen.find(({ id }) => id === wish.group);
        chosen.hidden = !group;
        pickOne.hidden = Boolean(group) || !facts.gruppen.length;
        if (group && named !== group.id) name.value = group.name;
        named = group?.id ?? null;
        remove.hidden = !group?.dazu;
        const away = [...facts.ausgeblendet.map((each) => ({ ...each, missing: false })), ...facts.fehlt.map((each) => ({ ...each, missing: true }))];
        hiddenTitle.hidden = hidden.hidden = !away.length;
        keyed(hidden, away, ({ id }) => {
          const line = create("li");
          const press = button("", "quiet-button", () => once(press, () => tell(press.missing ? removeGroup(server, office.id, id) : showGroup(server, office.id, id))));
          line.append(create("span"), press);
          return line;
        }, (line, each) => {
          const [words, press] = line.children;
          write(words, each.name);
          words.title = each.ordner;
          press.missing = each.missing;
          write(press, text(each.missing ? "media.remove" : "media.show_again"));
          press.setAttribute("aria-label", text(each.missing ? "media.remove_named" : "media.show_named", { name: each.name }));
        });
      },
    };
  }

  /** Nur die letzte Antwort zählt. @param {string | null} mark was die Seite schon hat; ohne liest das Büro alles neu */
  async function refresh(mark = null) {
    if (!office) return;
    clearTimeout(timer);
    const [mine, here] = [++turn, office];
    const { answer, trouble } = await library(server, here.id, mark);
    if (mine !== turn) return;
    if (answer) {
      facts = answer;
      touched(here.id);
    }
    unread = trouble ?? "";
    if (showNews && facts) {
      showNews = false;
      wish.news = new Set(newOnes(facts).map(({ id }) => id));
    }
    present();
    if (wanted && facts) {
      const id = wanted;
      wanted = null;
      open(id);
    }
    follow();
  }

  function follow() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      // Ist sie zu oder das Fenster verdeckt, fragt niemand.
      if (panel.hidden) return;
      if (document.visibilityState === "visible") refresh(facts?.stand);
      else follow();
    }, ASKS_EVERY);
  }

  function present() {
    const why = !office ? text("view.no_office") : facts ? "" : unread || text("media.reading");
    show({ zeit: now, quellen: [] }, office, why);
    render();
  }

  return {
    /** Beim Öffnen: Hier fängt jeder Besuch frisch an. */
    open() {
      opened = null;
      [tidying, heard] = [false, null];
      written = "";
      known.clear();
      refresh();
    },
    /** Beim Schließen: Niemand fragt weiter, und ein großes Bild behält keinen Speicher. */
    leave() {
      clearTimeout(timer);
      turn += 1;
      opened = wanted = origin = null;
      wish.news = null;
      letters.leave();
      sprites.clear();
      tiles.leave();
      single.leave();
      sounds.leave();
    },
    /** Zeigt gleich diesen Eintrag groß oder alles von dieser Art; beides `null` für die Übersicht. @param {string | null} entry @param {string | null} [kind] @param {boolean} [news] nur, was neu ist @param {object | null} [from] wohin `Esc` zurückführt */
    aim(entry, kind = null, news = false, from = null) {
      wanted = entry;
      origin = from;
      showNews = news;
      if (entry || kind || news) widen(kind ?? "alles");
    },
    /** Der Schalter „Bewegung“ steht jetzt so. */
    setMoving(on) {
      sounds.setMoving(on);
      if (on) return;
      tiles.leave();
      single.still();
    },
    show(state, { office: next }) {
      now = state.zeit;
      const moved = next?.id !== office?.id;
      office = next;
      if (moved) {
        [facts, opened, unread, tidying, heard] = [null, null, "", false, null];
        wish = { ...wish, group: null, words: "", news: null };
        search.value = "";
        known.clear();
        refresh();
      }
      // Der Stand kommt zweimal je Sekunde, die Liste ändert er nicht.
      const lead = office && leaderOf(office);
      const key = JSON.stringify([office?.id, office?.name, lead?.id, lead?.steuerbar, language()]);
      if (key === written) return;
      written = key;
      present();
    },
    focus: () => panel.focus({ preventScroll: true }),
    setVolume(percent) {
      sounds.setVolume(percent);
      single.setVolume(percent);
    },
  };
}

/** Einzeln ansehen lässt sich alles außer Klängen. */
const toLookAt = (entries) => entries.filter(({ art }) => art !== "klang");

const soon = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

const KIND_NAMES = { alles: "media.kind_all", bild: "media.kind_pictures", klang: "media.kind_sounds", film: "media.kind_films" };
const WAY_NAMES = { kind: "media.lift_kind", words: "media.lift_words", news: "media.lift_news", all: "media.lift_all" };
const SORT_NAMES = { name: "media.sort_name", neueste: "media.sort_newest", groesste: "media.sort_largest" };
