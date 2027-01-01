// Ein Sprite groß: zusammengesetzt, drehbar und in Bewegung. Fläche, Zoom und die Angaben daneben gehören `viewer.mjs`.

import { button, create, keyed, say, sayingButton, write } from "../dom.mjs";
import { pictureAddress } from "../media.mjs";
import { Player } from "../player.mjs";
import { choiceName, choices, course, due, runningName, soundFile } from "../scenes.mjs";
import { layersOf, painter, sheetStore } from "../sheets.mjs";
import { tooLarge } from "../sounds.mjs";
import { axisName, besideScenes, DIRECTION, frameAt, fromSheet, kept, movements, onSheet, pace, parts, passed, round, sheetName, sliders, SPEEDS, spread, stack, stageOf, stepped, TEAMS, turned, usable, valueOf } from "../sprites.mjs";
import { text } from "../texts.mjs";
import { switchOf } from "./switch.mjs";

export const SPEED_NAMES = { 0.25: "sprite.speed_quarter", 0.5: "sprite.speed_half", 1: "sprite.speed_one", 2: "sprite.speed_two" };
const TEAM_NAMES = { rot: "sprite.team_red", blau: "sprite.team_blue", gruen: "sprite.team_green", violett: "sprite.team_violet", weiss: "sprite.team_white" };
/** Knopf für das, was steht, ohne Bewegung. Kein Bogen heißt so: Ein Name aus der JSON ist nie leer. */
const STANDING = "";
/** Knopf für den Ablauf wie im Spiel, vor denen für einzelne Szenen. */
const GAME = "game";

/** Leert eine Fläche und stellt sie auf ihre Größe ein. */
function emptied(canvas, [width, height], scale) {
  const context = canvas.getContext("2d");
  // Wer die Größe setzt, leert die Fläche.
  if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
  else {
    context.resetTransform();
    context.clearRect(0, 0, width, height);
  }
  context.setTransform(scale, 0, 0, scale, 0, 0);
  return context;
}

/**
 * @param {object} world
 * @param {typeof fetch} world.fetch
 * @param {() => boolean} world.moving der Schalter „Bewegung“: ob sich von selbst etwas bewegen darf
 * @param {() => [number, number]} world.area wie groß die Fläche ist
 * @param {(size: [number, number]) => void} world.resized so groß ist das Bild jetzt, in seinen eigenen Pixeln
 * @param {(file: string) => void} world.changed das Zusammengesetzte ist zu sehen, vor allem aus dieser Datei
 * @param {(sheet: object) => void} world.whole diesen Bogen kann niemand abspielen: ihn ganz zeigen
 * @param {() => void} world.failed eine Datei fehlt oder ist beschädigt
 * @param {() => object[]} world.groups alle Gruppen der Mediathek: Dort liegen auch die Klänge
 * @param {() => void} world.drawn es ist neu gemalt, läuft oder steht
 * @param {() => void} world.focus die Fläche bekommt den Fokus, damit die Leertaste dort ankommt
 */
export function player({ fetch, moving, area, resized, changed, whole, failed, groups, focus, drawn }) {
  const store = sheetStore(fetch);
  /** Dasselbe Sprite in einer anderen Fassung, zum Vergleichen: in derselben Richtung und demselben Bild. @type {{sprite: object, address: (file: string) => string, ready: boolean} | null} */
  let other = null;
  const otherStore = sheetStore(fetch);
  const otherCanvas = create("canvas");
  otherCanvas.role = "img";
  const paint = painter();
  const canvas = create("canvas");
  canvas.role = "img";
  const context = canvas.getContext("2d");
  // Ohne Sprite ist hier nichts zu bedienen.
  const away = () => (below.hidden = beside.hidden = true);
  let [office, sprite, files] = [null, null, new Map()];
  /** @type {import("../sprites.mjs").Sheet | null} */
  let movement = null;
  /** Bei einer Szene: was wann läuft. @type {ReturnType<typeof course> | null} */
  let scenes = null;
  let [values, chosen] = [{}, {}];
  /** Wo der Ablauf steht, in Bildern. */
  let at = 0;
  /** Wie viele Bilder bisher vergingen. Danach richtet sich, was neben einer Szene läuft. */
  let beat = 0;
  let playing = false;
  /** Die Bögen, die zu sehen sind, sobald sie geladen sind. */
  let ready = false;
  let [every, night, speed, team] = [false, false, 1, TEAMS[0]];
  /** Welcher Bogen gerade stattdessen ganz zu sehen ist; `false`, wenn es eine andere Datei ist, `null`, wenn es das Zusammengesetzte ist. */
  let apart = null;
  let [size, tick, last, turn] = [[0, 0], 0, null, 0];
  /** Ob Klänge mitspielen: Von selbst tun sie es nie. */
  let loud = false;
  const sound = new Player({
    context: () => new AudioContext(),
    async load(from, signal) {
      const answer = await fetch(from, { signal });
      if (!answer.ok) throw new Error(from);
      return answer.arrayBuffer();
    },
    changed() {},
  });

  const motions = say(create("ul", "", "motions"), { label: "sprite.movements" });
  const play = button("", "choice play", () => toggle());
  const [back, on] = [[-1, "sprite.back", "before"], [1, "sprite.on", "after"]].map(([by, label, kind]) => sayingButton({ label, title: label }, `turn ${kind}`, () => step(by)));
  const line = say(Object.assign(create("input"), { type: "range", min: 0 }), { label: "sprite.line" });
  const count = create("output", "", "frame");
  const speeds = switchOf("sprite-speed", "sprite.speed", SPEEDS.map((each) => [each, SPEED_NAMES[each]]), (value) => (speed = Number(value)));
  speeds.set(speed);
  const sounding = say(button("", "choice", () => {
    loud = !loud;
    if (!loud) sound.stop();
    render();
  }), { text: "scene.sound", title: "scene.sound_hint" });
  const controls = create("div", "", "playing");
  controls.append(play, back, line, on, count, sounding, speeds.root);
  const below = create("div", "", "below");
  const list = say(create("ul", "", "motions scenes"), { label: "scene.scenes" });
  const running = create("p", "", "hint running");
  below.append(motions, list, controls, running);

  const work = create("div", "", "work");
  const progress = say(Object.assign(create("input"), { type: "range", min: 0, max: 100 }), { label: "scene.progress" });
  progress.addEventListener("input", () => {
    if (!scenes.goTo(Number(progress.value) / 100)) return tell();
    begin();
  });
  const reached = create("output");
  const label = create("label");
  label.append(say(create("span"), { text: "scene.progress" }), progress);
  const everything = sayingButton("scene.whole", "choice", () => {
    scenes.whole();
    begin(true);
  });
  work.append(label, reached, everything);
  const axes = create("ul", "", "axes");
  const all = say(button("", "choice", () => {
    every = !every;
    render();
    draw();
  }), { text: "sprite.every_direction" });
  const teams = colours();
  const lights = switchOf("sprite-light", "sprite.light", [["tag", "sprite.day"], ["nacht", "sprite.night"]], (value) => {
    night = value === "nacht";
    reload();
  });
  lights.set("tag");
  const together = say(create("ul", "", "together"), { label: "sprite.together", title: "sprite.together" });
  const beside = create("div", "", "beside");
  beside.append(work, axes, all, teams, lights.root, together);

  for (const each of [below, beside]) {
    // Wer mit der Maus klickt, will danach mit der Leertaste anhalten und nicht noch einmal klicken.
    each.addEventListener("click", ({ detail, target }) => detail && !target.matches('input[type="range"]') && focus());
  }
  away();
  line.addEventListener("input", () => jump(Number(line.value)));

  function colours() {
    const root = create("form", "", "teams");
    const set = create("fieldset");
    set.append(say(create("legend"), { text: "sprite.team" }));
    for (const each of TEAMS) {
      const label = say(create("label"), { title: TEAM_NAMES[each.name] });
      const input = say(Object.assign(create("input"), { type: "radio", name: "sprite-team", value: each.name, checked: each === team }), { label: TEAM_NAMES[each.name] });
      const colour = create("span");
      colour.style.background = each.colour;
      label.append(input, colour);
      set.append(label);
    }
    root.append(set);
    root.addEventListener("change", ({ target }) => {
      team = TEAMS.find(({ name }) => name === target.value);
      draw();
    });
    return root;
  }

  const shown = () => stack(sprite, movement, chosen);
  /** Beide Fassungen haben gleich viel Platz und den Fußpunkt an derselben Stelle. */
  const stage = () => stageOf([...usable(sprite), ...(other?.ready ? usable(other.sprite) : [])]);
  const twin = () => movements(other.sprite).find(({ name }) => name === movement?.name) ?? null;
  const otherShown = () => stack(other.sprite, twin(), chosen);
  const address = (file) => pictureAddress(office.id, files.get(file));
  const glowing = () => shown().some(({ ebenen }) => ebenen.glow && ebenen.color);
  /** Was nicht leuchtet, hat den Schalter nicht und bliebe sonst ohne Ausweg dunkel. */
  const dark = () => night && glowing();
  const directions = () => sliders(shown()).find(({ name }) => name === DIRECTION)?.count ?? 1;

  /** Der Bogen, den der Nutzer meint, wenn er auf das Zusammengesetzte zeigt. */
  const meant = () => movement ?? shown().find(({ ebenen }) => ebenen.color) ?? shown()[0];
  const fileOf = ({ ebenen }) => ebenen.color ?? Object.values(ebenen).find(Boolean);

  /** Der Ablauf, der gerade läuft: eine ganze Bewegung oder ein Stück einer Szene. */
  const flow = () => (scenes ? { bilder: scenes.now.frames, fps: movement.ablauf.fps, schleife: !scenes.now.rest, pause: scenes.now.rest } : movement.ablauf);
  /** Welches Bild ein Bogen gerade zeigt. */
  function frameOf(sheet) {
    if (!movement) return 0;
    const now = frameAt(at, flow());
    if (sheet === movement) return scenes ? scenes.now.frames[now] : now;
    if (sheet === movement.szenen?.zustaende) return scenes.now.states[now];
    return sheet.ablauf ? Math.floor((beat / movement.ablauf.fps) * sheet.ablauf.fps) % sheet.ablauf.bilder.length : 0;
  }
  /** Ebenso für die andere Fassung. Ist ihre Bewegung kürzer, wartet sie am Ende. */
  function otherFrameOf(sheet) {
    const same = twin();
    if (!same) return 0;
    if (sheet === same) return Math.min(frameOf(movement), same.ablauf.bilder.length - 1);
    if (sheet === same.szenen?.zustaende) return movement.szenen?.zustaende ? frameOf(movement.szenen.zustaende) : 0;
    return frameOf(sheet);
  }
  /** Woran man merkt, dass etwas anderes zu malen ist. */
  const seen = () => shown().map(frameOf).join();

  function draw() {
    if (!ready) return;
    const { size: cell, foot } = stage();
    const many = every ? directions() : 1;
    const { columns, rows, scale } = many > 1 ? spread(many, cell, area()) : { columns: 1, rows: 1, scale: 1 };
    const next = [columns * cell[0], rows * cell[1]];
    const edges = next.map((edge) => Math.max(1, Math.round(edge * scale)));
    const views = Array.from({ length: many }, (_, index) => ({
      values: many > 1 ? { ...values, [DIRECTION]: index / many } : values,
      at: [(index % columns) * cell[0], Math.floor(index / columns) * cell[1]],
    }));
    const lay = (target, sheets, frame, from, where) => {
      const bitmap = (sheet, layer) => (sheet.ebenen[layer] ? from.of(where(sheet.ebenen[layer])) : null);
      paint(emptied(target, edges, scale), { shown: sheets.map((sheet) => ({ sheet, frame: frame(sheet) })), bitmap, foot, views, team: team.colour, night: dark() });
    };
    lay(canvas, shown(), frameOf, store, address);
    if (other?.ready) lay(otherCanvas, otherShown(), otherFrameOf, otherStore, other.address);
    if (many > 1) numbers(views, cell[1]);
    if (next.some((edge, axis) => edge !== size[axis])) {
      size = next;
      resized(size);
    }
    drawn();
  }

  function letGo() {
    otherStore.drop();
    Object.assign(otherCanvas, { width: 0, height: 0 });
  }

  /** Damit der Nutzer sagen kann, welche Richtung nicht stimmt. */
  function numbers(views, height) {
    const edge = Math.max(9, height / 9);
    Object.assign(context, { font: `600 ${edge}px Onest, sans-serif`, textBaseline: "top", lineJoin: "round", lineWidth: edge / 4, strokeStyle: "#ffffff", fillStyle: "#16211f" });
    views.forEach(({ at: [left, top] }, index) => {
      context.strokeText(index + 1, left + edge / 3, top + edge / 4);
      context.fillText(index + 1, left + edge / 3, top + edge / 4);
    });
  }

  /** Angehalten läuft hier nichts, auch keine Uhr. */
  function run() {
    if (tick || !playing || !movement || !ready) return;
    last = null;
    tick = requestAnimationFrame(next);
  }

  function next(time) {
    tick = requestAnimationFrame(next);
    const [before, from] = [seen(), frameAt(at, flow())];
    const step = last === null ? 0 : passed(Math.max(0, time - last) / 1000, flow(), speed);
    last = time;
    beat += step;
    const [to, length] = [at + step, round(flow())];
    at = to % length;
    if (scenes && to >= length) {
      hear(from, Infinity);
      scenes.next();
      at = to - length;
      hear(-1, frameAt(at, flow()));
    } else if (scenes) hear(from, frameAt(at, flow()));
    if (seen() !== before) draw();
    if (to >= length || frameAt(at, flow()) !== from) tell();
  }

  /** Spielt, was zwischen diesen Bildern fällig ist. Es klingt immer nur eines, wie überall in der Mediathek. */
  async function hear(from, to) {
    if (!loud || !playing) return;
    const file = due(scenes.now, from, to).map((name) => soundFile(groups(), name)).findLast(Boolean);
    if (!file || (await tooLarge(file, async () => null)) || !playing) return;
    sound.play(pictureAddress(office.id, file), 0, audible().map((each) => pictureAddress(office.id, each)));
  }
  /** Alle Klänge dieser Szenen, die es gibt. */
  function audible() {
    const { leerlauf, stufen } = movement.szenen;
    const all = [...leerlauf, ...stufen.flatMap(({ einstieg, schleifen, szenen, einlagen }) => [...(einstieg ? [einstieg] : []), ...schleifen, ...szenen, ...einlagen])];
    return [...new Set(all.flatMap(({ klaenge }) => klaenge.map(({ name }) => name)))].map((name) => soundFile(groups(), name)).filter(Boolean);
  }

  /** Etwas anderes ist dran, von seinem ersten Bild an. @param {boolean} [wish] ob es laufen soll, auch wenn gerade alles steht */
  function begin(wish = playing) {
    at = 0;
    sound.stop();
    toggle(wish);
    if (playing) hear(-1, 0);
    render();
    draw();
  }

  function rest() {
    cancelAnimationFrame(tick);
    tick = 0;
  }

  function toggle(wish = !playing) {
    playing = wish;
    if (playing) run();
    else {
      rest();
      sound.stop();
    }
    tell();
    drawn();
  }

  function jump(frame) {
    beat = Math.max(0, beat + frame - frameAt(at, flow()));
    at = frame;
    toggle(false);
    draw();
  }
  function step(by) {
    if (!movement) return;
    const now = frameAt(at, flow());
    if (!scenes || by < 0 || now < flow().bilder.length - 1) return jump(stepped(at, by, flow()));
    // Nach dem letzten Bild geht es mit dem weiter, was auch im Spiel folgt.
    scenes.next();
    [at, beat] = [0, beat + 1];
    toggle(false);
    draw();
  }

  /** Lädt, was jetzt zu sehen sein soll. Bis es da ist, bleibt das alte Bild stehen. */
  async function reload() {
    const mine = ++turn;
    ready = false;
    rest();
    render();
    const wanted = (sheets, where) => sheets.flatMap((sheet) => layersOf(sheet, dark())).map(where);
    // Fehlt von der anderen Fassung etwas, ist diese trotzdem zu sehen.
    const beside = other && otherStore.load(wanted(otherShown(), other.address)).then(() => true, () => false);
    try {
      await store.load(wanted(shown(), address));
    } catch {
      if (mine === turn) failed();
      return;
    }
    const works = await beside;
    if (mine !== turn) return;
    ready = true;
    if (other) {
      other.ready = works;
      other.done(works);
    }
    draw();
    run();
  }

  /** Was bei einer Szene eingestellt ist. */
  const setting = () => scenes && { mode: scenes.mode, only: scenes.only, progress: scenes.at(frameAt(at, flow())).progress };

  /** @param {{mode: string, only: string | null, progress: number} | null} [before] was bei derselben Szene schon eingestellt war */
  function take(next, before = null) {
    [movement, at, beat] = [next, 0, 0];
    scenes = next?.szenen ? course(next.szenen, next.ablauf.fps) : null;
    sound.stop();
    if (!scenes || !before) return;
    if (before.mode === "whole") scenes.whole();
    else if (before.only) scenes.play(before.only);
    else if (before.progress) scenes.goTo(before.progress);
  }

  function choose(next, before) {
    take(next, before);
    apart = null;
    reload();
    const { ebenen } = movement ?? parts(sprite)[0];
    changed(ebenen.color ?? Object.values(ebenen).find(Boolean));
  }

  function tell() {
    const words = text(playing ? "sprite.pause" : "sprite.play");
    write(play, words);
    play.title = `${words} (${text("sprite.space")})`;
    if (!movement) return;
    const [now, many] = [frameAt(at, flow()), flow().bilder.length];
    line.max = many - 1;
    line.value = now;
    write(count, text("sprite.frame", { number: now + 1, count: many }));
    line.setAttribute("aria-valuetext", count.textContent);
    if (!scenes) return;
    const here = scenes.at(now);
    // Die Nummer im Bogen steht so auch im Spiel und in der JSON.
    const frame = scenes.now.frames[now];
    write(running, [runningName(here), frame === null ? "" : text("scene.in_sheet", { number: frame })].filter(Boolean).join(", "));
    const percent = Math.round(here.progress * 100);
    progress.value = percent;
    write(reached, text("number.percent", { value: percent }));
    progress.setAttribute("aria-valuetext", `${reached.textContent}, ${runningName({ kind: "", stage: here.stage })}`);
    const pressed = scenes.only ?? (scenes.mode === "game" ? GAME : null);
    for (const item of list.children) item.firstChild.setAttribute("aria-pressed", String(item.dataset.key === pressed));
  }

  /** Alles, was zur Auswahl steht. Was gerade in der Hand des Nutzers ist, behält sein Element. */
  function render() {
    const broken = sprite.boegen.filter(({ grund }) => grund);
    const still = parts(sprite).length ? [{ id: STANDING, name: text("sprite.standing"), about: "" }] : [];
    const moves = movements(sprite).map((sheet) => ({ id: sheet.name, name: sheetName(sheet.name), about: pace(sheet.ablauf) }));
    const sheets = broken.map(({ name }) => ({ id: name, name: sheetName(name), about: text("sprite.whole_sheet") }));
    const several = [...still, ...moves, ...sheets];
    motions.hidden = several.length < 2 && !moves.length;
    keyed(motions, several, ({ id }) => {
      const item = create("li");
      const press = button("", "choice motion", () => {
        const sheet = sprite.boegen.find(({ name }) => name === id) ?? null;
        if (sheet?.grund) whole(sheet);
        else choose(sheet);
      });
      press.append(create("strong"), create("span"));
      item.append(press);
      return item;
    }, (item, { name, about }) => {
      write(item.firstChild.children[0], name);
      write(item.firstChild.children[1], about);
    });
    renderScenes();
    const here = sliders(shown());
    keyed(axes, here.map(({ name, count: many }) => ({ id: name, many })), ({ id }) => {
      const item = create("li");
      const label = create("label");
      const range = Object.assign(create("input"), { type: "range", min: 0 });
      range.addEventListener("input", () => {
        values[id] = kept(id, Number(range.value), Number(range.max) + 1);
        render();
        draw();
      });
      label.append(create("span"), range);
      item.append(label, create("output"));
      return item;
    }, (item, { id, many }) => {
      const [label, value] = item.children;
      write(label.firstChild, axisName(id));
      const range = label.lastChild;
      range.max = many - 1;
      range.value = valueOf(values, id, many);
      range.disabled = id === DIRECTION && every;
      write(value, text("sprite.value", { number: valueOf(values, id, many) + 1, count: many }));
    });
    all.hidden = directions() < 2;
    all.setAttribute("aria-pressed", String(every));
    teams.hidden = !shown().some(({ ebenen }) => ebenen.team);
    lights.root.hidden = !glowing();
    const layers = [...parts(sprite), ...besideScenes(sprite, movement)];
    together.hidden = layers.length + (movement ? 1 : 0) < 2;
    keyed(together, layers.map(({ name }) => ({ id: name })), ({ id }) => {
      const item = create("li");
      item.append(button("", "choice", () => {
        chosen = { ...chosen, [id]: !shown().some(({ name }) => name === id) };
        reload();
      }));
      return item;
    }, (item, { id }) => {
      write(item.firstChild, sheetName(id));
      item.firstChild.setAttribute("aria-pressed", String(shown().some(({ name }) => name === id)));
    });
    beside.hidden = apart !== null || (!here.length && [work, all, teams, lights.root, together].every(({ hidden }) => hidden));
    controls.hidden = apart !== null || !movement;
    below.hidden = motions.hidden && controls.hidden;
    const pressed = apart ?? movement?.name ?? STANDING;
    for (const item of motions.children) item.firstChild.setAttribute("aria-pressed", String(item.dataset.key === pressed));
    tell();
  }

  function renderScenes() {
    const single = scenes ? choices(movement.szenen) : [];
    list.hidden = apart !== null || !single.length;
    running.hidden = apart !== null || !scenes;
    work.hidden = !movement?.szenen?.stufen.length;
    sounding.hidden = !scenes || !audible().length;
    sounding.setAttribute("aria-pressed", String(loud));
    if (!scenes) return;
    const named = single.map((each) => ({ id: each.id, name: choiceName(each), about: text("sprite.frames", { count: each.part.bilder }) }));
    keyed(list, [{ id: GAME, name: text("scene.game"), about: "" }, ...named], ({ id }) => {
      const item = create("li");
      const press = button("", "choice motion", () => {
        if (id === GAME) scenes.goTo(scenes.at(frameAt(at, flow())).progress);
        else scenes.play(id);
        begin(true);
      });
      press.append(create("strong"), create("span"));
      item.append(press);
      return item;
    }, (item, { name, about }) => {
      write(item.firstChild.children[0], name);
      write(item.firstChild.children[1], about);
    });
  }

  return {
    canvas,
    below,
    beside,
    get size() {
      return size;
    },
    /**
     * @param {object} next Antwort von `…/aufbau` mit mindestens einem Bogen, der sich zeichnen lässt
     * @param {boolean} aside der Nutzer sieht sich gerade eine Datei daraus an: nur bereitlegen und nichts laden. War das Sprite schon offen, bleiben Bewegung und Richtung
     */
    show(here, entry, next, aside) {
      const before = sprite ? { name: movement?.name ?? STANDING, values, chosen, every, playing, now: setting() } : null;
      this.leave();
      [office, sprite] = [here, next];
      files = new Map([...entry.dateien, ...next.dateien].map((file) => [file.id, file]));
      canvas.ariaLabel = entry.name;
      if (before) ({ values, chosen, every, playing } = before);
      else playing = moving();
      const found = before && movements(sprite).find(({ name }) => name === before.name);
      const start = found ?? (before?.name === STANDING && parts(sprite).length ? null : (movements(sprite)[0] ?? null));
      if (aside) take(start, found && before.now);
      else choose(start, found && before.now);
    },
    /** Vom ganzen Bogen zurück. */
    resume: () => choose(movement, setting()),
    /** Stattdessen ist eine Datei ganz zu sehen. @param {string | false} name welcher Bogen; `false`, wenn es keiner ist, den jemand wählen kann */
    aside(name) {
      if (!sprite) return;
      apart = name;
      turn += 1;
      rest();
      sound.stop();
      render();
    },
    setVolume: (percent) => sound.setVolume(percent),
    /** Die andere Fassung, gemalt wie diese: gleich groß, im selben Bild. */
    otherCanvas,
    /**
     * Malt eine andere Fassung mit, bis jemand `null` schickt.
     * @param {object | null} next Antwort von `…/aufbau` @param {(file: string) => string} [where] die Adresse einer Datei daraus
     * @param {(works: boolean) => void} [done] sie ist zu sehen, oder etwas davon fehlt
     */
    compare(next, where, done) {
      if (!sprite || (!next && !other)) return;
      other = next && { sprite: next, address: where, done, ready: false };
      if (!next) letGo();
      if (apart === null) reload();
    },
    /** Ob es die Bewegung, die gerade zu sehen ist, auch in der anderen Fassung gibt. */
    alike: () => !movement || !other || twin() !== null,
    /** Der Schalter „Bewegung“ ging aus: Dann steht auch hier alles still, bis jemand abspielt. */
    still: () => sprite && toggle(false),
    /** @returns {boolean} ob Ziehen dreht */
    turns: () => !every && directions() > 1,
    /** Welche Stelle welcher Datei hier zu sehen ist. @param {[number, number]} point in den Punkten von `size` @returns {{datei: string, x: number, y: number} | null} */
    spotAt([x, y]) {
      if (!ready) return null;
      const { size: [wide, high], foot } = stage();
      const many = every ? directions() : 1;
      const index = Math.floor(y / high) * Math.round(size[0] / wide) + Math.floor(x / wide);
      const facing = many > 1 ? { ...values, [DIRECTION]: Math.min(index, many - 1) / many } : values;
      const sheet = meant();
      const file = fileOf(sheet);
      const found = onSheet(sheet, facing, frameOf(sheet), foot, [x % wide, y % high]);
      return found && { datei: file, x: found[0], y: found[1] };
    },
    /** Wo diese Stelle hier liegt. @param {{datei: string, x: number, y: number}} spot @returns {[number, number] | null} `null`, wenn sie gerade nicht zu sehen ist oder das Bild läuft: Ein Ring, der mitblinkt, zeigt nichts */
    placeOf({ datei, x, y }) {
      if (!ready || (playing && movement)) return null;
      const { size: [wide, high], foot } = stage();
      const sheet = meant();
      if (fileOf(sheet) !== datei) return null;
      const many = every ? directions() : 1;
      const columns = Math.round(size[0] / wide);
      for (let index = 0; index < many; index += 1) {
        const facing = many > 1 ? { ...values, [DIRECTION]: index / many } : values;
        const at = fromSheet(sheet, facing, frameOf(sheet), foot, [x, y]);
        if (at) return [at[0] + (index % columns) * wide, at[1] + Math.floor(index / columns) * high];
      }
      return null;
    },
    turnBy(points) {
      values[DIRECTION] = turned(values[DIRECTION] ?? 0, points);
      render();
      draw();
    },
    leave() {
      rest();
      turn += 1;
      store.drop();
      other = null;
      letGo();
      sound.leave();
      [sprite, movement, scenes, ready, values, chosen, every, size, apart] = [null, null, null, false, {}, {}, false, [0, 0], null];
      // Eine leere Fläche behält keinen Speicher.
      Object.assign(canvas, { width: 0, height: 0 });
      away();
    },
    /** @param {KeyboardEvent} event @returns {boolean} ob die Taste hier etwas tut */
    press({ key, target }) {
      if (!movement) return false;
      if (key === " " && !target.matches("button")) toggle();
      else if (key === ",") step(-1);
      else if (key === ".") step(1);
      else return false;
      return true;
    },
  };
}
