// Ein Eintrag der Mediathek für sich: links groß, mit Zoom und Verschieben, rechts, was das Büro darüber weiß.

import { mediaSprite } from "../actions.mjs";
import { button, create, keyed, say, sayingButton, write } from "../dom.mjs";
import { mayMove } from "../film.mjs";
import { fitted, hasPicture, isDrawing, isVideo, liesAs, moved, namesItsSize, partName, pictureAddress, PIXELS_FROM, STEP, unexplained, zoomed } from "../media.mjs";
import { family } from "../scenes.mjs";
import { previews, usable } from "../sprites.mjs";
import { language, text } from "../texts.mjs";
import { aboutPart } from "./about.mjs";
import { comparingPart } from "./comparing.mjs";
import { filmPart } from "./film.mjs";
import { player } from "./player.mjs";
import { pictureOf, spotRing } from "./spot.mjs";
import { switchOf } from "./switch.mjs";

export const GROUNDS = ["schachbrett", "hell", "dunkel"];
const GROUND_NAMES = { schachbrett: "media.ground_checks", hell: "media.ground_light", dunkel: "media.ground_dark" };
/** So weit schiebt eine Pfeiltaste mit Umschalt, in Punkten. */
const NUDGE = 60;
/** Der Knopf für das zusammengesetzte Sprite, neben denen für seine Dateien. */
const WHOLE = "zusammen";
const NUDGES = { ArrowLeft: [NUDGE, 0], ArrowRight: [-NUDGE, 0], ArrowUp: [0, NUDGE], ArrowDown: [0, -NUDGE] };

/**
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {(words: string) => Promise<void>} actions.copy
 * @param {ReturnType<import("../choice.mjs").remembered>} actions.ground
 * @param {() => void} actions.back
 * @param {(by: 1 | -1) => void} actions.step zum nächsten oder vorigen Eintrag
 * @param {(entry: string) => void} actions.open zu diesem Eintrag
 * @param {() => Promise<void>} actions.judged siehe `aboutPart`
 * @param {(office: string, place: object) => void} actions.toBoard siehe `aboutPart`
 * @param {() => boolean} actions.moving ob sich von selbst etwas bewegen darf
 */
export function viewer({ server, copy, ground, back, step, open, moving, judged, toBoard }) {
  let [office, entry, file] = [null, null, null];
  let position = { number: 0, count: 0, now: "", groups: [] };
  /** Größe des Bildes in Pixeln, sobald es da ist, und wo es liegt. */
  let [size, place] = [null, null];
  /** Seine Maße, wenn nur der Browser sie kennt. Von einem SVG ohne eigene Größe kennt sie niemand. */
  let measures = null;
  /** Die Adresse der Datei, die für sich zu sehen ist oder gleich kommt. */
  let showing = "";
  /** Wo der Nutzer das Bild gerade festhält, auf der Seite. */
  let grip = null;
  /** Bei einem Sprite: wie es entsteht, sobald der Server es sagt, und wofür er gefragt ist. */
  let [sprite, built] = [null, ""];
  /** Ob das Zusammengesetzte zu sehen ist und nicht eine Datei daraus. */
  let together = false;
  /** Der Nutzer hat diese Datei selbst gewählt, mit `name` als Bogen: Dann bleibt sie stehen, auch wenn das Team neu rendert. @type {{name?: string} | null} */
  let picked = null;
  let building = 0;
  /** So groß war das Zusammengesetzte zuletzt. */
  let composedSize = null;
  /** Der Nutzer soll eine Stelle wählen: Dann bekommt `marking` sie. */
  let marking = null;
  /** Die Stelle, die er meint. */
  let spot = null;

  const head = create("div", "", "head");
  const name = create("h3");
  const where = create("p", "", "hint position");
  const [before, after] = [[-1, "media.before", "before"], [1, "media.after", "after"]].map(([by, label, kind]) => sayingButton({ label, title: label }, `turn ${kind}`, () => step(by)));
  /** Ruhe, Bau und Arbeit eines Gebäudes. */
  const tabs = say(create("ul", "", "tabs"), { label: "scene.tabs" });
  head.append(sayingButton("media.back", "quiet-button", back), name, tabs, before, where, after);

  const image = Object.assign(create("img"), { draggable: false });
  const lacks = create("p", "", "lacks");
  const field = create("div", "", "lying");
  field.tabIndex = 0;
  field.setAttribute("role", "group");
  const play = player({
    fetch: server.fetch,
    moving,
    area,
    resized,
    changed: assemble,
    whole: ({ name, ebenen }) => pick(fileOf(ebenen) ?? entry.dateien[0], name),
    failed() {
      choose(file);
      write(why, text("sprite.failed"));
    },
    groups: () => position.groups,
    focus: () => field.focus({ preventScroll: true }),
    drawn: () => encircle(),
  });
  const film = filmPart({
    fetch: server.fetch,
    moving,
    focus: () => field.focus({ preventScroll: true }),
    drawn: () => compare.follow(),
  });
  const compare = comparingPart({ server, play, reel: () => film.reel, focus: () => field.focus({ preventScroll: true }) });
  const ring = spotRing();
  field.append(image, ring.root, compare.today, lacks);
  compare.fields.append(field);
  /** Warum ein Bogen ganz zu sehen ist und nicht zusammengesetzt. */
  const why = create("p", "", "hint why");
  const [smaller, larger, fit, whole] = [
    ["media.smaller", () => zoom(1 / STEP)], ["media.larger", () => zoom(STEP)], ["media.fit", () => put(fitted(size, area()))], ["media.whole", () => zoom(1 / place.scale)],
  ].map(([key, act]) => sayingButton(key === "media.fit" || key === "media.whole" ? key : { label: key, title: key }, "choice", () => size && act()));
  smaller.classList.add("smaller");
  larger.classList.add("larger");
  const share = create("output", "", "share");
  const grounds = switchOf("media-ground", "media.ground", GROUNDS.map((each) => [each, GROUND_NAMES[each]]), (value) => {
    ground.set(value);
    lay();
  });
  const lay = () => {
    field.dataset.ground = compare.pane.dataset.ground = ground.value;
    grounds.set(ground.value);
  };
  const tools = create("div", "", "tools");
  tools.append(smaller, share, larger, fit, whole, grounds.root);
  const parts = say(create("ul", "", "parts"), { label: "media.parts" });
  const stage = create("section", "", "stage");
  stage.append(compare.fields, why, play.below, film.below, compare.root, tools, parts);

  const marker = {
    ask(found) {
      if (!size) return;
      play.still();
      film.still();
      marking = found;
      field.classList.add("marking");
      field.focus({ preventScroll: true });
    },
    stop: unmark,
    show(next) {
      spot = next;
      encircle();
    },
  };
  const about = aboutPart({ server, copy, judged, toBoard, marker });
  about.root.prepend(play.beside);
  const root = create("div", "", "single");
  root.append(head, stage, about.root);
  lay();

  function area() {
    return [field.clientWidth, field.clientHeight];
  }

  /** Was gerade auf der Fläche liegt. */
  const node = () => (together ? play.canvas : (film.reel?.node ?? image));

  function put(next) {
    place = next;
    const { scale, x, y } = place;
    const [wide, high] = area();
    Object.assign(node().style, { width: `${size[0] * scale}px`, height: `${size[1] * scale}px`, translate: `${(wide - size[0] * scale) / 2 + x}px ${(high - size[1] * scale) / 2 + y}px` });
    field.classList.toggle("pixels", scale >= PIXELS_FROM);
    field.classList.toggle("movable", size[0] * scale > wide || size[1] * scale > high);
    write(share, text("number.percent", { value: Math.round(scale * 100) }));
    compare.lay(size, place);
    encircle();
  }

  function unmark() {
    marking = null;
    field.classList.remove("marking");
  }

  /** Der Ring um die Stelle, wenn das zu sehen ist, worauf sie liegt. */
  function encircle() {
    const on = !spot || !size || !place ? null : together ? play.placeOf(spot) : spot.datei === file.id ? [spot.x + 0.5, spot.y + 0.5] : null;
    ring.show(on && on.map((value, axis) => (area()[axis] - size[axis] * place.scale) / 2 + [place.x, place.y][axis] + value * place.scale));
  }

  /** Wo der Nutzer hinklickt, in Bildpunkten. */
  function mean(event) {
    const box = field.getBoundingClientRect();
    const at = [event.clientX - box.left, event.clientY - box.top].map((value, axis) => (value - (area()[axis] - size[axis] * place.scale) / 2 - [place.x, place.y][axis]) / place.scale);
    if (at.some((value, axis) => value < 0 || value >= size[axis])) return;
    const point = at.map(Math.floor);
    const found = together ? play.spotAt(point) : { datei: file.id, x: point[0], y: point[1] };
    if (!found) return;
    const next = { ...found, bild: pictureOf(node(), size, point) };
    const tell = marking;
    unmark();
    tell(next);
  }

  function resized(next) {
    if (!together) return;
    // Nur neu gerendert: Dann bleibt der Ausschnitt, wie ihn der Nutzer hat.
    const same = place && String(composedSize) === String(next);
    size = composedSize = next;
    field.classList.add("ready");
    put(same && !place.fits ? zoomed(place, 1, size, area()) : fitted(size, area()));
    mark();
  }

  /** @param {[number, number]} [point] von der Mitte der Fläche aus */
  const zoom = (factor, point) => size && put(zoomed(place, factor, size, area(), point));

  image.addEventListener("load", () => {
    if (together) return;
    // Ein SVG ohne eigene Größe hat keine. Dann füllt es, was da ist.
    size = [image.naturalWidth || 300, image.naturalHeight || 300];
    field.classList.add("ready");
    put(fitted(size, area()));
    measure(file, image.getAttribute("src"));
  });
  image.addEventListener("error", () => image.hasAttribute("src") && lack(text("media.broken")));
  new ResizeObserver(() => size && field.clientWidth && put(place.fits ? fitted(size, area()) : zoomed(place, 1, size, area()))).observe(field);

  // Liegen zwei Fassungen nebeneinander, bewegen sich beide, egal welche der Nutzer anfasst.
  for (const each of [field, compare.pane]) {
    each.addEventListener("wheel", (event) => {
      if (!size) return;
      event.preventDefault();
      const box = each.getBoundingClientRect();
      zoom(Math.exp(-Math.sign(event.deltaY) * Math.min(0.3, Math.abs(event.deltaY) / 400)), [event.clientX - box.left - box.width / 2, event.clientY - box.top - box.height / 2]);
    }, { passive: false });
    each.addEventListener("dblclick", () => size && (place.fits ? zoom(1 / place.scale) : put(fitted(size, area()))));
    each.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || !size) return;
      // Eine Stelle lässt sich nur auf der jetzigen Fassung meinen.
      if (marking) return void (each === field && mean(event));
      each.setPointerCapture(event.pointerId);
      grip = [event.clientX, event.clientY];
    });
    each.addEventListener("pointermove", (event) => {
      if (!size || !each.hasPointerCapture(event.pointerId)) return;
      // Mit Umschalt verschiebt es sich, wie mit den Pfeiltasten.
      if (together && play.turns() && !event.shiftKey) {
        play.turnBy(event.clientX - grip[0]);
        grip = [event.clientX, event.clientY];
        return;
      }
      // `movementX` zählt je nach Browser und Skalierung in anderen Punkten als die Seite.
      const next = [event.clientX, event.clientY];
      put(moved(place, next.map((value, axis) => value - grip[axis]), size, area()));
      grip = next;
    });
  }

  async function measure(shown, address) {
    const own = !isDrawing(shown) || namesItsSize(await server.fetch(address).then((answer) => answer.text(), () => ""));
    if (file !== shown || image.getAttribute("src") !== address) return;
    measures = own ? [image.naturalWidth, image.naturalHeight] : null;
    describe();
  }

  function lack(words) {
    write(lacks, words);
    lacks.hidden = !words;
    image.hidden = Boolean(words) || together || film.reel !== null;
    play.canvas.hidden = Boolean(words) || !together;
    for (const each of [smaller, larger, fit, whole]) each.disabled = Boolean(words);
    // Ein Film ist nirgends durchsichtig, und wo keiner zu sehen ist, gibt es auch nichts zu vergrößern.
    grounds.root.hidden = !hasPicture(entry);
    tools.hidden = Boolean(words) && !hasPicture(entry);
    if (words) write(share, "");
  }

  const fileOf = (layers) => entry.dateien.find(({ id }) => id === (layers.color ?? Object.values(layers).find(Boolean)));

  /** Das Sprite ist zusammengesetzt zu sehen, vor allem aus dieser Datei. */
  function assemble(id) {
    const before = file;
    file = entry.dateien.find((each) => each.id === id) ?? entry.dateien[0];
    if (!together || before !== file) measures = null;
    [together, picked, showing] = [true, null, ""];
    letGoOfFilm();
    lack("");
    write(why, sprite?.hinweis ?? "");
    image.removeAttribute("src");
    if (play.size[0]) resized(play.size);
    else {
      size = null;
      field.classList.remove("ready");
    }
    mark();
    describe();
  }

  function pick(next, name) {
    picked = { name };
    choose(next, name);
  }

  /** Eine Datei für sich. @param {string} [name] der Bogen, um den es geht */
  function choose(next, name = sprite?.boegen.find(({ grund, ebenen }) => grund && Object.values(ebenen).includes(next.id))?.name) {
    const address = pictureAddress(office.id, next);
    const same = file?.id === next.id && showing === address;
    file = next;
    together = false;
    play.aside(name ?? false);
    write(why, sprite?.boegen.find((sheet) => sheet.name === name)?.grund ?? sprite?.grund ?? (unexplained(entry) ? text("sprite.no_description") : ""));
    mark();
    describe();
    field.dataset.kind = liesAs(entry);
    if (same) return;
    showing = address;
    size = measures = null;
    letGoOfFilm();
    lack("");
    write(share, "");
    field.classList.remove("ready");
    display(next, address);
  }

  function letGoOfFilm() {
    film.reel?.node.remove();
    film.leave();
  }

  /** Ob sich ein GIF bewegt, sagt erst sein Inhalt. Wenn nicht, ist es ein Bild wie jedes andere. */
  async function display(next, address) {
    const filmed = isVideo(next);
    if (filmed || mayMove(next, entry)) {
      image.removeAttribute("src");
      const runs = await film.show(address, filmed);
      if (showing !== address) return;
      if (runs) {
        const { reel } = film;
        image.after(reel.node);
        reel.node.ariaLabel = entry.name;
        size = reel.size;
        measures = filmed ? [...size, reel.length] : size;
        lack("");
        field.classList.add("ready");
        put(fitted(size, area()));
        return describe();
      }
      if (filmed) return lack(text("film.unplayable"));
    }
    image.src = address;
  }

  function describe() {
    about.show(office, entry, file, position, measures);
    // Solange niemand weiß, ob es sich zusammensetzen lässt, steht auch nicht fest, was zu vergleichen ist.
    if (!entry.beschreibung || sprite) compare.show(office, entry, together ? null : file, position.now);
  }

  /** Der Server liest die JSON. Bis er antwortet, steht nichts da: Ein zerlegter Bogen für einen Augenblick wäre schlimmer. */
  async function build() {
    const mine = ++building;
    const { answer, trouble } = await mediaSprite(server, office.id, entry.id);
    if (mine !== building || !entry) return;
    if (trouble) {
      // Was zu sehen ist, bleibt, und beim nächsten Nachsehen fragt die Ansicht noch einmal.
      built = "";
      if (!together) choose(file);
      return write(why, trouble);
    }
    sprite = answer;
    list();
    if (!usable(sprite).length) {
      play.leave();
      play.canvas.remove();
      return choose(file);
    }
    // Die Fläche hängt nur in der Seite, solange ein Sprite offen ist.
    image.after(play.canvas);
    play.show(office, entry, sprite, picked !== null);
    if (picked) choose(file, sprite.boegen.find(({ name, grund }) => grund && name === picked.name)?.name);
  }

  /** Was unter dem Bild zur Wahl steht: das Zusammengesetzte, jede Datei und fertige Vorschaubögen. */
  function list() {
    const whole = sprite && usable(sprite).length ? [{ id: WHOLE, words: text("sprite.composed"), title: "", act: play.resume }] : [];
    const files = entry.dateien.map((each) => ({ id: each.id, words: partName(entry, each), title: each.name, act: () => pick(entry.dateien.find(({ id }) => id === each.id)) }));
    const sheets = entry.art === "sprite" ? previews(position.groups, entry).map(({ id, name }) => ({ id, words: name, title: text("sprite.preview"), act: () => open(id) })) : [];
    const related = family(position.groups, entry);
    tabs.hidden = !related.length;
    keyed(tabs, related, () => {
      const line = create("li");
      line.append(button("", "choice", () => {
        if (line.entry === entry.id) return;
        open(line.entry);
        field.focus({ preventScroll: true });
      }));
      return line;
    }, (line, { entry: id, words }) => {
      line.entry = id;
      write(line.firstChild, words);
      line.firstChild.setAttribute("aria-pressed", String(id === entry.id));
    });
    const all = [...whole, ...files, ...sheets];
    parts.hidden = all.length < 2;
    keyed(parts, all, () => {
      const line = create("li");
      line.append(button("", "choice", () => line.act()));
      return line;
    }, (line, { words, title, act }) => {
      line.act = act;
      write(line.firstChild, words);
      line.firstChild.title = title;
    });
    mark();
  }

  return {
    root,
    /** Der Schalter „Bewegung“ ging aus. */
    still() {
      play.still();
      film.still();
    },
    setVolume(percent) {
      play.setVolume(percent);
      film.setVolume(percent);
    },
    /** @param {{number: number, count: number, now: string, groups: object[]}} next wo in der Übersicht er steht */
    show(here, next, found) {
      const other = entry?.id !== next.id;
      [office, entry, position] = [here, next, found];
      if (other) {
        file = null;
        compare.leave();
        forget();
      }
      write(name, entry.name);
      write(where, text("media.position", { number: position.number, count: position.count }));
      before.disabled = after.disabled = position.count < 2;
      image.alt = entry.name;
      film.render();
      const still = entry.dateien.find(({ id }) => id === file?.id);
      const current = still ?? entry.dateien[0];
      if (!still) picked = null;
      if (entry.beschreibung) {
        const known = JSON.stringify([office.id, entry.id, entry.geaendert, entry.beschrieben, entry.dateien.map(({ id, geaendert }) => [id, geaendert]), language()]);
        if (built !== known) {
          file = current;
          field.dataset.kind = liesAs(entry);
          if (!sprite && !showing) lack("");
          built = known;
          build();
        }
      } else {
        // Seine JSON ist weg: Dann ist es ein Bild wie jedes andere.
        if (sprite || built) forget();
        choose(current);
      }
      list();
      describe();
    },
    /** Niemand sieht mehr hin: Ein großes Bild soll keinen Speicher behalten. */
    leave() {
      if (!entry) return;
      about.leave();
      compare.leave();
      [entry, file, size, measures] = [null, null, null, null];
      forget();
      image.removeAttribute("src");
    },
    focus: () => field.focus({ preventScroll: true }),
    /** @param {KeyboardEvent} event @returns {boolean} ob die Taste hier etwas tut */
    press({ key, shiftKey, target }) {
      if (key === "Escape" && !marking && !target.matches("textarea") && compare.stop()) return true;
      if (target.matches("textarea, select")) return false;
      if ((together ? play : film).press({ key, target })) return true;
      if (target.matches("input")) return false;
      if (key === "Escape" && marking) {
        about.stop();
        return true;
      }
      if (shiftKey && NUDGES[key]) {
        if (size) put(moved(place, NUDGES[key], size, area()));
      } else if (key === "ArrowLeft") step(-1);
      else if (key === "ArrowRight") step(1);
      else if (key === "+") zoom(STEP);
      else if (key === "-") zoom(1 / STEP);
      else return false;
      return true;
    },
  };

  function forget() {
    building += 1;
    unmark();
    ring.show(null);
    [sprite, built, together, picked, size, composedSize, showing] = [null, "", false, null, null, null, ""];
    letGoOfFilm();
    image.removeAttribute("src");
    play.leave();
    play.canvas.remove();
    write(why, "");
    field.classList.remove("ready");
  }

  function mark() {
    for (const line of parts.children) line.firstChild.setAttribute("aria-pressed", String(line.dataset.key === (together ? WHOLE : file.id)));
    const turns = together && play.turns();
    field.classList.toggle("turnable", turns);
    field.setAttribute("aria-label", text(turns ? "sprite.field" : "media.field", { name: entry.name }));
  }
}
