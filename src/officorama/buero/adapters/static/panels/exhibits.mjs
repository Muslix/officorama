// Kacheln unter einem Text am Board (Spec 3.9): Ein Klick spielt Film oder Klang gleich dort ab oder zeigt das Bild größer. Auf der ganzen Seite läuft immer
// nur eine davon; Abspielen und Anhalten kommen aus `film.mjs`.

import { exhibitStanding, joinExhibit } from "../actions.mjs";
import { button, create, keyed, once, write } from "../dom.mjs";
import { exhibitAddress, exhibitPreview, inShort, remarkOn } from "../exhibits.mjs";
import { clock, mayMove } from "../film.mjs";
import { loudness } from "../player.mjs";
import { text } from "../texts.mjs";
import { filmPart } from "./film.mjs";

/** So viele Vorschaubilder stehen klein nebeneinander. */
const PEEKS = 3;

/**
 * @param {object} world
 * @param {{fetch: typeof fetch, token: string}} world.server
 * @param {() => boolean} world.moving der Schalter „Bewegung“
 * @param {(office: string, entry: string, press: HTMLElement) => void} world.toLibrary zeigt den Eintrag in der Mediathek; zurück geht es zu `press`
 * @param {(office: string) => void} world.touched in der Mediathek dieses Büros steht jetzt mehr
 * @param {(office: string) => Promise<unknown>} world.refresh liest das Board neu
 * @param {(office: string, question: object, file: string) => void} world.openQuestion öffnet eine Frage mit dieser Datei
 */
export function exhibitStage({ server, moving, toLibrary, touched, refresh, openQuestion }) {
  /** Die Kachel, die gerade offen ist. */
  let open = null;
  const tiles = new Set();
  /** Was die Mediathek über eine Datei weiß, je Büro. */
  const standings = new Map();
  const film = filmPart({ fetch: server.fetch, moving, focus: () => open?.focus(), drawn: () => {}, name: "exhibit-speed" });
  const sound = soundPart();

  const standingOf = (office, { id, geaendert }) => {
    if (!standings.has(office)) standings.set(office, new Map());
    const [mine, key] = [standings.get(office), `${id} ${geaendert}`];
    if (!mine.has(key)) {
      const asking = exhibitStanding(server, office, id);
      mine.set(key, asking);
      // Ohne Antwort fragt der nächste, der es wissen will, noch einmal.
      asking.then(({ answer }) => !answer && mine.get(key) === asking && mine.delete(key));
    }
    return mine.get(key);
  };

  /** In der Mediathek dieses Büros steht jetzt vielleicht anderes: Dann gilt nichts mehr davon. */
  function forget(office) {
    standings.delete(office);
    for (const tile of tiles) tile.ask();
  }

  function leave() {
    film.leave();
    sound.leave();
    const before = open;
    open = null;
    before?.closed();
  }

  /** Was nicht mehr zu sehen ist, soll auch nicht weiterspielen. */
  function settle() {
    for (const tile of tiles) if (!tile.root.isConnected) tiles.delete(tile);
    if (open && !open.root.checkVisibility()) leave();
  }

  /** @param {(office: string) => Promise<unknown>} reread liest den Text neu, der die Datei nennt */
  function tileOf(reread) {
    let [office, exhibit, standing, asked] = ["", null, null, ""];
    /** Wie sie zuletzt im Text stand. Gezeichnet wird zweimal je Sekunde, gelesen selten. */
    let read = null;
    let turn = 0;
    const root = create("div", "", "exhibit");
    root.role = "listitem";
    const thumb = thumbOf();
    const press = button("", "exhibit-press", () => (open === tile ? leave() : begin(true)));
    const words = create("span", "", "called");
    words.append(create("strong"), create("span", "", "hint"), create("span", "", "remark"));
    press.append(thumb.root, words);
    const screen = create("div", "", "screen");
    screen.tabIndex = 0;
    screen.role = "group";
    const place = button("", "choice", () => once(place, async () => {
      if (standing?.eintrag) return toLibrary(office, standing.eintrag, place);
      if ((await lookAgain()).gone) return lose();
      const { answer, trouble } = await joinExhibit(server, office, exhibit.id);
      tell(trouble ?? text("exhibits.joined"), trouble !== null);
      if (!answer) return;
      touched(office);
      forget(office);
    }));
    const said = create("p", "", "said");
    said.setAttribute("role", "status");
    root.append(press, screen, place, said);

    const tile = {
      root,
      focus: () => screen.focus({ preventScroll: true }),
      closed() {
        turn += 1;
        render();
        screen.replaceChildren();
      },
      show(here, next) {
        const another = office !== here || exhibit?.id !== next.id;
        tiles.add(tile);
        // Was sich beim Klick zeigte, gilt, bis der Text neu gelesen ist. Auch wer keine Antwort bekam, fragt erst dann wieder.
        if (!another && read === next) return render();
        read = next;
        // Beim Abspielen hat sich vielleicht schon gezeigt, dass sie neuer ist als das, was das Board zuletzt wusste. Von einer gelöschten kennt es keine Zeit.
        if (another || next.fehlt || exhibit.geaendert <= next.geaendert) exhibit = next;
        office = here;
        // Was es nicht mehr gibt, ließe sich auch nicht mehr zuklappen.
        if (exhibit.fehlt && open === tile) leave();
        render();
        tile.ask();
      },
      async ask() {
        if (exhibit.fehlt) return;
        const wanted = standingOf(office, exhibit);
        if (asked === wanted) return;
        asked = wanted;
        const { answer } = await wanted;
        if (asked !== wanted) return;
        standing = answer;
        render();
      },
      begin,
      press,
    };

    /** Wie es gerade um sie steht. Nach einem Neustart kennt der Server ihre Kennung erst wieder, wenn er den Text gelesen hat, der sie nennt. */
    async function lookAgain() {
      const first = await exhibitStanding(server, office, exhibit.id);
      if (!first.gone) return first;
      await reread(office);
      return exhibitStanding(server, office, exhibit.id);
    }

    function lose() {
      exhibit = { ...exhibit, fehlt: true };
      render();
    }

    /** @param {boolean} wanted ob der Nutzer sie abspielen will und nicht nur hingeführt wurde */
    async function begin(wanted) {
      leave();
      open = tile;
      const mine = ++turn;
      tell("");
      render();
      // Seit das Board gelesen wurde, kann sie neu entstanden oder gelöscht sein.
      const { answer, gone } = await lookAgain();
      if (mine !== turn) return;
      if (gone) {
        lose();
        return leave();
      }
      if (answer && answer.geaendert !== exhibit.geaendert) exhibit = { ...exhibit, geaendert: answer.geaendert, neuer: true };
      // Kannte der Server sie vorher nicht, fehlt noch der Knopf zur Mediathek.
      tile.ask();
      const address = exhibitAddress(office, exhibit);
      if (exhibit.art === "klang") {
        screen.replaceChildren(sound.root);
        sound.show(address, () => tell(text("exhibits.unplayable"), true));
        if (wanted) sound.toggle(true);
      // Auch ein PNG: Hier geht es nur um dieses eine, da lohnt es sich, hineinzusehen.
      } else if ((exhibit.art === "film" || mayMove(exhibit, { art: "film" })) && (await film.show(address, exhibit.art === "film"))) {
        if (mine !== turn) return;
        film.reel.node.setAttribute("aria-label", exhibit.name);
        screen.replaceChildren(film.reel.node, film.below);
        if (wanted) film.reel.toggle(true);
      } else if (mine !== turn) return;
      else if (exhibit.art === "film") {
        leave();
        tell(text("exhibits.unplayable"), true);
      } else {
        const picture = Object.assign(create("img"), { src: address, alt: exhibit.name });
        screen.replaceChildren(picture);
        // Erst dann steht fest, wie hoch es ist. Lässt es sich nicht zeichnen, bleibt sein Name.
        await picture.decode().catch(() => {});
        if (mine !== turn) return;
      }
      root.scrollIntoView({ block: "nearest" });
      render();
    }

    screen.addEventListener("keydown", (event) => {
      if (event.ctrlKey || event.altKey || event.metaKey || event.defaultPrevented) return;
      const done = exhibit.art === "klang" ? event.key === " " && !event.target.matches("button") && sound.toggle() : film.press(event);
      if (done) event.preventDefault();
    });

    function tell(words, trouble = false) {
      write(said, words);
      said.classList.toggle("trouble", trouble);
    }

    function render() {
      const shown = open === tile;
      const plays = exhibit.art !== "bild" || mayMove(exhibit, exhibit);
      root.classList.toggle("shown", shown);
      root.classList.toggle("gone", exhibit.fehlt);
      thumb.show(office, exhibit);
      write(words.children[0], exhibit.name);
      write(words.children[1], exhibit.fehlt ? "" : text(shown ? "exhibits.close" : plays ? "exhibits.play" : "exhibits.enlarge"));
      write(words.children[2], remarkOn(exhibit));
      press.title = exhibit.geschrieben[0] ?? exhibit.name;
      press.disabled = exhibit.fehlt;
      press.setAttribute("aria-expanded", String(shown));
      screen.hidden = !shown;
      screen.setAttribute("aria-label", exhibit.name);
      place.hidden = exhibit.fehlt || !(standing?.eintrag || standing?.aufnehmen);
      write(place, text(standing?.eintrag ? "exhibits.to_library" : "exhibits.join"));
      place.setAttribute("aria-label", text(standing?.eintrag ? "exhibits.to_library_named" : "exhibits.join_named", { name: exhibit.name }));
    }
    return tile;
  }

  return {
    /** Die Kacheln unter einem Text. @param {(office: string) => Promise<unknown>} [reread] liest ihn neu; ohne steht er an einer offenen Frage und kommt mit dem Board */
    part(reread = refresh) {
      const root = create("div", "", "exhibits");
      root.role = "list";
      const mine = new Map();
      return {
        root,
        /** @param {string} office @param {import("../exhibits.mjs").Exhibit[]} [media] */
        show(office, media = []) {
          root.hidden = !media.length;
          keyed(root, media, ({ id }) => {
            const tile = tileOf(reread);
            mine.set(id, tile);
            return tile.root;
          }, (_, each) => mine.get(each.id).show(office, each));
          for (const [id, tile] of mine) if (!tile.root.isConnected && !root.contains(tile.root)) mine.delete(id);
        },
        /** Zeigt diese Datei offen, ohne dass sie laut losspielt. @returns {boolean} ob sie hier steht */
        reveal(file) {
          const tile = mine.get(file);
          if (!tile) return false;
          tile.begin(false);
          tile.press.focus({ preventScroll: true });
          tile.root.scrollIntoView({ block: "nearest" });
          return true;
        },
      };
    },
    /** Klein, wo für mehr kein Platz ist: Ein Klick öffnet die Frage. */
    peek() {
      let [office, question] = ["", null];
      const pictures = Array.from({ length: PEEKS }, thumbOf);
      const name = create("span", "", "called");
      const root = button("", "peek", () => openQuestion(office, question, question.medien[0].id));
      root.append(...pictures.map((each) => each.root), name);
      return {
        root,
        /** @param {object | null} asked */
        show(here, asked) {
          const media = asked?.medien ?? [];
          root.hidden = !media.length;
          if (!media.length) return;
          [office, question] = [here, asked];
          pictures.forEach((each, index) => {
            each.root.hidden = !media[index];
            if (media[index]) each.show(here, media[index]);
          });
          write(name, inShort(media));
          root.title = text("exhibits.open_question");
          root.setAttribute("aria-label", text("exhibits.open_question_with", { names: inShort(media) }));
        },
      };
    },
    forget,
    leave,
    settle,
    /** Der Schalter „Bewegung“ steht jetzt so. */
    setMoving: (on) => on || film.still(),
    setVolume(percent) {
      film.setVolume(percent);
      sound.setVolume(percent);
    },
  };
}

/** Das Vorschaubild, sonst das Zeichen der Art. Von einem Film ist sein erstes Bild zu sehen. */
function thumbOf() {
  const root = create("span", "", "thumb");
  const mark = create("span", "", "moving-mark");
  root.append(mark);
  let [address, node] = ["", null];
  return {
    root,
    show(office, exhibit) {
      root.dataset.kind = exhibit.art;
      root.classList.toggle("moves", !exhibit.fehlt && (exhibit.art === "film" || mayMove(exhibit, exhibit)));
      const next = exhibit.fehlt || exhibit.art === "klang" ? "" : exhibit.art === "film" ? exhibitAddress(office, exhibit) : exhibitPreview(office, exhibit);
      if (next === address) return;
      address = next;
      root.classList.remove("ready");
      node = !next ? null : exhibit.art === "film" ? Object.assign(create("video"), { preload: "metadata", muted: true, playsInline: true, tabIndex: -1 }) : Object.assign(create("img"), { alt: "", draggable: false, loading: "lazy" });
      root.replaceChildren(...(node ? [node] : []), mark);
      if (!node) return;
      node.addEventListener(exhibit.art === "film" ? "loadeddata" : "load", () => root.classList.add("ready"));
      node.src = next;
    },
  };
}

/** Ein Klang für sich: Er spielt, während er lädt, darum braucht es hier nicht den Abspieler der Mediathek. */
function soundPart() {
  const audio = Object.assign(new Audio(), { preload: "metadata" });
  let broken = () => {};
  const play = button("", "choice play", () => toggle());
  const line = Object.assign(create("input"), { type: "range", min: 0, step: 0.01 });
  const count = create("output", "", "frame");
  const root = create("div", "", "playing");
  root.append(play, line, count);
  const length = () => (Number.isFinite(audio.duration) ? audio.duration : 0);

  function toggle(wish = audio.paused) {
    if (wish) audio.play().catch(() => {});
    else audio.pause();
    return true;
  }

  function render() {
    write(play, text(audio.paused ? "sprite.play" : "sprite.pause"));
    line.setAttribute("aria-label", text("exhibits.line"));
    line.max = length();
    line.value = audio.currentTime;
    write(count, text("film.at", { at: clock(audio.currentTime), whole: clock(length()) }));
    line.setAttribute("aria-valuetext", count.textContent);
  }
  line.addEventListener("input", () => (audio.currentTime = Number(line.value)));
  for (const event of ["play", "pause", "ended", "timeupdate", "seeked", "loadedmetadata"]) audio.addEventListener(event, render);
  audio.addEventListener("error", () => audio.hasAttribute("src") && broken());

  return {
    root,
    show(address, failed) {
      broken = failed;
      audio.src = address;
      render();
    },
    toggle,
    setVolume: (percent) => (audio.volume = loudness(percent)),
    leave() {
      broken = () => {};
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
    },
  };
}
