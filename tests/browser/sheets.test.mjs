import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { sheetStore } from "../../src/officorama/buero/adapters/static/sheets.mjs";

/** Zwei davon sind mehr, als liegen bleiben darf. */
const LARGE = [6000, 5000];
/** Je Adresse, was ihre Anfrage beendet, und welche Bilder wieder freigegeben sind. */
let [answer, closed] = [{}, []];

const fetch = (address, { signal }) => new Promise((resolve, reject) => {
  signal.addEventListener("abort", () => reject(signal.reason));
  answer[address] = (ok = true) => resolve({ ok, blob: async () => address });
});

beforeEach(() => {
  [answer, closed] = [{}, []];
  globalThis.createImageBitmap = async (address) => ({ address, width: LARGE[0], height: LARGE[1], close: () => closed.push(address) });
});

async function loaded(store, address) {
  const coming = store.load([address]);
  answer[address]?.();
  await coming;
}

test("wer eine Bewegung anklickt und gleich zurückgeht, behält das Bild, das zu sehen ist", async () => {
  const store = sheetStore(fetch);
  await loaded(store, "gehen");
  const late = store.load(["feuern"]);
  await store.load(["gehen"]);
  answer.feuern();
  await late;
  assert.equal(store.of("gehen")?.address, "gehen");
  assert.deepEqual(closed, ["feuern"]);
});

test("beim Wechsel geht, was am längsten niemand brauchte", async () => {
  const store = sheetStore(fetch);
  await loaded(store, "gehen");
  await loaded(store, "feuern");
  assert.deepEqual([store.of("gehen"), store.of("feuern")?.address, closed], [null, "feuern", ["gehen"]]);
});

test("was zusammen zu sehen ist, bleibt, auch wenn es zu viel ist", async () => {
  const store = sheetStore(fetch);
  const coming = store.load(["farbe", "schatten"]);
  answer.farbe();
  answer.schatten();
  await coming;
  assert.deepEqual([store.of("farbe")?.address, store.of("schatten")?.address, closed], ["farbe", "schatten", []]);
});

test("eine fehlende Datei wird gemeldet und beim nächsten Mal neu geholt", async () => {
  const store = sheetStore(fetch);
  const coming = store.load(["weg"]);
  answer.weg(false);
  await assert.rejects(coming);
  await loaded(store, "weg");
  assert.equal(store.of("weg")?.address, "weg");
});

test("beim Schließen wird alles frei, und was noch lädt, bricht ab", async () => {
  const store = sheetStore(fetch);
  await loaded(store, "gehen");
  const coming = store.load(["feuern"]);
  store.drop();
  await assert.rejects(coming);
  assert.deepEqual([store.of("gehen"), store.of("feuern"), closed], [null, null, ["gehen"]]);
});
