// Die Klänge der Mediathek: Zeilen für die Liste und darunter der Abspieler. Von selbst spielt nie etwas, und zwei zugleich spielen nie.

import { button, create, keyed, say, sayingButton, write } from "../dom.mjs";
import { note, pictureAddress } from "../media.mjs";
import { Player } from "../player.mjs";
import { hindrance, nextTrack, peaksOf, played, tooLarge, trackOf, variantName, waveform } from "../sounds.mjs";
import { text } from "../texts.mjs";
import { newsName } from "../verdicts.mjs";
import { aboutPart } from "./about.mjs";

/** So viele Striche hat eine Wellenform. */
const BARS = 160;
/** So viel springen die Pfeiltasten auf der Wellenform, als Anteil des Klangs. */
const JUMP = 0.05;
const SVG = "http://www.w3.org/2000/svg";

/**
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {(words: string) => Promise<void>} actions.copy
 * @param {(percent: number) => void} actions.loud der Nutzer will es so laut
 * @param {() => boolean} actions.moving ob sich im Büro etwas bewegt
 * @param {() => Promise<void>} actions.judged siehe `aboutPart`
 * @param {(office: string, place: object) => void} actions.toBoard siehe `aboutPart`
 * @param {() => void} actions.changed ein anderer Klang ist gewählt, oder er beginnt oder endet
 */
export function listeningPart({ server, copy, loud, moving, changed, judged, toBoard }) {
  let [office, entries, place] = [null, [], { now: "", groups: [] }];
  /** @type {import("../sounds.mjs").Track | null} */
  let now = null;
  /** Womit der Nutzer vergleicht. @type {import("../sounds.mjs").Track | null} */
  let other = null;
  let pending = 0;
  /** Zu welchem Klang die Wellenform gehört. */
  let drawn = null;
  /** Welche Dateien ausgepackt zu groß sind. Das zeigt sich erst, wenn sie spielen sollen. */
  const large = new Set();

  const player = new Player({
    context: () => new AudioContext(),
    async load(address, signal) {
      // Der Klang ist da schon gewählt, und die Angaben daneben fragen gerade nach seiner Dauer.
      const { file } = now;
      if (await tooLarge(file, () => about.lasts(file.id))) {
        if (!signal.aborted) large.add(stamp(file));
        throw new Error(text("sounds.too_long"));
      }
      const answer = await server.fetch(address, { signal });
      if (!answer.ok) throw new Error(String(answer.status));
      return answer.arrayBuffer();
    },
    changed() {
      update();
      changed();
    },
  });
  const probe = new Audio();
  const stamp = ({ id, geaendert }) => `${id} ${geaendert}`;
  const hindered = (file) => hindrance(file, (type) => probe.canPlayType(type)) || (large.has(stamp(file)) ? text("sounds.too_long") : "");
  const usual = (entry) => trackOf(entry, (file) => !hindered(file));
  const addressOf = ({ file }) => pictureAddress(office.id, file);

  const go = button("", "start-stop", toggle);
  const record = create("span", "", "record");
  const name = create("strong");
  const time = create("span", "", "time");
  const loop = sayingButton({ text: "sounds.loop", title: "sounds.loop_hint" }, "choice", () => player.setLoop(!player.loop));
  const level = say(Object.assign(create("input"), { type: "range", min: 0, max: 100, step: 5 }), { label: "sounds.volume", title: "sounds.volume" });
  // Zu hören ist es schon beim Ziehen, gespeichert wird erst beim Loslassen.
  level.addEventListener("input", () => player.setVolume(Number(level.value)));
  level.addEventListener("change", () => loud(Number(level.value)));
  const top = create("div", "", "line");
  top.append(go, record, name, time, loop, level);

  const wave = say(create("div", "", "wave"), { label: "sounds.position" });
  Object.assign(wave, { role: "slider", tabIndex: 0, ariaValueMin: "0", ariaValueMax: "100" });
  const [whole, gone] = ["whole", "gone"].map((kind) => {
    const picture = document.createElementNS(SVG, "svg");
    picture.setAttribute("viewBox", `0 0 ${BARS} 2`);
    picture.setAttribute("preserveAspectRatio", "none");
    picture.setAttribute("aria-hidden", "true");
    picture.classList.add(kind);
    picture.append(document.createElementNS(SVG, "path"));
    return picture;
  });
  const reason = create("p", "", "hint reason");
  reason.setAttribute("role", "status");
  wave.append(whole, gone);

  const pin = sayingButton({ text: "sounds.pin", title: "sounds.pin_hint" }, "choice", () => {
    other = now;
    update();
  });
  const swap = button("", "choice", swapped);
  const forget = sayingButton("sounds.unpin", "quiet-button", () => {
    other = null;
    update();
    pin.focus({ preventScroll: true });
  });
  const versus = create("p", "", "hint versus");
  const compare = create("div", "", "line");
  compare.append(pin, swap, versus, forget);
  const root = say(create("section", "", "player"), { label: "sounds.player" });
  root.append(top, wave, reason, compare);
  const about = aboutPart({ server, copy, judged, toBoard });
  // Bis ein Klang gewählt ist, gibt es keine Angaben. `update()` läuft erst, wenn die Klänge zu sehen sind.
  about.root.hidden = true;

  const called = ({ entry, file }) => (entry.dateien.length > 1 ? text("sounds.variant", { name: entry.name, variant: variantName(entry, file) }) : entry.name);

  /** Wählt einen Klang und spielt ihn, wenn der Browser ihn kann. */
  function start(track, at = 0) {
    now = track;
    if (hindered(track.file)) player.leave();
    else player.play(addressOf(track), at, other ? [addressOf(other)] : []);
    update();
    changed();
  }

  /** Derselbe Knopf hält an, was er gestartet hat. */
  function press(track) {
    if (now?.file.id === track.file.id) toggle();
    else start(track);
  }

  function toggle() {
    if (!now) return entries.length && start(usual(entries[0]));
    if (player.state === "playing" || player.state === "loading") player.pause();
    else start(now, player.position);
  }

  /** Zum anderen Klang, an derselben Stelle. */
  function swapped() {
    if (!other || !now) return;
    const [next, at] = [other, player.position];
    other = now;
    start(next, at);
  }

  function jump(share) {
    if (player.buffer) player.seek(share * player.buffer.duration);
  }

  wave.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    wave.setPointerCapture(event.pointerId);
    drag(event);
  });
  wave.addEventListener("pointermove", (event) => wave.hasPointerCapture(event.pointerId) && drag(event));
  function drag({ clientX }) {
    const { left, width } = wave.getBoundingClientRect();
    jump(Math.min(1, Math.max(0, (clientX - left) / width)));
  }
  wave.addEventListener("keydown", (event) => {
    const by = { ArrowLeft: -JUMP, ArrowRight: JUMP }[event.key];
    if (!by || !player.buffer || event.ctrlKey || event.altKey || event.metaKey) return;
    event.preventDefault();
    jump(Math.min(1, Math.max(0, player.position / player.buffer.duration + by)));
  });

  // Auch wenn der Fokus gerade woanders steht, etwa in der Karte daneben: `Esc` macht still.
  addEventListener("keydown", ({ key }) => key === "Escape" && now && player.stop(), { capture: true });

  function update() {
    const { state, buffer, loop: looping } = player;
    const busy = state === "playing" || state === "loading";
    const why = now ? hindered(now.file) || (state === "broken" ? text("sounds.broken") : "") : text("sounds.pick");
    root.classList.toggle("sounding", state === "playing");
    record.classList.toggle("turning", state === "playing" && moving());
    go.disabled = now ? Boolean(hindered(now.file)) : !entries.length;
    go.classList.toggle("stops", busy);
    say(go, busy ? { label: "sounds.pause", title: "sounds.pause" } : { label: "sounds.play", title: "sounds.play" });
    write(name, now ? called(now) : "");
    loop.setAttribute("aria-pressed", String(looping));
    write(reason, why);
    reason.hidden = !why;
    wave.hidden = Boolean(why);
    compare.hidden = !now;
    const same = other?.file.id === now?.file.id;
    pin.hidden = Boolean(other);
    pin.disabled = Boolean(now && hindered(now.file));
    swap.hidden = !other || same;
    forget.hidden = !other;
    write(versus, other ? (same ? text("sounds.pinned", { name: called(other) }) : "") : "");
    versus.hidden = !versus.textContent;
    write(swap, other && !same ? text("sounds.swap", { name: called(other) }) : "");
    if (drawn !== buffer) {
      drawn = buffer;
      const shape = buffer ? waveform(peaksOf(Array.from({ length: buffer.numberOfChannels }, (_, channel) => buffer.getChannelData(channel)), BARS)) : "";
      for (const picture of [whole, gone]) picture.firstChild.setAttribute("d", shape);
    }
    if (now) about.show(office, now.entry, now.file, place);
    about.root.hidden = !now;
    tick();
  }

  /** Wie weit es ist. Solange etwas spielt, folgt das nächste Bild. */
  function tick() {
    cancelAnimationFrame(pending);
    const { buffer, position, state } = player;
    const share = buffer ? position / buffer.duration : 0;
    gone.style.clipPath = `inset(0 ${((1 - share) * 100).toFixed(2)}% 0 0)`;
    const words = buffer ? played(position, buffer.duration) : "";
    write(time, words);
    wave.ariaValueNow = String(Math.round(share * 100));
    wave.ariaValueText = words;
    if (state === "playing") pending = requestAnimationFrame(tick);
  }

  return {
    root,
    side: about.root,
    /** Der Schalter „Bewegung“ steht jetzt so. Der Klang läuft weiter. */
    setMoving: (on) => record.classList.toggle("turning", on && player.state === "playing"),
    /** Eine Zeile der Liste. Ihre Knöpfe merken sich, was sie spielen: Der Eintrag kann sich ändern, die Zeile bleibt. */
    rowOf() {
      const line = create("li", "", "sound");
      const main = button("", "sound-name", () => press(now?.entry.id === line.entry.id ? now : usual(line.entry)));
      main.append(create("span", "", "cue"), create("strong"), create("span", "", "news-mark"), create("span", "", "note"));
      line.append(main, create("span", "", "variants"));
      return line;
    },
    showRow(line, entry, reachable) {
      line.entry = entry;
      const [main, variants] = line.children;
      const current = now?.entry.id === entry.id;
      main.dataset.entry = entry.id;
      main.tabIndex = reachable ? 0 : -1;
      main.title = [entry.ordner, entry.name].filter(Boolean).join("/");
      if (current) main.setAttribute("aria-current", "true");
      else main.removeAttribute("aria-current");
      line.classList.toggle("sounding", current && player.state === "playing");
      write(main.children[1], entry.name);
      write(main.children[2], newsName(entry));
      write(main.children[3], entry.dateien.every(hindered) ? text("sounds.not_here") : note(entry));
      const several = entry.dateien.length > 1;
      keyed(variants, several ? entry.dateien : [], ({ id }) => button("", "choice", () => press({ entry: line.entry, file: line.entry.dateien.find((file) => file.id === id) })), (node, file) => {
        write(node, variantName(entry, file));
        node.title = file.name;
        node.tabIndex = reachable ? 0 : -1;
        node.setAttribute("aria-label", called({ entry, file }));
        node.setAttribute("aria-pressed", String(now?.file.id === file.id));
      });
    },
    /** @param {object[]} order was die Liste zeigt, in ihrer Reihenfolge @param {{now: string, groups: object[]}} next */
    show(here, order, next) {
      [office, entries, place] = [here, order, next];
      // Die Liste kann neu gelesen sein: Gibt es den Klang nicht mehr, endet er.
      const found = (track) => {
        const entry = track && next.groups.flatMap(({ eintraege }) => eintraege).find(({ id }) => id === track.entry.id);
        const file = entry?.dateien.find(({ id }) => id === track.file.id);
        return file ? { entry, file } : null;
      };
      const before = now;
      [now, other] = [found(now), found(other)];
      if (before && !now) player.leave();
      update();
    },
    start: (entry) => start(usual(entry)),
    /** Was gilt, gleich ob es hier, in den Einstellungen oder in einem anderen Fenster gewählt wurde. */
    setVolume(percent) {
      level.value = String(percent);
      player.setVolume(percent);
    },
    get current() {
      return now?.entry.id ?? null;
    },
    /** @param {KeyboardEvent} event @returns {boolean} ob die Taste hier etwas tut */
    press({ key, shiftKey, target }) {
      if (shiftKey) return false;
      if (key === " ") {
        // Die Art und die Lautstärke brauchen die Leertaste nicht, wohl aber jedes Feld zum Schreiben.
        if (target.closest("button, summary, select, textarea, input:not([type=radio], [type=range])")) return false;
        toggle();
      } else if (/^Arrow/.test(key)) {
        // Die Angaben rollen mit auf und ab.
        if (target.closest(/Up|Down/.test(key) ? "input, select, textarea, dl" : "input, select, textarea")) return false;
        const next = nextTrack(entries, now, key, (file) => !hindered(file));
        if (next) start(next);
      } else return false;
      return true;
    },
    /** Niemand hört mehr zu. */
    leave() {
      if (!office) return;
      [now, other, office, entries] = [null, null, null, []];
      player.loop = false;
      player.leave();
      about.leave();
      about.root.hidden = true;
    },
  };
}
