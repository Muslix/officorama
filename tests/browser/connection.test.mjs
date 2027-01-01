import assert from "node:assert/strict";
import { test } from "node:test";

import { Gate, pause, stayConnected } from "../../src/officorama/buero/adapters/static/connection.mjs";

class FakeStream extends EventTarget {
  closed = false;
  close() {
    this.closed = true;
  }
  open() {
    this.dispatchEvent(new Event("open"));
  }
  send(name, data) {
    this.dispatchEvent(new MessageEvent(name, { data: JSON.stringify(data) }));
  }
  break() {
    this.dispatchEvent(new Event("error"));
  }
}

/** Ein Server, der ausfallen kann, und eine Seite, die mitschreibt. */
function setUp() {
  const world = { up: true, states: 0, streams: [], pauses: [] };
  const seen = [];
  const stop = new AbortController();
  const done = stayConnected(
    {
      loadState: async () => {
        if (!world.up) throw new Error("kein Server");
        world.states += 1;
        return { nr: world.states };
      },
      openStream: () => {
        world.streams.push(new FakeStream());
        return world.streams.at(-1);
      },
      wait: async (milliseconds) => {
        world.pauses.push(milliseconds);
        world.onPause?.();
        await settle();
      },
    },
    {
      showState: (state) => seen.push(["stand", state]),
      showEvent: (event) => seen.push(["ereignis", event]),
      showConnection: (connected) => seen.push(["verbunden", connected]),
    },
    stop.signal,
  );
  return { world, seen, stop, done };
}

const settle = () => new Promise((resolve) => setImmediate(resolve));

/** Wartet begrenzt, damit ein Fehler rot wird statt endlos zu laufen. */
async function until(condition) {
  for (let round = 0; round < 1000; round += 1) {
    if (condition()) return;
    await settle();
  }
  assert.fail("nie eingetreten");
}

test("lädt zuerst den Stand und zeigt dann, was der Strom bringt", async () => {
  const { world, seen, stop, done } = setUp();
  await settle();
  world.streams[0].open();
  world.streams[0].send("stand", { nr: 7 });
  world.streams[0].send("ereignis", { art: "kommt" });
  assert.deepEqual(seen, [
    ["stand", { nr: 1 }],
    ["verbunden", true],
    ["stand", { nr: 7 }],
    ["ereignis", { art: "kommt" }],
  ]);
  stop.abort();
  await done;
  assert.equal(world.streams[0].closed, true);
  assert.equal(world.streams.length, 1);
});

test("verbindet nach einem Abbruch neu und lädt den Stand noch einmal", async () => {
  const { world, seen, stop, done } = setUp();
  await settle();
  world.streams[0].open();
  world.streams[0].break();
  assert.equal(world.streams[0].closed, true);
  await settle();
  await settle();
  assert.equal(world.streams.length, 2);
  world.streams[1].open();
  assert.deepEqual(seen, [
    ["stand", { nr: 1 }],
    ["verbunden", true],
    ["verbunden", false],
    ["stand", { nr: 2 }],
    ["verbunden", true],
  ]);
  stop.abort();
  await done;
});

test("wartet länger, solange der Server fehlt, und beginnt nach dem Erfolg wieder kurz", async () => {
  const { world, stop, done } = setUp();
  await settle();
  world.up = false;
  world.onPause = () => {
    world.up = world.pauses.length >= 6;
  };
  world.streams[0].open();
  world.streams[0].break();
  await until(() => world.streams.length === 2);
  assert.deepEqual(world.pauses, [1000, 2000, 4000, 8000, 10_000, 10_000]);
  world.streams[1].open();
  world.streams[1].break();
  await until(() => world.streams.length === 3);
  assert.equal(world.pauses.at(-1), 1000);
  stop.abort();
  await done;
});

test("ein Strom, der nie öffnet, zählt nicht als Erfolg", async () => {
  const { world, stop, done } = setUp();
  await settle();
  world.streams[0].break();
  await until(() => world.streams.length === 2);
  world.streams[1].break();
  await until(() => world.streams.length === 3);
  assert.deepEqual(world.pauses, [pause(0), pause(1)]);
  stop.abort();
  await done;
});

test("schließt das Büro, wartet jede Anfrage, bis es doch offen bleibt", async () => {
  const gate = new Gate();
  const through = [];
  const ask = (name) => gate.passed().then(() => through.push(name));
  await ask("offen");
  gate.shut();
  gate.shut();
  ask("erste");
  ask("zweite");
  await settle();
  assert.deepEqual(through, ["offen"]);
  gate.open();
  await settle();
  assert.deepEqual(through, ["offen", "erste", "zweite"]);
  await ask("danach");
  assert.equal(through.at(-1), "danach");
});

test("geht sie sofort wieder zu, kommt auch wer schon wartete nicht durch", async () => {
  const gate = new Gate();
  let through = false;
  gate.shut();
  gate.passed().then(() => {
    through = true;
  });
  gate.open();
  gate.shut();
  await settle();
  assert.equal(through, false);
  gate.open();
  await settle();
  assert.equal(through, true);
});
