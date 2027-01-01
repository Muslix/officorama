import assert from "node:assert/strict";
import { test } from "node:test";

import { ChosenModels, GRACE, withChoice } from "../../src/officorama/buero/adapters/static/chosen-models.mjs";
import { chosenFor } from "../../src/officorama/buero/adapters/static/models.mjs";

const OPUS = { modell: "opus", aufwand: "xhigh" };
const SONNET = { modell: "sonnet", aufwand: "medium" };
const HAIKU = { modell: "haiku", aufwand: "low" };
const own = (rolle, choice) => ({ rolle, ...choice });
const models = (alle = OPUS, ...rollen) => ({ alle, rollen, zuletzt: [] });
const stand = (modelle = models()) => ({ zeit: "", bueros: [{ id: "a", modelle }, { id: "b", modelle: models() }] });

/** Der Server antwortet erst, wenn der Test es sagt. */
function world() {
  const sent = [];
  const waiting = [];
  const clock = { now: 0, changes: 0 };
  const chosen = new ChosenModels({
    send(...choice) {
      sent.push(choice);
      return new Promise((resolve) => waiting.push(resolve));
    },
    now: () => clock.now,
    changed: () => (clock.changes += 1),
  });
  const answer = async (trouble = null) => {
    waiting.shift()({ trouble });
    await new Promise(setImmediate);
  };
  const starts = (role, state = stand(), office = 0) => {
    const { modell, aufwand } = chosenFor(chosen.onto(state).bueros[office].modelle, role);
    return { modell, aufwand };
  };
  return { chosen, sent, clock, answer, starts };
}

test("eine Wahl rechnet sich wie auf dem Server", () => {
  const some = models(OPUS, own("Ton", SONNET), own("Spiel", HAIKU));
  assert.deepEqual(withChoice(some, "Ton", HAIKU).rollen, [own("Spiel", HAIKU), own("Ton", HAIKU)]);
  assert.deepEqual(withChoice(some, "Ton", OPUS).rollen, [own("Spiel", HAIKU)], "was für alle gilt, ist keine eigene Wahl");
  assert.deepEqual(withChoice(some, null, SONNET), models(SONNET), "für alle heißt auch für die mit einer eigenen");
  assert.deepEqual(withChoice(some, null, OPUS), models(OPUS));
  for (const [role, choice] of [["Ton", SONNET], ["Test", OPUS]]) assert.equal(withChoice(some, role, choice), some);
  assert.equal(withChoice(models(), null, OPUS).rollen.length, 0);
});

test("wer gleich nach der Wahl startet, bekommt das neue Modell, auch vor Antwort und Stand", async () => {
  const { chosen, clock, answer, starts } = world();
  const old = stand();
  assert.equal(chosen.onto(old), old);
  const done = chosen.choose("a", "Test", SONNET);
  assert.equal(clock.changes, 1);
  assert.deepEqual([starts("Test"), starts("Ton"), starts("Test", old, 1)], [SONNET, OPUS, OPUS]);
  chosen.see(old);
  await answer();
  assert.deepEqual(await done, { trouble: null });
  chosen.see(old); // Dieser Stand war schon unterwegs.
  assert.deepEqual(starts("Test"), SONNET);
  assert.deepEqual(old, stand(), "der Stand selbst bleibt, wie er kam");
});

test("sagt der Stand es auch, gilt wieder nur er", async () => {
  const { chosen, answer, starts } = world();
  chosen.choose("a", "Test", SONNET);
  await answer();
  chosen.see(stand(models(OPUS, own("Test", SONNET))));
  assert.deepEqual(starts("Test", stand(models(OPUS, own("Test", HAIKU)))), HAIKU);
});

test("sagt der Stand es nie, etwa weil ein anderes Fenster anders wählte, gilt nach einer Weile er", async () => {
  const { chosen, clock, answer, starts } = world();
  chosen.choose("a", "Test", SONNET);
  await answer();
  const other = stand(models(OPUS, own("Test", HAIKU)));
  clock.now = GRACE - 1;
  chosen.see(other);
  assert.deepEqual(starts("Test", other), SONNET);
  clock.now = GRACE;
  chosen.see(other);
  assert.deepEqual(starts("Test", other), HAIKU);
  // Auch ein Büro, das es nicht mehr gibt, bleibt nicht für immer gemerkt.
  chosen.choose("weg", "Test", SONNET);
  await answer();
  clock.now = 2 * GRACE;
  chosen.see(other);
  assert.equal(chosen.onto(other), other);
});

test("lehnt der Server ab, gilt wieder das alte", async () => {
  const { chosen, clock, answer, starts } = world();
  const done = chosen.choose("a", "Test", SONNET);
  await answer("Dieses Modell gibt es nicht.");
  assert.deepEqual(await done, { trouble: "Dieses Modell gibt es nicht." });
  assert.deepEqual([starts("Test"), clock.changes], [OPUS, 2]);
});

test("wählt der Nutzer schnell weiter, geht nur das Letzte hinaus, auch nach einer Absage", async () => {
  const { chosen, sent, answer, starts } = world();
  const calls = [SONNET, HAIKU, OPUS].map((choice) => chosen.choose("a", "Test", choice));
  assert.deepEqual(starts("Test"), OPUS);
  await answer("Dieses Modell gibt es nicht.");
  await answer();
  assert.deepEqual(sent, [["a", "Test", SONNET], ["a", "Test", OPUS]]);
  assert.deepEqual(await Promise.all(calls), Array(3).fill({ trouble: null }));
});

test("eine Wahl für alle ersetzt die davor, eine danach für eine Rolle bleibt", async () => {
  const { chosen, answer, starts } = world();
  chosen.choose("a", "Test", HAIKU);
  chosen.choose("a", null, SONNET);
  chosen.choose("a", "Ton", HAIKU);
  assert.deepEqual([starts("Test"), starts("Ton")], [SONNET, HAIKU]);
  for (let each = 0; each < 3; each += 1) await answer();
  assert.deepEqual([starts("Test"), starts("Ton")], [SONNET, HAIKU]);
  chosen.see(stand(models(SONNET)));
  assert.deepEqual(starts("Ton"), HAIKU);
  const told = stand(models(SONNET, own("Ton", HAIKU)));
  chosen.see(told);
  assert.deepEqual(starts("Ton", told), HAIKU);
});
