// Was sich in einem Bild von selbst bewegt: ein Film oder ein GIF. Beide lassen sich gleich bedienen, Knöpfe hat hier keins (`film.mjs`).

import { create } from "../dom.mjs";
import { clock, stands, stepped, USUAL } from "../film.mjs";
import { loudness } from "../player.mjs";
import { text } from "../texts.mjs";

/** Ein Schritt ist nie länger: War die Seite verdeckt, holt niemand die Zeit nach. */
const LONGEST_STEP = 0.25;
/** So lange wartet ein Sprung höchstens darauf, dass sein Bild zu sehen ist, in Millisekunden. */
const PATIENCE = 150;

/**
 * @typedef {object} Reel
 * @property {HTMLElement} node
 * @property {[number, number] | null} size in Pixeln, sobald etwas zu sehen ist
 * @property {boolean} playing
 * @property {number} at wo er steht: bei einem Film in Sekunden, bei einem bewegten Bild das wievielte Bild
 * @property {number} length ebenso
 * @property {boolean} timed ob `at` Sekunden sind
 */

/** Ein Film. Der Browser holt nur, was er gerade braucht. @param {() => void} changed er läuft, steht, springt oder ist da @returns {Reel & Record<string, Function>} */
export function videoReel(changed) {
  const node = Object.assign(create("video"), { preload: "metadata", playsInline: true, disablePictureInPicture: true, disableRemotePlayback: true });
  /** Wann das Bild beginnt, das gerade zu sehen ist. */
  let shown = 0;
  /** Ob das Bild davor gleich davor im Film steht. Nach einem Sprung ist der Abstand keine Bildlänge. */
  let next = false;
  /** So lang ist ein Bild; `null`, solange es niemand weiß. */
  let frame = null;
  let [tick, turn] = [0, 0];
  /** Wer darauf wartet, dass ein Bild zu sehen ist, das hier oder davor beginnt. */
  let settle = null;
  /** Solange die Seite misst, springt der Film hin und her. Wo der Nutzer war, und wie viele Schritte er seither wollte. @type {{at: number, by: number} | null} */
  let measuring = null;

  function watch() {
    node.requestVideoFrameCallback?.((_, { mediaTime }) => {
      const step = mediaTime - shown;
      if (next && !node.paused && step > 0.001) frame = Math.min(frame ?? Infinity, step);
      [shown, next] = [mediaTime, true];
      settle?.(mediaTime);
      watch();
    });
  }
  watch();
  node.addEventListener("seeking", () => (next = false));

  function follow() {
    cancelAnimationFrame(tick);
    changed();
    if (!node.paused && !node.ended) tick = requestAnimationFrame(follow);
  }
  for (const event of ["play", "pause", "ended", "seeked", "ratechange"]) node.addEventListener(event, follow);

  /** Springt und wartet, bis das Bild von dort zu sehen ist. */
  async function jump(at) {
    node.currentTime = at;
    // Kommt ein zweiter Sprung dazwischen, meldet sich vielleicht noch der erste.
    do await new Promise((resolve) => node.addEventListener("seeked", resolve, { once: true }));
    while (node.seeking);
    await new Promise((resolve) => {
      settle = (begins) => begins <= at + 0.001 && resolve();
      setTimeout(resolve, PATIENCE);
    });
  }

  /** Wie lang ein Bild ist, sagt kein Browser. Also ein Stück weiter, bis ein anderes zu sehen ist. @returns {Promise<number | null>} `null`, wenn der Nutzer inzwischen etwas anderes wollte */
  async function learn(mine) {
    await jump(0);
    const first = shown;
    for (const guess of USUAL) {
      if (mine !== measuring) return null;
      if (guess >= node.duration) break;
      await jump(guess + 0.001);
      if (mine === measuring && shown > first) return shown - first;
    }
    return mine === measuring ? 1 / 25 : null;
  }

  /** Bricht das Messen ab und geht zurück, wo der Nutzer war. */
  function resume() {
    if (!measuring) return;
    const { at } = measuring;
    measuring = null;
    node.currentTime = at;
  }

  return {
    node,
    timed: true,
    get size() {
      return node.videoWidth ? [node.videoWidth, node.videoHeight] : null;
    },
    get playing() {
      return !node.paused && !node.ended;
    },
    get at() {
      return measuring?.at ?? node.currentTime;
    },
    get length() {
      return Number.isFinite(node.duration) ? node.duration : 0;
    },
    get loop() {
      return node.loop;
    },
    get speed() {
      return node.playbackRate;
    },
    get words() {
      return text("film.at", { at: clock(this.at), whole: clock(this.length) });
    },
    /** @returns {Promise<boolean>} ob der Browser ihn abspielen kann */
    async load(address) {
      const mine = ++turn;
      [frame, shown, measuring] = [null, 0, null];
      node.src = address;
      const event = (name) => new Promise((resolve) => node.addEventListener(name, resolve, { once: true }));
      const ready = await Promise.race([event("loadeddata").then(() => true), event("error").then(() => false)]);
      if (mine !== turn || !ready || !node.videoWidth) return false;
      if (!Number.isFinite(node.duration)) {
        // Manche Aufnahme sagt nicht, wie lang sie ist. Am Ende weiß es der Browser.
        await jump(Number.MAX_SAFE_INTEGER);
        await jump(0);
      }
      return mine === turn;
    },
    toggle(wish = node.paused || node.ended) {
      if (!wish) return node.pause();
      resume();
      node.play().catch(() => {});
    },
    seek(at) {
      measuring = null;
      node.currentTime = at;
    },
    async step(by) {
      node.pause();
      if (measuring) {
        measuring.by += by;
        return;
      }
      const mine = { at: node.currentTime, by };
      if (frame === null) {
        measuring = mine;
        const learned = await learn(mine);
        if (learned === null) return;
        [frame, measuring] = [learned, null];
      }
      node.currentTime = stepped(mine.at, mine.by, frame, node.duration);
    },
    setSpeed(speed) {
      // Ein neuer Film beginnt sonst wieder mit der gewöhnlichen.
      node.defaultPlaybackRate = node.playbackRate = speed;
    },
    setLoop(on) {
      node.loop = on;
    },
    /** @param {number} percent 0 bis 100 */
    setVolume(percent) {
      node.volume = loudness(percent);
    },
    setQuiet(on) {
      node.muted = on;
    },
    /** Niemand sieht mehr hin: Dann lädt auch nichts mehr. */
    leave() {
      turn += 1;
      measuring = null;
      cancelAnimationFrame(tick);
      node.pause();
      node.removeAttribute("src");
      node.load();
    },
  };
}

/** Ein GIF oder WebP, das sich bewegt. In einem `<img>` ließe es sich nicht anhalten. @param {typeof fetch} fetch @param {() => void} changed @returns {Reel & Record<string, Function>} */
export function pictureReel(fetch, changed) {
  const node = create("canvas");
  node.role = "img";
  const context = node.getContext("2d");
  let decoder = null;
  let [size, count, at, turn, tick] = [null, 0, 0, 0, 0];
  let [playing, loop, speed] = [false, true, 1];
  /** Wie lange das Bild steht, das zu sehen ist, und wie lange es das schon tut, in Sekunden. */
  let [stays, since, last] = [0, 0, null];
  /** Es packt gerade ein Bild aus, und welches danach dran ist. `aim` ist das zuletzt gewünschte, auch wenn es noch nicht zu sehen ist. */
  let [busy, wanted, aim] = [false, null, 0];

  async function show(index) {
    wanted = aim = index;
    if (busy) return;
    busy = true;
    const from = decoder;
    try {
      while (wanted !== null && decoder === from) {
        const next = wanted;
        wanted = null;
        const { image } = await from.decode({ frameIndex: next });
        if (decoder === from) {
          context.clearRect(0, 0, ...size);
          context.drawImage(image, 0, 0);
          [at, stays, since] = [next, stands(image.duration), 0];
        }
        image.close();
      }
    } catch {
      // Beschädigt oder schon wieder zu: Das letzte Bild bleibt stehen.
      [playing, aim] = [false, at];
    } finally {
      busy = false;
    }
    changed();
  }

  function run(time) {
    tick = playing ? requestAnimationFrame(run) : 0;
    const passed = last === null ? 0 : Math.min((time - last) / 1000, LONGEST_STEP) * speed;
    last = time;
    if (!playing || busy) return;
    since += passed;
    if (since < stays) return;
    if (at < count - 1) show(at + 1);
    else if (loop) show(0);
    else halt();
  }

  function halt() {
    playing = false;
    cancelAnimationFrame(tick);
    tick = 0;
    changed();
  }

  return {
    node,
    timed: false,
    get size() {
      return size;
    },
    get playing() {
      return playing;
    },
    get at() {
      return at;
    },
    get length() {
      return count - 1;
    },
    get loop() {
      return loop;
    },
    get speed() {
      return speed;
    },
    get words() {
      return text("sprite.frame", { number: at + 1, count });
    },
    /** @returns {Promise<boolean>} ob es sich bewegt und dieser Browser es auspacken kann */
    async load(address) {
      this.leave();
      const mine = turn;
      if (!("ImageDecoder" in window)) return false;
      let made = null;
      try {
        const answer = await fetch(address);
        if (!answer.ok) return false;
        made = new ImageDecoder({ type: answer.headers.get("Content-Type"), data: await answer.arrayBuffer() });
        await made.completed;
        const { image } = await made.decode({ frameIndex: 0 });
        const { frameCount } = made.tracks.selectedTrack;
        const edges = [image.displayWidth, image.displayHeight];
        image.close();
        if (mine !== turn || frameCount < 2) {
          made.close();
          return false;
        }
        [decoder, count, size] = [made, frameCount, edges];
      } catch {
        made?.close();
        return false;
      }
      Object.assign(node, { width: size[0], height: size[1] });
      await show(0);
      return mine === turn;
    },
    toggle(wish = !playing) {
      if (!wish) return halt();
      if (playing) return;
      [playing, last] = [true, null];
      if (at === count - 1) show(0);
      tick = requestAnimationFrame(run);
      changed();
    },
    seek: (index) => show(Math.min(count - 1, Math.max(0, Math.round(index)))),
    step(by) {
      halt();
      show((aim + by + count) % count);
    },
    setSpeed(next) {
      speed = next;
    },
    setLoop(on) {
      loop = on;
    },
    setVolume() {},
    setQuiet() {},
    leave() {
      turn += 1;
      playing = false;
      cancelAnimationFrame(tick);
      decoder?.close();
      [decoder, size, count, at, tick, wanted, aim] = [null, null, 0, 0, 0, null, 0];
      // Eine leere Fläche behält keinen Speicher.
      Object.assign(node, { width: 0, height: 0 });
    },
  };
}
