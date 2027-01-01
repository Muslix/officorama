import assert from "node:assert/strict";
import { test } from "node:test";

import { oneClick, Replies, spoken } from "../../src/officorama/buero/adapters/static/inquiry.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const question = (frage, mehrere = false) => ({ frage, mehrere, antworten: [{ name: "A", erklaerung: "" }, { name: "B", erklaerung: "" }] });
const single = { id: "1", fragen: [question("Rot oder weiß?")] };
const several = { id: "2", fragen: [question("Wo?"), question("Was?", true)] };

test("nur eine einzelne Frage mit einer Antwort ist mit einem Klick erledigt", () => {
  assert.equal(oneClick(single), true);
  assert.equal(oneClick(several), false);
  assert.equal(oneClick({ fragen: [question("Was?", true)] }), false);
});

test("die Person spricht ihre Frage, bei mehreren sagt sie, wie viele es sind", () => {
  assert.equal(spoken({ rueckfrage: single }), "Rot oder weiß?");
  assert.equal(spoken({ rueckfrage: several }), "2 Fragen: Wo?");
  assert.equal(spoken({ rueckfrage: null }), "");
  assert.equal(spoken({}), "");
});

test("ist eine Antwort erlaubt, ersetzt die neue die alte, auch einen eigenen Text", () => {
  const replies = new Replies();
  replies.choose("k", single, 0, 0);
  replies.choose("k", single, 0, 1);
  assert.deepEqual([...replies.of("k", single).answers[0].chosen], [1]);
  replies.write("k", single, 0, "Gestreift");
  assert.equal(replies.of("k", single).answers[0].chosen.size, 0);
  replies.choose("k", single, 0, 0);
  assert.deepEqual(replies.take("k", single), [{ gewaehlt: [0], text: "" }]);
});

test("sind mehrere erlaubt, bleibt alles stehen, und ein zweiter Klick nimmt zurück", () => {
  const replies = new Replies();
  replies.choose("k", several, 0, 0);
  assert.equal(replies.ready("k", several), false, "die zweite Frage fehlt noch");
  assert.equal(replies.take("k", several), null);
  for (const option of [1, 0]) replies.choose("k", several, 1, option);
  replies.write("k", several, 1, "  und mehr ");
  assert.deepEqual(replies.take("k", several), [{ gewaehlt: [0], text: "" }, { gewaehlt: [0, 1], text: "und mehr" }]);
  const again = new Replies();
  again.choose("k", several, 1, 1);
  again.choose("k", several, 1, 1);
  assert.equal(again.of("k", several).answers[1].chosen.size, 0);
});

test("nur Leerzeichen sind keine Antwort und nehmen auch keine weg", () => {
  const replies = new Replies();
  replies.write("k", single, 0, "  ");
  assert.equal(replies.ready("k", single), false);
  replies.choose("k", single, 0, 1);
  replies.write("k", single, 0, " ");
  assert.deepEqual([...replies.of("k", single).answers[0].chosen], [1]);
});

test("was unterwegs ist, geht nicht zweimal hinaus und ändert sich nicht mehr", () => {
  const replies = new Replies();
  replies.choose("k", single, 0, 1);
  assert.ok(replies.take("k", single));
  assert.equal(replies.take("k", single), null);
  replies.choose("k", single, 0, 0);
  replies.write("k", single, 0, "anders");
  replies.arrived("k", single, null);
  const { answers, sent, trouble } = replies.of("k", single);
  assert.deepEqual([[...answers[0].chosen], answers[0].text, sent, trouble], [[1], "", true, null]);
  assert.equal(replies.note("k", single), "Abgeschickt.");
});

test("ging es schief, steht da, warum, und derselbe Klick versucht es noch einmal", () => {
  const replies = new Replies();
  replies.choose("k", single, 0, 1);
  replies.take("k", single);
  replies.arrived("k", single, "Voll.");
  assert.equal(replies.note("k", single), "Voll.");
  replies.overdue("k", single);
  assert.equal(replies.note("k", single), "Voll.", "sie ist nicht mehr unterwegs");
  replies.choose("k", single, 0, 1);
  assert.equal(replies.note("k", single), "");
  assert.deepEqual(replies.take("k", single), [{ gewaehlt: [1], text: "" }]);
});

test("bei mehreren Fragen bleibt nach einem Fehler alles gewählt", () => {
  const replies = new Replies();
  replies.choose("k", several, 0, 1);
  replies.choose("k", several, 1, 0);
  const first = replies.take("k", several);
  replies.arrived("k", several, "Voll.");
  assert.deepEqual(replies.take("k", several), first);
});

test("holt die Sitzung die Antwort nicht ab, schickt das Büro ihn ins Terminal", () => {
  const replies = new Replies();
  replies.choose("k", single, 0, 1);
  replies.take("k", single);
  replies.arrived("k", single, null);
  replies.overdue("k", single);
  assert.match(replies.note("k", single), /im Terminal/);
  assert.equal(replies.of("k", single).sent, true);
});

test("nach dem Umschalten steht alles in der neuen Sprache da, die Frage selbst bleibt", (t) => {
  t.after(() => speak("de"));
  const replies = new Replies();
  replies.choose("k", single, 0, 1);
  replies.take("k", single);
  replies.arrived("k", single, null);
  speak("en");
  assert.equal(replies.note("k", single), "Sent.");
  assert.equal(spoken({ rueckfrage: several }), "2 questions: Wo?");
});

test("eine erledigte Rückfrage ist vergessen, eine offene nicht", () => {
  const replies = new Replies();
  const [open, gone] = [Replies.key("a", single), Replies.key("b", single)];
  assert.notEqual(open, gone);
  for (const key of [open, gone]) replies.choose(key, single, 0, 1);
  replies.keep({ bueros: [{ personen: [{ id: "a", rueckfrage: single }, { id: "b", rueckfrage: null }] }, { personen: [] }] });
  assert.deepEqual([replies.ready(open, single), replies.ready(gone, single)], [true, false]);
});
