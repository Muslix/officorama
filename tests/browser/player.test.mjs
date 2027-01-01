import assert from "node:assert/strict";
import { test } from "node:test";

import { Player } from "../../src/officorama/buero/adapters/static/player.mjs";

/** Ein Browser ohne Lautsprecher. Die Adresse sagt, wie lang der Klang ist: „tor:2“ sind zwei Sekunden, „kaputt“ geht nicht. */
function world(volume = 100) {
  const seen = { contexts: [], loads: [], signals: [], unpacked: [], waiting: null, unpacking: null, changes: 0 };
  class Context {
    currentTime = 0;
    state = "running";
    sources = [];
    gain = { gain: { value: 1 }, connect() {} };
    createGain = () => this.gain;
    /** Bricht ab, was noch anläuft: So macht es der Browser, wenn der Kontext dabei schließt. */
    #interrupt = () => {};
    resume = () => {
      if (this.state !== "suspended") return Promise.resolve();
      const { promise, resolve, reject } = Promise.withResolvers();
      this.#interrupt = () => reject(new Error("AudioContext is closed."));
      setImmediate(() => this.state !== "closed" && resolve((this.state = "running")));
      return promise;
    };
    suspend = async () => (this.state = "suspended");
    close = async () => {
      this.state = "closed";
      this.#interrupt();
    };
    async decodeAudioData(address) {
      seen.unpacked.push(address);
      await seen.unpacking;
      const duration = Number(address.split(":")[1]);
      if (Number.isNaN(duration)) throw new Error("beschädigt");
      return { duration, address };
    }
    createBufferSource() {
      const source = { on: false, connect() {}, start(_, at) { Object.assign(this, { on: true, at }); }, stop() { this.on = false; } };
      this.sources.push(source);
      return source;
    }
  }
  const player = new Player({
    context: () => (seen.contexts.push(new Context()), seen.contexts.at(-1)),
    load: async (address, signal) => {
      seen.loads.push(address);
      seen.signals.push(signal);
      await seen.waiting;
      return address;
    },
    changed: () => (seen.changes += 1),
  });
  player.setVolume(volume);
  const context = () => seen.contexts.at(-1);
  return { player, seen, context, on: () => context().sources.filter((source) => source.on), pass: (seconds) => (context().currentTime += seconds) };
}

/** Bis alles erledigt ist, was nicht auf den Test wartet. */
const settled = () => new Promise((resolve) => setImmediate(resolve));

test("von selbst spielt nichts, und ohne Klang entsteht auch kein Kontext", () => {
  const { player, seen } = world();
  player.setVolume(40);
  player.setLoop(true);
  player.seek(3);
  player.leave();
  assert.deepEqual([player.state, player.position, seen.contexts.length], ["still", 0, 0]);
});

test("ein Klang läuft bis zum Ende und ist dann still, ohne dass ein anderer folgt", async () => {
  const { player, context, on, pass } = world();
  await player.play("tor:2");
  pass(1.5);
  assert.deepEqual([player.state, player.position, on().length], ["playing", 1.5, 1]);
  on()[0].onended();
  assert.deepEqual([player.state, player.position, context().state, context().sources.length], ["still", 0, "suspended", 1]);
});

test("es klingt höchstens einer, auch wenn der Nutzer schnell weitergeht", async () => {
  const { player, seen, on } = world();
  await player.play("tor:2");
  const [first] = on();
  const held = Promise.withResolvers();
  seen.waiting = held.promise;
  const second = player.play("alarm:1");
  assert.deepEqual([on().length, player.state], [0, "loading"], "der alte endet gleich, nicht erst, wenn der neue da ist");
  const third = player.play("wind:3");
  held.resolve();
  await Promise.all([second, third]);
  assert.deepEqual(on().map(({ buffer }) => buffer.address), ["wind:3"]);
  first.onended();
  assert.equal(player.state, "playing", "das Ende des alten geht den neuen nichts an");
});

test("wer schnell weitergeht, bricht ab, was noch lädt, und packt es nicht mehr aus", async () => {
  const { player, seen, on } = world();
  const held = Promise.withResolvers();
  seen.waiting = held.promise;
  const all = ["a:1", "b:1", "c:1"].map((address) => player.play(address));
  assert.deepEqual(seen.signals.map(({ aborted }) => aborted), [true, true, false]);
  held.resolve();
  await Promise.all(all);
  assert.deepEqual([seen.unpacked, on().length], [["c:1"], 1]);
});

test("ausgepackt wird einer nach dem anderen, und nur der letzte Wunsch wartet darauf", async () => {
  const { player, seen, on } = world();
  const held = Promise.withResolvers();
  seen.unpacking = held.promise;
  const all = [player.play("a:1")];
  await settled();
  for (const address of ["b:1", "kaputt", "c:1"]) all.push(player.play(address));
  await settled();
  assert.deepEqual(seen.unpacked, ["a:1"], "auspacken lässt sich nicht abbrechen, also wartet der nächste");
  held.resolve();
  await Promise.all(all);
  assert.deepEqual([seen.unpacked, on().map(({ buffer }) => buffer.address)], [["a:1", "c:1"], ["c:1"]]);
});

test("schließen, während er noch auspackt: Beim nächsten Mal wartet niemand auf den alten", async () => {
  const { player, seen, on } = world();
  seen.unpacking = new Promise(() => {});
  player.play("a:1");
  await settled();
  player.leave();
  seen.unpacking = null;
  await player.play("b:1");
  assert.equal(on()[0].buffer.address, "b:1");
});

test("schließen, während er noch lädt: Er beginnt nicht mehr", async () => {
  for (const end of ["leave", "stop", "pause"]) {
    const { player, seen, context } = world();
    const held = Promise.withResolvers();
    seen.waiting = held.promise;
    const loading = player.play("tor:2");
    player[end]();
    held.resolve();
    await loading;
    assert.deepEqual([player.state, context().sources.length], ["still", 0], end);
  }
});

test("schließen gibt alles her", async () => {
  const { player, seen, context, on } = world();
  await player.play("tor:2");
  player.leave();
  assert.deepEqual([on().length, context().state, player.buffer, player.address], [0, "closed", null, null]);
  await player.play("tor:2");
  assert.deepEqual([seen.contexts.length, seen.loads.length, on().length], [2, 2, 1]);
});

test("anhalten merkt sich die Stelle, still machen nicht", async () => {
  const { player, on, pass } = world();
  await player.play("tor:2");
  pass(0.5);
  player.pause();
  pass(9);
  assert.deepEqual([player.position, on().length], [0.5, 0]);
  await player.play("tor:2", player.position);
  assert.equal(on()[0].at, 0.5);
  player.stop();
  assert.deepEqual([player.position, player.state, player.buffer.duration], [0, "still", 2]);
});

test("springen geht beim Spielen und davor, aber nicht über den Rand", async () => {
  const { player, on, pass } = world();
  await player.play("tor:2");
  player.seek(1.5);
  pass(0.25);
  assert.deepEqual([player.position, on().length, on()[0].at], [1.75, 1, 1.5]);
  player.pause();
  player.seek(-4);
  assert.deepEqual([player.position, player.state], [0, "still"]);
  player.seek(99);
  assert.equal(player.position, 2);
  await player.play("tor:2", player.position);
  assert.equal(on()[0].at, 0, "vom Ende aus beginnt er vorn");
});

test("eine Schleife läuft in derselben Quelle weiter, also ohne Lücke", async () => {
  const { player, context, pass } = world();
  player.setLoop(true);
  await player.play("wind:2");
  pass(5);
  assert.deepEqual([player.position, context().sources.length, context().sources[0].loop], [1, 1, true]);
  // Wer sie beim Spielen ausschaltet, hört diese Runde noch zu Ende.
  player.setLoop(false);
  pass(0.5);
  assert.deepEqual([player.position, context().sources[0].loop], [1.5, false]);
});

test("beim Vergleichen beginnt der andere an derselben Stelle, ohne neu zu laden", async () => {
  const { player, seen, on, pass } = world();
  await player.play("a:4");
  await player.play("b:3", 0, ["a:4"]);
  pass(1);
  await player.play("a:4", player.position, ["b:3"]);
  assert.deepEqual([on()[0].buffer.address, on()[0].at], ["a:4", 1]);
  pass(2.5);
  await player.play("b:3", player.position, ["a:4"]);
  assert.equal(on()[0].at, 0, "so weit reicht der kürzere nicht");
  assert.deepEqual(seen.loads, ["a:4", "b:3"]);
  await player.play("c:1");
  await player.play("a:4");
  assert.equal(seen.loads.length, 4, "was niemand mehr vergleicht, behält keinen Speicher");
});

test("ein beschädigter Klang sagt es, und der nächste geht wieder", async () => {
  const { player, on } = world();
  await player.play("kaputt");
  assert.deepEqual([player.state, player.position], ["broken", 0]);
  await player.play("leer:0");
  assert.equal(player.state, "broken");
  await player.play("tor:2");
  assert.deepEqual([player.state, on().length], ["playing", 1]);
});

test("die Lautstärke gilt sofort und für jeden weiteren Klang", async () => {
  const { player, context } = world(50);
  await player.play("tor:2");
  assert.equal(context().gain.gain.value, 0.25);
  player.setVolume(100);
  assert.equal(context().gain.gain.value, 1);
  player.setVolume(0);
  player.leave();
  await player.play("tor:2");
  assert.equal(context().gain.gain.value, 0);
});

test("wer schließt, während der Ton nach einer Pause wieder anläuft, löst keinen Fehler aus", async () => {
  const { player, context } = world();
  await player.play("tor:2");
  player.pause();
  const again = player.play("tor:2");
  const closing = context();
  player.leave();
  await again;
  await settled();
  assert.deepEqual([player.state, closing.state], ["still", "closed"]);
});
