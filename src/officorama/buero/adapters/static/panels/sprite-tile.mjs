// Eine Kachel der Übersicht, die sich bewegt, solange die Maus darauf steht. Es läuft immer nur eine.

import { create } from "../dom.mjs";
import { pictureAddress } from "../media.mjs";
import { reel } from "../scenes.mjs";
import { layersOf, painter, sheetStore } from "../sheets.mjs";
import { advanced, frameAt, movements, stack, TEAMS, tileStage } from "../sprites.mjs";

/** Wer mit der Maus nur vorbeikommt, lädt keine großen Bögen. */
const LINGERS = 150;

/** @param {typeof fetch} fetch */
export function tilePlayer(fetch) {
  const store = sheetStore(fetch);
  const paint = painter();
  const canvas = create("canvas");
  const context = canvas.getContext("2d");
  let [thumb, timer, tick] = [null, 0, 0];

  function leave() {
    clearTimeout(timer);
    cancelAnimationFrame(tick);
    thumb?.classList.remove("plays");
    thumb = null;
    canvas.remove();
    store.drop();
    Object.assign(canvas, { width: 0, height: 0 });
  }

  async function play(office, entry, sprite) {
    const here = thumb;
    const [movement] = movements(sprite);
    const shown = stack(sprite, movement);
    const stage = tileStage(sprite);
    const files = new Map([...entry.dateien, ...sprite.dateien].map((file) => [file.id, file]));
    const film = movement.szenen && reel(movement.szenen, movement.ablauf.fps);
    const flow = film ? { bilder: film.frames, fps: movement.ablauf.fps, schleife: true } : movement.ablauf;
    const states = movement.szenen?.zustaende;
    const address = (file) => pictureAddress(office, files.get(file));
    try {
      await store.load(shown.flatMap((sheet) => layersOf(sheet, false)).map(address));
    } catch {
      return; // Das Vorschaubild steht ja da.
    }
    if (thumb !== here) return;
    Object.assign(canvas, { width: stage.size[0], height: stage.size[1] });
    here.append(canvas);
    here.classList.add("plays");
    const bitmap = (sheet, layer) => (sheet.ebenen[layer] ? store.of(address(sheet.ebenen[layer])) : null);
    let [at, last, before] = [0, null, -1];
    const next = (time) => {
      tick = requestAnimationFrame(next);
      at = advanced(at, last === null ? 0 : Math.max(0, time - last) / 1000, flow);
      last = time;
      const frame = frameAt(at, flow);
      if (frame === before) return;
      before = frame;
      context.clearRect(0, 0, canvas.width, canvas.height);
      paint(context, { shown: shown.map((sheet) => ({ sheet, frame: sheet === states ? film.states[frame] : sheet !== movement ? 0 : film ? film.frames[frame] : frame })), bitmap, foot: stage.foot, views: [{ values: {}, at: [0, 0] }], team: TEAMS[0].colour, night: false });
    };
    tick = requestAnimationFrame(next);
  }

  return {
    /** @param {HTMLElement} node das Feld mit dem Vorschaubild */
    enter(node, office, entry, sprite) {
      leave();
      if (!movements(sprite).length) return;
      thumb = node;
      timer = setTimeout(() => play(office, entry, sprite), LINGERS);
    },
    leave,
  };
}
