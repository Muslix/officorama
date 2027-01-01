import assert from "node:assert/strict";
import { test } from "node:test";

import { BOARD, DESKS, FRAMES, DOOR, IDEAS_JAR, MEETING_TABLE, RULES, SCREEN, SHELF, SLIP_BOX, TASK_WALL, TURNTABLE } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { boardAt, boardCentre, boardsUnder, deskAt, hanging, onJar, onSlipBox, personAt, SHELF_FACE, shelfAt } from "../../src/officorama/buero/adapters/static/room/pointing.mjs";
import { floorAt, project } from "../../src/officorama/buero/adapters/static/room/projection.mjs";

const view = { scale: 50, left: 600, top: 200 };
const someone = (id, at, hip = 0.8) => ({ member: { id }, pose: { at, hip } });
const chest = ({ pose }) => project(view, ...pose.at, pose.hip + 0.4);

test("die Maus trifft, wer dort steht, vom Haar bis zu den Füßen", () => {
  const one = someone("a", [5, 5]);
  const [x] = project(view, 5, 5);
  assert.equal(personAt(view, [one], chest(one)), "a");
  assert.equal(personAt(view, [one], [x, project(view, 5, 5, 0.02)[1]]), "a");
  assert.equal(personAt(view, [one], [x, project(view, 5, 5, 1.7)[1]]), "a");
  assert.equal(personAt(view, [one], [x + 60, chest(one)[1]]), null);
  assert.equal(personAt(view, [one], [x, project(view, 5, 5, 2.2)[1]]), null);
  assert.equal(personAt(view, [], [0, 0]), null);
});

test("verdeckt einer den anderen, gilt der vordere", () => {
  const behind = someone("hinten", [5, 5]);
  const before = someone("vorn", [5.4, 5.4]);
  for (const people of [[behind, before], [before, behind]]) assert.equal(personAt(view, people, chest(before)), "vorn");
});

test("anklicken lässt sich nur, was hängt: die drei Tafeln mit einem Team oder einem Board, der Bildschirm nur mit Git", () => {
  assert.equal(hanging({ team: {}, board: {}, git: null }, "git"), null);
  assert.equal(hanging({ team: null, board: null, git: { offen: 0 } }, "git"), "git");
  const of = (office) => ["tasks", "board", "rules", null].map((board) => hanging(office, board));
  assert.deepEqual(of({ team: {}, board: null }), ["tasks", "board", "rules", null]);
  assert.deepEqual(of({ team: null, board: {} }), ["tasks", "board", "rules", null]);
  for (const office of [null, { team: null, board: null }]) assert.deepEqual(of(office), [null, null, null, null]);
});

test("die Maus trifft eine Tafel genau dort, wo sie hängt", () => {
  for (const [name, { left, from, to, bottom, top }] of [["tasks", TASK_WALL], ["board", BOARD], ["rules", RULES], ["git", SCREEN]]) {
    const at = (s, z) => boardAt(view, left ? project(view, 0, s, z) : project(view, s, 0, z));
    for (const [s, z] of [[from, bottom], [from, top], [to, bottom], [to, top]]) {
      const [inS, inZ] = [Math.sign(from + to - 2 * s) * 0.05, Math.sign(bottom + top - 2 * z) * 0.05];
      assert.equal(at(s + inS, z + inZ), name, `${name} ${s}/${z}`);
      assert.notEqual(at(s - inS, z), name);
      assert.equal(at(s, z - inZ), null);
    }
    assert.equal(boardAt(view, boardCentre(view, name)), name);
  }
  assert.equal(boardCentre(view, "minutes"), null, "das Meeting als Text hängt nirgends");
});

test("neben der Tafel mit den Arbeitsregeln trifft die Maus weder sie noch das Brett, auch nicht auf der Tür", () => {
  const at = (s, z = 1.4) => boardAt(view, project(view, s, 0, z));
  assert.deepEqual([BOARD.to - 0.05, (BOARD.to + RULES.from) / 2, RULES.from + 0.05, RULES.to - 0.05, (RULES.to + DOOR.from) / 2, (DOOR.from + DOOR.to) / 2].map((s) => at(s)), ["board", null, "rules", "rules", null, null]);
});

test("was ein Rechteck von den Tafeln verdeckt, wächst mit ihm; daneben ist es nichts", () => {
  const [x, y] = boardCentre(view, "tasks");
  const around = (half) => boardsUnder(view, { left: x - half, top: y - half, width: 2 * half, height: 2 * half });
  assert.ok(Math.abs(around(10) - 400) < 60, String(around(10)));
  assert.ok(around(20) > around(10));
  const [edge] = project(view, TASK_WALL.from, 0);
  assert.equal(boardsUnder(view, { left: edge - 100, top: y - 100, width: 99, height: 200 }), 0);
  assert.ok(boardsUnder(view, { left: edge - 100, top: y - 100, width: 104, height: 200 }) > 0, "auch ein schmaler Rand zählt");
  const [screenX, screenY] = boardCentre(view, "git");
  assert.ok(boardsUnder(view, { left: screenX - 10, top: screenY - 10, width: 20, height: 20 }) > 300, "auch an der linken Wand");
  assert.equal(boardsUnder(view, { left: x, top: 5000, width: 50, height: 50 }), 0);
});

test("die Maus trifft einen Tisch an seiner Platte und an seinen Beinen", () => {
  for (const { id, footprint: [x0, y0, x1, y1] } of DESKS) {
    const [x, y] = [(x0 + x1) / 2, (y0 + y1) / 2];
    assert.equal(deskAt(view, project(view, x, y, 0.75)), id);
    assert.equal(deskAt(view, project(view, x1 - 0.05, y1 - 0.05, 0.1)), id);
  }
  assert.equal(deskAt(view, project(view, 3.5, 5)), null);
  assert.equal(deskAt(view, [0, 0]), null);
});

test("die Maus trifft das Regal vorn und oben, und einen Rahmen nur, wenn dort ein Bild steht", () => {
  const { off, from, to, top } = SHELF_FACE;
  const [middle, inside] = [(from + to) / 2, 0.05];
  for (const y of [from + inside, middle, to - inside]) assert.equal(shelfAt(view, project(view, off, y, top / 2), 3), "shelf");
  assert.equal(shelfAt(view, project(view, off - inside, from + inside, top), 3), "shelf", "die Fensterbank");
  for (const place of [[off, from - inside, 0.3], [off, to + inside, 0.3], [off + 1, middle, 0]]) assert.equal(shelfAt(view, project(view, ...place), 3), null);
  FRAMES.forEach((frame, index) => {
    const point = project(view, frame.off, (frame.from + frame.to) / 2, (frame.bottom + frame.top) / 2);
    assert.equal(shelfAt(view, point, 3), index);
    assert.notEqual(shelfAt(view, point, index), index);
  });
});

test("die Maus trifft den Plattenspieler nur, wenn er da ist, und er steht frei zwischen den Rahmen", () => {
  const { off, from, to, bottom, top } = TURNTABLE;
  const point = project(view, off, (from + to) / 2, (bottom + top) / 2);
  assert.equal(shelfAt(view, point, 3, true), "turntable");
  assert.notEqual(shelfAt(view, point, 3), "turntable");
  for (const frame of FRAMES) assert.ok(frame.to < from || frame.from > to, "kein Rahmen steht darin");
  const [x0, y0, x1, y1] = SHELF.footprint;
  assert.ok(off > x0 && off < x1 && from > y0 && to < y1 && bottom === SHELF.height, "er steht auf dem Regal");
});

test("vom Bild zurück in den Raum kommt derselbe Punkt heraus", () => {
  const [x, y] = floorAt(view, project(view, 3, 7, 0.75), 0.75);
  assert.ok(Math.abs(x - 3) < 1e-9 && Math.abs(y - 7) < 1e-9);
});

test("das Glas steht ganz auf dem Besprechungstisch, und die Maus trifft es auch knapp daneben", () => {
  const { at: [x, y], radius, bottom, top } = IDEAS_JAR;
  const [x0, y0, x1, y1] = MEETING_TABLE.footprint;
  assert.ok(x - radius > x0 && x + radius < x1 && y - radius > y0 && y + radius < y1 && bottom >= MEETING_TABLE.height);
  const middle = boardCentre(view, "ideas");
  assert.equal(onJar(view, middle), true);
  const [, high] = project(view, x, y, top);
  assert.deepEqual([[middle[0], high - 3], [middle[0], high - 30], [middle[0] + 40, middle[1]]].map((point) => onJar(view, point)), [true, false, false]);
});

test("der Kasten unter dem schwarzen Brett ist auch zu treffen", () => {
  const { from, to, bottom, top, depth } = SLIP_BOX;
  const middle = project(view, (from + to) / 2, depth, (bottom + top) / 2);
  assert.equal(onSlipBox(view, middle), true);
  assert.deepEqual([[middle[0], middle[1] - 60], [middle[0] + 60, middle[1]], [middle[0] - 60, middle[1]], [middle[0], middle[1] + 60]].map((point) => onSlipBox(view, point)), [false, false, false, false]);
});
