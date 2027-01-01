// Ein Film oder ein bewegtes Bild groß: abspielen, anhalten, Bild für Bild, langsamer. Fläche und Zoom gehören `viewer.mjs`.

import { button, create, say, sayingButton, write } from "../dom.mjs";
import { SPEEDS } from "../sprites.mjs";
import { text } from "../texts.mjs";
import { SPEED_NAMES } from "./player.mjs";
import { pictureReel, videoReel } from "./reel.mjs";
import { switchOf } from "./switch.mjs";

/**
 * @param {object} world
 * @param {typeof fetch} world.fetch
 * @param {() => boolean} world.moving der Schalter „Bewegung“: ob sich von selbst etwas bewegen darf
 * @param {() => void} world.focus die Fläche bekommt den Fokus, damit die Leertaste dort ankommt
 * @param {() => void} world.drawn er läuft, steht oder ist woanders
 * @param {string} [world.name] so heißt die Auswahl des Tempos; je Stelle auf der Seite ein eigener
 */
export function filmPart({ fetch, moving, focus, drawn, name = "film-speed" }) {
  const changed = () => {
    render();
    drawn();
  };
  const reels = { film: videoReel(changed), picture: pictureReel(fetch, changed) };
  /** @type {import("./reel.mjs").Reel | null} */
  let reel = null;
  let quiet = false;
  let turn = 0;

  const play = button("", "choice play", () => reel.toggle());
  const [back, on] = [[-1, "sprite.back", "before"], [1, "sprite.on", "after"]].map(([by, label, kind]) => sayingButton({ label, title: label }, `turn ${kind}`, () => reel.step(by)));
  const line = say(Object.assign(create("input"), { type: "range", min: 0 }), { label: "film.line" });
  line.addEventListener("input", () => {
    // Das Anhalten stellt den Regler dorthin, wo das Bild steht.
    const wanted = Number(line.value);
    if (!reel.timed) reel.toggle(false);
    reel.seek(wanted);
  });
  const count = create("output", "", "frame");
  const loop = sayingButton("film.loop", "choice", () => {
    reel.setLoop(!reel.loop);
    render();
  });
  const sound = sayingButton("film.sound", "choice", () => {
    quiet = !quiet;
    reels.film.setQuiet(quiet);
    render();
  });
  const speeds = switchOf(name, "sprite.speed", SPEEDS.map((each) => [each, SPEED_NAMES[each]]), setSpeed);
  const below = create("div", "", "playing");
  const buttons = [play, back, line, on, count, loop, sound, speeds.root];
  below.hidden = true;
  below.addEventListener("click", ({ detail, target }) => detail && !target.matches('input[type="range"]') && focus());

  function setSpeed(value) {
    speeds.set(value);
    for (const each of Object.values(reels)) each.setSpeed(Number(value));
  }
  setSpeed(1);

  function render() {
    if (!reel) return;
    const words = text(reel.playing ? "sprite.pause" : "sprite.play");
    write(play, words);
    play.title = `${words} (${text("sprite.space")})`;
    Object.assign(line, { max: reel.length, step: reel.timed ? 0.01 : 1 });
    line.value = reel.at;
    write(count, reel.words);
    line.setAttribute("aria-valuetext", count.textContent);
    loop.setAttribute("aria-pressed", String(reel.loop));
    sound.hidden = !reel.timed;
    sound.setAttribute("aria-pressed", String(!quiet));
  }

  return {
    below,
    /** Was gerade zu sehen ist; `null`, wenn es kein Film ist. */
    get reel() {
      return reel;
    },
    /** @param {boolean} film sonst ist es ein Bild, das sich vielleicht bewegt @returns {Promise<boolean>} ob es jetzt hier läuft; wenn nicht, ist es ein Bild wie jedes andere oder nicht abzuspielen */
    async show(address, film) {
      this.leave();
      const mine = turn;
      const next = film ? reels.film : reels.picture;
      const works = await next.load(address);
      if (mine !== turn) return false;
      if (!works) {
        next.leave();
        return false;
      }
      reel = next;
      below.append(...buttons);
      below.hidden = false;
      // Ein Film beginnt nie von selbst: Er kann laut sein.
      if (!film && moving()) reel.toggle(true);
      render();
      return true;
    },
    setVolume: (percent) => reels.film.setVolume(percent),
    still: () => reel?.toggle(false),
    leave() {
      turn += 1;
      for (const each of Object.values(reels)) each.leave();
      reel = null;
      below.replaceChildren();
      below.hidden = true;
    },
    /** @param {KeyboardEvent} event @returns {boolean} ob die Taste hier etwas tut */
    press({ key, target }) {
      if (!reel) return false;
      if (key === " " && !target.matches("button")) reel.toggle();
      else if (key === ",") reel.step(-1);
      else if (key === ".") reel.step(1);
      else return false;
      return true;
    },
    render,
  };
}
